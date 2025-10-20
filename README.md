# RAG Gampes Chatbot

This repository contains the code for a Retrieval Augmented Generation (RAG) chatbot, divided into two main components: an **API** to receive requests and a **Worker** to process them asynchronously.

## Architecture

The system is designed to handle chat requests robustly and scalably, following the flow below:

1.  **Request Reception**: The **API**, built with FastAPI, receives a chat request through a POST endpoint.
2.  **Task Creation**: The API creates an initial record in Elasticsearch with the status "processing" and inserts a new task into the `fila_processamento_agentes` table in a SQL Server database. The API immediately returns a `task_id` and a URL to query the task status.
3.  **Asynchronous Processing**: The **Worker** continuously monitors the task queue in SQL Server. When it finds a new task, it starts processing it.
4.  **RAG Pipeline**: For each task, the Worker executes a complete RAG pipeline:
    *   **Document Retrieval**: Fetches relevant documents and pages from data sources (OCR APIs, Elasticsearch).
    *   **Enhanced Prompt Generation**: Uses a language model to refine and optimize the user's original prompt.
    *   **Hybrid Search**: Performs BM25 (keyword-based) and vector similarity searches to find the most relevant snippets in the documents.
    *   **Reranking**: Combines and reranks the search results to select the best candidates.
    *   **Response Generation**: Assembles a final prompt with the retrieved context and sends it to a language model to generate the answer.
5.  **Storage and Update**: The final response is stored in Elasticsearch, and the task status is updated to "completed" in SQL Server. The user can query the final result through the status URL provided by the API.

## Features

*   **Asynchronous Processing**: Allows the API to respond quickly while heavy processing is done in the background.
*   **Hybrid Search and Reranking**: Combines the best of keyword and semantic searches for greater accuracy in information retrieval.
*   **Scalability**: The queue-based architecture allows scaling the number of workers to handle a higher load of requests.
*   **Task Monitoring**: Endpoints to check the status and result of each request.
*   **Detailed Logging**: Records the pipeline phases and performance metrics in the database.

## Technologies Used

*   **Backend**: Python
*   **API**: FastAPI, Uvicorn
*   **Worker**: Python (processing loop)
*   **Database**: SQL Server (for the task queue and logs)
*   **Search and Response Storage**: Elasticsearch
*   **Language Models**: Azure OpenAI
*   **Containerization**: Docker

## Prerequisites

*   Docker and Docker Compose
*   Access to a SQL Server instance
*   Access to an Elasticsearch cluster
*   Credentials for the Azure OpenAI APIs

## Installation and Execution

### 1. Environment Setup

1.  **Clone the repository**:
    ```sh
    git clone https://github.com/your-username/rag_gampes_chatbot.git
    cd rag_gampes_chatbot
    ```

2.  **Create the environment files**:
    *   In the project root, create a `.env` file from the `worker/.env_exemple` example.
    *   Fill in the environment variables with the correct credentials and endpoints for SQL Server, Elasticsearch, and Azure OpenAI.

### 2. Running with Docker

The project is configured to run with Docker.

1.  **Build the API and Worker images**:
    ```sh
    docker build -t rag-gampes-api -f API/dockerfile .
    docker build -t rag-gampes-worker -f worker/Dockerfile .
    ```

2.  **Start the containers**:
    You can use `docker run` to start each service individually or create a `docker-compose.yml` file to orchestrate both.

    *   **For the API**:
        ```sh
        docker run -d --name rag_api_container --env-file .env -p 8000:8000 rag-gampes-api
        ```
    *   **For the Worker**:
        ```sh
        docker run -d --name rag_worker_container --env-file .env rag-gampes-worker
        ```

## How to Use the API

### 1. Send a Chat Request

Send a `POST` request to the `/rag` endpoint with a payload containing your question details.

*   **URL**: `http://localhost:8000/rag`
*   **Method**: `POST`
*   **Body** (example):
    ```json
    {
      "id_documentos_mni": [123, 456],
      "id_documentos_gampes": [789],
      "prompt_text": "What is the procedure for requesting vacation?",
      "user": "user.name"
    }
    ```

The API will respond immediately with a `task_id`:

```json
{
  "task_id": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
  "url": "http://<elasticsearch_host>/<index_name>/_doc/a1b2c3d4-e5f6-7890-1234-567890abcdef",
  "message": "Request received and processing started in the background."
}
```

### 2. Query the Task Status

Use the received `task_id` to check the progress and result of your request.

*   **URL**: `http://localhost:8000/rag/status/{task_id}`
*   **Method**: `GET`

The response will contain the status (`202` for processing, `200` for completed) and, when finished, the full result.

## Project Structure

```
/
├── API/                # Contains the FastAPI application to receive requests.
│   ├── app.py          # Main logic of the API.
│   ├── dockerfile      # Dockerfile for the API.
│   └── requirements.txt
│
├── worker/             # Contains the worker for asynchronous processing.
│   ├── main.py         # Main logic of the worker and the RAG pipeline.
│   ├── Dockerfile      # Dockerfile for the worker.
│   ├── src/            # RAG pipeline modules (Elastic, Model, Prompt, etc.).
│   └── requirements.txt
│
├── .gitignore
├── README.md           # This file.
└── LICENSE
```
