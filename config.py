import os
from dotenv import load_dotenv

# Загружаем переменные из файла .env
load_dotenv()

BOT_TOKEN = os.getenv("TOKEN")

VACANCIES_PATH = os.getenv("VACANCIES_PATH")
PROMT_PATH = os.getenv("PROMT_PATH")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")
MODEL_NAME = os.getenv("MODEL_NAME")

DB_PATH = os.getenv("DB_PATH")
