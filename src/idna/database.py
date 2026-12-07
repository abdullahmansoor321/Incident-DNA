import psycopg


def create_incident(application_name, health_url, failure_count, error):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO incidents (
                application_name,
                health_url,
                failure_count,
                error
            )
            VALUES (%s, %s, %s, %s)

            ON CONFLICT (health_url)
            WHERE status = 'OPEN'
            DO NOTHING

            RETURNING id
            """,
            (application_name, health_url, failure_count, error)
        )

        result = cursor.fetchone()

        if result is None:
            return None

        incident_id = result[0]

        cursor.execute(
            """
            INSERT INTO investigation_jobs (incident_id)
            VALUES (%s)
            """,
            (incident_id,)
        )

        return incident_id
    
def resolve_incident(health_url):

    with psycopg.connect(connect_timeout=5) as conn:

        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE incidents
            SET status = 'RESOLVED'
            WHERE health_url = %s
            AND status = 'OPEN'
            """,
            (health_url,)
        )

        return cursor.rowcount