# config.py
import os
from google import genai
from dotenv import load_dotenv

# 環境変数の読み込み
load_dotenv()

# クライアント初期化
client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
MODEL_NAME = "gemini-2.0-flash"

def get_client():
    return client