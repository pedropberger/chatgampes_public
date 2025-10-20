import sys
from unittest.mock import MagicMock, patch
sys.modules['pyodbc'] = MagicMock()
import pytest
from src.worker.pipeline import process_rag_task

@pytest.fixture
def mock_es_client():
    return MagicMock()

@pytest.fixture
def mock_db_connection():
    return MagicMock()

@patch('src.worker.pipeline.consultar_apis')
@patch('src.worker.pipeline.buscar_paginas_por_ids')
@patch('src.worker.pipeline.buscar_vetores_por_ids')
@patch('src.worker.pipeline.generate_chat_completion')
@patch('src.worker.pipeline.get_embeddings')
@patch('src.worker.pipeline.bm25_similarity_search')
@patch('src.worker.pipeline.vector_similarity_search')
@patch('src.worker.pipeline.merge_and_rerank_rrf')
@patch('src.worker.pipeline.process_merged_results')
@patch('src.worker.pipeline.enhance_results')
@patch('src.worker.pipeline.create_full_prompt')
@patch('src.worker.pipeline.build_structured_response')
@patch('src.worker.pipeline.update_document')
@patch('src.worker.pipeline.save_logs_to_database')
def test_process_rag_task_happy_path(
    mock_save_logs, mock_update_doc, mock_build_response, mock_create_prompt,
    mock_enhance_results, mock_process_merged, mock_rerank, mock_vector_search,
    mock_bm25_search, mock_get_embeddings, mock_chat_completion, mock_buscar_vetores,
    mock_buscar_paginas, mock_consultar_apis, mock_es_client, mock_db_connection
):
    # Arrange
    task_id = "test-task-123"
    payload = {
        "id_documentos_mni": [1], "id_documentos_gampes": [2],
        "prompt_text": "original prompt", "user": "test",
        "idfuncao": "f1", "idorgao": "o1"
    }

    # Mock return values for each step of the pipeline
    mock_consultar_apis.return_value = ["textual_id_1"]
    mock_buscar_paginas.return_value = ["page_id_1"]
    mock_buscar_vetores.return_value = None
    mock_chat_completion.side_effect = [
        {"choices": [{"message": {"content": "enhanced prompt"}}]},
        {"id": "llm-response-id", "choices": [{"message": {"content": "Final LLM response"}}]}
    ]
    mock_get_embeddings.return_value = [0.1, 0.2, 0.3]
    mock_bm25_search.return_value = [("page_id_1", 1.0)]
    mock_vector_search.return_value = [("page_id_1", 0.9)]
    mock_rerank.return_value = [("page_id_1", 1.5)]
    mock_process_merged.return_value = [{"id_pagina": "page_id_1", "texto": "content"}]
    mock_enhance_results.return_value = [{"id_pagina": "page_id_1", "texto": "content", "id_documento_gampes": 1}]
    mock_create_prompt.return_value = "final prompt"
    mock_build_response.return_value = {"content": "structured response"}

    # Act
    process_rag_task(
        task_id=task_id,
        payload=payload,
        es=mock_es_client,
        connection_string="dummy_conn_str",
        azure_key="dummy_key",
        endpoint_embed="dummy_embed",
        endpoint_api="dummy_api",
        deployment="dummy_deployment",
        subscription_key="dummy_sub",
        url_api_ocr_gampes="dummy_gampes_url",
        url_api_ocr_mni="dummy_mni_url"
    )

    # Assert
    mock_consultar_apis.assert_called_once()
    mock_buscar_paginas.assert_called_once()
    mock_chat_completion.assert_called()
    assert mock_chat_completion.call_count == 2
    mock_get_embeddings.assert_called_once()
    mock_bm25_search.assert_called_once()
    mock_vector_search.assert_called_once()
    mock_rerank.assert_called_once()
    mock_process_merged.assert_called_once()
    mock_enhance_results.assert_called_once()
    mock_create_prompt.assert_called_once()
    mock_build_response.assert_called_once()
    mock_update_doc.assert_called_once()
    mock_save_logs.assert_called_once()
