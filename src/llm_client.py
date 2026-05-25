import os
from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI

from src.settings import USE_OPENAI

_PROVIDER_CONFIG = {
    False: {
        "name": "DeepSeek",
        "env_var": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    True: {
        "name": "OpenAI",
        "env_var": "OPENAI_API_KEY",
        "base_url": None,
        "model": "gpt-4o-mini",
    },
}


class ApiTranslator:
    """HTTP client for PDF text translation via DeepSeek or OpenAI."""

    def __init__(self, api_key: Optional[str] = None, use_openai: Optional[bool] = None) -> None:
        load_dotenv()
        use_openai = USE_OPENAI if use_openai is None else use_openai
        cfg = _PROVIDER_CONFIG[use_openai]

        resolved = api_key or os.getenv(cfg["env_var"])
        if not resolved:
            raise ValueError(
                f"{cfg['env_var']} is missing. Set it in the environment or .env file."
            )

        self.provider_name = cfg["name"]
        self.model = cfg["model"]
        client_kwargs = {"api_key": resolved}
        if cfg["base_url"]:
            client_kwargs["base_url"] = cfg["base_url"]

        self._http = OpenAI(**client_kwargs)

    @staticmethod
    def _build_prompt(source_lang: str, target_lang: str, text: str) -> str:
        return (
            "Translate the text below into the target language while preserving meaning.\n"
            f"Source language: {source_lang}\n"
            f"Target language: {target_lang}\n"
            "Rules: keep line breaks, bullets, and numbering; "
            "do not add comments; return only the translated text.\n\n"
            f"---\n{text}"
        )

    def request_translation(self, text: str, source_lang: str, target_lang: str) -> str:
        if not text.strip():
            return text

        user_message = self._build_prompt(source_lang, target_lang, text)
        response = self._http.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a professional translator. Reply with translated text only.",
                },
                {"role": "user", "content": user_message},
            ],
            temperature=0.2,
        )
        content = response.choices[0].message.content
        return (content or "").strip()
