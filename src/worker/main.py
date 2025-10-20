import time
import json
import logging
import os
from elasticsearch import Elasticsearch
from dotenv import load_dotenv
from src.worker.pipeline import process_rag_task
from src.worker.database import TaskQueue

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Configuration ---
# Azure OpenAI
AZURE_KEY = os.getenv('AZURE_OPENAI_KEY')
ENDPOINT_EMBED = os.getenv('AZURE_OPENAI_ENDPOINT')
ENDPOINT_API = os.getenv("ENDPOINT_URL")
DEPLOYMENT = os.getenv("DEPLOYMENT_NAME")
SUBSCRIPTION_KEY = os.getenv("AZURE_OPENAI_API_KEY")

# Elasticsearch
ELASTICSEARCH_HOSTS = os.getenv('ELASTICSEARCH_HOSTS', 'http://localhost:9200').split(',')
ELASTICSEARCH_USER = os.getenv('ELASTICSEARCH_USER')
ELASTICSEARCH_PWD = os.getenv('ELASTICSEARCH_PASSWORD')

# Database
CONNECTION_STRING = os.getenv("SQL_SERVER_CNXN_STR_IA")

# OCR APIs
URL_API_OCR_GAMPES = os.getenv("URL_API_OCR_GAMPES")
URL_API_OCR_MNI = os.getenv("URL_API_OCR_MNI")

# Worker settings
MAX_ATTEMPTS = 3
POLL_INTERVAL = 5  # seconds

def get_es_client():
    """Initializes and returns an Elasticsearch client."""
    if ELASTICSEARCH_USER and ELASTICSEARCH_PWD:
        return Elasticsearch(
            ELASTICSEARCH_HOSTS,
            basic_auth=(ELASTICSEARCH_USER, ELASTICSEARCH_PWD),
        )
    return Elasticsearch(ELASTICSEARCH_HOSTS)

def main():
    """Main worker loop to process tasks from the queue."""
    logging.info("Worker started. Waiting for tasks...")
    es_client = get_es_client()
    task_queue = TaskQueue(CONNECTION_STRING)

    while True:
        try:
            task = task_queue.get_next_task()

            if task:
                task_id, elasticsearch_id, attempts, payload_str = task

                if attempts >= MAX_ATTEMPTS:
                    logging.warning(f"Task {task_id} exceeded max attempts. Marking as error.")
                    task_queue.update_task_status(
                        task_id=task_id,
                        status=429,
                        attempts=attempts + 1,
                        error_message="Maximum number of attempts exceeded"
                    )
                    continue

                logging.info(f"Processing task {task_id} (Attempt {attempts + 1}/{MAX_ATTEMPTS})")

                try:
                    payload = json.loads(payload_str)
                    process_rag_task(
                        task_id=elasticsearch_id,
                        payload=payload,
                        es=es_client,
                        connection_string=CONNECTION_STRING,
                        azure_key=AZURE_KEY,
                        endpoint_embed=ENDPOINT_EMBED,
                        endpoint_api=ENDPOINT_API,
                        deployment=DEPLOYMENT,
                        subscription_key=SUBSCRIPTION_KEY,
                        url_api_ocr_gampes=URL_API_OCR_GAMPES,
                        url_api_ocr_mni=URL_API_OCR_MNI,
                    )

                    task_queue.update_task_status(
                        task_id=task_id,
                        status=200,
                        attempts=attempts + 1
                    )
                    logging.info(f"Task {task_id} processed successfully.")

                except Exception as e:
                    logging.error(f"Error processing task {task_id}: {e}", exc_info=True)
                    task_queue.update_task_status(
                        task_id=task_id,
                        status=500,
                        attempts=attempts + 1,
                        error_message=str(e)
                    )
            else:
                time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logging.info("Worker shutting down.")
            break
        except Exception as e:
            logging.error(f"An unexpected error occurred in the main loop: {e}", exc_info=True)
            time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    main()
