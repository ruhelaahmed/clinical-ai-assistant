import os
from dotenv import load_dotenv

load_dotenv()

# Provider and model settings
PROVIDER = os.getenv("PROVIDER", "mtuo")  
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
MODEL = os.getenv("MODEL", "chatgpt-4o-latest") 
UPLOADS_DIR = os.getenv("UPLOADS_DIR", "./uploads")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.0"))  # default deterministic
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "800"))

# Ensure uploads directory exists
os.makedirs(UPLOADS_DIR, exist_ok=True)
