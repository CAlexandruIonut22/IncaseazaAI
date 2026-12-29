from django.contrib.auth.models import AbstractUser
from django.db import models as m
from django.db.models import Q


class Company(m.Model):
    name = m.CharField(max_length=120, unique=True)


class User(AbstractUser):
    company = m.ForeignKey(Company, on_delete=m.PROTECT)
    manager = m.BooleanField(default=False)


class Customer(m.Model):
    company = m.ForeignKey(Company, on_delete=m.PROTECT)
    code = m.CharField(max_length=48)
    name = m.CharField(max_length=120)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["company", "code"], name="customer_code")
        ]


class Invoice(m.Model):
    company = m.ForeignKey(Company, on_delete=m.PROTECT)
    customer = m.ForeignKey(Customer, on_delete=m.PROTECT, related_name="invoices")
    series = m.CharField(max_length=32)
    number = m.CharField(max_length=40)
    issued = m.DateField()
    due = m.DateField()
    total = m.PositiveBigIntegerField()
    version = m.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["company", "series", "number"], name="invoice_key"
            ),
            m.CheckConstraint(
                condition=Q(total__gt=0) & Q(due__gte=m.F("issued")),
                name="invoice_values",
            ),
        ]

    def __str__(self):
        return f"{self.series}-{self.number}"


class Payment(m.Model):
    invoice = m.ForeignKey(Invoice, on_delete=m.PROTECT, related_name="payments")
    value = m.PositiveBigIntegerField()
    date = m.DateField()
    version = m.PositiveIntegerField()
    token = m.UUIDField(unique=True)
    author = m.ForeignKey(User, on_delete=m.PROTECT)
    void_reason = m.CharField(max_length=500, blank=True)
    voided = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=Q(value__gt=0), name="positive_payment")
        ]


class Promise(m.Model):
    invoice = m.ForeignKey(Invoice, on_delete=m.PROTECT, related_name="promises")
    value = m.PositiveBigIntegerField()
    date = m.DateField()
    created = m.DateTimeField()
    version = m.PositiveIntegerField()
    state = m.CharField(max_length=20, default="active")

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["invoice"],
                condition=Q(state="active"),
                name="one_active_promise",
            ),
            m.CheckConstraint(condition=Q(value__gt=0), name="positive_promise"),
        ]


class Dispute(m.Model):
    invoice = m.ForeignKey(Invoice, on_delete=m.PROTECT, related_name="disputes")
    opened = m.DateTimeField()
    reason = m.CharField(max_length=500)
    closed = m.DateTimeField(null=True)
    resolution = m.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["invoice"], condition=Q(closed=None), name="one_dispute"
            )
        ]


class Activity(m.Model):
    invoice = m.ForeignKey(Invoice, on_delete=m.PROTECT, related_name="events")
    customer = m.ForeignKey(Customer, on_delete=m.PROTECT, related_name="events")
    kind = m.CharField(max_length=48)
    author = m.ForeignKey(User, on_delete=m.PROTECT)
    when = m.DateTimeField(db_index=True)
    note = m.TextField()
    version = m.PositiveIntegerField()
    token = m.UUIDField(null=True, unique=True)

    class Meta:
        ordering = ["-when", "-id"]


class Upload(m.Model):
    company = m.ForeignKey(Company, on_delete=m.PROTECT)
    author = m.ForeignKey(User, on_delete=m.PROTECT)
    created = m.DateTimeField()
    digest = m.CharField(max_length=64)
    mapping = m.JSONField(default=dict)
    rows = m.JSONField(default=list)
    results = m.JSONField(default=list)
    saved = m.BooleanField(default=False)


class LoginCounter(m.Model):
    key = m.CharField(max_length=128, unique=True)
    attempts = m.PositiveIntegerField(default=0)
    started = m.DateTimeField()
