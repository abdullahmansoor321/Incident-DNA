from datetime import datetime, timedelta
from pathlib import Path


def _to_local_naive(value) -> datetime | None:
    """Convert a datetime or ISO string to local naive datetime."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None

    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def get_logs_for_incident(
    detected_at,
    minutes_before: int = 5,
    max_lines: int = 80,
    future_buffer_seconds: int = 15,
) -> str:
    """Retrieve application logs from `minutes_before` before `detected_at` up to `detected_at + future_buffer_seconds`."""

    log_path = Path("logs/test_app.log")

    if not log_path.exists():
        return "Application logs are unavailable."

    lines = log_path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return "Application log file is empty."

    safe_minutes = max(1, min(minutes_before, 60))
    target_dt = _to_local_naive(detected_at)

    if target_dt is None:
        recent = lines[-20:]
        return (
            "[Note: Incident timestamp unavailable; showing last 20 log lines]\n"
            + "\n".join(recent)
        )

    start_dt = target_dt - timedelta(minutes=safe_minutes)
    end_dt = target_dt + timedelta(seconds=max(0, future_buffer_seconds))
    filtered: list[str] = []
    include_entry = False

    for line in lines:
        try:
            log_dt = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S")
            include_entry = start_dt <= log_dt <= end_dt
        except ValueError:
            pass

        if include_entry:
            filtered.append(line)

    if not filtered:
        return (
            f"No application logs found between "
            f"{start_dt.strftime('%Y-%m-%d %H:%M:%S')} and "
            f"{end_dt.strftime('%Y-%m-%d %H:%M:%S')} "
            f"({safe_minutes} minutes before target timestamp)."
        )

    return "\n".join(filtered[-max_lines:])


def get_latest_error_log_info() -> tuple[datetime | None, str | None]:
    """Return (local_naive_dt, error_message) of the most recent ERROR line in test_app.log."""
    log_path = Path("logs/test_app.log")
    if not log_path.exists():
        return None, None

    lines = log_path.read_text(encoding="utf-8").splitlines()
    for line in reversed(lines):
        if " - ERROR - " in line:
            try:
                dt = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S")
                msg = line.split(" - ERROR - ", 1)[1].strip()
                return dt, msg
            except ValueError:
                continue
    return None, None


if __name__ == "__main__":
    print(get_logs_for_incident(datetime.now(), minutes_before=60))