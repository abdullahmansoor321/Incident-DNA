import httpx
import time
import psycopg

from database import (
    create_incident,
    maybe_schedule_followup,
    resolve_incident,
)
from evidence import get_latest_error_log_info
from notifier import notify_incident_opened, notify_incident_resolved

url = "http://localhost:8001/health"

application_name = "Test Application"

failure_count = 0

while True:

    error = None

    try:
        response = httpx.get(url, timeout=5)

        if response.status_code == 200:
            print("Application is available")

        else:
            error = f"HTTP {response.status_code}"

    except httpx.RequestError as e:
        error = str(e)

    try:

        if error is None:

            failure_count = 0

            resolved = resolve_incident(url)

            if resolved > 0:
                print("Incident resolved!")
                notify_incident_resolved(application_name, url)

        else:

            failure_count += 1

            print("Health check failed:", error)
            print("Failure count:", failure_count)

            if failure_count >= 3:

                latest_err_dt, latest_err_msg = get_latest_error_log_info()

                incident_id = create_incident(
                    application_name,
                    url,
                    failure_count,
                    error,
                    latest_err_msg,
                )

                if incident_id is not None:
                    print("Incident created:", incident_id)
                    notify_incident_opened(incident_id, application_name, url, error)
                else:
                    followup_job_id = maybe_schedule_followup(
                        url,
                        error,
                        latest_err_dt,
                        latest_err_msg,
                        failure_count=failure_count,
                    )
                    if followup_job_id is not None:
                        print("New evidence detected! Follow-up job created:", followup_job_id)

    except psycopg.Error as e:
        print("IncidentDNA database error:", e)

    time.sleep(5)