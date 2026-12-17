"""Immagini di Nora: provider finto end-to-end e adapter Cloudflare con un server finto."""
import base64
import json

import httpx
import pytest

from app.character.schema import load_sheet_file
from app.core.config import get_settings
from app.images.service import build_prompt, choose_provider, detect_shot, load_references
from app.providers.base import ProviderError
from app.providers.images import CloudflareImageProvider, ImageInfo, ImageRequest


@pytest.fixture(autouse=True)
def images_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "images_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "image_model", "mock-image")
    return tmp_path


def test_nora_has_visual_identity_and_face_reference():
    vi = load_sheet_file().visual_identity
    assert vi is not None and "copper" in vi.prompt
    refs = load_references(vi, 4)
    assert len(refs) == 1 and refs[0][:2] == b"\xff\xd8"  # JPEG


def test_prompt_puts_reference_and_scene():
    vi = load_sheet_file().visual_identity
    p = build_prompt(vi, "caffè al mattino in cucina", 1)
    assert p.startswith("Casual selfie taken by the woman in the reference image")
    assert "caffè al mattino" in p and "non-explicit" in p and "fully clothed" in p
    assert "reference image" not in build_prompt(vi, "al mare", 0)
    assert build_prompt(vi, "al mare", 1, "pro").startswith("Professional portrait")


@pytest.mark.parametrize(
    ("scene", "shot"),
    [
        ("at a cafe with a cappuccino", "selfie"),
        ("mirror selfie in the hallway", "mirror"),
        ("foto allo specchio col vestito nero", "mirror"),
        ("outfit photo, face not visible, black dress, hallway mirror", "outfit"),
        ("foto del vestito senza viso", "outfit"),
        ("on the beach, taken by a friend", "friend"),
        ("professional photo on a rooftop", "pro"),
    ],
)
def test_detect_shot(scene, shot):
    assert detect_shot(scene) == shot


def test_outfit_prompt_has_no_face():
    p = build_prompt(load_sheet_file().visual_identity, "black dress", 0, "outfit")
    assert "copper-red hair" in p and "green eyes" not in p and "non-explicit" in p


def test_light_model_when_face_is_hidden(monkeypatch, images_dir):
    monkeypatch.setattr(get_settings(), "image_model", "cf-flux2-klein")

    def used(scene, shot="selfie"):
        provider, light = choose_provider(scene, shot)
        assert light == (provider.info.id == "cf-flux2-klein-4b")
        return provider.info.id

    assert used("at the cafe") == "cf-flux2-klein"
    assert used("on the beach with sunglasses") == "cf-flux2-klein-4b"
    assert used("sul lungofiume, di spalle", "friend") == "cf-flux2-klein-4b"
    assert used("black dress", "outfit") == "cf-flux2-klein-4b"

    # Le foto leggere non consumano la scorta del modello fedele; finita la scorta si passa al leggero
    for i in range(6):
        (images_dir / f"20261217-12000{i}-0000000{i}-l.jpg").write_bytes(b"x")
    assert used("at the cafe") == "cf-flux2-klein"
    for i in range(6):
        (images_dir / f"20261217-12000{i}-0000000{i}.jpg").write_bytes(b"x")
    assert used("at the cafe") == "cf-flux2-klein-4b"


async def test_light_photo_is_listed_and_served(logged, monkeypatch):
    from app.images import service

    mock = service.get_image_provider("mock-image")
    monkeypatch.setattr(service, "choose_provider", lambda *_: (mock, True))
    img = (await logged.post("/api/images", json={"scene": "vestito nero", "shot": "outfit"})).json()
    assert img["name"].endswith("-l.png")
    assert (await logged.get(img["url"])).status_code == 200
    assert (await logged.get("/api/images")).json()[0]["name"] == img["name"]


async def test_gallery_rejects_unknown_shot(logged):
    assert (await logged.post("/api/images", json={"scene": "al mare", "shot": "drone"})).status_code == 422


async def test_generate_list_and_download(logged, images_dir):
    r = await logged.post("/api/images", json={"scene": "sul tram 28 a Lisbona, giacca di jeans"})
    assert r.status_code == 200, r.text
    img = r.json()
    assert (images_dir / img["name"]).is_file()

    listed = (await logged.get("/api/images")).json()
    assert listed[0]["name"] == img["name"]

    got = await logged.get(img["url"])
    assert got.status_code == 200 and got.content[:4] == b"\x89PNG"
    assert (await logged.get("/api/images/../../etc/passwd")).status_code == 404


async def test_explicit_scene_refused(logged):
    r = await logged.post("/api/images", json={"scene": "nuda sul letto"})
    assert r.status_code == 422


async def test_daily_limit(logged, monkeypatch):
    monkeypatch.setattr(get_settings(), "daily_image_limit", 1)
    assert (await logged.post("/api/images", json={"scene": "al mare"})).status_code == 200
    assert (await logged.post("/api/images", json={"scene": "al mare di nuovo"})).status_code == 429


async def test_images_need_login(client):
    assert (await client.get("/api/images")).status_code == 401


def _cf(handler) -> CloudflareImageProvider:
    info = ImageInfo(id="t", adapter="cloudflare", model="@cf/black-forest-labs/flux-2-klein-9b", max_references=2)
    return CloudflareImageProvider(info, transport=httpx.MockTransport(handler))


async def test_cloudflare_sends_multipart_with_references(monkeypatch):
    monkeypatch.setenv("VGS_CF_ACCOUNT_ID", "acc123")
    monkeypatch.setenv("VGS_CF_API_TOKEN", "tok")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["ctype"] = request.headers["content-type"]
        seen["body"] = request.content
        return httpx.Response(200, json={"result": {"image": base64.b64encode(b"\x89PNGfinta").decode()}})

    out = await _cf(handler).generate(ImageRequest("ritratto", 768, 1024, [b"a", b"b", b"c"]))
    assert out == b"\x89PNGfinta"
    assert seen["url"].endswith("/accounts/acc123/ai/run/@cf/black-forest-labs/flux-2-klein-9b")
    assert seen["auth"] == "Bearer tok"
    assert seen["ctype"].startswith("multipart/form-data")
    assert b'name="input_image_1"' in seen["body"] and b'name="input_image_2"' not in seen["body"]
    assert b'name="prompt"' in seen["body"]


async def test_cloudflare_errors_are_friendly(monkeypatch):
    monkeypatch.setenv("VGS_CF_ACCOUNT_ID", "acc")
    monkeypatch.setenv("VGS_CF_API_TOKEN", "tok")
    p = _cf(lambda r: httpx.Response(429, text=json.dumps({"errors": []})))
    with pytest.raises(ProviderError, match="Quota"):
        await p.generate(ImageRequest("x"))


async def test_cloudflare_needs_keys(monkeypatch):
    monkeypatch.delenv("VGS_CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("VGS_CF_API_TOKEN", raising=False)
    with pytest.raises(ProviderError, match=".env"):
        await _cf(lambda r: httpx.Response(200)).generate(ImageRequest("x"))


async def test_reference_face_served(logged):
    r = await logged.get("/api/images/reference")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"


async def test_portrait_clips_listed_and_served(logged):
    r = await logged.get("/api/images/clips")
    assert r.status_code == 200
    names = {c["name"] for c in r.json()}
    assert {"sorriso", "occhiolino"} <= names
    v = await logged.get("/api/images/clips/sorriso.mp4")
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4" and v.content[4:8] == b"ftyp"
    assert (await logged.get("/api/images/clips/..%2Fvolto.jpg")).status_code == 404
