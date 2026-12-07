from pathlib import Path


def get_application_logs() -> str:
    """Retrieve recent logs from the monitored application."""

    log_path = Path("logs/test_app.log")

    if not log_path.exists():
        return "Application logs are unavailable"

    content = log_path.read_text(encoding="utf-8")

    lines = content.splitlines()

    recent_lines = lines[-20:]

    return "\n".join(recent_lines)


if __name__ == "__main__":
    print(get_application_logs())