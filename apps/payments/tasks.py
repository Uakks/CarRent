import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.payments.models import Payment, Refund


logger = logging.getLogger(__name__)


@shared_task(bind=True, name="payments.process_pending_refunds", max_retries=3)
def process_pending_refunds(self) -> int:
    """Process pending refunds for paid payments."""
    processed = 0
    pending_ids = list(
        Refund.objects.filter(
            status=Refund.Status.PENDING,
            deleted_at__isnull=True,
            payment__status=Payment.Status.PAID,
            payment__deleted_at__isnull=True,
        ).values_list("pk", flat=True)
    )

    for refund_id in pending_ids:
        with transaction.atomic():
            refund = (
                Refund.objects.select_for_update()
                .filter(
                    pk=refund_id,
                    status=Refund.Status.PENDING,
                    deleted_at__isnull=True,
                )
                .first()
            )
            if refund is None:
                continue
            refund.status = Refund.Status.SUCCEEDED
            refund.updated_at = timezone.now()
            refund.save(update_fields=["status", "updated_at"])
            processed += 1

    logger.info("Processed %d pending refunds.", processed)
    return processed
