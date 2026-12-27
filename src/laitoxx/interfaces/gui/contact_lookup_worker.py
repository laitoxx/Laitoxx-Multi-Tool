import io
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image
from PyQt6.QtCore import QThread, pyqtSignal

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup.models import LookupCancelled
from laitoxx.features.osint.contact_lookup.service import lookup_contacts
from laitoxx.features.osint.contact_lookup.transport import FetchError, Transport

_JOBS = set()


def thumbnail(url, cancelled):
    client = Transport(cancelled, budget=10)
    try:
        status, headers, data, _ = client.download(url, limit=1_500_000)
        if status != 200 or not headers.get("Content-Type", "").lower().startswith("image/"):
            return b""
        with Image.open(io.BytesIO(data)) as picture:
            if picture.width * picture.height > 4_000_000 or picture.format not in {"PNG", "JPEG", "WEBP", "GIF"}:
                return b""
            picture.thumbnail((128, 128))
            output = io.BytesIO()
            picture.convert("RGBA").save(output, format="PNG")
            return output.getvalue()
    except (FetchError, LookupCancelled, OSError, ValueError, Image.DecompressionBombError):
        return b""
    finally:
        client.close()


class ContactLookupWorker(QThread):
    result_ready = pyqtSignal(object)
    avatar_ready = pyqtSignal(str, int, bytes)
    domain_ready = pyqtSignal(dict)
    phone_ready = pyqtSignal(dict)
    report_ready = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, query, kind, source_ids, registration=False):
        super().__init__()
        self.query, self.kind, self.source_ids = query, kind, source_ids
        self.registration = registration
        self.cancel_event = threading.Event()
        self.language = translator.language
        self.finished.connect(self._release)

    def launch(self):
        _JOBS.add(self)
        self.start()

    def _release(self):
        _JOBS.discard(self)
        self.deleteLater()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            profile = self._phone_profile() if self.kind == "phone" else None
            report = lookup_contacts(self.query, self.kind, source_ids=self.source_ids, registration=self.registration,
                                     cancelled=self.cancel_event.is_set, on_result=self.result_ready.emit)
            if profile is not None:
                report["phone_profile"] = profile
            if self.kind == "email" and not self.cancel_event.is_set():
                from laitoxx.features.osint.email_osint import inspect_mail_domain

                report["mail_domain"] = inspect_mail_domain(self.query.rsplit("@", 1)[1])
                self.domain_ready.emit(report["mail_domain"])
            self._portraits(report)
            report["cancelled"] = self.cancel_event.is_set()
            self.report_ready.emit(report)
        except Exception as error:
            self.failed.emit(str(error))

    def _phone_profile(self):
        from laitoxx.features.osint.contact_lookup.phone_geo_client import enrich_phone
        from laitoxx.features.osint.contact_lookup.phone_metadata import describe_phone

        profile = describe_phone(self.query, self.language)
        self.phone_ready.emit(profile)
        if self.cancel_event.is_set():
            return profile
        try:
            profile = enrich_phone(profile, self.cancel_event.is_set)
        except LookupCancelled:
            return profile
        self.phone_ready.emit(profile)
        return profile

    def _portraits(self, report):
        jobs = [(row["source_id"], i, profile["avatar_url"])
                for row in report["results"] for i, profile in enumerate(row["profiles"])
                if profile.get("avatar_url")][:16]
        if not jobs or self.cancel_event.is_set():
            return
        by_url = {}
        for source, index, url in jobs:
            by_url.setdefault(url, []).append((source, index))
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="contact-avatar") as pool:
            tasks = {pool.submit(thumbnail, url, self.cancel_event.is_set): targets for url, targets in by_url.items()}
            for task in as_completed(tasks):
                if self.cancel_event.is_set():
                    for pending in tasks:
                        pending.cancel()
                    break
                data = task.result()
                if data:
                    for source, index in tasks[task]:
                        self.avatar_ready.emit(source, index, data)
