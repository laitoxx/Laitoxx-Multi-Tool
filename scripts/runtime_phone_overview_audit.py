from __future__ import annotations

import copy
import json
import os
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from laitoxx.core.localization.i18n import translator
from laitoxx.features.osint.contact_lookup import phone_geo_client as geo
from laitoxx.features.osint.contact_lookup.models import LookupCancelled, LookupResult
from laitoxx.features.osint.contact_lookup.phone_geography import _layer, _record
from laitoxx.features.osint.contact_lookup.phone_metadata import describe_phone
from laitoxx.features.osint.contact_lookup.transport import FetchError
from laitoxx.interfaces.gui import contact_lookup_worker as workers
from laitoxx.interfaces.gui.contact_lookup_window import ContactLookupWindow


def record(name="Demo city", kind="city", country="gb", latitude=51.5, longitude=-0.12):
    span = .45 if kind == "state" else .1
    outline = [(-1, -.1), (-.8, -.7), (-.2, -1), (.3, -.8), (.7, -.9), (1, -.3),
               (.85, .1), (1, .5), (.4, .65), (.1, 1), (-.6, .8), (-.75, .3), (-1, -.1)]
    ring = [[longitude + x * span, latitude + y * span * .5] for x, y in outline]
    return {"name": name, "addresstype": kind, "lat": str(latitude), "lon": str(longitude),
            "address": {"country_code": country, "state": "Demo county"},
            "geojson": {"type": "Polygon", "coordinates": [ring]}, "osm_type": "relation", "osm_id": "1"}


class Client:
    def __init__(self, _cancelled=None, rows=None):
        self.rows = rows if rows is not None else [record()]
        self.closed = False
        self.weather_calls = 0

    def search(self, _name, _country, _language, scope):
        return [record("Demo county", "state", latitude=51.6, longitude=-.3)] if scope == "state" else self.rows

    def weather(self, _lat, _lon):
        self.weather_calls += 1
        return {"temperature": 16, "wind": 9, "code": 2, "timezone": "Europe/London"}

    def close(self):
        self.closed = True


def metadata():
    profile = describe_phone("+442079460018", "ru")
    assert profile["country_code"] == "GB" and profile["currencies"][0]["code"] == "GBP"
    assert profile["valid"] and profile["city"] == "" and profile["number_type"] == "fixed_line"
    assert describe_phone("+77011234567")["country_code"] == "KZ"
    assert all(zone.startswith("Asia/A") for zone in describe_phone("+77011234567")["timezones"])
    assert describe_phone("+80012345678")["country_code"] == ""
    assert not describe_phone("+999123456789")["valid"]
    invalid = describe_phone("+19990000000")
    assert not invalid["valid"] and not invalid["layers"]
    assert geo.enrich_phone(invalid, client_factory=lambda _: (_ for _ in ()).throw(AssertionError("unneeded network"))) == invalid
    print("PASS offline metadata, currency, shared calling code, invalid and nongeographic numbers")
    return profile


def geography(profile):
    client = Client()
    result = geo.enrich_phone(profile, client_factory=lambda _, client=client: client)
    assert client.closed and client.weather_calls == 1
    assert [layer["role"] for layer in result["layers"]] == ["region", "city"]
    assert result["city"] == "Demo city" and result["region"] == "Demo county"
    assert not profile["layers"] and result["weather"]["temperature"] == 16
    for kind in ("state", "country"):
        client = Client(rows=[record("Demo area", kind)])
        only = geo.enrich_phone(profile, client_factory=lambda _, client=client: client)
        assert not only["city"]
        assert client.weather_calls == (1 if kind == "state" else 0)
    assert _record([record(country="us")], "GB") is None
    assert _record([record(), record(latitude=55)], "GB") is None
    assert _record([record(latitude=float("nan"))], "GB") is None
    for geometry in (None, [], {"type": "Polygon", "coordinates": None},
                     {"type": "Polygon", "coordinates": [[[0, float("inf")]] * 4]},
                     {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1]]]},
                     {"type": "MultiPolygon", "coordinates": [[[[0, 0]] * 15001]]}):
        row = record()
        row["geojson"] = geometry
        assert _layer(row, "city")["geometry"]["type"] == "Point"
    for error in (FetchError("http_503"), LookupCancelled()):
        client = Client()
        with patch.object(client, "search", side_effect=error):
            try:
                failed = geo.enrich_phone(profile, client_factory=lambda _, client=client: client)
            except LookupCancelled:
                assert isinstance(error, LookupCancelled)
            else:
                assert failed["country"] == profile["country"] and failed["issues"]
        assert client.closed
    print("PASS city/region boundaries, honest country-only fallback, ambiguity, geometry bounds and failure cleanup")
    return result


def cache_policy():
    client = geo.PhoneGeoClient()
    geo._CACHE.clear()
    geo._NEXT_REQUEST = 0
    clock = [100.0]
    requests = []

    def fetch(url):
        requests.append((clock[0], parse_qs(urlsplit(url).query)))
        return [record()]

    with patch.object(client, "_json", fetch), patch.object(client.transport, "check"), patch.object(geo.time, "monotonic", side_effect=lambda: clock[0]), patch.object(geo.time, "sleep", side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
        first = client.search("Demo city", "GB")
        first[0]["name"] = "Mutated"
        assert client.search("Demo city", "GB")[0]["name"] == "Demo city"
        client.search("Demo county", "GB")
    assert len(requests) == 2 and requests[1][0] - requests[0][0] >= 1.05 - 1e-9
    assert requests[0][1]["q"] == ["Demo city"]
    client.close()
    geo._CACHE.clear()
    geo._NEXT_REQUEST = 0
    print("PASS shared geocoder cache, independent values, area-only query and global request pacing")


def gui(app, profile):
    events, threads = [], []

    def enrich(value, _cancelled):
        events.append("geography")
        threads.append(threading.current_thread())
        return copy.deepcopy(profile)

    def lookup(query, kind, **kwargs):
        events.append("sources")
        item = LookupResult("callfilter", "Callfilter", query, "https://callfilter.app/442079460018",
                            status="no_data", reason="explicit_empty", http_status=200)
        kwargs["on_result"](item)
        return {"query": query, "kind": kind, "results": [item.to_dict()], "cancelled": False}

    worker = workers.ContactLookupWorker(profile["query"], "phone", {"callfilter"})
    worker.phone_ready.connect(lambda value: events.append("basic" if not value["layers"] else "map"))
    with patch.object(geo, "enrich_phone", enrich), patch.object(workers, "lookup_contacts", lookup):
        worker.run()
    assert events == ["basic", "geography", "map", "sources"]
    worker.deleteLater()
    window = ContactLookupWindow(kind="phone")
    window.source_ids = {"callfilter"}
    window.input.setText(profile["query"])
    with patch.object(geo, "enrich_phone", enrich), patch.object(workers, "lookup_contacts", lookup):
        window.show()
        window.start_search()
        deadline = time.monotonic() + 5
        while window.worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.005)
        assert window.worker is None
    panel = window.phone_overview
    assert threads[-1] is not threading.main_thread()
    assert panel.fields["city"].text() == "Demo city" and "GBP" in panel.fields["currency"].text()
    assert "Europe/London" in panel.fields["time"].text() and "16" in panel.fields["weather"].text()
    assert len(panel.map.layers) == 2 and panel.map.colors()["region"] != panel.map.colors()["city"]
    assert panel.map.scene().items() and panel.clock.isActive()
    panel.map.scale(1.2, 1.2)
    panel.map._zoom = 1
    before = panel.map.transform()
    window.update_theme({"accent_color": "#59adcb", "map_city_color": "#e59255"})
    assert panel.map.transform() == before and panel.map.colors()["city"] == "#e59255"
    assert json.loads(window.report_text())["phone_profile"]["city"] == "Demo city"
    panel.map.fit_area()
    app.processEvents()
    if "--snapshot" in sys.argv:
        window.resize(1180, 1000)
        app.processEvents()
        Path("docs/images").mkdir(exist_ok=True)
        assert window.grab().save("docs/images/phone_overview.png")
    window.hide()
    app.processEvents()
    assert not panel.clock.isActive()
    window.show()
    app.processEvents()
    assert panel.clock.isActive()
    panel.clear()
    assert not panel.clock.isActive() and not panel.map.layers
    window.close()
    app.processEvents()
    print("PASS metadata-first worker, native map, local time, theme preservation, timer lifecycle and JSON export")


def main():
    translator.set_language("ru")
    profile = geography(metadata())
    cache_policy()
    app = QApplication.instance() or QApplication([])
    gui(app, profile)
    print("phone overview runtime audit passed")


if __name__ == "__main__":
    main()
