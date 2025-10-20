import sys
from unittest.mock import MagicMock
sys.modules['pyodbc'] = MagicMock()

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from src.api.app import app

client = TestClient(app)

@pytest.fixture
def mock_db():
    with patch('src.api.app.db', new_callable=MagicMock) as mock:
        yield mock

@pytest.fixture
def mock_es_client():
    with patch('src.api.app.es_client', new_callable=MagicMock) as mock:
        yield mock

def test_rag_endpoint_success(mock_db, mock_es_client):
    # Arrange
    payload = {
        "id_documentos_mni": [123],
        "id_documentos_gampes": [456],
        "prompt_text": "What is the meaning of life?",
        "idfuncao": "func1",
        "idorgao": "org1",
        "user": "testuser"
    }
    mock_es_client.create_initial_document.return_value = None
    mock_db.insert_task.return_value = None

    # Act
    response = client.post("/rag", json=payload)

    # Assert
    assert response.status_code == 202
    json_response = response.json()
    assert "task_id" in json_response
    assert "url" in json_response
    mock_es_client.create_initial_document.assert_called_once()
    mock_db.insert_task.assert_called_once()

def test_rag_endpoint_es_fails(mock_db, mock_es_client):
    # Arrange
    payload = {
        "id_documentos_mni": [123],
        "id_documentos_gampes": [456],
        "prompt_text": "What is the meaning of life?",
        "idfuncao": "func1",
        "idorgao": "org1",
        "user": "testuser"
    }
    mock_es_client.create_initial_document.side_effect = Exception("ES Error")

    # Act
    response = client.post("/rag", json=payload)

    # Assert
    assert response.status_code == 500
    assert response.json() == {"detail": "Failed to create task."}
    mock_db.insert_task.assert_not_called()
