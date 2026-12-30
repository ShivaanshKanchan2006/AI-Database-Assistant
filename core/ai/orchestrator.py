import requests
from django.conf import settings
from .prompt_builder import PromptBuilder


class AIOrchestrator:
    @classmethod
    def generate_sql(cls, user_query, connector, allowed_tables, context=None):
        if getattr(settings, "DEMO_MODE", False):
            from deployment.presets import generate
            return generate(user_query)
        system_prompt = PromptBuilder.build_system_prompt(connector, allowed_tables)
        payload = {
            "model": settings.OLLAMA_MODEL,
            "system": system_prompt,
            "prompt": PromptBuilder.build_user_prompt(user_query, context),
            "stream": False,
            "options": {"temperature": 0.0},
        }
        try:
            response = requests.post(f"{settings.OLLAMA_URL}/api/generate", json=payload, timeout=(5, settings.OLLAMA_TIMEOUT))
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise RuntimeError("AI returned an invalid response.")
            raw = data.get("response", "")
            if not isinstance(raw, str) or not raw.strip():
                raise RuntimeError("AI returned an empty query.")
            return raw
        except requests.exceptions.Timeout as exc:
            raise TimeoutError("AI generation timed out.") from exc
        except (requests.RequestException, ValueError) as exc:
            raise RuntimeError("Local AI is unavailable or returned an invalid response.") from exc
