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

    task_acks_late=True, #only tell Redis "task done" after it finishes, not when a worker picks it up
    task_reject_on_worker_lost=True, # worker holds exactly one task at a time, 
    worker_prefetch_multiplier=1, # and a detected crash puts the task back for someone else.
)

celery_app.autodiscover_tasks(["app"])