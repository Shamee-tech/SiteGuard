import os
from functools import lru_cache

from azure.identity import DefaultAzureCredential
from azure.storage.queue import QueueClient
from azure.data.tables import TableClient


@lru_cache(maxsize=1)
def get_azure_storage_clients():
    queue_url = os.getenv("AZURE_STORAGE_QUEUE_URL")
    table_url = os.getenv("AZURE_STORAGE_TABLE_URL")

    if not queue_url or not table_url:
        raise RuntimeError(
            "Azure Storage environment variables are missing."
        )

    credential = DefaultAzureCredential()

    queue_client = QueueClient.from_queue_url(
        queue_url,
        credential=credential
    )

    table_client = TableClient(
        endpoint=table_url,
        table_name="siteguardmonitoringhistory",
        credential=credential
    )

    return queue_client, table_client

def save_monitoring_log_to_table(table_client, log):
    """Save one SQL monitoring log to Azure Table Storage."""

    entity = {
        "PartitionKey": str(log.website_id),
        "RowKey": str(log.id),
        "status": log.status,
        "http_status_code": log.http_status_code,
        "response_time": log.response_time,
        "checked_at": (
            log.checked_at.isoformat()
            if log.checked_at
            else None
        ),
        "error_message": log.error_message
    }

    # Remove optional properties with None values.
    entity = {
        key: value
        for key, value in entity.items()
        if value is not None
    }

    table_client.upsert_entity(
        entity=entity,
        mode="MERGE"
    )

    return entity
