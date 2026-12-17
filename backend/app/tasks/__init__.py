"""Celery tasks (used when USE_CELERY=true). Worker:  celery -A app.tasks worker --loglevel=info"""

from celery import Celery

from app.core.config import settings
from app.core.database import SessionLocal

celery_app = Celery("fraudshield", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
# Own queue name: the three apps can share one Redis without workers taking each other's tasks.
celery_app.conf.update(task_default_queue="fraudshield", task_serializer="json", accept_content=["json"],
                       task_acks_late=True, worker_prefetch_multiplier=1)


@celery_app.task(name="fraudshield.retrain")
def retrain_task(seed: int = 42) -> str:
    from app.services import model_service

    with SessionLocal() as db:
        return model_service.train_and_activate(db, seed=seed).version
