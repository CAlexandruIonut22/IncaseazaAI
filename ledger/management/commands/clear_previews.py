from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ledger.models import Upload


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        count, _ = Upload.objects.filter(
            saved=False, created__lt=timezone.now() - timedelta(hours=1)
        ).delete()
        self.stdout.write(f"Previzualizari eliminate: {count}")
