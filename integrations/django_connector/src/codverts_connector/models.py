from django.db import models


class RequestNonce(models.Model):
    fingerprint = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
