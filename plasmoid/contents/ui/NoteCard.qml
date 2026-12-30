import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls

Rectangle {
    id: card
    property var note: ({})
    property string baseUrl: "http://localhost:8090"
    property bool justCopied: false

    signal copyRequested(string text)
    signal pinToggled(int noteId, bool pinned)
    signal checklistToggled(int noteId, var items)
    signal editRequested(var noteObj)
    signal taskRequested(var noteObj)
    signal enrichRequested(int noteId)
    signal deleteRequested(int noteId)
    signal tagClicked(string tagName)

    function bgForColor(c) {
        switch (c) {
            case "amber": return "#271e12"
            case "teal": return "#102426"
            case "violet": return "#1f172e"
            case "rose": return "#29141d"
            case "emerald": return "#10241c"
            case "sky": return "#112030"
            default: return "#171d2e"
        }
    }

    function borderForColor(c) {
        switch (c) {
            case "amber": return "#664318"
            case "teal": return "#1d585e"
            case "violet": return "#4b3078"
            case "rose": return "#692540"
            case "emerald": return "#1f5c44"
            case "sky": return "#20517a"
            default: return "#2a3552"
        }
    }

    function buildCopyText() {
        var parts = []
        if (note.title) parts.push(note.title)
        if (note.body) parts.push(note.body)
        if (note.url && (!note.body || note.body.indexOf(note.url) === -1)) parts.push(note.url)
        if (note.items && note.items.length > 0) {
            var lines = []
            for (var i = 0; i < note.items.length; i++) {
                lines.push((note.items[i].done ? "[x] " : "[ ] ") + note.items[i].text)
            }
            parts.push(lines.join("\n"))
        }
        return parts.join("\n").trim()
    }

    color: bgForColor(note.color)
    border.color: borderForColor(note.color)
    border.width: 1
    radius: 12
    implicitHeight: col.implicitHeight + 22

    Timer {
        id: copiedReset
        interval: 1500
        onTriggered: card.justCopied = false
    }

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: 11
        spacing: 7

        // Header: Title + Pin
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: Boolean(note.title || note.link_title || note.pinned)

            Controls.Label {
                Layout.fillWidth: true
                text: note.title ? note.title : (note.link_title ? note.link_title : "")
                font.pixelSize: 13
                font.weight: Font.Bold
                color: "#f0f4ff"
                wrapMode: Text.Wrap
            }

            Controls.ToolButton {
                text: note.pinned ? "📌" : "📍"
                opacity: note.pinned ? 1.0 : 0.45
                font.pixelSize: 12
                implicitWidth: 26
                implicitHeight: 24
                onClicked: card.pinToggled(note.id, !note.pinned)
                Controls.ToolTip.visible: hovered
                Controls.ToolTip.text: note.pinned ? "Unpin" : "Pin to top"
            }
        }

        // Karakeep-style Link Card
        Rectangle {
            Layout.fillWidth: true
            visible: Boolean(note.url)
            color: "#1a000000"
            border.color: linkHover.containsMouse ? "#00d4ff" : "#26ffffff"
            border.width: 1
            radius: 8
            implicitHeight: linkCol.implicitHeight + 14

            ColumnLayout {
                id: linkCol
                anchors.fill: parent
                anchors.margins: 7
                spacing: 3

                Controls.Label {
                    Layout.fillWidth: true
                    text: "🔗 " + (note.link_domain ? note.link_domain : note.url)
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    color: "#00d4ff"
                    elide: Text.ElideRight
                }
                Controls.Label {
                    Layout.fillWidth: true
                    visible: Boolean(note.link_title && note.link_title !== note.title)
                    text: note.link_title || ""
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    color: "#e6ecf8"
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Controls.Label {
                    Layout.fillWidth: true
                    visible: Boolean(note.link_description)
                    text: note.link_description || ""
                    font.pixelSize: 11
                    color: "#9aa8c7"
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
            }

            MouseArea {
                id: linkHover
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: Qt.openUrlExternally(note.url)
            }
        }

        // AI Summary pill
        Rectangle {
            Layout.fillWidth: true
            visible: Boolean(note.ai_summary)
            color: "#1800d4ff"
            radius: 6
            implicitHeight: aiLbl.implicitHeight + 10

            Controls.Label {
                id: aiLbl
                anchors.fill: parent
                anchors.margins: 5
                text: "✦ " + (note.ai_summary || "")
                font.pixelSize: 11
                color: "#a5f3fc"
                wrapMode: Text.Wrap
            }
        }

        // Attachments (Images & Files)
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: Boolean(note.attachments && note.attachments.length > 0)

            Repeater {
                model: note.attachments || []
                delegate: Item {
                    Layout.fillWidth: true
                    implicitHeight: modelData.is_image ? 140 : 30

                    Rectangle {
                        anchors.fill: parent
                        visible: Boolean(modelData.is_image)
                        radius: 8
                        color: "#22000000"
                        border.color: imgHover.containsMouse ? "#00d4ff" : "#26ffffff"
                        border.width: 1
                        clip: true

                        Image {
                            anchors.fill: parent
                            anchors.margins: 1
                            source: card.baseUrl + (modelData.url || ("/api/uploads/" + modelData.stored_name))
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            cache: true
                        }

                        MouseArea {
                            id: imgHover
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: Qt.openUrlExternally(card.baseUrl + (modelData.url || ("/api/uploads/" + modelData.stored_name)))
                        }
                    }

                    Rectangle {
                        anchors.fill: parent
                        visible: !Boolean(modelData.is_image)
                        radius: 7
                        color: "#1a000000"
                        border.color: fileHover.containsMouse ? "#00d4ff" : "#26ffffff"
                        border.width: 1

                        Controls.Label {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            verticalAlignment: Text.AlignVCenter
                            text: "📄 " + (modelData.filename || "attachment")
                            font.pixelSize: 12
                            color: "#dce4f5"
                            elide: Text.ElideRight
                        }

                        MouseArea {
                            id: fileHover
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: Qt.openUrlExternally(card.baseUrl + (modelData.url || ("/api/uploads/" + modelData.stored_name)) + "?download=1")
                        }
                    }
                }
            }
        }

        // Selectable Note Body (native highlight + Ctrl+C!)
        TextEdit {
            Layout.fillWidth: true
            visible: Boolean(note.body)
            text: note.body || ""
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            color: "#d6dff2"
            selectionColor: "#00d4ff"
            selectedTextColor: "#0b1020"
            font.pixelSize: 13
        }

        // Interactive Checklist
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            visible: Boolean(note.items && note.items.length > 0)

            Repeater {
                model: note.items || []
                delegate: RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    Controls.CheckBox {
                        checked: Boolean(modelData.done)
                        padding: 0
                        onToggled: {
                            var copy = []
                            for (var i = 0; i < note.items.length; i++) {
                                copy.push({
                                    text: note.items[i].text,
                                    done: (i === index) ? checked : Boolean(note.items[i].done)
                                })
                            }
                            card.checklistToggled(note.id, copy)
                        }
                    }

                    Controls.Label {
                        Layout.fillWidth: true
                        text: modelData.text || ""
                        font.pixelSize: 13
                        font.strikeout: Boolean(modelData.done)
                        color: modelData.done ? "#7d8aa8" : "#dce4f5"
                        wrapMode: Text.Wrap
                    }
                }
            }
        }

        // Tags
        Flow {
            Layout.fillWidth: true
            spacing: 5
            visible: Boolean(note.tags && note.tags.length > 0)

            Repeater {
                model: note.tags || []
                delegate: Rectangle {
                    implicitWidth: tagLbl.implicitWidth + 12
                    implicitHeight: 20
                    radius: 10
                    color: modelData === "sms" ? "#2800d4ff" : "#18ffffff"

                    Controls.Label {
                        id: tagLbl
                        anchors.centerIn: parent
                        text: "#" + modelData
                        font.pixelSize: 11
                        color: modelData === "sms" ? "#00d4ff" : "#b8c6e6"
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: card.tagClicked(modelData)
                    }
                }
            }
        }

        // Footer actions
        RowLayout {
            Layout.fillWidth: true
            spacing: 4

            Controls.Label {
                text: (note.source === "sms" ? "📱 SMS" : (note.source === "email" ? "✉️ Email" : (note.source === "google-keep" ? "📥 Keep" : "")))
                font.pixelSize: 11
                color: "#8b98b8"
            }

            Item { Layout.fillWidth: true }

            Controls.Button {
                text: card.justCopied ? "✓ Copied" : "📋 Copy"
                font.pixelSize: 11
                flat: true
                implicitHeight: 24
                onClicked: {
                    card.copyRequested(card.buildCopyText())
                    card.justCopied = true
                    copiedReset.restart()
                }
            }

            Controls.Button {
                text: "📅 Remind"
                font.pixelSize: 11
                flat: true
                implicitHeight: 24
                onClicked: card.taskRequested(card.note)
                Controls.ToolTip.visible: hovered
                Controls.ToolTip.text: "Send Google Calendar reminder (Date + Time)"
            }

            Controls.Button {
                text: "Edit"
                font.pixelSize: 11
                flat: true
                implicitHeight: 24
                onClicked: card.editRequested(card.note)
            }

            Controls.Button {
                text: "✦"
                font.pixelSize: 11
                flat: true
                implicitHeight: 24
                implicitWidth: 26
                onClicked: card.enrichRequested(note.id)
                Controls.ToolTip.visible: hovered
                Controls.ToolTip.text: "Run AI Tag / URL Unfurl"
            }
        }
    }
}
