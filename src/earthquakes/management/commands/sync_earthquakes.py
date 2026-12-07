from django.core.management.base import BaseCommand

from earthquakes.ingestion import sync


class Command(BaseCommand):
    help = "Import USGS records synchronously."

    def handle(self, *args, **options):
        self.stdout.write(str(sync()))
