from django.core.management.base import BaseCommand

from beauty import hairstyles


class Command(BaseCommand):
    help = "(Re)generate the transparent hairstyle PNG templates in static/hairstyles/"

    def handle(self, *args, **opts):
        for path in hairstyles.write_templates():
            self.stdout.write(f"wrote {path}")
