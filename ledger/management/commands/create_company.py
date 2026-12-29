from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ledger.models import Company, User


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("company")
        parser.add_argument("username")
        parser.add_argument("--operator", action="store_true")

    @transaction.atomic
    def handle(self, company, username, operator, **kwargs):
        if User.objects.filter(username=username).exists():
            raise CommandError("Utilizator existent.")
        org, _ = Company.objects.get_or_create(name=company)
        user = User(company=org, username=username, manager=not operator)
        password = getpass("Parola: ")
        if password != getpass("Repeta parola: "):
            raise CommandError("Parole diferite.")
        try:
            validate_password(password, user)
            user.set_password(password)
            user.full_clean()
        except ValidationError as exc:
            raise CommandError(str(exc))
        user.save()
        self.stdout.write("Cont creat.")
