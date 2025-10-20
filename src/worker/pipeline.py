import time
import json
import logging
import markdown
from datetime import datetime, timezone
from elasticsearch import Elasticsearch
from src.worker.elastic import (
    buscar_paginas_por_ids,
    buscar_vetores_por_ids,
    vector_similarity_search,
    bm25_similarity_search,
    merge_and_rerank_rrf,
    process_merged_results,
    enhance_results,
    update_document,
)
from src.worker.embed import get_embeddings
from src.worker.model import generate_chat_completion
from src.worker.prompt import build_structured_response, create_full_prompt
from src.worker.utils import save_logs_to_database, consultar_apis

# Reranking parameters
MERGED_TOP_K = 5
BM25_TOP_K = 10
VECTOR_TOP_K = 10

# System prompts
ROLE_UPGRADE_PROMPT = "You are an expert in analyzing extensive legal documents such as police inquiries, arrest warrants, etc. Your task is to enhance queries to facilitate information retrieval from these documents. Given the following user query: Tasks: Refine and Expand: Rewrite the query to make it more detailed and comprehensive, including possible synonyms and related legal terms. For example, if the query is - Who are the victims? -, consider including variations like - identification of victims -, - injured parties -, or - aggrieved parties -. Contextualize: Consider that the documents may contain information distributed in different sections and with varied terminology. Justify: After reformulation, provide a brief explanation of the changes made to improve information retrieval. Return: Provide only the refined query and nothing else."
ROLE_ANSWER = "You are a specialized legal assistant helping prosecutors analyze cases. Your role is to provide answers based solely on the provided documents. If the information is not in the documents, state clearly that no reference is available. Do not guess or infer answers beyond the retrieved content. Maintain a formal and objective tone, appropriate for a legal environment. Whenever you provide an answer based on the documents, include the sources used as footnotes, clearly indicating the document ID and the corresponding page. If the question is irrelevant to the procedural context, politely state that your function is exclusively to assist in the analysis of the documents."


def process_rag_task(
    task_id: str,
    payload: dict,
    es: Elasticsearch,
    connection_string: str,
    azure_key: str,
    endpoint_embed: str,
    endpoint_api: str,
    deployment: str,
    subscription_key: str,
    url_api_ocr_gampes: str,
    url_api_ocr_mni: str,
):
    start_time = time.time()

    # 1. Preparation
    logging.info(f"Task {task_id}: Starting phase 1: Preparation")
    prompt_data = payload
    ids_documento_mni = prompt_data["id_documentos_mni"]
    ids_documento_gampes = prompt_data["id_documentos_gampes"]
    prompt_original = prompt_data["prompt_text"]
    logging.info(f"Task {task_id}: Phase 1 completed in {time.time() - start_time:.2f} seconds")

    # 2. Document retrieval
    logging.info(f"Task {task_id}: Starting phase 2: Document retrieval")
    id_textual_list = consultar_apis(ids_documento_gampes, ids_documento_mni, url_api_ocr_gampes, url_api_ocr_mni)
    id_paginas_list = buscar_paginas_por_ids(id_textual_list, es)
    buscar_vetores_por_ids(id_paginas_list, es, azure_key, endpoint_embed)
    logging.info(f"Task {task_id}: Phase 2.0 completed in {time.time() - start_time:.2f} seconds")

    # 2.1. Enhanced prompt generation
    logging.info(f"Task {task_id}: Starting phase 2.1: Enhanced prompt generation")
    prompt_enhanced_response = generate_chat_completion(endpoint_api, deployment, subscription_key, ROLE_UPGRADE_PROMPT, prompt_original)
    prompt_enhanced = prompt_enhanced_response["choices"][0]["message"]["content"]
    prompt_embedding = get_embeddings(prompt_enhanced, azure_key, endpoint_embed)
    logging.info(f"Task {task_id}: Phase 2.1 completed in {time.time() - start_time:.2f} seconds")

    # 3. Hybrid search
    logging.info(f"Task {task_id}: Starting phase 3: Hybrid search")
    bm25_results = bm25_similarity_search(es, prompt_enhanced, id_paginas_list, k=BM25_TOP_K)
    vector_results = vector_similarity_search(es, prompt_embedding, id_list=id_paginas_list, k=VECTOR_TOP_K)
    logging.info(f"Task {task_id}: Phase 3 completed in {time.time() - start_time:.2f} seconds")

    # 4. Reranking
    logging.info(f"Task {task_id}: Starting phase 4: Reranking")
    merged_results = merge_and_rerank_rrf(vector_results, bm25_results, k=30)
    logging.info(f"Task {task_id}: Phase 4 completed in {time.time() - start_time:.2f} seconds")

    # 5. Context and compression
    logging.info(f"Task {task_id}: Starting phase 5: Context and compression")
    processed_results = process_merged_results(es, merged_results)
    top_k_merged_results = processed_results[:MERGED_TOP_K]
    enhanced_results = enhance_results(es, top_k_merged_results)
    prompt_final = create_full_prompt(prompt_enhanced, enhanced_results)
    time.sleep(1)  # Pause for 1 second to avoid rate limiting
    logging.info(f"Task {task_id}: Phase 5 completed in {time.time() - start_time:.2f} seconds")

    # 6. Response generation
    logging.info(f"Task {task_id}: Starting phase 6: Response generation")
    llm_response = generate_chat_completion(endpoint_api, deployment, subscription_key, ROLE_ANSWER, prompt_final)
    llm_response_html = markdown.markdown(llm_response["choices"][0]["message"]["content"], extensions=['extra', 'codehilite', 'tables'])
    logging.info(f"Task {task_id}: Phase 6 completed in {time.time() - start_time:.2f} seconds")

    # 7. Final response assembly
    logging.info(f"Task {task_id}: Starting phase 7: Final response assembly")
    response = build_structured_response(
        llm_response_html,
        enhanced_results,
        llm_response["id"]
    )
    update_document(id=task_id, es=es, id_requisicao=llm_response["id"], texto_resposta=llm_response_html, texto_aux=str(enhanced_results), status=200, data_criacao=datetime.now(timezone.utc).isoformat(), usuario=prompt_data["user"], tipo_requisicao="RAG")
    logging.info(f"Task {task_id}: Phase 7 completed in {time.time() - start_time:.2f} seconds")

    # 8. Logging and metrics
    processing_time = time.time() - start_time
    logging.info(f"Task {task_id}: Total processing time: {processing_time:.2f} seconds")
    save_logs_to_database(connection_string, llm_response, prompt_original, prompt_final, prompt_data, processing_time)

    return response
