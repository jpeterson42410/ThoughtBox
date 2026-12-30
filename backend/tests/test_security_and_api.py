import hashlib
import importlib
import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def app_module(tmp_path, monkeypatch):
    db_file = tmp_path / "test_thoughtbox.db"
    monkeypatch.setenv("THOUGHTBOX_DB", str(db_file))
    monkeypatch.delenv("THOUGHTBOX_PASSWORD", raising=False)
    monkeypatch.delenv("THOUGHTBOX_PUBLIC_HOST", raising=False)
    monkeypatch.delenv("THOUGHTBOX_SECRET_KEY", raising=False)

    backend_dir = str(Path(__file__).resolve().parent.parent)
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    if "main" in sys.modules:
        mod = importlib.reload(sys.modules["main"])
    else:
        import main as mod
    mod.init_db()
    return mod


def test_password_hashing_and_legacy_upgrade(app_module):
    mod = app_module
    h1 = mod.hash_password("super-secret-123")
    h2 = mod.hash_password("super-secret-123")
    assert h1.startswith("scrypt$")
    assert h1 != h2  # unique salts
    ok, rehash = mod.verify_password("super-secret-123", h1)
    assert ok and not rehash
    ok_bad, _ = mod.verify_password("wrong", h1)
    assert not ok_bad

    legacy_hash = hashlib.sha256(b"legacy-pass").hexdigest()
    ok_leg, rehash_leg = mod.verify_password("legacy-pass", legacy_hash)
    assert ok_leg and rehash_leg


def test_public_auth_fails_closed_without_password(app_module):
    mod = app_module
    with TestClient(mod.app, base_url="https://testserver") as client:
        # Local request works without password
        r_local = client.get("/api/notes")
        assert r_local.status_code == 200

        # Public request without configured password fails closed with 503 (never accepts "thoughtbox")
        r_pub = client.get("/api/notes", headers={"cf-ray": "test-ray"})
        assert r_pub.status_code == 503

        # Configure password locally
        r_set = client.post("/api/settings", json={"web_password": "vtr-strong-password"})
        assert r_set.status_code == 200
        assert r_set.json()["settings"]["web_password_configured"] is True

        # Now public request gets 401 until logged in
        r_unauth = client.get("/api/notes", headers={"cf-ray": "test-ray"})
        assert r_unauth.status_code == 401

        # Login over simulated HTTPS sets Secure cookie
        r_login = client.post(
            "/api/auth/login",
            json={"password": "vtr-strong-password"},
            headers={"x-forwarded-proto": "https"},
        )
        assert r_login.status_code == 200
        set_cookie = r_login.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert "secure" in set_cookie

        # Authenticated public request succeeds
        r_authed = client.get("/api/notes", headers={"cf-ray": "test-ray"})
        assert r_authed.status_code == 200


def test_secrets_encrypted_at_rest(app_module):
    mod = app_module
    assert mod._get_fernet() is not None, "cryptography Fernet must be active"
    mod.set_setting("gemini_api_key", "AIzaSy-TEST-KEY-12345")
    mod.set_setting("gv_app_password", "abcd efgh ijkl mnop")

    # Verify raw SQLite value is ciphertext, NOT plaintext
    conn = sqlite3.connect(mod.DB_PATH)
    raw_gemini = conn.execute("SELECT value FROM settings WHERE key='gemini_api_key'").fetchone()[0]
    raw_gv = conn.execute("SELECT value FROM settings WHERE key='gv_app_password'").fetchone()[0]
    conn.close()

    assert raw_gemini.startswith("enc:v1:")
    assert "AIzaSy-TEST-KEY-12345" not in raw_gemini
    assert raw_gv.startswith("enc:v1:")
    assert "abcd" not in raw_gv

    # Verify transparent decryption
    s = mod.get_settings_raw()
    assert s["gemini_api_key"] == "AIzaSy-TEST-KEY-12345"
    assert s["gv_app_password"] == "abcd efgh ijkl mnop"


def test_ssrf_blocks_private_and_local_urls(app_module):
    mod = app_module
    blocked = [
        "http://127.0.0.1:8090/api/settings",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.1/",
        "http://10.0.0.1/",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ]
    for u in blocked:
        ok, _ = mod._validate_public_url(u)
        assert not ok, f"Expected SSRF protection to block {u}"


def test_webhook_rejects_http_and_private_urls(app_module):
    mod = app_module
    with TestClient(mod.app) as client:
        r1 = client.post("/api/settings", json={"gcal_webhook_url": "http://example.com/hook"})
        assert r1.status_code == 400
        r2 = client.post("/api/settings", json={"gcal_webhook_url": "https://127.0.0.1/hook"})
        assert r2.status_code == 400


def test_gemini_uses_header_not_query_param(app_module, monkeypatch):
    mod = app_module
    captured = {}

    class DummyResp:
        status_code = 200
        def json(self):
            return {
                "candidates": [{
                    "content": {"parts": [{"text": json.dumps({"title": "T", "summary": "S", "tags": ["test"]})}]}
                }]
            }

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["headers"] = headers or {}
            return DummyResp()

    monkeypatch.setattr(mod.httpx, "AsyncClient", DummyClient)
    import asyncio
    res = asyncio.run(
        mod.call_gemini_enrich("Hello", "World", "", "", "", "", "SECRET_GEMINI_KEY", "gemini-2.5-flash-lite")
    )
    assert res == {"title": "T", "summary": "S", "tags": ["test"]}
    assert "SECRET_GEMINI_KEY" not in captured["url"]
    assert captured["headers"].get("x-goog-api-key") == "SECRET_GEMINI_KEY"


def test_notes_crud_and_checklist_parsing(app_module):
    mod = app_module
    with TestClient(mod.app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["version"] == "1.2.0"

        r = client.post("/api/notes", json={"title": "Groceries", "body": "- Milk\n- Eggs #errands", "color": "teal"})
        assert r.status_code == 200
        note = r.json()["note"]
        assert note["kind"] == "checklist"
        assert len(note["items"]) == 2
        assert "errands" in note["tags"]

        nid = note["id"]
        r_patch = client.patch(f"/api/notes/{nid}", json={"pinned": True, "color": "amber"})
        assert r_patch.status_code == 200
        assert r_patch.json()["note"]["pinned"] is True
        assert r_patch.json()["note"]["color"] == "amber"

        r_del = client.delete(f"/api/notes/{nid}")
        assert r_del.status_code == 200


def test_frontend_js_bug_regressions():
    js_path = Path(__file__).resolve().parent.parent / "static" / "app.js"
    src = js_path.read_text(encoding="utf-8")
    assert "arguments.callee" not in src
    assert 'confirm("Delete' not in src
    assert "safeHttpUrl" in src
    assert "taskStatusMsg\").innerHTML" not in src


def test_attachments_upload_serve_security_and_cleanup(app_module):
    mod = app_module
    with TestClient(mod.app) as client:
        # Upload image + HTML file with a new note
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        html_bytes = b"<script>alert(1)</script>"
        r = client.post(
            "/api/notes/upload",
            data={"title": "Files", "body": "Attached docs", "color": "teal"},
            files=[
                ("files", ("photo.png", png_bytes, "image/png")),
                ("files", ("payload.html", html_bytes, "text/html")),
            ],
        )
        assert r.status_code == 200
        note = r.json()["note"]
        assert len(note["attachments"]) == 2
        png_att = next(a for a in note["attachments"] if a["filename"] == "photo.png")
        html_att = next(a for a in note["attachments"] if a["filename"] == "payload.html")

        # Safe raster image served inline with nosniff
        r_png = client.get(png_att["url"])
        assert r_png.status_code == 200
        assert r_png.headers.get("x-content-type-options") == "nosniff"
        assert "inline" in r_png.headers.get("content-disposition", "").lower()

        # Active HTML forced to attachment download (never inline XSS)
        r_html = client.get(html_att["url"])
        assert r_html.status_code == 200
        assert r_html.headers.get("x-content-type-options") == "nosniff"
        assert "attachment" in r_html.headers.get("content-disposition", "").lower()

        # Add another attachment to existing note
        r_add = client.post(
            f"/api/notes/{note['id']}/attachments",
            files=[("files", ("notes.txt", b"hello world", "text/plain"))],
        )
        assert r_add.status_code == 200
        assert len(r_add.json()["note"]["attachments"]) == 3

        # Delete single attachment removes file from disk
        stored_html = mod.UPLOAD_DIR / html_att["stored_name"]
        assert stored_html.is_file()
        r_del_att = client.delete(f"/api/notes/{note['id']}/attachments/{html_att['id']}")
        assert r_del_att.status_code == 200
        assert not stored_html.exists()

        # Deleting note cleans up remaining attachment files
        stored_png = mod.UPLOAD_DIR / png_att["stored_name"]
        assert stored_png.is_file()
        r_del_note = client.delete(f"/api/notes/{note['id']}")
        assert r_del_note.status_code == 200
        assert not stored_png.exists()


def test_email_ingest_helpers_and_settings(app_module):
    mod = app_module
    assert mod._compute_email_ingest_address("user@gmail.com", "thoughtbox") == "user+thoughtbox@gmail.com"
    assert "signature" not in mod.clean_direct_email_body("Hello note\n-- \nMy signature")

    with TestClient(mod.app) as client:
        r = client.post(
            "/api/settings",
            json={
                "gv_gmail_address": "alice@gmail.com",
                "email_ingest_enabled": True,
                "email_ingest_tag": "tb_inbox",
                "email_allowed_senders": "alice@gmail.com",
            },
        )
        assert r.status_code == 200
        s = r.json()["settings"]
        assert s["email_ingest_enabled"] is True
        assert s["email_ingest_tag"] == "tb_inbox"
        assert s["email_ingest_address"] == "alice+tb_inbox@gmail.com"
