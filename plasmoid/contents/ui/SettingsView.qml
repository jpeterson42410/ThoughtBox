import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls

Controls.ScrollView {
    id: view
    contentWidth: availableWidth
    clip: true

    property string serverUrl: "http://localhost:8090"
    property var settingsData: ({})
    property string statusMsg: ""
    property string pollMsg: ""

    signal backRequested()
    signal saveServerUrl(string newUrl)
    signal saveBackendSettings(var payload)
    signal pollSmsNow()
    signal openWebRequested()

    ColumnLayout {
        width: view.availableWidth - 8
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            Controls.Label {
                text: "⚙ ThoughtBox Settings"
                font.pixelSize: 14
                font.weight: Font.Bold
                color: "#00d4ff"
            }
            Item { Layout.fillWidth: true }
            Controls.Button {
                text: "← Back"
                font.pixelSize: 11
                onClicked: view.backRequested()
            }
        }

        // Server URL
        Rectangle {
            Layout.fillWidth: true
            color: "#171d2e"
            border.color: "#2a3552"
            radius: 10
            implicitHeight: srvCol.implicitHeight + 20

            ColumnLayout {
                id: srvCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                Controls.Label {
                    text: "Server Address"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                    color: "#e6ecf8"
                }
                RowLayout {
                    Layout.fillWidth: true
                    Controls.TextField {
                        id: srvField
                        Layout.fillWidth: true
                        text: view.serverUrl
                        placeholderText: "http://localhost:8090"
                    }
                    Controls.Button {
                        text: "Apply"
                        onClicked: view.saveServerUrl(srvField.text.trim())
                    }
                }
            }
        }

        // Gemini AI
        Rectangle {
            Layout.fillWidth: true
            color: "#171d2e"
            border.color: "#2a3552"
            radius: 10
            implicitHeight: gemCol.implicitHeight + 20

            ColumnLayout {
                id: gemCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                Controls.Label {
                    text: "✦ Gemini AI Auto-Tagging"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                    color: "#00d4ff"
                }
                Controls.CheckBox {
                    id: gemEnabled
                    text: "Enable auto-tags & link summaries"
                    checked: Boolean(view.settingsData.gemini_enabled)
                }
                Controls.TextField {
                    id: gemKey
                    Layout.fillWidth: true
                    echoMode: TextInput.Password
                    placeholderText: view.settingsData.gemini_configured
                        ? "API key saved (paste new key to replace)"
                        : "Paste Gemini API key"
                }
                Controls.ComboBox {
                    id: gemModel
                    Layout.fillWidth: true
                    model: ["gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"]
                    currentIndex: {
                        var idx = model.indexOf(view.settingsData.gemini_model || "gemini-2.5-flash-lite")
                        return idx >= 0 ? idx : 0
                    }
                }
            }
        }

        // Google Voice SMS
        Rectangle {
            Layout.fillWidth: true
            color: "#171d2e"
            border.color: "#2a3552"
            radius: 10
            implicitHeight: gvCol.implicitHeight + 20

            ColumnLayout {
                id: gvCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                Controls.Label {
                    text: "📱 Google Voice SMS-to-Note"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                    color: "#00f5a0"
                }
                Controls.CheckBox {
                    id: gvEnabled
                    text: "Poll Gmail for Google Voice texts"
                    checked: Boolean(view.settingsData.gv_enabled)
                }
                Controls.TextField {
                    id: gvEmail
                    Layout.fillWidth: true
                    text: view.settingsData.gv_gmail_address || ""
                    placeholderText: "Gmail address (e.g. you@gmail.com)"
                }
                Controls.TextField {
                    id: gvPass
                    Layout.fillWidth: true
                    echoMode: TextInput.Password
                    placeholderText: view.settingsData.gv_app_password_configured
                        ? "App Password saved (paste new to replace)"
                        : "16-char Gmail App Password"
                }
                Controls.TextField {
                    id: gvSenders
                    Layout.fillWidth: true
                    text: view.settingsData.gv_allowed_senders || ""
                    placeholderText: "Whitelisted cell number(s), e.g. 9195551234"
                }
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Button {
                        text: "↻ Poll SMS Now"
                        font.pixelSize: 11
                        onClicked: view.pollSmsNow()
                    }
                    Controls.Label {
                        Layout.fillWidth: true
                        text: view.pollMsg || (view.settingsData.gv_last_error ? ("Err: " + view.settingsData.gv_last_error) : ("Imported: " + (view.settingsData.gv_ingested_count || 0)))
                        font.pixelSize: 11
                        color: view.settingsData.gv_last_error ? "#ff6b81" : "#8b98b8"
                        wrapMode: Text.Wrap
                    }
                }
            }
        }

        // Google Calendar Auto-Add Webhook
        Rectangle {
            Layout.fillWidth: true
            color: "#171d2e"
            border.color: "#2a3552"
            radius: 10
            implicitHeight: gcalCol.implicitHeight + 20

            ColumnLayout {
                id: gcalCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                Controls.Label {
                    text: "📅 Google Calendar Auto-Add"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                    color: "#38bdf8"
                }
                Controls.Label {
                    Layout.fillWidth: true
                    text: "Optional: paste a Google Apps Script Web App URL for instant auto-add (otherwise 📅 Remind opens Google Calendar pre-filled)."
                    font.pixelSize: 11
                    color: "#9aa8c7"
                    wrapMode: Text.Wrap
                }
                Controls.TextField {
                    id: gcalWebhook
                    Layout.fillWidth: true
                    text: view.settingsData.gcal_webhook_url || ""
                    placeholderText: "https://script.google.com/macros/s/.../exec"
                }
            }
        }

        // Google Keep Import shortcut
        Rectangle {
            Layout.fillWidth: true
            color: "#171d2e"
            border.color: "#2a3552"
            radius: 10
            implicitHeight: impCol.implicitHeight + 20

            ColumnLayout {
                id: impCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                Controls.Label {
                    text: "📥 Import from Google Keep"
                    font.pixelSize: 12
                    font.weight: Font.Bold
                    color: "#fbbf24"
                }
                Controls.Label {
                    Layout.fillWidth: true
                    text: "Upload your Google Takeout .zip in the ThoughtBox web app (Settings → Import Google Keep)."
                    font.pixelSize: 11
                    color: "#9aa8c7"
                    wrapMode: Text.Wrap
                }
                Controls.Button {
                    text: "↗ Open ThoughtBox Web UI"
                    font.pixelSize: 11
                    onClicked: view.openWebRequested()
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Controls.Label {
                Layout.fillWidth: true
                text: view.statusMsg
                font.pixelSize: 12
                color: "#00f5a0"
                wrapMode: Text.Wrap
            }
            Controls.Button {
                text: "Save Settings"
                highlighted: true
                onClicked: {
                    var body = {
                        gemini_enabled: gemEnabled.checked,
                        gemini_model: gemModel.currentText,
                        gv_enabled: gvEnabled.checked,
                        gv_gmail_address: gvEmail.text.trim(),
                        gv_allowed_senders: gvSenders.text.trim(),
                        gcal_webhook_url: gcalWebhook.text.trim()
                    }
                    if (gemKey.text.trim().length > 0) body.gemini_api_key = gemKey.text.trim()
                    if (gvPass.text.trim().length > 0) body.gv_app_password = gvPass.text.trim()
                    gemKey.text = ""
                    gvPass.text = ""
                    view.saveBackendSettings(body)
                }
            }
        }
    }
}
