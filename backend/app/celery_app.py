from celery import Celery
from app.config import settings

celery_app = Celery(
    "rentora",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend
)

celery_app.conf.update(
    task_serializer='json', # "don't serialize ORM database objects into Celery messages"
    result_serializer='json',
    accept_content=['json'],
    timezone='UTC',
    enable_utc=True,
    
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
)

celery_app.autodiscover_tasks(["app"])