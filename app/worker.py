import sqlite3
import threading
import time
from datetime import datetime

from app.config import LOCAL_TIMEZONE, config
from app.enums import Emoji
from app.logger import get_logger
from app.memos.client import add_comment, archive_memo, get_memo
from app.notifier.ntfy import send_reminder
from app.store import database, repository

log = get_logger(__name__)


def _format_message(text: str, due_at: int, now_ts: int) -> str:
    return f"{text} (опоздало)" if now_ts - due_at > config.OVERDUE_THRESHOLD_SECONDS else text


def _cancel_memo(row: sqlite3.Row, conn: sqlite3.Connection, now_ts: int, reason: str) -> None:
    log.info("Memo %s canceled, cancel id=%s, reason=%s", row["memo_id"], row["id"], reason)
    repository.mark_cancelled(conn, row["id"], when=now_ts)


def _error_memo(row: sqlite3.Row, conn: sqlite3.Connection, now_ts: int) -> None:
    repository.mark_error(conn, row["id"], when=now_ts)
    attempts = row["attempts"] + 1
    add_comment(row["memo_id"], f"{Emoji.WARNING} Ошибка отправки (попытка {attempts})")
    log.warning("Failed reminder id=%s attempts=%s", row["id"], attempts)


def _handle_memo(row: sqlite3.Row, conn: sqlite3.Connection, now_ts: int) -> bool:
    result = get_memo(row["memo_id"])

    if result.status == "not_found":
        _cancel_memo(row, conn, now_ts, "deleted")
        return False

    if result.status == "ok" and result.memo is not None and result.memo.state != "NORMAL":
        _cancel_memo(row, conn, now_ts, "archived")
        return False

    if result.status == "error":
        log.warning("Memos unavailable, sending anyway id=%s", row["id"])

    msg = _format_message(row["text"], row["due_at"], now_ts)
    send_result = send_reminder(msg)
    if not send_result:
        _error_memo(row, conn, now_ts)
        return False

    repository.mark_sent(conn, row["id"], when=now_ts)

    if result.status == "ok":
        if not archive_memo(row["memo_id"]):
            log.warning("Sent but archive failed memo=%s", row["memo_id"])

        now_local = datetime.fromtimestamp(now_ts, tz=LOCAL_TIMEZONE)
        add_comment(row["memo_id"], f"{Emoji.OK} Отправлено {now_local:%d.%m.%Y %H:%M}")

    log.info("Sent reminder id=%s", row["id"])
    return True


def run_once(conn: sqlite3.Connection, now_ts: int | None = None) -> int:
    now_ts = int(time.time()) if now_ts is None else now_ts
    rows = repository.fetch_due(conn, now_ts=now_ts)
    sent = 0

    for row in rows:
        result = _handle_memo(row, conn, now_ts)
        if not result:
            continue
        sent += 1
    return sent


def run_loop(db_path: str, stop_event: threading.Event) -> None:
    conn = database.connect(db_path)
    log.info("Started, interval=%ss.", config.WORKER_INTERVAL)

    try:
        while not stop_event.is_set():
            try:
                sent = run_once(conn)
                log.info("Sent %d reminder(s)", sent)
            except Exception as exception:
                log.exception("Failed %s", exception)
            stop_event.wait(config.WORKER_INTERVAL)
    finally:
        conn.close()
        log.info("Stopped")
