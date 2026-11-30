from __future__ import annotations

import io
import json
import math
import time
from datetime import datetime

from laitoxx.core.settings.app_settings import settings
from laitoxx.core.settings.network_manager import new_session

from .astro import altitude_contour
from .environment import USER_AGENT

API = "https://nova.astrometry.net/api/"


def astrometry_key() -> str:
    stored = settings.integrations.get("astrometry")
    return str(stored.get("key", "")).strip() if isinstance(stored, dict) else ""


def save_astrometry_key(key: str) -> None:
    integrations = settings.integrations
    integrations["astrometry"] = {"key": key.strip()}
    settings.integrations = integrations


class PlateSolveError(RuntimeError):
    pass


def _post(session, path: str, payload: dict, files=None) -> dict:
    data = {"request-json": json.dumps(payload)}
    response = session.post(API + path, data=data, files=files, timeout=120)
    if response.status_code != 200:
        raise PlateSolveError(f"astrometry.net: HTTP {response.status_code}")
    result = response.json()
    if result.get("status") == "error":
        raise PlateSolveError(f"astrometry.net: {result.get('errormessage', 'error')}")
    return result


def _image_bytes(image, max_side: int = 2000) -> bytes:
    picture = image.convert("RGB")
    picture.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=92)
    return buffer.getvalue()


def solve(image, *, key: str | None = None, cancelled=None, progress=None, timeout_s: int = 600) -> dict:
    key = key or astrometry_key()
    if not key:
        raise PlateSolveError("Add an astrometry.net API key first")
    with new_session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        login = _post(session, "login", {"apikey": key})
        token = login["session"]
        upload = _post(
            session,
            "upload",
            {"session": token, "publicly_visible": "n", "allow_modifications": "n", "allow_commercial_use": "n"},
            files={"file": ("photo.jpg", _image_bytes(image), "image/jpeg")},
        )
        submission = upload["subid"]
        started = time.monotonic()
        job = None
        while time.monotonic() - started < timeout_s:
            if cancelled and cancelled():
                raise PlateSolveError("Cancelled")
            time.sleep(5)
            info = session.get(f"{API}submissions/{submission}", timeout=60).json()
            jobs = [item for item in info.get("jobs") or [] if item]
            if jobs:
                job = jobs[0]
                state = session.get(f"{API}jobs/{job}", timeout=60).json().get("status", "")
                if progress:
                    progress(state)
                if state == "success":
                    calibration = session.get(f"{API}jobs/{job}/calibration", timeout=60).json()
                    objects = session.get(f"{API}jobs/{job}/objects_in_field", timeout=60).json().get("objects_in_field", [])
                    return {"job": job, "calibration": calibration, "objects": objects[:30],
                            "url": f"https://nova.astrometry.net/status/{submission}"}
                if state == "failure":
                    raise PlateSolveError("astrometry.net could not find a star field in this photo")
            elif progress:
                progress("queued")
        raise PlateSolveError("astrometry.net did not finish in time")


def visibility_band(ra_deg: float, dec_deg: float, moment: datetime, min_altitude: float = 20.0) -> dict:
    curves = altitude_contour(math.radians(ra_deg), math.radians(dec_deg), moment, min_altitude)
    high = altitude_contour(math.radians(ra_deg), math.radians(dec_deg), moment, 60.0)
    lat_min = max(-90.0, dec_deg - (90 - min_altitude))
    lat_max = min(90.0, dec_deg + (90 - min_altitude))
    return {"curves": curves, "high_curves": high, "latitude_range": (round(lat_min, 1), round(lat_max, 1))}
