import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    property var notesList: []
    property var tagsList: []
    property var settingsData: ({})
    property int unreadCount: 0
    property bool backendOffline: false
    property bool pinnedOpen: false
    property bool showSettings: false
    property bool showArchived: false
    property string activeFilter: "all"
    property string activeTag: ""
    property bool showTags: false
    property string searchQuery: ""
    property string composerColor: "default"
    property var editingNote: null
    property var taskTargetNote: null
    property string taskStatusMsg: ""
    property string editColor: "default"
    property string toastText: ""

    // Keep popup open when pinned so copying from other windows never closes ThoughtBox!
    hideOnWindowDeactivate: !root.pinnedOpen

    Api {
        id: api
        baseUrl: plasmoid.configuration.serverUrl || "http://localhost:8090"
    }

    // Hidden native TextEdit for rock-solid Wayland/KDE clipboard writes
    TextEdit {
        id: clipHelper
        visible: false
    }

    function copyToClipboard(txt) {
        clipHelper.text = txt || ""
        clipHelper.selectAll()
        clipHelper.copy()
        showToast("Copied to clipboard")
    }

    function showToast(msg) {
        root.toastText = msg
        toastTimer.restart()
    }

    Timer {
        id: toastTimer
        interval: 2000
        onTriggered: root.toastText = ""
    }

    function loadNotes() {
        var qs = []
        if (root.searchQuery.trim().length > 0) qs.push("q=" + encodeURIComponent(root.searchQuery.trim()))
        if (root.activeTag.length > 0) qs.push("tag=" + encodeURIComponent(root.activeTag))
        if (root.showArchived) qs.push("archived=1")
        if (root.activeFilter === "pinned") qs.push("pinned_only=1")
        if (root.activeFilter === "link" || root.activeFilter === "checklist") qs.push("kind=" + root.activeFilter)
        var path = "/api/notes" + (qs.length > 0 ? ("?" + qs.join("&")) : "")

        api.getJson(path, function(data) {
            root.backendOffline = false
            root.notesList = data.notes || []
            root.tagsList = data.tags || []
            root.recomputeUnread()
        }, function() {
            root.backendOffline = true
        })
    }

    function recomputeUnread() {
        var lastSeen = plasmoid.configuration.lastSeenAt || ""
        if (!lastSeen) {
            // First run: baseline to now so existing notes don't show as unread
            plasmoid.configuration.lastSeenAt = new Date().toISOString()
            root.unreadCount = 0
            return
        }
        if (root.expanded) {
            plasmoid.configuration.lastSeenAt = new Date().toISOString()
            root.unreadCount = 0
            return
        }
        var cnt = 0
        for (var i = 0; i < root.notesList.length; i++) {
            var n = root.notesList[i]
            if (n.created_at && n.created_at > lastSeen) {
                cnt++
            }
        }
        root.unreadCount = cnt
    }

    function loadSettings() {
        api.getJson("/api/settings", function(data) {
            root.backendOffline = false
            root.settingsData = data
        }, function() {
            root.backendOffline = true
        })
    }

    function todayDateStr() {
        var d = new Date()
        var m = String(d.getMonth() + 1)
        var day = String(d.getDate())
        if (m.length < 2) m = "0" + m
        if (day.length < 2) day = "0" + day
        return d.getFullYear() + "-" + m + "-" + day
    }

    function openTaskDialog(nObj) {
        root.showSettings = false
        root.editingNote = null
        root.taskStatusMsg = ""
        root.taskTargetNote = nObj
        var fallback = nObj.title || nObj.link_title || ((nObj.body || "").split("\n")[0].slice(0, 80))
        taskTitleField.text = fallback
        taskDateField.text = root.todayDateStr()
        taskTimeField.text = ""
    }

    function saveQuickNote(titleTxt, bodyTxt) {
        var t = (titleTxt || "").trim()
        var b = (bodyTxt || "").trim()
        if (!t && !b) return
        api.postJson("/api/notes", {
            title: t,
            body: b,
            color: root.composerColor,
            source: "widget"
        }, function() {
            root.showToast("Saved!")
            root.loadNotes()
            delayedReload.restart()
        }, function(err) {
            root.showToast("Error: " + err)
        })
    }

    Timer {
        id: delayedReload
        interval: 2600
        onTriggered: root.loadNotes()
    }

    Timer {
        id: pollTimer
        interval: 30000
        running: true
        repeat: true
        onTriggered: root.loadNotes()
    }

    Component.onCompleted: {
        loadNotes()
        loadSettings()
    }

    onExpandedChanged: {
        if (root.expanded) {
            plasmoid.configuration.lastSeenAt = new Date().toISOString()
            root.unreadCount = 0
            loadNotes()
            loadSettings()
        }
    }

    // Panel compact representation: custom ThoughtBox icon + unread badge only
    compactRepresentation: Item {
        Layout.minimumWidth: compactRow.implicitWidth + 10
        Layout.preferredWidth: compactRow.implicitWidth + 10
        Layout.fillHeight: true

        RowLayout {
            id: compactRow
            anchors.centerIn: parent
            spacing: 4

            Image {
                source: Qt.resolvedUrl("../images/thoughtbox.svg")
                sourceSize.width: 22
                sourceSize.height: 22
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                fillMode: Image.PreserveAspectFit
                opacity: root.backendOffline ? 0.45 : 1.0
            }

            Rectangle {
                visible: root.unreadCount > 0
                implicitWidth: Math.max(18, unreadLbl.implicitWidth + 8)
                implicitHeight: 18
                radius: 9
                color: "#00f5a0"

                Controls.Label {
                    id: unreadLbl
                    anchors.centerIn: parent
                    text: root.unreadCount > 99 ? "99+" : String(root.unreadCount)
                    font.pixelSize: 10
                    font.weight: Font.Bold
                    color: "#09101b"
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.expanded = !root.expanded
        }
    }

    // Full native popup
    fullRepresentation: Rectangle {
        id: fullRep
        Layout.preferredWidth: 540
        Layout.preferredHeight: 680
        Layout.minimumWidth: 380
        Layout.minimumHeight: 420
        color: "#111420"
        radius: 14
        clip: true

        readonly property var paletteColors: [
            { name: "default", hex: "#25304d" },
            { name: "amber", hex: "#b45309" },
            { name: "teal", hex: "#0f766e" },
            { name: "violet", hex: "#6d28d9" },
            { name: "rose", hex: "#be123c" },
            { name: "emerald", hex: "#047857" },
            { name: "sky", hex: "#0369a1" }
        ]

        onVisibleChanged: {
            if (visible && !root.showSettings && !root.editingNote) {
                quickBody.forceActiveFocus()
            }
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 9

            // Top header bar
            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Controls.Label {
                    text: "✦ ThoughtBox"
                    font.pixelSize: 15
                    font.weight: Font.Bold
                    color: "#00d4ff"
                }

                Rectangle {
                    implicitWidth: stLbl.implicitWidth + 12
                    implicitHeight: 20
                    radius: 10
                    color: root.backendOffline ? "#3a1b24" : "#133029"
                    Controls.Label {
                        id: stLbl
                        anchors.centerIn: parent
                        text: root.backendOffline ? "Offline" : (root.settingsData.gv_enabled ? "● Sync + SMS" : "● Synced")
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        color: root.backendOffline ? "#ff6b81" : "#00f5a0"
                    }
                }

                Item { Layout.fillWidth: true }

                Controls.ToolButton {
                    text: root.pinnedOpen ? "📌 Pinned" : "📍 Pin"
                    font.pixelSize: 11
                    checked: root.pinnedOpen
                    onClicked: root.pinnedOpen = !root.pinnedOpen
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: "Keep ThoughtBox open while switching windows to copy/paste"
                }

                Controls.ToolButton {
                    text: "↗"
                    font.pixelSize: 12
                    onClicked: Qt.openUrlExternally(api.baseUrl)
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: "Open Web UI (for Google Keep Import)"
                }

                Controls.ToolButton {
                    text: "⚙"
                    font.pixelSize: 12
                    onClicked: {
                        root.editingNote = null
                        root.taskTargetNote = null
                        root.showSettings = !root.showSettings
                        if (root.showSettings) root.loadSettings()
                    }
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: "Settings"
                }

                Controls.ToolButton {
                    text: "↻"
                    font.pixelSize: 13
                    onClicked: root.loadNotes()
                    Controls.ToolTip.visible: hovered
                    Controls.ToolTip.text: "Refresh"
                }
            }

            // SETTINGS VIEW
            SettingsView {
                id: settingsView
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: root.showSettings
                serverUrl: api.baseUrl
                settingsData: root.settingsData
                onBackRequested: root.showSettings = false
                onSaveServerUrl: (newUrl) => {
                    plasmoid.configuration.serverUrl = newUrl
                    settingsView.statusMsg = "✓ Server URL updated"
                    root.loadNotes()
                    root.loadSettings()
                }
                onSaveBackendSettings: (payload) => {
                    api.postJson("/api/settings", payload, function(resp) {
                        root.settingsData = resp.settings || root.settingsData
                        settingsView.statusMsg = "✓ Saved!"
                    }, function(err) {
                        settingsView.statusMsg = "Error: " + err
                    })
                }
                onPollSmsNow: {
                    settingsView.pollMsg = "Checking Gmail..."
                    api.postJson("/api/gv/poll", {}, function(resp) {
                        settingsView.pollMsg = resp.ok
                            ? ("✓ Imported " + resp.ingested + " text(s)")
                            : ("Err: " + resp.error)
                        if (resp.ingested > 0) root.loadNotes()
                        root.loadSettings()
                    }, function(err) {
                        settingsView.pollMsg = "Err: " + err
                    })
                }
                onOpenWebRequested: Qt.openUrlExternally(api.baseUrl)
            }

            // SEND GOOGLE CALENDAR REMINDER VIEW (Zero-setup via Gmail App Password)
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !root.showSettings && root.taskTargetNote !== null
                color: "#171d2e"
                border.color: "#2a3552"
                radius: 12
                clip: true

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        Controls.Label {
                            text: "📅 Send Calendar Reminder"
                            font.pixelSize: 13
                            font.weight: Font.Bold
                            color: "#00d4ff"
                        }
                        Item { Layout.fillWidth: true }
                        Controls.Button {
                            text: "✕ Cancel"
                            font.pixelSize: 11
                            implicitHeight: 26
                            onClicked: root.taskTargetNote = null
                        }
                    }

                    Controls.Label {
                        text: "Reminder Title"
                        font.pixelSize: 11
                        color: "#8b98b8"
                    }
                    Controls.TextField {
                        id: taskTitleField
                        Layout.fillWidth: true
                        placeholderText: "Reminder title"
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Controls.Label {
                                text: "Date (YYYY-MM-DD)"
                                font.pixelSize: 11
                                color: "#8b98b8"
                            }
                            Controls.TextField {
                                id: taskDateField
                                Layout.fillWidth: true
                                placeholderText: "2026-12-27"
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Controls.Label {
                                text: "Time (e.g. 14:30 or 2:30pm)"
                                font.pixelSize: 11
                                color: "#8b98b8"
                            }
                            Controls.TextField {
                                id: taskTimeField
                                Layout.fillWidth: true
                                placeholderText: "Optional (blank = all day)"
                            }
                        }
                    }

                    // Quick date & time presets
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Controls.Button {
                            text: "Today"
                            font.pixelSize: 11
                            implicitHeight: 24
                            onClicked: taskDateField.text = root.todayDateStr()
                        }
                        Controls.Button {
                            text: "Tomorrow"
                            font.pixelSize: 11
                            implicitHeight: 24
                            onClicked: {
                                var d = new Date()
                                d.setDate(d.getDate() + 1)
                                var m = String(d.getMonth() + 1)
                                var day = String(d.getDate())
                                if (m.length < 2) m = "0" + m
                                if (day.length < 2) day = "0" + day
                                taskDateField.text = d.getFullYear() + "-" + m + "-" + day
                            }
                        }
                        Controls.Button {
                            text: "9:00 AM"
                            font.pixelSize: 11
                            implicitHeight: 24
                            onClicked: taskTimeField.text = "09:00"
                        }
                        Controls.Button {
                            text: "2:00 PM"
                            font.pixelSize: 11
                            implicitHeight: 24
                            onClicked: taskTimeField.text = "14:00"
                        }
                    }

                    Controls.Label {
                        Layout.fillWidth: true
                        text: root.settingsData.gcal_webhook_configured
                            ? "Automatically adds this reminder directly to your Google Calendar."
                            : "Opens Google Calendar pre-filled (1 click Save). Add an Apps Script URL in ⚙ Settings for instant background add."
                        font.pixelSize: 11
                        color: "#8b98b8"
                        wrapMode: Text.Wrap
                    }

                    Controls.Label {
                        Layout.fillWidth: true
                        visible: root.taskStatusMsg.length > 0
                        text: root.taskStatusMsg
                        font.pixelSize: 11
                        color: "#ff6b81"
                        wrapMode: Text.Wrap
                    }

                    Item { Layout.fillHeight: true }

                    RowLayout {
                        Layout.fillWidth: true
                        Item { Layout.fillWidth: true }
                        Controls.Button {
                            text: root.settingsData.gcal_webhook_configured ? "Add to Google Calendar" : "Open in Google Calendar"
                            highlighted: true
                            font.pixelSize: 12
                            implicitHeight: 30
                            onClicked: {
                                if (!root.taskTargetNote) return
                                root.taskStatusMsg = ""
                                api.postJson("/api/notes/" + root.taskTargetNote.id + "/remind", {
                                    title: taskTitleField.text.trim(),
                                    due_date: taskDateField.text.trim(),
                                    due_time: taskTimeField.text.trim()
                                }, function(resp) {
                                    root.taskTargetNote = null
                                    if (resp.mode === "webhook") {
                                        root.showToast("✓ Added to Google Calendar!")
                                    } else if (resp.calendar_url) {
                                        Qt.openUrlExternally(resp.calendar_url)
                                        root.showToast("Opened in Google Calendar!")
                                    }
                                    root.loadNotes()
                                }, function(err) {
                                    root.taskStatusMsg = err
                                })
                            }
                        }
                    }
                }
            }

            // INLINE NOTE EDITOR VIEW
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 200
                visible: !root.showSettings && root.editingNote !== null && root.taskTargetNote === null
                color: "#171d2e"
                border.color: "#2a3552"
                radius: 12
                clip: true

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Controls.Label {
                            text: "Edit Note"
                            font.pixelSize: 13
                            font.weight: Font.Bold
                            color: "#00d4ff"
                        }
                        Item { Layout.fillWidth: true }
                        Controls.Button {
                            text: "📋 Copy"
                            font.pixelSize: 11
                            implicitHeight: 26
                            onClicked: {
                                var parts = []
                                if (editTitleField.text.trim()) parts.push(editTitleField.text.trim())
                                if (editBodyArea.text.trim()) parts.push(editBodyArea.text.trim())
                                root.copyToClipboard(parts.join("\n"))
                            }
                        }
                        Controls.Button {
                            text: "✕ Cancel"
                            font.pixelSize: 11
                            implicitHeight: 26
                            onClicked: root.editingNote = null
                        }
                    }

                    Controls.TextField {
                        id: editTitleField
                        Layout.fillWidth: true
                        placeholderText: "Title (optional)"
                        text: root.editingNote ? (root.editingNote.title || "") : ""
                    }

                    Controls.ScrollView {
                        id: editScroll
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 80
                        clip: true
                        Controls.ScrollBar.horizontal.policy: Controls.ScrollBar.AlwaysOff

                        Controls.TextArea {
                            id: editBodyArea
                            width: editScroll.availableWidth
                            wrapMode: TextArea.Wrap
                            placeholderText: "Note text (Ctrl+C / Ctrl+V works natively)"
                            text: root.editingNote ? (root.editingNote.body || "") : ""
                            selectByMouse: true
                        }
                    }

                    Controls.TextField {
                        id: editTagsField
                        Layout.fillWidth: true
                        placeholderText: "Tags (comma-separated)"
                        text: root.editingNote && root.editingNote.tags ? root.editingNote.tags.join(", ") : ""
                    }

                    // Color picker row
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Controls.Label {
                            text: "Color:"
                            font.pixelSize: 11
                            color: "#8b98b8"
                        }
                        Repeater {
                            model: fullRep.paletteColors
                            delegate: Rectangle {
                                width: 18; height: 18; radius: 9
                                color: modelData.hex
                                border.color: root.editColor === modelData.name ? "#ffffff" : "transparent"
                                border.width: 2
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.editColor = modelData.name
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                    }

                    // Action buttons row
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Controls.Button {
                            text: root.editingNote && root.editingNote.archived ? "Restore" : "Archive"
                            font.pixelSize: 11
                            implicitHeight: 28
                            onClicked: {
                                if (!root.editingNote) return
                                api.patchJson("/api/notes/" + root.editingNote.id, {
                                    archived: !root.editingNote.archived
                                }, function() {
                                    root.editingNote = null
                                    root.showToast("Updated")
                                    root.loadNotes()
                                })
                            }
                        }
                        Controls.Button {
                            text: "Delete"
                            font.pixelSize: 11
                            implicitHeight: 28
                            onClicked: {
                                if (!root.editingNote) return
                                api.delJson("/api/notes/" + root.editingNote.id, function() {
                                    root.editingNote = null
                                    root.showToast("Deleted")
                                    root.loadNotes()
                                })
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Controls.Button {
                            text: "Save"
                            highlighted: true
                            font.pixelSize: 11
                            implicitHeight: 28
                            onClicked: {
                                if (!root.editingNote) return
                                var rawTags = editTagsField.text.split(",")
                                var cleanTags = []
                                for (var i = 0; i < rawTags.length; i++) {
                                    var t = rawTags[i].trim()
                                    if (t) cleanTags.push(t)
                                }
                                api.patchJson("/api/notes/" + root.editingNote.id, {
                                    title: editTitleField.text.trim(),
                                    body: editBodyArea.text,
                                    tags: cleanTags,
                                    color: root.editColor
                                }, function() {
                                    root.editingNote = null
                                    root.showToast("Saved")
                                    root.loadNotes()
                                })
                            }
                        }
                    }
                }
            }

            // MAIN NOTES VIEW
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !root.showSettings && root.editingNote === null && root.taskTargetNote === null
                spacing: 8

                // Quick Capture Card
                Rectangle {
                    Layout.fillWidth: true
                    color: "#171d2e"
                    border.color: quickBody.activeFocus ? "#00d4ff" : "#2a3552"
                    border.width: 1
                    radius: 12
                    implicitHeight: compCol.implicitHeight + 16

                    ColumnLayout {
                        id: compCol
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 5

                        Controls.TextField {
                            id: quickTitle
                            Layout.fillWidth: true
                            placeholderText: "Title (optional)"
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            background: Item {}
                        }

                        Controls.TextArea {
                            id: quickBody
                            Layout.fillWidth: true
                            Layout.maximumHeight: 110
                            placeholderText: "Capture a thought, paste a URL, or start lines with - for a checklist... (Ctrl+Enter)"
                            wrapMode: TextArea.Wrap
                            selectByMouse: true
                            font.pixelSize: 13
                            background: Item {}
                            Keys.onPressed: (event) => {
                                if ((event.modifiers & Qt.ControlModifier) && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter)) {
                                    event.accepted = true
                                    root.saveQuickNote(quickTitle.text, quickBody.text)
                                    quickTitle.text = ""
                                    quickBody.text = ""
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 5

                            Repeater {
                                model: fullRep.paletteColors
                                delegate: Rectangle {
                                    width: 15; height: 15; radius: 8
                                    color: modelData.hex
                                    border.color: root.composerColor === modelData.name ? "#ffffff" : "transparent"
                                    border.width: 2
                                    MouseArea {
                                        anchors.fill: parent
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.composerColor = modelData.name
                                    }
                                }
                            }

                            Item { Layout.fillWidth: true }

                            Controls.Button {
                                text: "📋 Paste"
                                flat: true
                                font.pixelSize: 11
                                implicitHeight: 26
                                onClicked: {
                                    quickBody.forceActiveFocus()
                                    quickBody.paste()
                                }
                                Controls.ToolTip.visible: hovered
                                Controls.ToolTip.text: "Paste clipboard into note"
                            }

                            Controls.Button {
                                text: "Save"
                                highlighted: true
                                font.pixelSize: 12
                                implicitHeight: 26
                                onClicked: {
                                    root.saveQuickNote(quickTitle.text, quickBody.text)
                                    quickTitle.text = ""
                                    quickBody.text = ""
                                }
                            }
                        }
                    }
                }

                // Search + Archive toggle
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    Controls.TextField {
                        id: searchBox
                        Layout.fillWidth: true
                        placeholderText: "Search notes, links, #tags..."
                        font.pixelSize: 12
                        onTextChanged: {
                            root.searchQuery = text
                            searchDebounce.restart()
                        }
                    }

                    Controls.Button {
                        text: root.showArchived ? "Active" : "Archive"
                        font.pixelSize: 11
                        checked: root.showArchived
                        onClicked: {
                            root.showArchived = !root.showArchived
                            root.loadNotes()
                        }
                    }
                }

                Timer {
                    id: searchDebounce
                    interval: 180
                    onTriggered: root.loadNotes()
                }

                // Filter pills + top tags
                Flickable {
                    Layout.fillWidth: true
                    implicitHeight: 28
                    contentWidth: pillsRow.implicitWidth
                    clip: true

                    RowLayout {
                        id: pillsRow
                        spacing: 5

                        Repeater {
                            model: [
                                { id: "all", label: "All" },
                                { id: "pinned", label: "📌 Pinned" },
                                { id: "link", label: "🔗 Links" },
                                { id: "checklist", label: "☑ Lists" }
                            ]
                            delegate: Rectangle {
                                implicitWidth: pLbl.implicitWidth + 16
                                implicitHeight: 24
                                radius: 12
                                color: (root.activeFilter === modelData.id && root.activeTag === "") ? "#2600d4ff" : "#182033"
                                border.color: (root.activeFilter === modelData.id && root.activeTag === "") ? "#00d4ff" : "#2a3552"
                                Controls.Label {
                                    id: pLbl
                                    anchors.centerIn: parent
                                    text: modelData.label
                                    font.pixelSize: 11
                                    color: (root.activeFilter === modelData.id && root.activeTag === "") ? "#00d4ff" : "#b4c1de"
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.activeFilter = modelData.id
                                        root.activeTag = ""
                                        root.loadNotes()
                                    }
                                }
                            }
                        }

                        // Tags button: opens the full tag list below
                        Rectangle {
                            implicitWidth: tagsLbl.implicitWidth + 16
                            implicitHeight: 24
                            radius: 12
                            color: root.activeTag !== "" ? "#2600f5a0" : "#182033"
                            border.color: root.activeTag !== "" ? "#00f5a0" : "#2a3552"
                            Controls.Label {
                                id: tagsLbl
                                anchors.centerIn: parent
                                text: "🏷 " + (root.activeTag !== "" ? "#" + root.activeTag : "Tags") + (root.showTags ? " ▴" : " ▾")
                                font.pixelSize: 11
                                color: root.activeTag !== "" ? "#00f5a0" : "#b4c1de"
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.showTags = !root.showTags
                            }
                        }
                    }
                }

                // Full tag list (scrolls when long)
                Flickable {
                    Layout.fillWidth: true
                    visible: root.showTags
                    implicitHeight: Math.min(tagFlow.implicitHeight, 140)
                    contentHeight: tagFlow.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    Controls.ScrollBar.vertical: Controls.ScrollBar {}

                    Flow {
                        id: tagFlow
                        width: parent.width
                        spacing: 5

                        Repeater {
                            model: root.tagsList
                            delegate: Rectangle {
                                implicitWidth: tLbl.implicitWidth + 14
                                implicitHeight: 24
                                radius: 12
                                color: root.activeTag === modelData.tag ? "#2600f5a0" : "#182033"
                                border.color: root.activeTag === modelData.tag ? "#00f5a0" : "#2a3552"
                                Controls.Label {
                                    id: tLbl
                                    anchors.centerIn: parent
                                    text: "#" + modelData.tag + " (" + modelData.count + ")"
                                    font.pixelSize: 11
                                    color: root.activeTag === modelData.tag ? "#00f5a0" : "#9aa8c7"
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.activeTag = (root.activeTag === modelData.tag) ? "" : modelData.tag
                                        root.activeFilter = "all"
                                        root.showTags = false
                                        root.loadNotes()
                                    }
                                }
                            }
                        }
                    }
                }

                // Notes List
                Controls.ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: availableWidth
                    clip: true

                    ColumnLayout {
                        width: parent.width - 8
                        spacing: 8

                        Controls.Label {
                            Layout.fillWidth: true
                            visible: root.notesList.length === 0
                            horizontalAlignment: Text.AlignHCenter
                            topPadding: 28
                            text: root.backendOffline
                                ? "Cannot reach ThoughtBox server (" + api.baseUrl + ")"
                                : "No notes in this view yet."
                            color: "#8b98b8"
                            font.pixelSize: 12
                        }

                        Repeater {
                            model: root.notesList
                            delegate: NoteCard {
                                Layout.fillWidth: true
                                note: modelData
                                baseUrl: api.baseUrl
                                onCopyRequested: (txt) => root.copyToClipboard(txt)
                                onPinToggled: (nid, p) => {
                                    api.patchJson("/api/notes/" + nid, { pinned: p }, function() { root.loadNotes() })
                                }
                                onChecklistToggled: (nid, items) => {
                                    api.patchJson("/api/notes/" + nid, { items: items }, function() { root.loadNotes() })
                                }
                                onEditRequested: (nObj) => {
                                    root.editColor = nObj.color || "default"
                                    root.editingNote = nObj
                                }
                                onTaskRequested: (nObj) => root.openTaskDialog(nObj)
                                onEnrichRequested: (nid) => {
                                    root.showToast("Running AI tag / URL unfurl...")
                                    api.postJson("/api/notes/" + nid + "/enrich", {}, function() {
                                        root.showToast("Enriched!")
                                        root.loadNotes()
                                    })
                                }
                                onTagClicked: (tg) => {
                                    root.activeTag = (root.activeTag === tg) ? "" : tg
                                    root.loadNotes()
                                }
                            }
                        }
                    }
                }
            }
        }

        // Floating Toast
        Rectangle {
            visible: root.toastText.length > 0
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 14
            implicitWidth: toastLbl.implicitWidth + 24
            implicitHeight: 28
            radius: 14
            color: "#133029"
            border.color: "#00f5a0"
            border.width: 1

            Controls.Label {
                id: toastLbl
                anchors.centerIn: parent
                text: root.toastText
                font.pixelSize: 12
                font.weight: Font.DemiBold
                color: "#00f5a0"
            }
        }
    }
}
