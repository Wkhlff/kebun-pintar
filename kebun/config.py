"""Konfigurasi dari environment variable (.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else ROOT / p


LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://demokebun:mcpdemo6@localhost:5432/kebun_demo"
)
MCP_ENDPOINT = os.getenv("MCP_ENDPOINT", "http://127.0.0.1:8000/sse")
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
CHROMA_DIR = _path("CHROMA_DIR", "data/chroma")
DOCS_DIR = _path("DOCS_DIR", "docs")
RAG_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.30"))
