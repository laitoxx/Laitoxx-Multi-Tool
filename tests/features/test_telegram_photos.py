from __future__ import annotations

import asyncio
import base64
import io
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from PIL import Image
from telethon import errors
from telethon.tl import functions, types

from laitoxx.app.reporting import data_report
from laitoxx.features.osint.telegram import images
from laitoxx.features.osint.telegram.photos import collect_photos
from laitoxx.shared.graph.model import Graph, Node
from laitoxx.shared.reports import render_html

OWNER = types.User(id=1, access_hash=1, first_name="Owner", username="owner")
START = datetime(2024, 5, 6, 10, tzinfo=UTC)


def picture(stripes, side=320, quality=90):
    image = Image.new("L", (side, side))
    image.putdata([255 if (column * stripes // side + row * 3 // side) % 2 else 20 for row in range(side) for column in range(side)])
    output = io.BytesIO()
    image.save(output, "JPEG", quality=quality)
    return output.getvalue()


def photo(number, date, video=None):
    sizes = [types.PhotoStrippedSize("i", b"x"), types.PhotoSize("c", 640, 640, 9), types.PhotoSize("a", 160, 160, 1)]
    return types.Photo(id=number, access_hash=1, file_reference=b"", date=date, sizes=sizes, dc_id=2, video_sizes=video)


PHOTOS = [
    photo(4, START + timedelta(days=400)), photo(3, START + timedelta(minutes=3), [types.VideoSize("u", 640, 640, 9)]),
    photo(2, START), photo(1, START - timedelta(days=2), [types.VideoSizeEmojiMarkup(emoji_id=1, background_colors=[1])]),
]
DATA = {1: picture(5), 2: picture(9), 3: picture(3), 4: picture(9, 300, 60), 9: picture(7)}


class Client:
    def __init__(self, flood=()):
        self.flood, self.sizes = flood, []

    async def __call__(self, request):
        if isinstance(request, functions.users.GetFullUserRequest):
            return SimpleNamespace(full_user=SimpleNamespace(fallback_photo=photo(9, START + timedelta(days=10))))
        assert isinstance(request, functions.photos.GetUserPhotosRequest)
        return types.photos.Photos(PHOTOS[request.offset:request.offset + request.limit], [])

    async def download_media(self, item, file, thumb):
        self.sizes.append(thumb)
        if item.id in self.flood:
            raise errors.FloodWaitError(None, 900)
        return DATA[item.id]


def collect(client=None, keep=True, cancelled=lambda: False):
    steps = []
    report = asyncio.run(collect_photos(client or Client(), OWNER, cancelled, lambda done, limit: steps.append((done, limit)), keep))
    return report, steps


def test_photos_have_exact_dates_and_repeats():
    client = Client()
    report, steps = collect(client)
    rows = {row["id"]: row for row in report["photos"]}
    assert [row["id"] for row in report["photos"]] == ["4", "9", "3", "2", "1"]
    assert rows["2"]["date"] == START.isoformat()
    assert rows["4"]["same_as"] == ["2"] and rows["2"]["same_as"] == ["4"] and not rows["1"]["same_as"]
    assert rows["3"]["video"] and rows["1"]["generated"] and not rows["1"]["video"] and rows["9"]["public"]
    assert set(client.sizes) == {"c"} and steps[-1] == (5, 5)
    summary = report["photo_summary"]
    assert summary["total"] == 5 and summary["years"] == {"2024": 4, "2025": 1} and summary["hours_utc"][10] == 5
    assert summary["longest_gap"]["days"] == 390
    assert summary["batches"] == [{"date": START.isoformat(), "count": 2}]


def test_the_same_outline_in_other_colors_is_another_photo():
    first, second = (Image.new("RGB", (64, 64), color) for color in ((200, 40, 40), (40, 90, 200)))
    assert images.alike(images.fingerprint(first), images.fingerprint(first))
    assert not images.alike(images.fingerprint(first), images.fingerprint(second))


def test_photo_bytes_are_returned_only_on_request():
    assert set(collect()[0]["pictures"]) == {"1", "2", "3", "4", "9"}
    assert "pictures" not in collect(keep=False)[0]


def test_limit_and_cancellation_keep_the_dates():
    limited, _steps = collect(Client(flood=(2,)))
    assert limited["stopped"] == "flood" and len(limited["photos"]) == 5
    stopped, _steps = collect(cancelled=lambda: True)
    assert stopped["stopped"] == "cancelled" and stopped["pictures"] == {} and stopped["photo_summary"]["first"]


def test_photo_report_contains_the_gallery():
    html = render_html(data_report("telegram", collect()[0]))
    assert html.count("data:image/jpeg;base64,") == 5
    assert "2024-05-06 10:00:00" in html and "animated" in html


def test_pictures_are_encoded_again_and_limited():
    text = images.shrink(picture(4, 900))
    with Image.open(io.BytesIO(base64.b64decode(text))) as image:
        assert image.size == (images.AVATAR, images.AVATAR)
    assert images.shrink(b"not a picture") == ""


def test_graph_keeps_the_picture_of_a_node():
    graph = Graph(name="people")
    first, second = Node.from_type("one", "Person"), Node.from_type("two", "Person")
    second.image = "cGljdHVyZQ=="
    graph.add_node(first)
    graph.add_node(second)
    data = graph.to_dict()
    assert "image" not in data["nodes"][0]
    assert Graph.from_dict(data).nodes[1].image == second.image
    graph.merge_nodes(first.id, [second.id])
    assert first.image == "cGljdHVyZQ=="
