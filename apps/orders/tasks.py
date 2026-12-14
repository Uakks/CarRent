import json

from celery import shared_task
from django.db import transaction
from django.utils import timezone
from django_redis import get_redis_connection
from redis.exceptions import RedisError

from .models import RentalOrder


@shared_task
def publish_order_event(order_id: str, status: str) -> None:
    try:
        get_redis_connection("default").publish(
            "carrent:orders", json.dumps({"order_id": str(order_id), "status": status}))
    except (RedisError, NotImplementedError):
        pass


@shared_task(name="orders.expire_holds")
def expire_holds() -> int:
    now = timezone.now()
    pending = RentalOrder.objects.filter(
        status=RentalOrder.Status.PENDING, hold_expires_at__lte=now, deleted_at__isnull=True)
    with transaction.atomic():
        ids = list(pending.select_for_update().order_by("pk").values_list("pk", flat=True)[:1000])
        count = pending.filter(pk__in=ids).update(
            status=RentalOrder.Status.EXPIRED, hold_expires_at=None, updated_at=now)
    for pk in ids:
        publish_order_event(str(pk), RentalOrder.Status.EXPIRED)
    return count
