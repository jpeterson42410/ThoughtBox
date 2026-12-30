# ✦ ThoughtBox

A lightweight, self-hosted **Google Keep + Karakeep + SMS-to-Note** inbox with a **pure native KDE Plasma 6 widget** (no clunky QtWebEngine webviews!).

Built with **FastAPI + SQLite** in a single tiny container or systemd service — no heavy search engines, no headless browsers, and no Twilio A2P 10DLC carrier fees.

## Screenshots

![ThoughtBox Desktop Web UI](screenshots/web-desktop.png)

<p align="center">
  <img src="screenshots/web-mobile.png" alt="ThoughtBox Mobile PWA" width="340" />
</p>

## Features

* **Google Keep Style:** Fast sticky notes, interactive checklists, color-coded cards, pinning, archiving, and instant search.
* **Karakeep Style Link Cards:** Drop or text any URL → automatically fetches page title, description, preview image, and optional **Gemini Flash** 1-sentence summary + auto-tags.
* **$0 Text-to-Note via Google Voice:** Text your Google Voice number from your phone → Google Voice forwards to Gmail → ThoughtBox polls Gmail IMAP (strictly whitelisting your cell number) and turns texts, checklists, and URLs straight into cards.
* **Google Calendar Reminders (`📅 Remind`):** Pick a Date & Time on any note → opens Google Calendar pre-filled out of the box (1-tap Save), or add a 20-line free **Google Apps Script** URL in Settings for instant automatic background creation with phone notifications — no Google Cloud Console required.
* **1-Click Google Keep Importer:** Upload your Google Takeout `.zip` (or `.json`) right in Settings — preserves notes, checklists, labels, colors, pins, links, and timestamps without duplicates.
* **Native KDE Plasma 6 Widget (Pure QML):** Instant open, **Pin Open** button (stays open when switching windows to copy/paste), native Wayland `Ctrl+C`/`Ctrl+V`, **1-click Copy** on every card, and **1-click Paste** in the composer.
* **Smart Remote Auth:** Password-free on your local LAN / KDE widget, automatically password-protected when accessed over Cloudflare Tunnel or a public domain.

---

## Quick Start (Docker)

```bash
git clone https://github.com/Jpeterson42410/thoughtbox.git
cd thoughtbox
# Edit THOUGHTBOX_PASSWORD in docker-compose.yml first!
docker compose up -d
```

Open **`http://localhost:8090`** in your browser.

## Quick Start (Bare Metal / Proxmox LXC)

```bash
python3 -m venv /opt/thoughtbox/venv
/opt/thoughtbox/venv/bin/pip install -r backend/requirements.txt
cp deploy/thoughtbox.service /etc/systemd/system/
mkdir -p /var/lib/thoughtbox
systemctl daemon-reload && systemctl enable --now thoughtbox.service
```

## Install the KDE Plasma 6 Widget

### Option A: Fedora Linux (COPR — Recommended)
```bash
sudo dnf copr enable valhallatechrecovery/vtr-plasma-tools
sudo dnf install thoughtbox
```

### Option B: From Source
```bash
chmod +x install-plasmoid.sh
./install-plasmoid.sh
```

Then right-click your KDE panel or desktop → **Add Widgets** → search **ThoughtBox**. Open **⚙ Settings** inside the widget to point it at your server URL (e.g. `http://192.168.x.x:8090`).

---

## Optional Integrations (All Configured in Web/Widget Settings)

1. **Google Voice SMS-to-Note:**
   * Enable **Google Voice → Settings → Messages → Forward messages to email**.
   * Turn on **2-Step Verification** on your Google account and create a 16-char **Gmail App Password** at `https://myaccount.google.com/apppasswords`.
   * Paste your Gmail, App Password, and whitelisted cell number into ThoughtBox **⚙ Settings**, enable polling, and click **↻ Poll SMS Now**.
   * See the full step-by-step guide (including checklist/`#tag`/URL texting tips and troubleshooting): **[Google Voice Setup Guide](docs/GOOGLE_VOICE_SETUP.md)**.
2. **Google Calendar Reminders (`📅 Remind`):**
   * Works immediately with zero setup (opens Google Calendar pre-filled with 1-tap Save).
   * For automatic background add straight onto Google Calendar, follow the 60-second **[Google Calendar Apps Script Guide](docs/GOOGLE_CALENDAR_SETUP.md)**.
3. **Gemini AI Auto-Tagging & Link Summaries:**
   * Grab a free API key from `https://aistudio.google.com/apikey` and paste it into **⚙ Settings**.
4. **Import Existing Google Keep Notes:**
   * Export *Keep* from `https://takeout.google.com` and upload the `.zip` in **⚙ Settings → Import from Google Keep**.

## License

MIT — see [LICENSE](LICENSE).
