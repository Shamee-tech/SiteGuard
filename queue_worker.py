
from database.connection import SessionLocal
from database.models import MonitoringLog
from monitoring import check_registered_websites
from azure_storage import save_monitoring_log_to_table
import json
from datetime import datetime, timezone
from uuid import uuid4

def enqueue_monitoring_job(queue_client):
    """Add a monitoring job to Azure Storage Queue."""

    job = {
        "job_id": str(uuid4()),
        "job_type": "monitor_all",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    queue_client.send_message(json.dumps(job))

    return job




def process_monitoring_job(
    job,
    table_client,
    session_factory=SessionLocal,
    monitoring_function=check_registered_websites
):
    """Process monitoring and synchronize SQL history to Azure Tables."""

    if not isinstance(job, dict):
        raise ValueError("Invalid monitoring job.")

    if job.get("job_type") != "monitor_all":
        raise ValueError("Unsupported monitoring job type.")

    created_at = job.get("created_at")

    if not created_at:
        raise ValueError("Monitoring job has no creation timestamp.")

    job_created_at = datetime.fromisoformat(created_at)

    db = session_factory()

    try:
        results = monitoring_function(
            db,
            job_id=job.get("job_id")
        )

        logs = (
            db.query(MonitoringLog)
            .filter(MonitoringLog.job_id == job.get("job_id"))
            .all()
        )

        for log in logs:
            save_monitoring_log_to_table(table_client, log)

        print(
            f"Monitoring job synchronized {len(logs)} "
            "history records to Azure Table Storage."
        )

        return results

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def consume_monitoring_queue(
    queue_client,
    table_client,
    stop_event,
    poll_interval=5
):
    """Receive and process monitoring jobs from Azure Queue."""

    import time

    while not stop_event.is_set():

        try:
            messages = queue_client.receive_messages(
                messages_per_page=1,
                visibility_timeout=300
            )

            message_found = False

            for message in messages:
                message_found = True

                try:
                    job = json.loads(message.content)

                    process_monitoring_job(job, table_client)

                    queue_client.delete_message(
                        message.id,
                        message.pop_receipt
                    )

                    print(
                        f"Monitoring job {job.get('job_id')} completed."
                    )

                except Exception as error:
                    print(f"Monitoring job failed: {error}")

            if not message_found:
                stop_event.wait(poll_interval)

        except Exception as error:
            print(f"Queue polling error: {error}")
            stop_event.wait(poll_interval)
