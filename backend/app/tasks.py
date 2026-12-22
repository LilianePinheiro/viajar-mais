"""Celery: worker executa, beat agenda. É isto que mantém as buscas rodando 24 h."""
from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, worker_ready

from .config import get_settings
from .connectors.base import ConnectorError
from .connectors.fx import Ptax, refresh_rates
from .connectors.promos import refresh_promos
from .db import session_scope
from .services import alerts, cache, monitor, notify
from .services.meter import Meter

s = get_settings()
celery = Celery("viajar", broker=s.redis_url)
celery.conf.update(
    timezone=s.timezone, task_ignore_result=True, worker_prefetch_multiplier=1, task_acks_late=True,
    task_time_limit=900, task_soft_time_limit=840, broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    beat_schedule={
        "varredura": {"task": "app.tasks.tick", "schedule": 300.0, "options": {"expires": 290}},
        "entregas": {"task": "app.tasks.deliver", "schedule": 60.0, "options": {"expires": 55}},
        "promocoes": {"task": "app.tasks.promos", "schedule": crontab(minute=17)},
        "cambio": {"task": "app.tasks.fx", "schedule": crontab(minute=5, hour="8,11,14,18")},
        "limpeza": {"task": "app.tasks.cleanup", "schedule": crontab(minute=40, hour=4)},
    })


@setup_logging.connect
def _logs(**_):
    from .logging_setup import setup
    setup()


@worker_ready.connect
def _first_run(**_):
    fx.delay()
    tick.delay()


@celery.task
def tick():
    with cache.lock("tick", 280) as got:
        if not got:
            return
        with session_scope() as db:
            ids = [w.id for w in monitor.due(db)]
        for i in ids:
            run_watch.apply_async([i], expires=3600)
        if not ids:
            evaluate_alerts.delay()


@celery.task
def run_watch(watch_id: int):
    with session_scope() as db:
        monitor.run_watch(db, watch_id)
    evaluate_alerts.delay()


@celery.task
def evaluate_alerts():
    with cache.lock("alerts", 600) as got:
        if got:
            with session_scope() as db:
                alerts.evaluate(db)


@celery.task
def deliver():
    with cache.lock("deliver", 300) as got:
        if got:
            with session_scope() as db:
                notify.deliver_due(db)


@celery.task
def promos():
    with session_scope() as db:
        refresh_promos(db, Meter())


@celery.task(bind=True, max_retries=5)
def fx(self):
    with session_scope() as db:
        try:
            refresh_rates(db, Ptax(meter=Meter()))
        except ConnectorError as e:
            raise self.retry(exc=e, countdown=600) from None


@celery.task
def cleanup():
    with session_scope() as db:
        monitor.purge(db, s.offer_retention_days)
