import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"


class Command(BaseCommand):
    help = "Download the MediaPipe face landmark model (needed for face shape and landmark-based makeup)"

    def handle(self, *args, **opts):
        target = Path(settings.MEDIAPIPE_FACE_MODEL)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.stdout.write(f"Downloading {URL}")
        try:
            urllib.request.urlretrieve(URL, target)
        except OSError as exc:
            raise CommandError(f"Download failed ({exc}). Download the file manually from the URL above and save it as {target}")
        self.stdout.write(self.style.SUCCESS(f"Saved {target} ({target.stat().st_size // 1024} KB)"))
