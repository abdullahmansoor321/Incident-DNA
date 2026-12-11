import time
import psycopg

from database import (
    claim_pending_job,
    complete_job,
    fail_job,
    is_incident_open,
)
from investigator import investigate
from notifier import notify_investigation_completed


while True:

    try:

        job = claim_pending_job()

        if job is None:
            time.sleep(2)
            continue

        job_id = job["job_id"]

        print("Investigation started:", job_id)

        try:

            report = investigate(job)

        except Exception as e:

            error_message = f"{type(e).__name__}: {e}"[:500]

            fail_job(job_id, error_message)

            print("Investigation failed:", error_message)

        else:

            complete_job(job_id, report)

            print("Investigation completed:", job_id)
            print("\n" + "=" * 60)
            print("INVESTIGATION REPORT")
            print("=" * 60)
            print(report)
            print("=" * 60 + "\n")

            if is_incident_open(job["incident_id"]):
                notify_investigation_completed(
                    incident_id=job["incident_id"],
                    job_id=job_id,
                    app_name=job["application_name"],
                    report=report,
                )
            else:
                print("Incident already resolved; skipping post-recovery Discord alert.")

    except psycopg.Error:

        print("Worker database operation failed")

        time.sleep(5)