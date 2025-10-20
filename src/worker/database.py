import pyodbc
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class TaskQueue:
    def __init__(self, connection_string):
        self.connection_string = connection_string

    def _get_connection(self):
        return pyodbc.connect(self.connection_string)

    def get_next_task(self):
        """
        Retrieves the next available task from the queue and marks it as processing.
        Returns the task row if a task is found, otherwise None.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                select_query = (
                    "SELECT TOP 1 id, id_elasticsearch, tentativas, payload "
                    "FROM fila_processamento_agentes "
                    "WHERE status = 102 AND id_agente = 101 "
                    "ORDER BY data_criacao ASC"
                )
                cursor.execute(select_query)
                task = cursor.fetchone()

                if task:
                    update_query = (
                        "UPDATE fila_processamento_agentes "
                        "SET data_inicio_processamento = ?, status = ? "
                        "WHERE id = ?"
                    )
                    cursor.execute(update_query, (datetime.now(), 202, task.id))
                    conn.commit()

                return task
        except pyodbc.Error as e:
            logging.error(f"Database error while fetching next task: {e}")
            return None

    def update_task_status(self, task_id, status, attempts, error_message=None):
        """
        Updates the status and other details of a task in the queue.
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                update_fields = ["status = ?", "tentativas = ?"]
                params = [status, attempts]

                if error_message:
                    update_fields.append("erro_mensagem = ?")
                    params.append(error_message)

                if status == 200:
                    update_fields.append("data_fim_processamento = ?")
                    params.append(datetime.now())

                query = f"UPDATE fila_processamento_agentes SET {', '.join(update_fields)} WHERE id = ?"
                params.append(task_id)

                cursor.execute(query, params)
                conn.commit()
        except pyodbc.Error as e:
            logging.error(f"Database error while updating task {task_id}: {e}")
