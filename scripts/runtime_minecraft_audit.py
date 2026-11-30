import base64
import io
import json
from unittest.mock import patch

from PIL import Image

from laitoxx.app.reporting import data_report
from laitoxx.features.osint.minecraft import MinecraftOptions, MinecraftSearchService
from laitoxx.features.osint.minecraft.discord import load_linked_accounts, snowflake_time
from laitoxx.features.osint.minecraft.identity import normalize_query, offline_uuid
from laitoxx.features.osint.minecraft.network import favicon_hash, murmur3_32
from laitoxx.features.osint.minecraft.profiles import json_path
from laitoxx.features.osint.minecraft.sanctions import parse_litebans
from laitoxx.features.osint.minecraft.servers import parse_statistic
from laitoxx.features.osint.minecraft.skin_render import render_body, render_cape, render_head
from laitoxx.features.osint.minecraft.stores import parse_store
from laitoxx.features.osint.minecraft.transport import Fetch, Transport
from laitoxx.shared.reports import render_html

UUID = "069a79f444e94726a5befca90e38aaf5"
STATISTIC = """<html><table><tr><td>State: offline UUID: 069a79f4 Last played: 01.01.2026 10:00</td></tr></table>
<div class="player-servers servers-list-item" data-last-visit="1767225600" data-total-time="7200">
<a class="lv-title" href="https://minecraft-statistic.net/en/server/example.html">Example SMP</a>
<ul><li class="copy-ip" data-clipboard-text="play.example.net">play.example.net</li>
<li title="Last game on the server 2026.01.01 10:00">x</li></ul></div></html>"""
LITEBANS = """<table><tr><th>Type</th><th>Player</th><th>Banned by</th><th>Reason</th><th>Date</th><th>Expires</th></tr>
<tr><td>Ban</td><td>Notch</td><td>Admin</td><td>alt of Griefer_99</td><td>2025-01-01</td><td>Permanent</td></tr>
<tr><td>Ban</td><td>NotchFan</td><td>Admin</td><td>spam</td><td>2025-01-02</td><td>Expired</td></tr></table>"""
STORE = '<div class="recent-payment-item"><span class="ign">Notch</span><span class="package">VIP</span><span class="price">$5</span></div>' \
        '<div class="recent-payment-item"><span class="ign">No***h</span><span class="package">VIP</span></div>'


def skin_png(color=(40, 200, 60, 255)) -> bytes:
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for box in ((8, 8, 16, 16), (20, 20, 28, 32), (44, 20, 48, 32), (36, 52, 40, 64), (4, 20, 8, 32), (20, 52, 24, 64)):
        image.paste(color, box)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def textures() -> str:
    payload = {"textures": {"SKIN": {"url": "https://textures.minecraft.net/texture/abc"}}}
    return base64.b64encode(json.dumps(payload).encode()).decode()


def fake_get(_self, url, **_kwargs):
    routes = {
        "api.minecraftservices.com": (200, json.dumps({"id": UUID, "name": "Notch"}).encode()),
        "sessionserver.mojang.com": (200, json.dumps({"id": UUID, "name": "Notch", "properties": [{"name": "textures", "value": textures()}]}).encode()),
        "crafty.gg": (200, json.dumps({"usernames": [{"username": "Notch", "changed_at": "2015-02-04"}, {"username": "Notch_Old", "changed_at": ""}],
                                       "skins": [{"hash": "abc", "slim": False}], "socials": [{"type": "discord", "username": "80351110224678912"}]}).encode()),
        "textures.minecraft.net": (200, skin_png()),
        "minecraft-statistic.net": (200, STATISTIC.encode()),
        "api.mcsrvstat.us": (200, json.dumps({"online": True, "ip": "203.0.113.7", "players": {"online": 1, "max": 20, "list": [{"name": "Notch"}]},
                                              "motd": {"clean": ["Welcome"]}, "version": "1.21"}).encode()),
        "s.optifine.net": (200, skin_png((200, 20, 20, 255))),
        "japi.rest": (200, json.dumps({"data": {"username": "notch_discord", "global_name": "Notch"}}).encode()),
        "internetdb.shodan.io": (404, b""),
    }
    for host, (status, body) in routes.items():
        if host in url:
            return Fetch(url, status, body, {}, url)
    return Fetch(url, 404, b"Not found", {}, url)


def check_units() -> None:
    assert murmur3_32(b"hello") == 613153351 and murmur3_32(b"") == 0
    assert isinstance(favicon_hash(b"\x89PNG"), int)
    assert offline_uuid("Notch") == "b50ad385-829d-3141-a216-7e7d7539ba7f"
    assert normalize_query(UUID) == ("uuid", "069a79f4-44e9-4726-a5be-fca90e38aaf5")
    for bad in ("", "a b", "x" * 17, "../etc"):
        try:
            normalize_query(bad)
            raise AssertionError(f"Accepted {bad!r}")
        except ValueError:
            pass
    assert json_path({"a": {"b": [{"c": 1}, {"c": 2}]}}, "$.a.b[*].c") == [1, 2] and json_path({"a": [5]}, "$.a[3]") == []
    records, facts = parse_statistic(STATISTIC, "Notch")
    assert records[0].address == "play.example.net" and records[0].hours_played == 2.0 and facts.get("State") == "offline"
    sanctions = parse_litebans(LITEBANS, "Panel", "Notch")
    assert len(sanctions) == 1 and sanctions[0].active is True and sanctions[0].staff == "Admin"
    purchases = parse_store(STORE, "store", ["Notch"], "https://store")
    assert len(purchases) == 1 and purchases[0].item == "VIP"
    assert snowflake_time("80351110224678912").startswith("2015-")
    for render in (render_head(skin_png()), render_body(skin_png(), True), render_cape(skin_png())):
        assert render.startswith("data:image/png;base64,")
    assert render_head(b"not an image") == ""


def check_pipeline(tmp_linked: str) -> None:
    with patch.object(Transport, "get", fake_get):
        options = MinecraftOptions(linked_accounts=[tmp_linked], litebans_panels=[])
        report = MinecraftSearchService(options).search("Notch")
    identity = report.identity
    assert identity.premium and identity.uuid.startswith("069a79f4") and identity.aliases == ["Notch", "Notch_Old"]
    assert report.servers and report.servers[0].player_present and report.renders.get("body")
    assert any(cape.provider == "OptiFine" and cape.active for cape in report.capes)
    assert {link.confidence for link in report.discord} == {"high", "medium"}
    assert any(c.subject == "Notch_Old" and c.confidence == "confirmed" for c in report.correlations)
    assert report.pivots and not report.cancelled
    data = report.to_dict()
    json.dumps(data, default=str)
    page = render_html(data_report("minecraft", data))
    assert "family-blocky" in page and "Example SMP" in page


def main() -> None:
    import tempfile
    from pathlib import Path

    check_units()
    with tempfile.TemporaryDirectory() as directory:
        linked = Path(directory) / "linkedaccounts.json"
        linked.write_text(json.dumps({"111111111111111111": "069a79f4-44e9-4726-a5be-fca90e38aaf5"}), encoding="utf-8")
        assert load_linked_accounts(str(linked)) == {"111111111111111111": UUID}
        check_pipeline(str(linked))
    print("PASS Minecraft identity, offline UUID, statistic and LiteBans parsing, stores, Discord, renders, correlation and report")


if __name__ == "__main__":
    main()
