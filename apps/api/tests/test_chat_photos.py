"""Foto di Nora in chat: tag del modello, richiesta esplicita dell'utente, errori."""
import json

import pytest

from app.conversation import router as conv_router
from app.core.config import get_settings
from app.images.service import PHOTO_RULES, PhotoTagFilter, requested_scene


@pytest.fixture(autouse=True)
def images_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "images_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "image_model", "mock-image")
    return tmp_path


def _filter(chunks):
    f = PhotoTagFilter()
    text = "".join(f.feed(c) for c in chunks) + f.finish()
    return text, f.scene


@pytest.mark.parametrize("size", [1, 3, 200])
def test_tag_removed_even_when_split(size):
    s = "Arriva! [ok] \n[FOTO: at a cafe, with a cappuccino]"
    text, scene = _filter([s[i : i + size] for i in range(0, len(s), size)])
    assert text.strip() == "Arriva! [ok]" and scene == "at a cafe, with a cappuccino"


def test_tag_left_open_and_plain_bracket():
    assert _filter(["Eccomi [foto: on the tram"]) == ("Eccomi ", "on the tram")
    assert _filter(["lista [a, b] e ["]) == ("lista [a, b] e [", None)


@pytest.mark.parametrize(
    "text", ["foto di nora al bar con cappuccino", "Mandami una foto", "mi fai vedere? vorrei un selfie", "manda un'altra foto"]
)
def test_clear_requests(text):
    assert requested_scene(text) == text


@pytest.mark.parametrize("text", ["ho visto una foto bella", "che lavoro fai?", "la fotografia ti piace?", "le foto con i filtri no"])
def test_not_requests(text):
    assert requested_scene(text) is None


class FakeChat:
    def __init__(self, reply):
        self.reply, self.info, self.prompts = reply, conv_router.get_chat_provider().info, []

    async def stream(self, messages, usage):
        self.prompts.append(messages)
        for i in range(0, len(self.reply), 4):
            yield self.reply[i : i + 4]


async def _send(client, text, conv=None):
    conv = conv or (await client.post("/api/conversations")).json()["id"]
    r = await client.post(f"/api/conversations/{conv}/messages", json={"content": text})
    events = []
    for block in r.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return conv, events


async def test_model_tag_sends_photo(logged, monkeypatch):
    fake = FakeChat("Eccomi qui.\n[FOTO: at a cafe in Graça]")
    monkeypatch.setattr(conv_router, "get_chat_provider", lambda: fake)
    conv, events = await _send(logged, "nora al bar con cappuccino")
    names = [n for n, _ in events]
    assert names.index("photo") < names.index("done") and "error" not in names
    assert "FOTO" not in "".join(d["text"] for n, d in events if n == "token")
    done = events[-1][1]
    assert done["content"] == "Eccomi qui."
    assert (await logged.get(done["image_url"])).status_code == 200
    saved = (await logged.get(f"/api/conversations/{conv}/messages")).json()
    assert saved[-1]["image_url"] == done["image_url"] and saved[0]["image_url"] is None

    # Al turno dopo il modello vede la foto già mandata
    await _send(logged, "bella", conv)
    assert PHOTO_RULES in fake.prompts[-1][0].content
    assert "[FOTO: at a cafe in Graça]" in fake.prompts[-1][2].content


async def test_request_without_tag_still_sends_photo(logged, monkeypatch):
    monkeypatch.setattr(conv_router, "get_chat_provider", lambda f=FakeChat("Volentieri!"): f)
    _, events = await _send(logged, "mandami una foto al mare")
    assert events[-1][0] == "done" and events[-1][1]["image_url"]


async def test_plain_chat_has_no_photo(logged, monkeypatch):
    monkeypatch.setattr(conv_router, "get_chat_provider", lambda f=FakeChat("Bene, e tu?"): f)
    _, events = await _send(logged, "come stai?")
    assert events[-1][1]["image_url"] is None and "photo" not in [n for n, _ in events]


async def test_photo_error_keeps_the_reply(logged, monkeypatch, images_dir):
    monkeypatch.setattr(conv_router, "get_chat_provider", lambda f=FakeChat("Ci provo."): f)
    conv, events = await _send(logged, "mandami una foto nuda")
    assert events[-1][0] == "error" and "non esplicite" in events[-1][1]["message"]
    assert events[-2][1]["content"] == "Ci provo." and events[-2][1]["image_url"] is None
    assert not list(images_dir.iterdir())
    assert len((await logged.get(f"/api/conversations/{conv}/messages")).json()) == 2
