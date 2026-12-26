# Google Voice SMS-to-Note & Calendar Reminders Setup

ThoughtBox lets you **text notes, checklists, and links straight from your phone for $0/month** — no Twilio account, no A2P 10DLC registration, and no paid webhooks.

It works by polling Gmail IMAP for unread emails forwarded from **Google Voice** (`txt.voice.google.com`), filtering strictly by your whitelisted phone number(s). The same Gmail App Password also powers **1-click Google Calendar reminders (`📅 Remind`)** on every note.

---

## Step 1: Forward Google Voice Texts to Gmail

1. Sign in to **[voice.google.com](https://voice.google.com)** with your Google account *(free Google Voice numbers are currently available in the US)*.
2. Click the **⚙ Settings** gear icon (top right).
3. Scroll to **Messages**.
4. Turn on **Forward messages to email**.

> **Note:** Make sure your Gmail inbox keeps forwarded Google Voice emails as **Unread** (avoid creating a Gmail filter that marks them as read, since ThoughtBox checks `UNSEEN` messages).

---

## Step 2: Enable 2-Step Verification & Create a Gmail App Password

Google hides App Passwords until 2-Step Verification (2FA) is turned on for the account.

1. Go to **[myaccount.google.com/security](https://myaccount.google.com/security)** and verify **2-Step Verification** is **On**.
2. Open **[myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)** *(or search **"App passwords"** at the top of your Google Account page)*.
3. Enter an app name such as **`ThoughtBox`** and click **Create**.
4. Copy the **16-character App Password** Google generates (spaces don't matter — ThoughtBox strips them automatically).
5. *(Optional check)* In Gmail web settings (**See all settings → Forwarding and POP/IMAP**), confirm **IMAP access** is enabled.

---

## Step 3: Configure ThoughtBox

1. Open ThoughtBox in your browser and click **⚙ Settings**.
2. Under **📱 Google Voice SMS & 📅 Calendar Reminders**:
   - Check **Poll Gmail for Google Voice texts**.
   - **Gmail address:** The Gmail address receiving your Google Voice forwards.
   - **Gmail 16-char App Password:** Paste the App Password from Step 2.
   - **Whitelisted cell number(s):** Enter your personal mobile number (e.g. `9195551234` or multiple comma-separated numbers like `9195551234, 9195559876`). Formatting like dashes, spaces, parentheses, or a leading `+1` is normalized automatically.
   - **Poll sec:** How often to check Gmail (`15`–`600` seconds; default `30`).
3. Click **Save Settings**.

---

## Step 4: Test It

1. From your whitelisted phone, send a text message to your **Google Voice number**.
2. Wait up to 30 seconds — or click **↻ Poll SMS Now** in **⚙ Settings** to test immediately.
3. Your text should appear as a sky-blue card tagged `#sms`.

---

## Texting Tips & Auto-Formatting

ThoughtBox automatically formats incoming texts based on what you send:

- **Quick Note:** Send any text → saved as a note card.
- **Link Card (Karakeep style):** Send any `http://` or `https://` URL → automatically fetches the page title, description, thumbnail image, and optional **Gemini Flash** 1-sentence summary + auto-tags.
- **Interactive Checklist:** Send 2 or more lines starting with `- `, `* `, `• `, or `[ ] `:
  ```text
  - Milk
  - Eggs
  - Coffee beans
  ```
  ThoughtBox converts it into a checkable list automatically.
- **Hashtags:** Include `#tags` anywhere in your text (e.g. `#todo #homelab`) to auto-tag the card.

---

## Bonus: Zero-OAuth Google Calendar Reminders (`📅 Remind`)

Once your Gmail address and App Password are saved, you can click **📅 Remind** on any ThoughtBox card, pick a **Date** (and optional **Time**), and click **Send Calendar Reminder**.

ThoughtBox emails a standard `.ics` calendar invite to your own Gmail address over SMTP (`smtp.gmail.com:465`), which drops straight onto **Google Calendar** with a phone notification — no Google Cloud Console or OAuth setup required.

---

## Privacy & Troubleshooting

- **Only Google Voice emails are inspected:** ThoughtBox searches strictly for `(UNSEEN FROM "txt.voice.google.com")` and fetches via `BODY.PEEK[]`, so texts from non-whitelisted numbers stay **Unread** and untouched in Gmail.
- **No duplicates:** Each email's `Message-ID` is tracked in SQLite, and ingested messages are marked as Read in Gmail.
- **Keep your whitelist filled in:** Always set at least one whitelisted cell number so spam/2FA texts sent to your Google Voice number are ignored.
- **Authentication error?** Double-check that you used a **16-character App Password** (not your normal Google password) and that **2-Step Verification** is enabled.
- **Texts aren't showing up?**
  - Verify the forwarded email arrived in your Gmail **Inbox** and is still **Unread** (not auto-archived or read on another device before the poll interval).
  - Verify your sending phone number matches the **Whitelisted cell number(s)** field.
  - Check the status message next to **↻ Poll SMS Now** in **⚙ Settings** for any error details.
