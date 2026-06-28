import requests
from typing import Set
from .prompt_builder import PromptBuilder
from core.connectors.base import DatabaseConnector

class AIOrchestrator:
    # Manages communication between backend data pipeline and the local LLM.

    OLLAMA_URL = "http://localhost:11434/api/generate"

    MODEL_NAME = "qwen2.5-coder:7b"

    @classmethod
    def generate_sql(cls, user_query: str, connector: DatabaseConnector, allowed_tables: Set[str]) -> str:
        # Build the strict System Prompt based of database type and allowed tables. 
        system_prompt = PromptBuilder.build_system_prompt(connector, allowed_tables)

        # Build the User Prompt based on the user query.
        user_prompt = PromptBuilder.build_user_prompt(user_query)

        payload = {
            "model": cls.MODEL_NAME,
            "system": system_prompt,
            "prompt": user_prompt,
            "stream": False,
            "options": {
                "temprature": 0.0
            }
        }

        try:
            # Send request payload to AI service
            response = requests.post(cls.OLLAMA_URL, json = payload, timeout = 60)
            response.raise_for_status()

            # Extract and return the generated query.
            result = response.json()
            raw_sql = result.get("response", "")

            print(raw_sql)
            return raw_sql

        except requests.exceptions.ConnectionError:
            raise Exception("Failed to connect to local AI.")
        except requests.exceptions.Timeout:
            raise Exception("AI Generation timed out. The model took too long to respond.")
        except Exception as e:
            raise Exception(f"AI Generation Error: {str(e)}")
