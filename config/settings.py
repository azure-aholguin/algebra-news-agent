import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = BASE_DIR / "prompts"

def cargar_prompt(nombre_archivo: str) -> str:
    path = PROMPTS_DIR / nombre_archivo
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de prompt: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()

class Settings:
    # Google AI / Gemma
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMMA_MODEL_NAME = os.getenv("GEMMA_MODEL_NAME", "gemma-4-31b-it")
    BATCH_SIZE = int(os.getenv("BATCH_SIZE", "5"))
    UMBRAL_PUNTAJE = int(os.getenv("UMBRAL_PUNTAJE", "5"))
    MAX_NOTICIAS = int(os.getenv("MAX_NOTICIAS", "20"))
    
    # SerpApi
    SERPAPI_KEY = os.getenv("SERPAPI_KEY")
    SEARCH_TIME_RANGE = os.getenv("SEARCH_TIME_RANGE", "qdr:w")

    # M365 / Microsoft Graph API
    M365_TENANT_ID = os.getenv("M365_TENANT_ID")
    M365_CLIENT_ID = os.getenv("M365_CLIENT_ID")
    M365_CLIENT_SECRET = os.getenv("M365_CLIENT_SECRET")
    M365_SENDER_EMAIL = os.getenv("M365_SENDER_EMAIL")
    RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL", os.getenv("M365_SENDER_EMAIL", ""))
    
    # Base de Datos
    DB_PATH = os.getenv("DB_PATH", "algebra_news.db")
    
    # Prompts
    PROMPT_FILTRO = cargar_prompt("filtro_lote.txt")
    PROMPT_REDACTOR = cargar_prompt("redactor.txt")

settings = Settings()