from datetime import datetime
from threading import Event, Lock, Thread

from .emailer import send_due_pending_reminders


_scheduler_lock = Lock()
_scheduler_stop = Event()
_scheduler_thread = None


def _seconds_until_next_minute():
    current_time = datetime.now()
    return max(1, 60 - current_time.second)


def _run_scheduler():
    while not _scheduler_stop.is_set():
        try:
            send_due_pending_reminders()
        except Exception as error:
            print(f"Email scheduler error: {error}")
        _scheduler_stop.wait(_seconds_until_next_minute())


def start_email_scheduler():
    global _scheduler_thread
    with _scheduler_lock:
        if _scheduler_thread and _scheduler_thread.is_alive():
            return _scheduler_thread
        _scheduler_stop.clear()
        _scheduler_thread = Thread(
            target=_run_scheduler,
            name="ppd-email-scheduler",
            daemon=True,
        )
        _scheduler_thread.start()
        return _scheduler_thread
