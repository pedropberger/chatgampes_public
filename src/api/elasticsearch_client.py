from elasticsearch import Elasticsearch, ApiError, TransportError
from elasticsearch.exceptions import NotFoundError
import logging
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class ElasticsearchClient:
    def __init__(self, hosts, user=None, password=None):
        if user and password:
            self.es = Elasticsearch(hosts, basic_auth=(user, password))
        else:
            self.es = Elasticsearch(hosts)

    def check_connection(self):
        try:
            if self.es.ping():
                logging.info("Elasticsearch connection successful.")
                return True
            else:
                logging.error("Elasticsearch connection failed: ping returned False.")
                return False
        except TransportError as e:
            logging.error(f"Elasticsearch connection failed: {e}")
            return False

    def create_initial_document(self, index, task_id, payload):
        try:
            initial_doc_body = {
                "status": 202,
                "texto_resposta": "processing request",
                "texto_aux": payload.get('prompt_text', ''),
                "data_criacao": datetime.now(timezone.utc).isoformat(),
            }
            self.es.index(index=index, id=task_id, document=initial_doc_body)
            logging.info(f"Initial Elasticsearch document {task_id} created.")
        except (ApiError, TransportError) as e:
            logging.error(f"Failed to create initial Elasticsearch document for task {task_id}: {e}")
            raise

    def get_task_status(self, index, task_id):
        try:
            return self.es.get(index=index, id=task_id)["_source"]
        except NotFoundError:
            raise
        except (ApiError, TransportError) as e:
            logging.error(f"Elasticsearch error fetching status for task {task_id}: {e}")
            raise
