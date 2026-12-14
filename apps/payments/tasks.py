import logging

from celery import shared_task
from django.db.models import QuerySet
from django.utils import timezone

from apps.payments.models import Payment, Refund


logger = logging.getLogger(__name__)


def pending_refunds() -> QuerySet[Refund]:
    return Refund.objects.filter(
        status=Refund.Status.PENDING,
        deleted_at__isnull=True,
        payment_id__in=Payment.objects.filter(
            status=Payment.Status.PAID, deleted_at__isnull=True
        ).values("pk"),
    )


@shared_task
def process_refund(refund_id: str) -> int:
    return pending_refunds().filter(pk=refund_id).update(
        status=Refund.Status.SUCCEEDED, updated_at=timezone.now()
    )


@shared_task(name="payments.process_pending_refunds")
def process_pending_refunds() -> int:
    """Process pending refunds for paid payments."""
    processed = pending_refunds().update(
        status=Refund.Status.SUCCEEDED, updated_at=timezone.now()
    )
    logger.info("Processed %d pending refunds.", processed)
    return processed
