import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch
import sys
sys.modules['pyodbc'] = MagicMock()
from src.api.app import app

client = TestClient(app)

@pytest.fixture
def mock_es_client():
    with patch('src.api.app.es_client', new_callable=MagicMock) as mock:
        yield mock

@pytest.fixture
def mock_db():
    with patch('src.api.app.db', new_callable=MagicMock) as mock:
        yield mock

def test_get_status_success(mock_es_client):
    # Arrange
    task_id = "test-task-id"
    expected_status = {"status": "completed", "result": "42"}
    mock_es_client.get_task_status.return_value = expected_status

    # Act
    response = client.get(f"/rag/status/{task_id}")

    # Assert
    assert response.status_code == 200
    assert response.json() == expected_status
    mock_es_client.get_task_status.assert_called_with(
        "gampes_agent_responses", task_id
    )

def test_get_status_not_found(mock_es_client):
    from elasticsearch.exceptions import NotFoundError
    # Arrange
    task_id = "not-found-id"
    mock_es_client.get_task_status.side_effect = NotFoundError("Not Found", None, None)

    # Act
    response = client.get(f"/rag/status/{task_id}")

    # Assert
    assert response.status_code == 404
    assert response.json() == {"detail": f"Task ID '{task_id}' not found."}

def test_save_evaluation_success(mock_db):
    # Arrange
    payload = {
        "id": "eval-id",
        "eval": True,
        "info": "Looks good"
    }
    mock_db.save_evaluation.return_value = None

    # Act
    response = client.post("/evaluate", json=payload)

    # Assert
    assert response.status_code == 201
    assert response.json() == {"message": "Evaluation saved successfully"}
    mock_db.save_evaluation.assert_called_with("eval-id", True, "Looks good")
