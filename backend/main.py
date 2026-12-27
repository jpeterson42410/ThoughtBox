import asyncio
import email
import hashlib
import hmac
import html
import imaplib
import io
import json
import os
import re
import secrets
import smtplib
import sqlite3
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("THOUGHTBOX_DB", str(BASE_DIR / "data" / "thoughtbox.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
HASHTAG_RE = re.compile(r"(?:^|\s)#([a-zA-Z0-9_-]{2,32})")
PHONE_DIGITS_RE = re.compile(r"\d+")

VALID_COLORS = {"default", "amber", "teal", "violet", "rose", "emerald", "sky"}

DEFAULT_SETTINGS = {
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash-lite",
    "gemini_enabled": "1",
    "gv_enabled": "0",
    "gv_gmail_address": "",
    "gv_app_password": "",
    "gv_allowed_senders": "",
    "gv_poll_seconds": "30",
    "gv_last_poll": "",
    "gv_last_error": "",
    "gv_ingested_count": "0",
    "inbound_token": "",
    "google_client_id": "",
    "google_client_secret": "",
    "google_access_token": "",
    "google_refresh_token": "",
    "google_token_expiry": "0",
    "google_timezone": "America/New_York",
    "gcal_webhook_url": "",
    "web_password_hash": "",
    "session_secret": "",
}

GOOGLE_REDIRECT_URI = "http://localhost:8090/api/google/callback"
GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/tasks "
    "https://www.googleapis.com/auth/calendar.events"
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'note',
                items_json TEXT NOT NULL DEFAULT '[]',
                url TEXT NOT NULL DEFAULT '',
                link_title TEXT NOT NULL DEFAULT '',
                link_description TEXT NOT NULL DEFAULT '',
                link_image TEXT NOT NULL DEFAULT '',
                link_domain TEXT NOT NULL DEFAULT '',
                ai_summary TEXT NOT NULL DEFAULT '',
                tags_json TEXT NOT NULL DEFAULT '[]',
                color TEXT NOT NULL DEFAULT 'default',
                pinned INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'web',
                source_meta TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_notes_archived_pinned
                ON notes (archived, pinned DESC, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_notes_source_meta
                ON notes (source_meta);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );
            """
        )
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )
        # Ensure persistent session secret & default public password
        sec_row = conn.execute("SELECT value FROM settings WHERE key='session_secret'").fetchone()
        if not sec_row or not sec_row["value"]:
            conn.execute(
                "UPDATE settings SET value=? WHERE key='session_secret'",
                (secrets.token_hex(32),),
            )
        pw_row = conn.execute("SELECT value FROM settings WHERE key='web_password_hash'").fetchone()
        if not pw_row or not pw_row["value"]:
            default_pw = os.environ.get("THOUGHTBOX_PASSWORD", "thoughtbox")
            conn.execute(
                "UPDATE settings SET value=? WHERE key='web_password_hash'",
                (hashlib.sha256(default_pw.encode()).hexdigest(),),
            )
        # Seed a welcome note only on brand-new DB
        count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        if count == 0:
            ts = now_iso()
            conn.execute(
                """
                INSERT INTO notes (
                    title, body, kind, items_json, tags_json, color, pinned, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Welcome to ThoughtBox",
                    "Drop quick thoughts, paste links to auto-fetch previews & AI tags, or text your Google Voice number from your phone.\n\nTip: Click the pin icon in the top bar of the KDE widget so it stays open while you copy/paste between windows.",
                    "checklist",
                    json.dumps(
                        [
                            {"text": "Try 1-click Copy or Ctrl+C / Ctrl+V on any note", "done": False},
                            {"text": "Paste a URL to test Karakeep-style link cards", "done": False},
                            {"text": "Add Gemini API key & Gmail App Password in Settings", "done": False},
                        ]
                    ),
                    json.dumps(["welcome", "tips"]),
                    "teal",
                    1,
                    "system",
                    ts,
                    ts,
                ),
            )
        conn.commit()


def get_settings_raw() -> dict[str, str]:
    with get_db() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    out = dict(DEFAULT_SETTINGS)
    for r in rows:
        out[r["key"]] = r["value"]
    return out


def set_setting(key: str, value: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        conn.commit()


def normalize_phone(raw: str) -> str:
    digits = "".join(PHONE_DIGITS_RE.findall(raw or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def extract_url(text: str) -> str:
    m = URL_RE.search(text or "")
    if not m:
        return ""
    return m.group(0).rstrip(".,;:!?)")


def extract_hashtags(text: str) -> list[str]:
    found = []
    for m in HASHTAG_RE.finditer(text or ""):
        t = m.group(1).lower()
        if t not in found:
            found.append(t)
    return found


def parse_checklist_from_text(body: str) -> tuple[list[dict[str, Any]], str]:
    """If lines look like '- item' or '[ ] item', convert to checklist items."""
    lines = [ln.strip() for ln in (body or "").splitlines() if ln.strip()]
    if len(lines) < 2:
        return [], body
    items = []
    for ln in lines:
        m = re.match(r"^(?:-\s*\[([ xX])\]\s*|\[([ xX])\]\s*|[-*•]\s+)(.+)$", ln)
        if not m:
            return [], body
        mark = m.group(1) or m.group(2)
        items.append({"text": m.group(3).strip(), "done": (mark or "").lower() == "x"})
    return items, ""


def row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    try:
        items = json.loads(r["items_json"] or "[]")
    except Exception:
        items = []
    try:
        tags = json.loads(r["tags_json"] or "[]")
    except Exception:
        tags = []
    return {
        "id": r["id"],
        "title": r["title"],
        "body": r["body"],
        "kind": r["kind"],
        "items": items,
        "url": r["url"],
        "link_title": r["link_title"],
        "link_description": r["link_description"],
        "link_image": r["link_image"],
        "link_domain": r["link_domain"],
        "ai_summary": r["ai_summary"],
        "tags": tags,
        "color": r["color"],
        "pinned": bool(r["pinned"]),
        "archived": bool(r["archived"]),
        "source": r["source"],
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


async def unfurl_url(url: str) -> dict[str, str]:
    parsed = urlparse(url)
    domain = parsed.netloc.lower().removeprefix("www.")
    meta = {
        "link_domain": domain,
        "link_title": "",
        "link_description": "",
        "link_image": "",
        "page_text": "",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=8.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code >= 400:
                return meta
            ctype = resp.headers.get("content-type", "")
            if "html" not in ctype.lower():
                return meta
            soup = BeautifulSoup(resp.text[:250_000], "html.parser")

            def pick_meta(*attrs: tuple[str, str]) -> str:
                for k, v in attrs:
                    tag = soup.find("meta", attrs={k: v})
                    if tag and tag.get("content"):
                        return html.unescape(tag["content"].strip())
                return ""

            title = pick_meta(("property", "og:title"), ("name", "twitter:title"))
            if not title and soup.title and soup.title.string:
                title = soup.title.string.strip()
            desc = pick_meta(
                ("property", "og:description"),
                ("name", "description"),
                ("name", "twitter:description"),
            )
            img = pick_meta(("property", "og:image"), ("name", "twitter:image"))
            if img:
                img = urljoin(str(resp.url), img)

            for bad in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
                bad.decompose()
            text = " ".join(soup.get_text(" ", strip=True).split())[:2200]

            meta["link_title"] = title[:240]
            meta["link_description"] = desc[:400]
            meta["link_image"] = img[:500]
            meta["page_text"] = text
    except Exception:
        pass
    return meta


async def call_gemini_enrich(
    title: str,
    body: str,
    url: str,
    link_title: str,
    link_description: str,
    page_text: str,
    api_key: str,
    model: str,
) -> Optional[dict[str, Any]]:
    if not api_key:
        return None
    model = (model or "gemini-2.5-flash-lite").strip()
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    content_parts = []
    if title:
        content_parts.append(f"Title: {title}")
    if body:
        content_parts.append(f"Note: {body[:1200]}")
    if url:
        content_parts.append(f"URL: {url}")
    if link_title:
        content_parts.append(f"Page title: {link_title}")
    if link_description:
        content_parts.append(f"Page description: {link_description}")
    if page_text:
        content_parts.append(f"Page excerpt: {page_text[:1800]}")

    prompt = (
        "You organize a personal note & bookmark inbox (like Google Keep + Karakeep). "
        "Given the item below, return STRICT JSON only (no markdown fences) with:\n"
        '- "title": short crisp title (max 60 chars) if helpful\n'
        '- "summary": 1 short sentence summary (max 160 chars; empty string if the note is already 1 short sentence with no URL)\n'
        '- "tags": array of 2 to 4 short lowercase single-word or hyphenated tags (e.g. ["homelab","recipe","to-buy"])\n\n'
        + "\n".join(content_parts)
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 220,
            "responseMimeType": "application/json",
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(endpoint, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
    except Exception:
        return None
    return None


async def enrich_note_task(note_id: int) -> None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row:
        return

    note = row_to_dict(row)
    settings = get_settings_raw()
    url = note["url"] or extract_url(note["body"])
    link_title = note["link_title"]
    link_description = note["link_description"]
    link_image = note["link_image"]
    link_domain = note["link_domain"]
    page_text = ""

    if url:
        meta = await unfurl_url(url)
        link_domain = meta["link_domain"] or link_domain
        link_title = meta["link_title"] or link_title
        link_description = meta["link_description"] or link_description
        link_image = meta["link_image"] or link_image
        page_text = meta["page_text"]

    ai_summary = note["ai_summary"]
    new_title = note["title"]
    tags = list(note["tags"])

    if settings.get("gemini_enabled", "1") == "1" and settings.get("gemini_api_key"):
        ai = await call_gemini_enrich(
            title=note["title"],
            body=note["body"],
            url=url,
            link_title=link_title,
            link_description=link_description,
            page_text=page_text,
            api_key=settings["gemini_api_key"],
            model=settings.get("gemini_model", "gemini-2.5-flash-lite"),
        )
        if ai:
            if not new_title and isinstance(ai.get("title"), str) and ai["title"].strip():
                new_title = ai["title"].strip()[:100]
            if isinstance(ai.get("summary"), str) and ai["summary"].strip():
                ai_summary = ai["summary"].strip()[:280]
            if isinstance(ai.get("tags"), list):
                for raw_t in ai["tags"]:
                    t = re.sub(r"[^a-z0-9-]", "", str(raw_t).lower().strip())
                    if t and t not in tags:
                        tags.append(t)

    if not new_title and link_title:
        new_title = link_title[:100]

    with get_db() as conn:
        conn.execute(
            """
            UPDATE notes
            SET title = ?, url = ?, link_title = ?, link_description = ?,
                link_image = ?, link_domain = ?, ai_summary = ?, tags_json = ?,
                kind = CASE WHEN ? != '' AND kind = 'note' THEN 'link' ELSE kind END,
                updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                url,
                link_title,
                link_description,
                link_image,
                link_domain,
                ai_summary,
                json.dumps(tags[:12]),
                url,
                now_iso(),
                note_id,
            ),
        )
        conn.commit()


def decode_mime_header(val: str) -> str:
    if not val:
        return ""
    parts = decode_header(val)
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(chunk)
    return "".join(out)


def clean_google_voice_body(raw: str) -> str:
    """Strip Google Voice email wrapper boilerplate and keep the user's SMS text."""
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    # Common Google Voice email markers
    stop_markers = [
        "YOUR ACCOUNT",
        "HELP CENTER",
        "To respond to this text message, reply to this email",
        "You received this email because you have email notifications",
        "Google LLC",
        "1600 Amphitheatre Parkway",
    ]
    lines = text.splitlines()
    cleaned = []
    for ln in lines:
        s = ln.strip()
        if any(m in s for m in stop_markers):
            break
        if s.startswith("<https://voice.google.com") or s.startswith("https://voice.google.com"):
            continue
        cleaned.append(ln)
    result = "\n".join(cleaned).strip()
    # Trim leading/trailing decorative blank lines or separator dashes
    result = re.sub(r"^[-_=]{4,}\s*", "", result)
    result = re.sub(r"\s*[-_=]{4,}$", "", result)
    return result.strip()


def extract_plain_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition", ""))
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    soup = BeautifulSoup(payload.decode(charset, errors="replace"), "html.parser")
                    return soup.get_text("\n")
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            raw = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                return BeautifulSoup(raw, "html.parser").get_text("\n")
            return raw
    return ""


def poll_google_voice_sync() -> dict[str, Any]:
    settings = get_settings_raw()
    addr = (settings.get("gv_gmail_address") or "").strip()
    pw = (settings.get("gv_app_password") or "").strip().replace(" ", "")
    allowed_raw = (settings.get("gv_allowed_senders") or "").strip()
    allowed = {normalize_phone(x) for x in allowed_raw.split(",") if normalize_phone(x)}

    if not addr or not pw:
        return {"ok": False, "ingested": 0, "error": "Gmail address or App Password not set"}

    ingested_ids: list[int] = []
    skipped_unallowed = 0
    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        imap.login(addr, pw)
        imap.select("INBOX")
        typ, data = imap.search(None, '(UNSEEN FROM "txt.voice.google.com")')
        if typ != "OK":
            imap.logout()
            return {"ok": False, "ingested": 0, "error": "IMAP search failed"}

        msg_nums = data[0].split() if data and data[0] else []
        for num in msg_nums[-25:]:
            # Use BODY.PEEK[] so non-whitelisted senders stay UNSEEN!
            typ, msg_data = imap.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            raw_bytes = msg_data[0][1]
            if not isinstance(raw_bytes, bytes):
                continue
            msg = email.message_from_bytes(raw_bytes)
            msg_id = (msg.get("Message-ID") or f"imap-{num.decode()}").strip()
            from_hdr = decode_mime_header(msg.get("From", ""))
            subj_hdr = decode_mime_header(msg.get("Subject", ""))

            # Identify sender phone number from Subject or From header
            sender_candidates = set()
            for token in re.findall(r"\+?1?[-.\s(]*\d{3}[-.\s)]*\d{3}[-.\s]*\d{4}", subj_hdr + " " + from_hdr):
                norm = normalize_phone(token)
                if len(norm) == 10:
                    sender_candidates.add(norm)

            if allowed and not (sender_candidates & allowed):
                skipped_unallowed += 1
                continue

            # Idempotency check
            with get_db() as conn:
                exists = conn.execute(
                    "SELECT id FROM notes WHERE source_meta = ?", (msg_id,)
                ).fetchone()
            if exists:
                imap.store(num, "+FLAGS", "\\Seen")
                continue

            body_text = clean_google_voice_body(extract_plain_body(msg))
            if not body_text:
                imap.store(num, "+FLAGS", "\\Seen")
                continue

            url = extract_url(body_text)
            tags = extract_hashtags(body_text)
            if "sms" not in tags:
                tags.insert(0, "sms")
            items, cleaned_body = parse_checklist_from_text(body_text)
            kind = "checklist" if items else ("link" if url else "note")

            ts = now_iso()
            with get_db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO notes (
                        title, body, kind, items_json, url, tags_json,
                        color, pinned, archived, source, source_meta, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "",
                        cleaned_body,
                        kind,
                        json.dumps(items),
                        url,
                        json.dumps(tags),
                        "sky",
                        0,
                        0,
                        "sms",
                        msg_id,
                        ts,
                        ts,
                    ),
                )
                note_id = cur.lastrowid
                conn.commit()
            ingested_ids.append(int(note_id))
            imap.store(num, "+FLAGS", "\\Seen")

        imap.close()
        imap.logout()

        prev_cnt = int(settings.get("gv_ingested_count", "0") or 0)
        set_setting("gv_last_poll", now_iso())
        set_setting("gv_last_error", "")
        if ingested_ids:
            set_setting("gv_ingested_count", str(prev_cnt + len(ingested_ids)))
        return {
            "ok": True,
            "ingested": len(ingested_ids),
            "note_ids": ingested_ids,
            "skipped_unallowed": skipped_unallowed,
        }
    except Exception as e:
        err = str(e)
        set_setting("gv_last_poll", now_iso())
        set_setting("gv_last_error", err[:240])
        return {"ok": False, "ingested": 0, "error": err}


async def gv_background_loop() -> None:
    await asyncio.sleep(5)
    while True:
        settings = get_settings_raw()
        interval = max(15, min(600, int(settings.get("gv_poll_seconds", "30") or 30)))
        if settings.get("gv_enabled") == "1" and settings.get("gv_gmail_address") and settings.get("gv_app_password"):
            res = await asyncio.to_thread(poll_google_voice_sync)
            for nid in res.get("note_ids", []):
                asyncio.create_task(enrich_note_task(nid))
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = asyncio.create_task(gv_background_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="ThoughtBox", lifespan=lifespan)

SESSION_COOKIE = "tb_session"


def _make_session_token(secret: str, pw_hash: str) -> str:
    return hmac.new(secret.encode(), pw_hash.encode(), hashlib.sha256).hexdigest()


def _is_public_request(request: Request) -> bool:
    # Requests coming through Cloudflare Tunnel or a configured public domain require login
    if request.headers.get("cf-connecting-ip") or request.headers.get("cf-ray"):
        return True
    pub_host = os.environ.get("THOUGHTBOX_PUBLIC_HOST", "").strip().lower()
    host = (request.headers.get("host") or "").lower().split(":")[0]
    if pub_host and host == pub_host:
        return True
    return False


@app.middleware("http")
async def public_auth_middleware(request: Request, call_next):
    path = request.url.path
    if (
        not _is_public_request(request)
        or path in ("/api/health", "/login", "/api/auth/login", "/api/auth/logout")
        or path.startswith("/static/")
    ):
        return await call_next(request)

    s = get_settings_raw()
    expected = _make_session_token(s.get("session_secret", ""), s.get("web_password_hash", ""))
    cookie_val = request.cookies.get(SESSION_COOKIE, "")
    if cookie_val and hmac.compare_digest(cookie_val, expected):
        return await call_next(request)

    if path.startswith("/api/"):
        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    return RedirectResponse("/login", status_code=302)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class NoteCreate(BaseModel):
    title: str = ""
    body: str = ""
    kind: Optional[str] = None
    items: Optional[list[dict[str, Any]]] = None
    url: str = ""
    tags: Optional[list[str]] = None
    color: str = "default"
    pinned: bool = False
    source: str = "web"


class NoteUpdate(BaseModel):
    title: Optional[str] = None
    body: Optional[str] = None
    kind: Optional[str] = None
    items: Optional[list[dict[str, Any]]] = None
    url: Optional[str] = None
    tags: Optional[list[str]] = None
    color: Optional[str] = None
    pinned: Optional[bool] = None
    archived: Optional[bool] = None


class SettingsUpdate(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    gemini_enabled: Optional[bool] = None
    gv_enabled: Optional[bool] = None
    gv_gmail_address: Optional[str] = None
    gv_app_password: Optional[str] = None
    gv_allowed_senders: Optional[str] = None
    gv_poll_seconds: Optional[int] = None
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_timezone: Optional[str] = None
    gcal_webhook_url: Optional[str] = None
    web_password: Optional[str] = None


class LoginPayload(BaseModel):
    password: str


class GoogleExchangePayload(BaseModel):
    code_or_url: str


class NoteToTaskPayload(BaseModel):
    list_id: str = "@default"
    title: Optional[str] = None
    notes: Optional[str] = None
    due_date: str = ""   # YYYY-MM-DD
    due_time: str = ""   # HH:MM (24h)
    add_calendar: bool = True


class InboundPayload(BaseModel):
    text: str
    title: str = ""
    source: str = "sms"
    token: str = ""


@app.get("/", response_class=HTMLResponse)
async def index():
    html_file = BASE_DIR / "templates" / "index.html"
    return HTMLResponse(html_file.read_text(encoding="utf-8"))


LOGIN_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ThoughtBox — Sign In</title>
  <style>
    body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0d111b;color:#e6ecf8;font-family:Inter,system-ui,sans-serif;padding:16px}
    .box{width:100%;max-width:360px;background:#151b2b;border:1px solid #27324d;border-radius:16px;padding:24px;box-shadow:0 16px 40px rgba(0,0,0,.4)}
    h1{margin:0 0 6px;font-size:20px;display:flex;align-items:center;gap:8px}
    .spark{color:#00d4ff}
    p{margin:0 0 16px;color:#8b98b8;font-size:13px}
    input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid #27324d;background:#0d111b;color:#e6ecf8;font-size:14px;margin-bottom:12px}
    button{width:100%;padding:10px;border:none;border-radius:10px;background:#00d4ff;color:#09101b;font-weight:700;font-size:14px;cursor:pointer}
    .err{color:#ff6b81;font-size:12.5px;margin-top:10px;min-height:18px}
  </style>
</head>
<body>
  <form class="box" id="f">
    <h1><span class="spark">✦</span> ThoughtBox</h1>
    <p>Enter your password to unlock remote access.</p>
    <input id="pw" type="password" placeholder="Password" autocomplete="current-password" autofocus required />
    <button type="submit">Unlock</button>
    <div class="err" id="err"></div>
  </form>
  <script>
    document.getElementById('f').onsubmit = async (e) => {
      e.preventDefault();
      const err = document.getElementById('err');
      err.textContent = '';
      const r = await fetch('/api/auth/login', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({password: document.getElementById('pw').value})
      });
      if (r.ok) location.href = '/';
      else err.textContent = 'Incorrect password';
    };
  </script>
</body>
</html>"""


@app.get("/login", response_class=HTMLResponse)
async def login_page():
    return HTMLResponse(LOGIN_HTML)


@app.post("/api/auth/login")
async def api_login(payload: LoginPayload, response: Response):
    s = get_settings_raw()
    cand = hashlib.sha256((payload.password or "").encode()).hexdigest()
    expected_hash = s.get("web_password_hash", "")
    if not expected_hash or not hmac.compare_digest(cand, expected_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    tok = _make_session_token(s.get("session_secret", ""), expected_hash)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=tok,
        max_age=30 * 24 * 3600,
        httponly=True,
        samesite="lax",
    )
    return {"ok": True}


@app.post("/api/auth/logout")
async def api_logout(response: Response):
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.get("/api/health")
async def health():
    with get_db() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM notes WHERE archived = 0").fetchone()[0]
    s = get_settings_raw()
    return {
        "ok": True,
        "service": "thoughtbox",
        "active_notes": cnt,
        "gemini_configured": bool(s.get("gemini_api_key")),
        "gv_enabled": s.get("gv_enabled") == "1",
        "gv_last_poll": s.get("gv_last_poll", ""),
        "gv_last_error": s.get("gv_last_error", ""),
    }


@app.get("/api/notes")
async def list_notes(
    q: str = "",
    tag: str = "",
    kind: str = "",
    archived: int = 0,
    pinned_only: int = 0,
):
    sql = "SELECT * FROM notes WHERE archived = ?"
    params: list[Any] = [1 if archived else 0]
    if pinned_only:
        sql += " AND pinned = 1"
    if kind in ("note", "checklist", "link"):
        sql += " AND kind = ?"
        params.append(kind)
    if q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (title LIKE ? OR body LIKE ? OR url LIKE ? OR link_title LIKE ? OR ai_summary LIKE ? OR tags_json LIKE ? OR items_json LIKE ?)"
        params.extend([like] * 7)
    sql += " ORDER BY pinned DESC, updated_at DESC LIMIT 250"

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()

    notes = [row_to_dict(r) for r in rows]
    if tag.strip():
        want = tag.strip().lower()
        notes = [n for n in notes if want in [t.lower() for t in n["tags"]]]

    # Collect tag counts across active notes
    with get_db() as conn:
        all_tags_rows = conn.execute(
            "SELECT tags_json FROM notes WHERE archived = 0"
        ).fetchall()
    tag_counts: dict[str, int] = {}
    for tr in all_tags_rows:
        try:
            for t in json.loads(tr["tags_json"] or "[]"):
                tl = str(t).lower()
                tag_counts[tl] = tag_counts.get(tl, 0) + 1
        except Exception:
            pass
    top_tags = [
        {"tag": k, "count": v}
        for k, v in sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return {"notes": notes, "tags": top_tags}


@app.post("/api/notes")
async def create_note(payload: NoteCreate, bg: BackgroundTasks):
    body = (payload.body or "").strip()
    title = (payload.title or "").strip()
    items = payload.items if payload.items is not None else []
    url = (payload.url or "").strip() or extract_url(body)

    if not items and body and payload.kind != "note":
        parsed_items, rem = parse_checklist_from_text(body)
        if parsed_items:
            items = parsed_items
            body = rem

    if not title and not body and not items and not url:
        raise HTTPException(status_code=400, detail="Note cannot be empty")

    kind = payload.kind
    if kind not in ("note", "checklist", "link"):
        kind = "checklist" if items else ("link" if url else "note")

    tags = []
    for t in (payload.tags or []) + extract_hashtags(title + " " + body):
        clean = re.sub(r"[^a-z0-9-]", "", str(t).lower().strip())
        if clean and clean not in tags:
            tags.append(clean)

    color = payload.color if payload.color in VALID_COLORS else "default"
    ts = now_iso()

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO notes (
                title, body, kind, items_json, url, link_domain, tags_json,
                color, pinned, archived, source, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                title,
                body,
                kind,
                json.dumps(items),
                url,
                urlparse(url).netloc.lower().removeprefix("www.") if url else "",
                json.dumps(tags),
                color,
                1 if payload.pinned else 0,
                payload.source or "web",
                ts,
                ts,
            ),
        )
        note_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()

    settings = get_settings_raw()
    if url or (settings.get("gemini_enabled") == "1" and settings.get("gemini_api_key")):
        bg.add_task(enrich_note_task, int(note_id))

    return {"ok": True, "note": row_to_dict(row)}


@app.patch("/api/notes/{note_id}")
async def update_note(note_id: int, payload: NoteUpdate, bg: BackgroundTasks):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Note not found")
        cur_note = row_to_dict(row)

        title = payload.title if payload.title is not None else cur_note["title"]
        body = payload.body if payload.body is not None else cur_note["body"]
        items = payload.items if payload.items is not None else cur_note["items"]
        url = payload.url if payload.url is not None else cur_note["url"]
        if not url and payload.body is not None:
            url = extract_url(body)
        kind = payload.kind if payload.kind in ("note", "checklist", "link") else cur_note["kind"]
        if payload.items is not None and len(items) > 0 and kind == "note":
            kind = "checklist"
        color = payload.color if payload.color in VALID_COLORS else cur_note["color"]
        pinned = payload.pinned if payload.pinned is not None else cur_note["pinned"]
        archived = payload.archived if payload.archived is not None else cur_note["archived"]
        if payload.tags is not None:
            tags = []
            for t in payload.tags:
                clean = re.sub(r"[^a-z0-9-]", "", str(t).lower().strip())
                if clean and clean not in tags:
                    tags.append(clean)
        else:
            tags = cur_note["tags"]

        url_changed = bool(url and url != cur_note["url"])
        conn.execute(
            """
            UPDATE notes
            SET title=?, body=?, kind=?, items_json=?, url=?, tags_json=?,
                color=?, pinned=?, archived=?, updated_at=?
            WHERE id=?
            """,
            (
                title,
                body,
                kind,
                json.dumps(items),
                url,
                json.dumps(tags),
                color,
                1 if pinned else 0,
                1 if archived else 0,
                now_iso(),
                note_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()

    if url_changed:
        bg.add_task(enrich_note_task, note_id)

    return {"ok": True, "note": row_to_dict(updated)}


@app.delete("/api/notes/{note_id}")
async def delete_note(note_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"ok": True}


@app.post("/api/notes/{note_id}/enrich")
async def trigger_enrich(note_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT id FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Note not found")
    await enrich_note_task(note_id)
    with get_db() as conn:
        updated = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return {"ok": True, "note": row_to_dict(updated)}


@app.post("/api/inbound")
async def inbound_webhook(payload: InboundPayload, bg: BackgroundTasks):
    s = get_settings_raw()
    expected = s.get("inbound_token", "").strip()
    if expected and payload.token != expected:
        raise HTTPException(status_code=403, detail="Invalid inbound token")
    nc = NoteCreate(title=payload.title, body=payload.text, source=payload.source or "sms", color="sky")
    return await create_note(nc, bg)


@app.get("/api/settings")
async def get_settings():
    s = get_settings_raw()
    return {
        "gemini_configured": bool(s.get("gemini_api_key")),
        "gemini_model": s.get("gemini_model", "gemini-2.5-flash-lite"),
        "gemini_enabled": s.get("gemini_enabled", "1") == "1",
        "gv_enabled": s.get("gv_enabled", "0") == "1",
        "gv_gmail_address": s.get("gv_gmail_address", ""),
        "gv_app_password_configured": bool(s.get("gv_app_password")),
        "gv_allowed_senders": s.get("gv_allowed_senders", ""),
        "gv_poll_seconds": int(s.get("gv_poll_seconds", "30") or 30),
        "gv_last_poll": s.get("gv_last_poll", ""),
        "gv_last_error": s.get("gv_last_error", ""),
        "gv_ingested_count": int(s.get("gv_ingested_count", "0") or 0),
        "google_configured": bool(s.get("google_client_id") and s.get("google_client_secret")),
        "google_connected": bool(s.get("google_refresh_token")),
        "google_client_id": s.get("google_client_id", ""),
        "google_timezone": s.get("google_timezone", "America/New_York"),
        "gcal_webhook_url": s.get("gcal_webhook_url", ""),
        "gcal_webhook_configured": bool((s.get("gcal_webhook_url") or "").strip()),
    }


@app.post("/api/settings")
async def update_settings(payload: SettingsUpdate):
    if payload.gemini_api_key is not None and payload.gemini_api_key.strip() != "":
        set_setting("gemini_api_key", payload.gemini_api_key.strip())
    if payload.gemini_model is not None and payload.gemini_model.strip():
        set_setting("gemini_model", payload.gemini_model.strip())
    if payload.gemini_enabled is not None:
        set_setting("gemini_enabled", "1" if payload.gemini_enabled else "0")
    if payload.gv_enabled is not None:
        set_setting("gv_enabled", "1" if payload.gv_enabled else "0")
    if payload.gv_gmail_address is not None:
        set_setting("gv_gmail_address", payload.gv_gmail_address.strip())
    if payload.gv_app_password is not None and payload.gv_app_password.strip() != "":
        set_setting("gv_app_password", payload.gv_app_password.strip().replace(" ", ""))
    if payload.gv_allowed_senders is not None:
        set_setting("gv_allowed_senders", payload.gv_allowed_senders.strip())
    if payload.gv_poll_seconds is not None:
        set_setting("gv_poll_seconds", str(max(15, min(600, payload.gv_poll_seconds))))
    if payload.google_client_id is not None and payload.google_client_id.strip() != "":
        set_setting("google_client_id", payload.google_client_id.strip())
    if payload.google_client_secret is not None and payload.google_client_secret.strip() != "":
        set_setting("google_client_secret", payload.google_client_secret.strip())
    if payload.google_timezone is not None and payload.google_timezone.strip():
        set_setting("google_timezone", payload.google_timezone.strip())
    if payload.gcal_webhook_url is not None:
        set_setting("gcal_webhook_url", payload.gcal_webhook_url.strip())
    if payload.web_password is not None and payload.web_password.strip() != "":
        set_setting("web_password_hash", hashlib.sha256(payload.web_password.strip().encode()).hexdigest())
    return {"ok": True, "settings": await get_settings()}


@app.post("/api/gv/poll")
async def poll_gv_now(bg: BackgroundTasks):
    res = await asyncio.to_thread(poll_google_voice_sync)
    for nid in res.get("note_ids", []):
        bg.add_task(enrich_note_task, nid)
    return res


KEEP_COLOR_MAP = {
    "YELLOW": "amber",
    "ORANGE": "amber",
    "BROWN": "amber",
    "TEAL": "teal",
    "CERULEAN": "sky",
    "BLUE": "sky",
    "PURPLE": "violet",
    "PINK": "rose",
    "RED": "rose",
    "GREEN": "emerald",
    "GRAY": "default",
    "DEFAULT": "default",
}


def _import_keep_json_obj(data: dict[str, Any], filename: str) -> str:
    if data.get("isTrashed"):
        return "trashed"
    title = (data.get("title") or "").strip()
    body = (data.get("textContent") or "").strip()
    list_content = data.get("listContent") or []
    items = []
    for li in list_content:
        txt = (li.get("text") or "").strip()
        if txt:
            items.append({"text": txt, "done": bool(li.get("isChecked"))})

    # Pull URL from annotations or text
    url = ""
    link_title = ""
    link_desc = ""
    for ann in data.get("annotations") or []:
        if ann.get("url"):
            url = ann["url"]
            link_title = (ann.get("title") or "")[:240]
            link_desc = (ann.get("description") or "")[:400]
            break
    if not url:
        url = extract_url(body)

    if not title and not body and not items and not url:
        return "empty"

    tags = ["google-keep"]
    for lb in data.get("labels") or []:
        name = re.sub(r"[^a-z0-9-]", "", (lb.get("name") or "").lower().replace(" ", "-"))
        if name and name not in tags:
            tags.append(name)
    for ht in extract_hashtags(title + " " + body):
        if ht not in tags:
            tags.append(ht)

    color = KEEP_COLOR_MAP.get((data.get("color") or "DEFAULT").upper(), "default")
    pinned = 1 if data.get("isPinned") else 0
    archived = 1 if data.get("isArchived") else 0
    kind = "checklist" if items else ("link" if url else "note")

    def usec_to_iso(usec: Any) -> str:
        try:
            u = int(usec)
            if u > 0:
                return datetime.fromtimestamp(u / 1_000_000, tz=timezone.utc).isoformat()
        except Exception:
            pass
        return now_iso()

    created_at = usec_to_iso(data.get("createdTimestampUsec"))
    updated_at = usec_to_iso(data.get("userEditedTimestampUsec") or data.get("createdTimestampUsec"))
    source_meta = f"gkeep:{filename}:{data.get('createdTimestampUsec', '')}"

    with get_db() as conn:
        exists = conn.execute(
            "SELECT id FROM notes WHERE source_meta = ?", (source_meta,)
        ).fetchone()
        if exists:
            return "duplicate"
        conn.execute(
            """
            INSERT INTO notes (
                title, body, kind, items_json, url, link_title, link_description, link_domain,
                tags_json, color, pinned, archived, source, source_meta, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                body,
                kind,
                json.dumps(items),
                url,
                link_title,
                link_desc,
                urlparse(url).netloc.lower().removeprefix("www.") if url else "",
                json.dumps(tags[:12]),
                color,
                pinned,
                archived,
                "google-keep",
                source_meta,
                created_at,
                updated_at,
            ),
        )
        conn.commit()
    return "imported"


@app.post("/api/import/google-keep")
async def import_google_keep(file: UploadFile = File(...)):
    raw = await file.read()
    fname = (file.filename or "").lower()
    stats = {"imported": 0, "duplicate": 0, "trashed": 0, "empty": 0, "errors": 0}

    if fname.endswith(".zip"):
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid zip file: {e}")
        for name in zf.namelist():
            if not name.lower().endswith(".json"):
                continue
            # Google Takeout puts Keep notes in Takeout/Keep/*.json (or root *.json)
            base = os.path.basename(name)
            if not base or base.startswith("."):
                continue
            try:
                obj = json.loads(zf.read(name).decode("utf-8", errors="replace"))
                if not isinstance(obj, dict):
                    continue
                if not any(k in obj for k in ("textContent", "listContent", "title", "userEditedTimestampUsec")):
                    continue
                res = _import_keep_json_obj(obj, base)
                stats[res] = stats.get(res, 0) + 1
            except Exception:
                stats["errors"] += 1
    elif fname.endswith(".json"):
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            objs = obj if isinstance(obj, list) else [obj]
            for i, o in enumerate(objs):
                if isinstance(o, dict):
                    res = _import_keep_json_obj(o, f"{fname}-{i}")
                    stats[res] = stats.get(res, 0) + 1
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")
    else:
        raise HTTPException(status_code=400, detail="Upload a Google Takeout .zip or Keep .json file")

    return {"ok": True, **stats}


# ---------------------------------------------------------------------------
# Zero-Setup Google Calendar Reminder via Gmail App Password (.ics invite)
# ---------------------------------------------------------------------------

def _parse_time_hhmm(raw: str) -> Optional[tuple[int, int]]:
    t = (raw or "").strip().lower()
    if not t:
        return None
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", t)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2) or 0)
    ap = m.group(3)
    if ap == "pm" and hh < 12:
        hh += 12
    elif ap == "am" and hh == 12:
        hh = 0
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return hh, mm


def _ics_escape(s: str) -> str:
    return (
        (s or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _send_calendar_invite_sync(
    gmail_addr: str,
    app_password: str,
    title: str,
    description: str,
    due_date: str,
    parsed_time: Optional[tuple[int, int]],
    tz_name: str,
) -> None:
    uid = f"{uuid.uuid4()}@thoughtbox.local"
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if parsed_time:
        hh, mm = parsed_time
        tz = ZoneInfo(tz_name or "America/New_York")
        local_start = datetime.strptime(due_date, "%Y-%m-%d").replace(hour=hh, minute=mm, tzinfo=tz)
        utc_start = local_start.astimezone(timezone.utc)
        utc_end = utc_start + timedelta(minutes=30)
        dt_lines = (
            f"DTSTART:{utc_start.strftime('%Y%m%dT%H%M%SZ')}\r\n"
            f"DTEND:{utc_end.strftime('%Y%m%dT%H%M%SZ')}\r\n"
        )
        alarm_trigger = "-PT0M"
    else:
        d_start = datetime.strptime(due_date, "%Y-%m-%d")
        d_end = d_start + timedelta(days=1)
        dt_lines = (
            f"DTSTART;VALUE=DATE:{d_start.strftime('%Y%m%d')}\r\n"
            f"DTEND;VALUE=DATE:{d_end.strftime('%Y%m%d')}\r\n"
        )
        alarm_trigger = "-PT15M"

    ics = (
        "BEGIN:VCALENDAR\r\n"
        "PRODID:-//ThoughtBox//Calendar Reminder//EN\r\n"
        "VERSION:2.0\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "METHOD:REQUEST\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}\r\n"
        f"DTSTAMP:{dtstamp}\r\n"
        f"{dt_lines}"
        f"SUMMARY:{_ics_escape(title)}\r\n"
        f"DESCRIPTION:{_ics_escape(description)}\r\n"
        f"ORGANIZER;CN=ThoughtBox:mailto:{gmail_addr}\r\n"
        f"ATTENDEE;CUTYPE=INDIVIDUAL;ROLE=REQ-PARTICIPANT;PARTSTAT=ACCEPTED;CN={gmail_addr}:mailto:{gmail_addr}\r\n"
        "STATUS:CONFIRMED\r\n"
        "SEQUENCE:0\r\n"
        "BEGIN:VALARM\r\n"
        "ACTION:DISPLAY\r\n"
        f"DESCRIPTION:{_ics_escape(title)}\r\n"
        f"TRIGGER:{alarm_trigger}\r\n"
        "END:VALARM\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Reminder: {title}"
    msg["From"] = f"ThoughtBox <{gmail_addr}>"
    msg["To"] = gmail_addr

    plain = f"{title}\nDate: {due_date}" + (f" {parsed_time[0]:02d}:{parsed_time[1]:02d}" if parsed_time else " (All day)")
    if description:
        plain += f"\n\n{description}"
    msg.attach(MIMEText(plain, "plain", "utf-8"))

    cal_part = MIMEText(ics, "calendar;method=REQUEST", "utf-8")
    cal_part.add_header("Content-Disposition", "inline; filename=\"reminder.ics\"")
    msg.attach(cal_part)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
        smtp.login(gmail_addr, app_password)
        smtp.sendmail(gmail_addr, [gmail_addr], msg.as_string())


def _build_google_calendar_url(
    title: str,
    description: str,
    due_date: str,
    parsed_time: Optional[tuple[int, int]],
    tz_name: str,
) -> tuple[str, str, str]:
    """Return (google_calendar_template_url, start_iso_utc, end_iso_utc)."""
    tz_clean = tz_name or "America/New_York"
    if parsed_time:
        hh, mm = parsed_time
        tz = ZoneInfo(tz_clean)
        local_start = datetime.strptime(due_date, "%Y-%m-%d").replace(hour=hh, minute=mm, tzinfo=tz)
        utc_start = local_start.astimezone(timezone.utc)
        utc_end = utc_start + timedelta(minutes=30)
        dates_param = f"{utc_start.strftime('%Y%m%dT%H%M%SZ')}/{utc_end.strftime('%Y%m%dT%H%M%SZ')}"
        start_iso = utc_start.strftime("%Y-%m-%dT%H:%M:%SZ")
        end_iso = utc_end.strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        d_start = datetime.strptime(due_date, "%Y-%m-%d")
        d_end = d_start + timedelta(days=1)
        dates_param = f"{d_start.strftime('%Y%m%d')}/{d_end.strftime('%Y%m%d')}"
        start_iso = ""
        end_iso = ""

    params = {
        "action": "TEMPLATE",
        "text": title,
        "dates": dates_param,
        "details": description[:1500],
        "ctz": tz_clean,
    }
    return f"https://calendar.google.com/calendar/render?{urlencode(params)}", start_iso, end_iso


@app.post("/api/notes/{note_id}/remind")
@app.post("/api/notes/{note_id}/to-task")
async def note_send_calendar_reminder(note_id: int, payload: NoteToTaskPayload):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Note not found")
    note = row_to_dict(row)
    s = get_settings_raw()
    tz = s.get("google_timezone", "America/New_York") or "America/New_York"
    webhook_url = (s.get("gcal_webhook_url") or "").strip()

    due_date = (payload.due_date or "").strip()
    if not due_date or not re.match(r"^\d{4}-\d{2}-\d{2}$", due_date):
        raise HTTPException(status_code=400, detail="Enter a valid date (YYYY-MM-DD)")

    parsed_time = _parse_time_hhmm(payload.due_time)
    if (payload.due_time or "").strip() and parsed_time is None:
        raise HTTPException(status_code=400, detail="Invalid time format (use e.g. 14:30 or 2:30pm)")

    base_title = (payload.title or "").strip() or note["title"] or note["link_title"]
    if not base_title:
        first_line = (note["body"] or "").strip().splitlines()
        base_title = first_line[0][:80] if first_line else "ThoughtBox Reminder"

    notes_parts = []
    if payload.notes is not None and payload.notes.strip():
        notes_parts.append(payload.notes.strip())
    else:
        if note["body"]:
            notes_parts.append(note["body"])
        if note["url"] and note["url"] not in (note["body"] or ""):
            notes_parts.append(note["url"])
        if note["items"]:
            notes_parts.append("\n".join(f"- {i['text']}" for i in note["items"]))
    desc = "\n\n".join(notes_parts)[:4000]

    calendar_url, start_iso, end_iso = _build_google_calendar_url(
        base_title, desc, due_date, parsed_time, tz
    )

    mode = "link"
    event_id = ""
    if webhook_url:
        req_body = {
            "title": base_title,
            "description": desc,
            "due_date": due_date,
            "due_time": f"{parsed_time[0]:02d}:{parsed_time[1]:02d}" if parsed_time else "",
            "timezone": tz,
            "all_day": parsed_time is None,
            "start_iso": start_iso,
            "end_iso": end_iso,
        }
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
                resp = await client.post(webhook_url, json=req_body)
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=502,
                    detail=f"Google Apps Script returned HTTP {resp.status_code}",
                )
            try:
                res_json = resp.json()
            except Exception:
                raise HTTPException(
                    status_code=502,
                    detail="Google Apps Script returned non-JSON (make sure Web App access is set to 'Anyone')",
                )
            if isinstance(res_json, dict) and res_json.get("ok") is False:
                raise HTTPException(
                    status_code=502,
                    detail=f"Apps Script error: {res_json.get('error', 'unknown error')}",
                )
            event_id = str(res_json.get("event_id", "")) if isinstance(res_json, dict) else ""
            mode = "webhook"
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Calendar webhook failed: {e}")

    tags = list(note["tags"])
    if "reminder" not in tags:
        tags.append("reminder")
        with get_db() as conn:
            conn.execute(
                "UPDATE notes SET tags_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(tags), now_iso(), note_id),
            )
            conn.commit()

    time_label = ""
    if parsed_time:
        hh, mm = parsed_time
        ampm = "AM" if hh < 12 else "PM"
        time_label = f"{hh % 12 or 12}:{mm:02d} {ampm}"

    return {
        "ok": True,
        "mode": mode,
        "calendar_url": calendar_url,
        "event_id": event_id,
        "due_date": due_date,
        "due_time": time_label,
    }
