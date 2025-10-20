# Legal Document RAG Chatbot

This project is an open-source implementation of a sophisticated Retrieval Augmented Generation (RAG) chatbot, originally designed for navigating and analyzing complex legal and juridical documents. It provides a powerful, scalable, and asynchronous architecture for handling user queries.

## Project Context

In the legal domain, professionals often need to extract specific information from thousands of pages of documents, such as case files, police inquiries, and arrest warrants. This chatbot was conceived to solve that problem by providing a conversational interface to a powerful RAG pipeline, allowing users to "ask questions" to a collection of documents and receive precise, source-cited answers.

## Architecture Overview

The system is built on a decoupled, asynchronous architecture to ensure responsiveness and scalability. It consists of two main services:

1.  **API (FastAPI)**: A lightweight web server that exposes endpoints for submitting queries and checking task statuses. When a new query is received, the API's only job is to create a task in the queue and immediately return a `task_id` to the client.

2.  **Worker (Python)**: A background process that continuously polls a task queue. When a new task is available, the worker picks it up and executes the entire RAG pipeline. The final result is stored in Elasticsearch, and the task status is updated.

This decoupled design allows the API to handle a high volume of requests without getting blocked by the computationally intensive RAG process.

### The RAG Pipeline

For each task, the worker executes the following steps:
1.  **Document Retrieval**: Fetches the content of the specified documents using internal OCR APIs.
2.  **Prompt Enhancement**: Uses a language model to refine and expand the user's query for better retrieval accuracy.
3.  **Hybrid Search**: Performs a combination of BM25 (keyword-based) and dense vector (semantic) search across the document content in Elasticsearch to find the most relevant text chunks.
4.  **Reranking**: The results from the hybrid search are merged and reranked using Reciprocal Rank Fusion (RRF) to produce the most relevant context.
5.  **Response Generation**: The top-ranked text chunks are combined with the enhanced prompt and fed to a final language model to generate a conversational, source-cited answer.

## Technology Stack

-   **Backend**: Python
-   **API Server**: FastAPI with Uvicorn
-   **Task Queue**: Microsoft SQL Server
-   **Search & Storage**: Elasticsearch for document indexing, vector search, and response storage.
-   **Language Models**: Azure OpenAI for embeddings and chat completions.
-   **Containerization**: Docker and Docker Compose for a unified development and deployment environment.
-   **Testing**: Pytest for unit and integration testing.

## Getting Started

### Prerequisites

-   Docker and Docker Compose
-   Access to a Microsoft SQL Server instance.
-   Access to an Elasticsearch cluster.
-   An Azure OpenAI account with API credentials.

### Installation & Setup

1.  **Clone the repository:**
    ```sh
    git clone https://github.com/your-username/legal-rag-chatbot.git
    cd legal-rag-chatbot
    ```

2.  **Configure Environment Variables:**
    Create a `.env` file from the provided example:
    ```sh
    cp .env.example .env
    ```
    Edit the `.env` file and fill in the credentials for your SQL Server, Elasticsearch, and Azure OpenAI services.

3.  **Run the Application:**
    The entire application stack (API and Worker) is orchestrated with Docker Compose. To start everything, simply run:
    ```sh
    docker-compose up --build
    ```
    This will build the Docker images for the API and worker and start both services. The API will be available at `http://localhost:8000`.

## How to Use the API

### 1. Submit a Chat Request

Send a `POST` request to the `/rag` endpoint with the document IDs and your query.

-   **URL**: `http://localhost:8000/rag`
-   **Method**: `POST`
-   **Body**:
    ```json
    {
      "id_documentos_mni": [123, 456],
      "id_documentos_gampes": [789],
      "prompt_text": "What is the procedure for requesting vacation?",
      "idfuncao": "func1",
      "idorgao": "org1",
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

### 2. Check the Task Status

Use the `task_id` to poll the status endpoint for your result.

-   **URL**: `http://localhost:8000/rag/status/{task_id}`
-   **Method**: `GET`

While the task is processing, the status will be `202`. Once complete, the status will be `200` and the response will contain the final answer from the chatbot.

## Running Tests

A comprehensive suite of unit tests is included. To run the tests, execute the following command from the project root:

```sh
pytest
```

## Project Structure

```
.
├── .env.example
├── docker-compose.yml
├── LICENSE
├── README.md
├── src
│   ├── __init__.py
│   ├── api
│   │   ├── __init__.py
│   │   ├── app.py
│   │   ├── database.py
│   │   ├── dockerfile
│   │   ├── elasticsearch_client.py
│   │   └── requirements.txt
│   └── worker
│       ├── __init__.py
│       ├── Dockerfile
│       ├── database.py
│       ├── main.py
│       ├── pipeline.py
│       └── requirements.txt
└── tests
    ├── __init__.py
    ├── test_api.py
    ├── test_api_endpoints.py
    └── test_worker.py
```
