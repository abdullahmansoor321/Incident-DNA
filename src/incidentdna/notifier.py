import os
import httpx


def _post_discord_embed(title: str, description: str, color: int, fields: list[dict] | None = None):
    """Send a Discord embed safely. Never crashes the caller if Discord fails."""
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("Discord webhook not configured; skipping notification.")
        return

    payload = {
        "username": "IncidentDNA",
        "embeds": [
            {
                "title": title[:250],
                "description": description[:3800],
                "color": color,
                "fields": fields or [],
            }
        ],
    }

    try:
        response = httpx.post(webhook_url, json=payload, timeout=5)
        response.raise_for_status()
    except Exception as e:
        print("Discord notification failed:", e)


def notify_incident_opened(incident_id: int, app_name: str, health_url: str, error: str):
    _post_discord_embed(
        title=f"Incident #{incident_id} Detected — {app_name}",
        description="Three consecutive health checks failed. AI investigation has been queued.",
        color=15158332,  # Red
        fields=[
            {"name": "Status", "value": "OPEN", "inline": True},
            {"name": "Endpoint", "value": health_url, "inline": True},
            {"name": "Observed Error", "value": error[:900], "inline": False},
        ],
    )


def notify_investigation_completed(incident_id: int, job_id: int, app_name: str, report: str):
    snippet = report.strip()
    if len(snippet) > 1600:
        snippet = snippet[:1600] + "\n\n...*(Full report on Dashboard: http://localhost:8000)*"
    else:
        snippet += "\n\n*Dashboard: http://localhost:8000*"

    _post_discord_embed(
        title=f"AI Investigation Ready — Incident #{incident_id} (Job #{job_id})",
        description=snippet,
        color=3447003,  # Blue
        fields=[
            {"name": "Application", "value": app_name, "inline": True},
            {"name": "Job Status", "value": "COMPLETED", "inline": True},
        ],
    )


def notify_incident_resolved(app_name: str, health_url: str):
    _post_discord_embed(
        title=f"Recovered — {app_name} is Healthy Again",
        description="Health checks succeeded. Open incident has been marked RESOLVED.",
        color=3066993,  # Green
        fields=[
            {"name": "Status", "value": "RESOLVED", "inline": True},
            {"name": "Endpoint", "value": health_url, "inline": True},
        ],
    )


if __name__ == "__main__":
    notify_incident_opened(
        incident_id=0,
        app_name="Test Application",
        health_url="http://localhost:8001/health",
        error="Discord integration test alert",
    )