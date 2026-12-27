# Google Calendar Reminders Setup (`📅 Remind`)

Every ThoughtBox card has a **📅 Remind** button that works in two ways:

1. **Out of the box (zero setup):** Clicking **📅 Remind** opens Google Calendar pre-filled with the note's title, date, time, and text — just tap **Save** (works on desktop browsers and opens the Google Calendar app on Android/iOS).
2. **100% Automatic Background Add (optional, 60-second setup):** Add a tiny free **Google Apps Script** Web App URL in ThoughtBox **⚙ Settings**. ThoughtBox POSTs straight to it and Google adds the event + popup notification directly to your primary Google Calendar within 1 second — no Google Cloud Console or OAuth required.

---

## Set Up Automatic Google Calendar Add (Google Apps Script)

1. Open **[script.google.com](https://script.google.com)** (signed into the Google account whose Calendar you want to use) and click **New project**.
2. Delete the placeholder code in `Code.gs` and paste this script:

```javascript
function doPost(e) {
  try {
    var data = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    var title = (data.title || "ThoughtBox Reminder").toString();
    var description = (data.description || "").toString();
    var cal = CalendarApp.getDefaultCalendar();
    var event;

    if (data.all_day || !data.start_iso) {
      var parts = (data.due_date || "").split("-");
      var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
      event = cal.createAllDayEvent(title, d, { description: description });
      event.addPopupReminder(15);
    } else {
      var start = new Date(data.start_iso);
      var end = data.end_iso ? new Date(data.end_iso) : new Date(start.getTime() + 30 * 60000);
      event = cal.createEvent(title, start, end, { description: description });
      event.addPopupReminder(0);
    }

    return ContentService
      .createTextOutput(JSON.stringify({ ok: true, event_id: event.getId() }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
```

3. Click **Deploy → New deployment**:
   - Click the gear icon next to *Select type* → choose **Web app**.
   - **Execute as:** `Me`
   - **Who has access:** `Anyone` *(required so ThoughtBox's server can POST to it)*
   - Click **Deploy**, then click **Authorize access** (Google may show "Google hasn't verified this app" — click **Advanced → Go to Untitled project (unsafe) → Allow**; this is your own private script running in your own account).
4. Copy the **Web app URL** (looks like `https://script.google.com/macros/s/AKfycb.../exec`).
5. Paste it into ThoughtBox **⚙ Settings → 📅 Google Calendar Reminders (Auto-Add Webhook)** and click **Save Settings**.

---

## Testing It

Click **📅 Remind** on any note, pick a date & time, and click **Add to Google Calendar**. The event should appear on your Google Calendar immediately with a popup notification!
