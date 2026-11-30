# ruff: noqa: F405
from .username_window_base import *  # noqa: F403


class _CorrelationWorker(QThread):
    completed = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, results, username, downloader, cached_paths):
        super().__init__()
        self.results = list(results)
        self.username = username
        self.downloader = downloader
        self.cached_paths = dict(cached_paths)

    def run(self):
        try:
            profiles = []
            for result in self.results:
                if self.isInterruptionRequested():
                    return
                avatar_hash = ""
                provenance = list(result.profile_evidence)

                if result.identity_avatar_url:
                    try:
                        import hashlib
                        key = "identity:" + result.site_name + ":" + hashlib.sha256(
                            result.identity_avatar_url.encode()).hexdigest()
                        path = self.downloader.download(result.identity_avatar_url,
                                                        result.observed_username or self.username, key)
                        if path and os.path.exists(path):
                            avatar_hash = avatar_fingerprint(path)["dhash"]
                    except Exception as error:
                        provenance.append(f"Avatar unavailable: {type(error).__name__}")
                if self.isInterruptionRequested():
                    return
                profiles.append(AccountProfile(
                    username=result.observed_username or self.username,
                    platform=result.site_name, display_name=result.display_name, bio=result.bio,
                    avatar_hash=avatar_hash, links=tuple(result.profile_links),
                    profile_url=result.profile_url or result.url, account_id=result.account_id,
                    provenance=tuple(provenance),
                ))
            comparisons = correlate_many(profiles, cancelled=self.isInterruptionRequested)
            if not self.isInterruptionRequested():
                self.completed.emit(comparisons, self.cached_paths)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))
