from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from typing import Dict, Any
import uuid
import logging
import os
import sys
from dotenv import load_dotenv
from elasticsearch.exceptions import NotFoundError

from src.api.database import Database
from src.api.elasticsearch_client import ElasticsearchClient

# Load environment variables
load_dotenv()

# --- Configuration ---
# Elasticsearch
ELASTICSEARCH_HOST = os.getenv('ELASTICSEARCH_HOST')
ELASTICSEARCH_USER = os.getenv('ELASTICSEARCH_USER')
ELASTICSEARCH_PWD = os.getenv('ELASTICSEARCH_PASSWORD')
ELASTICSEARCH_HOSTS = os.getenv('ELASTICSEARCH_HOSTS', 'http://localhost:9200').split(',')
INDEX_RESPONSES = os.getenv('ELASTICSEARCH_INDEX_RESPONSES', 'gampes_agent_responses')

# Database
CONNECTION_STRING = os.getenv("SQL_SERVER_CNXN_STR_IA")

# --- Initialize Clients ---
db = Database(CONNECTION_STRING)
es_client = ElasticsearchClient(
    hosts=ELASTICSEARCH_HOSTS,
    user=ELASTICSEARCH_USER,
    password=ELASTICSEARCH_PWD
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

app = FastAPI()

@app.on_event("startup")
def startup_event():
    """Application startup event handler."""
    if not db.check_connection():
        logging.critical("Application startup failed: could not connect to the database.")
        sys.exit(1)
    if not es_client.check_connection():
        logging.critical("Application startup failed: could not connect to Elasticsearch.")
        sys.exit(1)

# --- API Endpoints ---
class RAGPayload(BaseModel):
    id_documentos_mni: list
    id_documentos_gampes: list
    prompt_text: str
    idfuncao: str
    idorgao: str
    user: str

class EvalData(BaseModel):
    id: str
    eval: bool
    info: str

@app.post("/rag", status_code=status.HTTP_202_ACCEPTED)
async def rag_async_trigger(payload: RAGPayload):
    task_id = str(uuid.uuid4())
    elasticsearch_url = f"{ELASTICSEARCH_HOST}/{INDEX_RESPONSES}/_doc/{task_id}"

    try:
        es_client.create_initial_document(INDEX_RESPONSES, task_id, payload.model_dump())
        db.insert_task(task_id, payload.model_dump())
    except Exception as e:
        logging.error(f"Failed to create task {task_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create task.")

    return {
        "task_id": task_id,
        "url": elasticsearch_url,
        "message": "Request received and processing started in the background."
    }

@app.get("/rag/status/{task_id}")
async def get_rag_status(task_id: str):
    try:
        return es_client.get_task_status(INDEX_RESPONSES, task_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail=f"Task ID '{task_id}' not found.")
    except Exception:
        raise HTTPException(status_code=500, detail="Error querying task status.")

@app.post("/evaluate", status_code=status.HTTP_201_CREATED)
async def save_evaluation(data: EvalData):
    try:
        db.save_evaluation(data.id, data.eval, data.info)
        return {"message": "Evaluation saved successfully"}
    except pyodbc.IntegrityError:
        raise HTTPException(status_code=400, detail="Duplicate ID - This evaluation already exists")
    except Exception:
        raise HTTPException(status_code=500, detail="Database error")
