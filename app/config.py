from functools import lru_cache
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_streamlit_secrets() -> None:
    try:
        import streamlit as st

        secrets = getattr(st, "secrets", {})
        for key in (
            "GITHUB_TOKEN",
            "LLM_PROVIDER",
            "LLM_API_KEY",
            "LLM_MODEL",
            "LANGFUSE_PUBLIC_KEY",
            "LANGFUSE_SECRET_KEY",
            "LANGFUSE_HOST",
            "MAX_REPO_BYTES",
            "MAX_FILES",
            "MAX_FILE_BYTES",
            "MAX_GRAPH_NODES",
            "MAX_GRAPH_DEPTH",
            "MAX_AGENT_STEPS",
            "EMBEDDING_MODEL",
            "MAX_CONTEXT_CHARS",
        ):
            value = secrets.get(key)
            if value is not None:
                os.environ.setdefault(key, str(value))
    except Exception:
        pass


_load_streamlit_secrets()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    github_token: str = ""
    llm_provider: str = "groq"
    llm_api_key: str = ""
    llm_model: str = "openai/gpt-oss-20b"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""
    max_repo_bytes: int = 50_000_000
    max_files: int = 5_000
    max_file_bytes: int = 500_000
    max_graph_nodes: int = 30
    max_graph_depth: int = 2
    max_agent_steps: int = 8
    # Empty disables semantic search.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # Source sent to the model; sized for an 8,000 tokens-per-minute free tier.
    max_context_chars: int = 11_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
