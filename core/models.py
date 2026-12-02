"""Records that let a change sent twice be applied once."""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

KEEP_DAYS = 14


class ProcessedRequest(models.Model):
    """A change that was applied, by the id its form carried.

    A phone may send the same change again (the answer was lost, or it was saved offline and sent
    later). Seeing the id a second time means: already done, do nothing.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "request_id"], name="unique_request_per_user")
        ]

    def __str__(self) -> str:
        return str(self.request_id)


def purge_old_requests() -> int:
    """Forget records older than ``KEEP_DAYS``; returns how many were removed."""
    cutoff = timezone.now() - timedelta(days=KEEP_DAYS)
    removed, _ = ProcessedRequest.objects.filter(created_at__lt=cutoff).delete()
    return removed
