import os
import time
from app.celery_app import celery_app

@celery_app.task(name="chat.ping_test")
def ping_test(message: str) -> str:
    print(f"[worker pid={os.getpid()}] starting — sleeping 20s to simulate a slow Ollama call...")
    time.sleep(20)
    print(f"[worker pid={os.getpid()}] finished")
    return f"worker received: {message}"