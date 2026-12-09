import os

from celery import Celery

from CarRent.conf import ENV_ID


os.environ.setdefault('DJANGO_SETTINGS_MODULE', f'CarRent.env.{ENV_ID}')

app = Celery('CarRent')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
