from django.core.management.base import BaseCommand

from earthquakes.ingestion import sync
from earthquakes.tasks import sync_earthquakes


class Command(BaseCommand):
    help = "Import USGS records synchronously, or enqueue a Celery import."

    def add_arguments(self, parser):
        parser.add_argument("--enqueue", action="store_true")

    def handle(self, *args, **options):
        if options["enqueue"]:
            task = sync_earthquakes.delay()
            self.stdout.write(f"Enqueued import {task.id}")
        else:
            self.stdout.write(str(sync()))
