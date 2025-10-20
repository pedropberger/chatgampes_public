import pyodbc
import logging
import json

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class Database:
    def __init__(self, connection_string):
        self.connection_string = connection_string

    def _get_connection(self):
        return pyodbc.connect(self.connection_string)

    def check_connection(self):
        try:
            with self._get_connection():
                logging.info("Database connection successful.")
                return True
        except pyodbc.Error as e:
            logging.error(f"Database connection failed: {e}")
            return False

    def insert_task(self, elasticsearch_id, payload):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = """
                INSERT INTO IA.dbo.fila_processamento_agentes
                (id_elasticsearch, payload, status, data_criacao, id_agente)
                VALUES (?, ?, ?, GETDATE(), ?)
                """
                payload_str = json.dumps(payload, ensure_ascii=False)
                cursor.execute(query, elasticsearch_id, payload_str, 102, 101)
                conn.commit()
                logging.info(f"Task {elasticsearch_id} inserted into the queue.")
        except pyodbc.Error as e:
            logging.error(f"Error inserting task into queue: {e}")
            raise

    def save_evaluation(self, eval_id, evaluation, info):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = "INSERT INTO IA.dbo.rag_gampes_eval (id, eval, info) VALUES (?, ?, ?)"
                cursor.execute(query, (eval_id, int(evaluation), info))
                conn.commit()
                logging.info(f"Evaluation for {eval_id} saved.")
        except pyodbc.IntegrityError:
            raise  # Re-raise to be handled by the API layer
        except pyodbc.Error as e:
            logging.error(f"Database error while saving evaluation: {e}")
            raise
