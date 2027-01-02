import json
from uuid import uuid4

from django.db import models

from users.models.user import User


class Payment(models.Model):
    STATUS_STARTED = "started"
    STATUS_FAILED = "failed"
    STATUS_SUCCESS = "success"
    STATUSES = [
        (STATUS_STARTED, STATUS_STARTED),
        (STATUS_FAILED, STATUS_FAILED),
        (STATUS_SUCCESS, STATUS_SUCCESS),
    ]

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)

    reference = models.CharField(max_length=256, unique=True)
    user = models.ForeignKey(User, related_name="payments", null=True, on_delete=models.SET_NULL, db_index=True)
    product_code = models.CharField(max_length=64)

    created_at = models.DateTimeField(auto_now_add=True)

    amount = models.FloatField(default=0.0)
    status = models.CharField(choices=STATUSES, default=STATUS_STARTED, max_length=32)
    data = models.TextField(null=True)

    class Meta:
        db_table = "payments"

    @classmethod
    def create(cls, reference: str, user: User, product: dict, data: dict = None, status: str = STATUS_STARTED):
        return Payment.objects.create(
            reference=reference,
            user=user,
            product_code=product["code"],
            amount=product.get("amount") or 0.0,
            status=status,
            data=json.dumps(data),
        )

    @classmethod
    def get(cls, reference):
        return cls.objects.filter(reference=reference).first()

    @classmethod
    def get_or_create_success(cls, reference, user, product, data):
        return cls.objects.get_or_create(
            reference=reference,
            defaults={
                "user": user,
                "product_code": product["code"],
                "amount": product.get("amount") or 0.0,
                "status": cls.STATUS_SUCCESS,
                "data": json.dumps(data),
            },
        )

    @classmethod
    def for_user(cls, user):
        return Payment.objects.filter(user=user)
