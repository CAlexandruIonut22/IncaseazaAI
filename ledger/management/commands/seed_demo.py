from datetime import datetime
from uuid import uuid4

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import make_aware

from ledger.actions import record
from ledger.imports import inspect_upload, stage
from ledger.models import Company, Invoice, User


@transaction.atomic
def seed():
    org, _ = Company.objects.select_for_update().get_or_create(name="Atelier Demo")
    user, created = User.objects.get_or_create(
        username="demo",
        defaults={
            "company": org,
            "manager": True,
            "first_name": "Ana",
            "last_name": "Dima",
        },
    )
    if user.company != org:
        raise CommandError("Numele demo este ocupat.")
    if created:
        user.set_unusable_password()
        user.save()
    if not Invoice.objects.filter(company=org).exists():
        file = settings.BASE_DIR / "examples/facturi.csv"
        batch = stage(user, file.name, file.read_bytes())
        inspect_upload(
            user, batch.id, save=True, when=make_aware(datetime(2027, 3, 7, 9))
        )

        def event(num, day, action, **kw):
            inv = Invoice.objects.get(company=org, number=num)
            record(
                user,
                inv.id,
                dict(action=action, token=uuid4(), **kw),
                make_aware(datetime(2027, 3, day, 10)),
            )

        event("101", 8, "pay", value="200", date="2027-03-08")
        event("101", 9, "promise", value="600", date="2027-03-15")
        event("103", 9, "open", note="Cantitate contestată")
    return user


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        if not settings.LOCAL:
            raise CommandError("Comandă disponibilă doar local.")
        seed()
        self.stdout.write("Atelier Demo OK")
