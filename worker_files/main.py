from fastapi import FastAPI, HTTPException
import time
from elasticsearch import Elasticsearch
import os
from dotenv import load_dotenv
import json
from src.elastic import buscar_ids, buscar_paginas_por_ids, buscar_vetores_por_ids, vector_similarity_search, bm25_similarity_search, merge_and_rerank, merge_and_rerank_rrf, process_merged_results, enhance_results, update_document
from src.embed import get_embeddings
from src.model import generate_chat_completion
from src.prompt import build_structured_response, create_full_prompt
from src.utils import save_logs_to_database, consultar_apis, proximo_da_fila, update_fila
import logging
from typing import Dict, Any
import markdown
from datetime import datetime, timezone
import uuid
from fastapi import BackgroundTasks
from elasticsearch.exceptions import NotFoundError, TransportError, ApiError

# Load environment variables
load_dotenv()

# Azure OpenAI API connection
endpoint_api = os.getenv("ENDPOINT_URL")
endpoint_embed = os.getenv('AZURE_OPENAI_ENDPOINT')
azure_key = os.getenv('AZURE_OPENAI_KEY')
endpoint_model = os.getenv("ENDPOINT_URL")
deployment = os.getenv("DEPLOYMENT_NAME")
subscription_key = os.getenv("AZURE_OPENAI_API_KEY")

# Elasticsearch connection settings
elasticsearch_host = os.getenv('ELASTICSEARCH_HOST')
elasticsearch_user = os.getenv('ELASTICSEARCH_USER')
elasticsearch_pwd = os.getenv('ELASTICSEARCH_PASSWORD')
elasticsearch_hosts = os.getenv('ELASTICSEARCH_HOSTS')

# Split the hosts string into a list
elasticsearch_hosts_list = elasticsearch_hosts.split(',')

# Connect to Elasticsearch
es = Elasticsearch(
    elasticsearch_hosts_list,
    basic_auth=(elasticsearch_user, elasticsearch_pwd),
)

# Define the Elasticsearch index for storing responses
index_responses = os.getenv('ELASTICSEARCH_INDEX_RESPONSES')

# Database connection details
connection_string = os.getenv("SQL_SERVER_CNXN_STR_IA")

# URLs for OCR APIs
url_api_ocr_gampes = os.getenv("URL_API_OCR_GAMPES")
url_api_ocr_mni = os.getenv("URL_API_OCR_MNI")

#### Variables

# Prompt
role_upgrade_prompt = "You are an expert in analyzing extensive legal documents such as police inquiries, arrest warrants, etc. Your task is to enhance queries to facilitate information retrieval from these documents. Given the following user query: Tasks: Refine and Expand: Rewrite the query to make it more detailed and comprehensive, including possible synonyms and related legal terms. For example, if the query is - Who are the victims? -, consider including variations like - identification of victims -, - injured parties -, or - aggrieved parties -. Contextualize: Consider that the documents may contain information distributed in different sections and with varied terminology. Justify: After reformulation, provide a brief explanation of the changes made to improve information retrieval. Return: Provide only the refined query and nothing else."
role_answer = "You are a specialized legal assistant helping prosecutors analyze cases. Your role is to provide answers based solely on the provided documents. If the information is not in the documents, state clearly that no reference is available. Do not guess or infer answers beyond the retrieved content. Maintain a formal and objective tone, appropriate for a legal environment. Whenever you provide an answer based on the documents, include the sources used as footnotes, clearly indicating the document ID and the corresponding page. If the question is irrelevant to the procedural context, politely state that your function is exclusively to assist in the analysis of the documents."

# Reranking
merged_top_k = 5
bm25_top_k = 10
vector_top_k = 10

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def process_rag_task(
    task_id: str,
    payload: Dict[str, Any],
    es: Elasticsearch,
    connection_string: str
):
    start_time = time.time()
    response = {}
    try:
        # 1. Preparation
        logging.info("Starting phase 1: Preparation")
        prompt_data = json.loads(json.dumps(payload))
        ids_documento_mni = prompt_data['id_documentos_mni']
        ids_documento_gampes = prompt_data['id_documentos_gampes']
        prompt_original = prompt_data['prompt_text']
        logging.info(f"Phase 1 completed in {time.time() - start_time} seconds")

        # 2. Document retrieval
        logging.info("Starting phase 2: Document retrieval")
        id_textual_list = consultar_apis(ids_documento_gampes, ids_documento_mni, url_api_ocr_gampes, url_api_ocr_mni)
        id_paginas_list = buscar_paginas_por_ids(id_textual_list, es)
        id_vector_list = buscar_vetores_por_ids(id_paginas_list, es, azure_key, endpoint_embed)
        logging.info(f"Phase 2.0 completed in {time.time() - start_time} seconds")

        # 2.1. Enhanced prompt generation
        logging.info("Starting phase 2.1: Enhanced prompt generation")
        prompt_enhanced_response = generate_chat_completion(endpoint_api, deployment, subscription_key, role_upgrade_prompt, prompt_original)
        prompt_enhanced = prompt_enhanced_response["choices"][0]["message"]["content"]
        prompt_embedding = get_embeddings(prompt_enhanced, azure_key, endpoint_embed)
        logging.info(f"Phase 2.1 completed in {time.time() - start_time} seconds")

        # 3. Hybrid search
        logging.info("Starting phase 3: Hybrid search")
        bm25_results = bm25_similarity_search(es, prompt_enhanced, id_paginas_list, k=bm25_top_k)
        vector_results = vector_similarity_search(es, prompt_embedding, id_list=id_paginas_list, k=vector_top_k)
        logging.info(f"Phase 3 completed in {time.time() - start_time} seconds")

        # 4. Reranking
        logging.info("Starting phase 4: Reranking")
        merged_results = merge_and_rerank_rrf(vector_results, bm25_results, k=30)
        logging.info(f"Phase 4 completed in {time.time() - start_time} seconds")

        # 5. Context and compression
        logging.info("Starting phase 5: Context and compression")
        processed_results = process_merged_results(es, merged_results)
        top_k_merged_results = processed_results[:merged_top_k]
        enhanced_results = enhance_results(es, top_k_merged_results)
        prompt_final = create_full_prompt(prompt_enhanced, enhanced_results)
        time.sleep(1) # Pause for 1 second to avoid rate limiting
        logging.info(f"Phase 5 completed in {time.time() - start_time} seconds")

        # 6. Response generation
        logging.info("Starting phase 6: Response generation")
        llm_response = generate_chat_completion(endpoint_api, deployment, subscription_key, role_answer, prompt_final)
        llm_response_html = markdown.markdown(llm_response["choices"][0]["message"]["content"], extensions=['extra', 'codehilite', 'tables'])
        logging.info(f"Phase 6 completed in {time.time() - start_time} seconds")

        # 7. Final response assembly
        logging.info("Starting phase 7: Final response assembly")
        response = build_structured_response(
            llm_response_html,
            enhanced_results,
            llm_response["id"]
        )
        reponse_es = update_document(id=task_id, es=es, id_requisicao=llm_response["id"], texto_resposta=llm_response_html, texto_aux=str(enhanced_results), status=200, data_criacao=datetime.now(timezone.utc).isoformat(), usuario=prompt_data["user"], tipo_requisicao="RAG")
        logging.info(f"Phase 7 completed in {time.time() - start_time} seconds")

        # 8. Logging and metrics
        processing_time = time.time() - start_time
        logging.info(f"Total processing time: {processing_time} seconds")
        save_logs_to_database(connection_string, llm_response, prompt_original, prompt_final, prompt_data, processing_time)

    except json.JSONDecodeError as e:
        logging.error(f"JSON decoding error: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except KeyError as e:
        logging.error(f"Missing key in payload: {e}")
        raise HTTPException(status_code=400, detail=f"Missing key in payload: {e}")
    except Exception as e:
        logging.error(f"An unexpected error occurred: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
    return response

if __name__ == "__main__":
    while True:
        try:
            # Get the next item from the queue (only status 102)
            result = proximo_da_fila(connection_string)
            
            if result: # If there is an item to process
                id, id_elasticsearch, tentativas, payload = result
                
                # Check if the maximum number of attempts has been exceeded
                if tentativas >= 3:
                    print(f"Item {id} has exceeded the maximum number of attempts. Marking as an error.")
                    update_fila(
                        id_value=id,
                        connection_string=connection_string,
                        status=429,
                        erro_mensagem="Maximum number of attempts exceeded",
                        tentativas=tentativas + 1
                    )
                    continue
                
                print(f"Processing item {id} (Attempt {tentativas+1}/3)")
                
                try:
                    # Execute the main pipeline
                    payload_dict = json.loads(payload) if isinstance(payload, str) else payload
                    process_rag_task(task_id=id_elasticsearch, payload=payload_dict, es=es, connection_string=connection_string)

                    # If successful, update status
                    update_fila(
                        id_value=id,
                        connection_string=connection_string,
                        status=200,
                        data_fim_processamento=datetime.now(),
                        tentativas=tentativas + 1
                    )
                    print(f"Item {id} processed successfully.")
                
                except Exception as e:
                    print(f"Error processing item {id}: {str(e)}")
                    
                    # Update error status and increment attempts
                    new_status = 400 if "Payload" in str(e) else 500
                    update_fila(
                        id_value=id,
                        connection_string=connection_string,
                        status=new_status,
                        erro_mensagem=str(e),
                        tentativas=tentativas + 1
                    )
            
            # 5-second pause between rounds
            print("Waiting 5 seconds for the next check...")
            time.sleep(5)
            
        except KeyboardInterrupt:
            print("Processing interrupted by the user.")
            break
        except Exception as e:
            print(f"Unexpected error: {str(e)}")
            time.sleep(5)  # Pause even in case of error to avoid fast loops
