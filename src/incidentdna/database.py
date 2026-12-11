from datetime import datetime
import psycopg


def _to_local_naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def create_incident(application_name, health_url, failure_count, error, last_log_error=None):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO incidents (
                application_name,
                health_url,
                failure_count,
                error,
                last_log_error
            )
            VALUES (%s, %s, %s, %s, %s)

            ON CONFLICT (health_url)
            WHERE status = 'OPEN'
            DO NOTHING

            RETURNING id, detected_at
            """,
            (application_name, health_url, failure_count, error, last_log_error),
        )

        result = cursor.fetchone()

        if result is None:
            return None

        incident_id, detected_at = result

        cursor.execute(
            """
            INSERT INTO investigation_jobs (
                incident_id,
                job_type,
                trigger_error,
                triggered_at
            )
            VALUES (%s, 'INITIAL', %s, %s)
            """,
            (incident_id, error, detected_at),
        )

        return incident_id


def maybe_schedule_followup(
    health_url,
    observed_error,
    latest_error_dt,
    latest_error_msg,
    failure_count: int | None = None,
):
    """Update open incident failure_count and schedule a follow-up job ONLY if no active job exists and a new error appeared."""

    with psycopg.connect(connect_timeout=5) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, error, last_log_error
            FROM incidents
            WHERE health_url = %s
              AND status = 'OPEN'
            """,
            (health_url,),
        )
        incident_row = cursor.fetchone()
        if incident_row is None:
            return None

        incident_id, previous_error, previous_log_error = incident_row

        if failure_count is not None:
            cursor.execute(
                """
                UPDATE incidents
                SET failure_count = GREATEST(failure_count, %s)
                WHERE id = %s
                """,
                (failure_count, incident_id),
            )

        cursor.execute(
            """
            SELECT status, created_at
            FROM investigation_jobs
            WHERE incident_id = %s
            ORDER BY id DESC
            LIMIT 1
            """,
            (incident_id,),
        )
        job_row = cursor.fetchone()

        if job_row is not None and job_row[0] in ("PENDING", "RUNNING"):
            return None

        last_job_time = _to_local_naive(job_row[1]) if job_row else None
        error_changed = observed_error != previous_error
        new_distinct_log_error = (
            latest_error_dt is not None
            and latest_error_msg is not None
            and latest_error_msg != previous_log_error
            and (last_job_time is None or latest_error_dt > last_job_time)
        )

        if not (error_changed or new_distinct_log_error):
            return None

        cursor.execute(
            """
            UPDATE incidents
            SET error = %s,
                last_log_error = COALESCE(%s, last_log_error)
            WHERE id = %s
            """,
            (observed_error, latest_error_msg, incident_id),
        )

        cursor.execute(
            """
            INSERT INTO investigation_jobs (
                incident_id,
                job_type,
                previous_error,
                trigger_error,
                triggered_at
            )
            VALUES (%s, 'FOLLOWUP', %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (incident_id)
            WHERE status IN ('PENDING', 'RUNNING')
            DO NOTHING
            RETURNING id
            """,
            (incident_id, previous_error, observed_error),
        )
        new_job = cursor.fetchone()
        return new_job[0] if new_job else None


def is_incident_open(incident_id: int) -> bool:
    """Return True if the incident is still OPEN."""
    with psycopg.connect(connect_timeout=5) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT status FROM incidents WHERE id = %s",
            (incident_id,),
        )
        row = cursor.fetchone()
        return row is not None and row[0] == "OPEN"


def resolve_incident(health_url):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE incidents
            SET status = 'RESOLVED',
                resolved_at = CURRENT_TIMESTAMP
            WHERE health_url = %s
              AND status = 'OPEN'
            """,
            (health_url,),
        )

        return cursor.rowcount


def claim_pending_job(stale_minutes: int = 5):

    with psycopg.connect(
        connect_timeout=5,
        row_factory=psycopg.rows.dict_row,
    ) as conn:

        cursor = conn.cursor()

        # Reclaim stale RUNNING jobs if a previous worker crashed mid-investigation
        cursor.execute(
            """
            UPDATE investigation_jobs
            SET status = 'FAILED',
                error_message = 'WorkerTimeoutError: stale RUNNING job reclaimed',
                completed_at = CURRENT_TIMESTAMP
            WHERE status = 'RUNNING'
              AND COALESCE(started_at, created_at) < CURRENT_TIMESTAMP - (%s * INTERVAL '1 minute')
            """,
            (stale_minutes,),
        )

        cursor.execute(
            """
            WITH next_job AS (
                SELECT id
                FROM investigation_jobs
                WHERE status = 'PENDING'
                ORDER BY id
                LIMIT 1
                FOR UPDATE SKIP LOCKED
            )

            UPDATE investigation_jobs AS j
            SET status = 'RUNNING',
                started_at = CURRENT_TIMESTAMP

            FROM next_job, incidents AS i

            WHERE j.id = next_job.id
            AND i.id = j.incident_id

            RETURNING
                j.id AS job_id,
                j.job_type,
                j.previous_error,
                COALESCE(j.trigger_error, i.error) AS trigger_error,
                COALESCE(j.triggered_at, i.detected_at) AS triggered_at,
                i.id AS incident_id,
                i.application_name,
                i.health_url,
                i.detected_at,
                i.failure_count,
                i.error
            """
        )

        return cursor.fetchone()


def complete_job(job_id, report):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE investigation_jobs

            SET status = 'COMPLETED',
                report = %s,
                completed_at = CURRENT_TIMESTAMP

            WHERE id = %s
            AND status = 'RUNNING'
            """,
            (report, job_id),
        )


def fail_job(job_id, error_message):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE investigation_jobs

            SET status = 'FAILED',
                error_message = %s,
                completed_at = CURRENT_TIMESTAMP

            WHERE id = %s
            AND status = 'RUNNING'
            """,
            (error_message, job_id),
        )


def get_incidents_with_jobs(limit: int = 20):
    """Fetch recent incidents along with all of their investigation jobs for the dashboard."""
    with psycopg.connect(
        connect_timeout=5,
        row_factory=psycopg.rows.dict_row,
    ) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            WITH recent_incidents AS (
                SELECT
                    id,
                    application_name,
                    health_url,
                    detected_at,
                    resolved_at,
                    failure_count,
                    error,
                    status
                FROM incidents
                ORDER BY id DESC
                LIMIT %s
            )
            SELECT
                i.id AS incident_id,
                i.application_name,
                i.health_url,
                i.detected_at,
                i.resolved_at,
                i.failure_count,
                i.error,
                i.status AS incident_status,
                j.id AS job_id,
                j.status AS job_status,
                j.job_type,
                j.trigger_error,
                j.triggered_at,
                j.created_at AS job_created_at,
                j.completed_at AS job_completed_at,
                j.report,
                j.error_message AS job_error
            FROM recent_incidents AS i
            LEFT JOIN investigation_jobs AS j ON j.incident_id = i.id
            ORDER BY i.id DESC, j.id DESC
            """,
            (limit,),
        )
        rows = cursor.fetchall()

    incidents_map = {}
    for row in rows:
        inc_id = row["incident_id"]
        if inc_id not in incidents_map:
            incidents_map[inc_id] = {
                "id": inc_id,
                "application_name": row["application_name"],
                "health_url": row["health_url"],
                "detected_at": row["detected_at"].isoformat() if row["detected_at"] else None,
                "resolved_at": row["resolved_at"].isoformat() if row["resolved_at"] else None,
                "failure_count": row["failure_count"],
                "error": row["error"],
                "status": row["incident_status"],
                "jobs": [],
            }
        if row["job_id"] is not None:
            incidents_map[inc_id]["jobs"].append(
                {
                    "id": row["job_id"],
                    "status": row["job_status"],
                    "job_type": row["job_type"],
                    "trigger_error": row["trigger_error"],
                    "triggered_at": row["triggered_at"].isoformat() if row["triggered_at"] else None,
                    "created_at": row["job_created_at"].isoformat() if row["job_created_at"] else None,
                    "completed_at": row["job_completed_at"].isoformat() if row["job_completed_at"] else None,
                    "report": row["report"],
                    "error_message": row["job_error"],
                }
            )

    return list(incidents_map.values())