import QtQuick
import Whale.Overlays 1.0

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.03, 0.05, 0.08, 0.94)

    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)
    property alias text: kb.text
    property alias title: kb.title
    property alias controller: kb

    signal accepted(string value)
    signal cancelled()

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function open(initialText, titleText) {
        kb.open(initialText === undefined ? "" : initialText, titleText === undefined ? "" : titleText)
    }

    function moveFocus(dx, dy) {
        kb.moveFocus(dx, dy)
    }

    function activateFocused() {
        kb.activateFocused()
    }

    function goBack() {
        kb.cancel()
    }

    KeyboardController {
        id: kb
        objectName: "keyboardController"
        onAccepted: value => root.accepted(value)
        onCancelled: root.cancelled()
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Left) {
            kb.moveFocus(-1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Right) {
            kb.moveFocus(1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Up) {
            kb.moveFocus(0, -1)
            event.accepted = true
        } else if (event.key === Qt.Key_Down) {
            kb.moveFocus(0, 1)
            event.accepted = true
        } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            kb.activateFocused()
            event.accepted = true
        } else if (event.key === Qt.Key_Backspace) {
            kb.backspace()
            event.accepted = true
        } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
            kb.cancel()
            event.accepted = true
        }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - px(80), px(1240))
        height: contentCol.implicitHeight + px(48)
        radius: px(20)
        color: "#151c27"
        border.width: px(2)
        border.color: "#2b3648"

        Column {
            id: contentCol
            anchors.fill: parent
            anchors.margins: px(24)
            spacing: px(16)

            Text {
                width: parent.width
                visible: kb.title.length > 0
                text: kb.title
                color: "#f7f8fc"
                font.pixelSize: px(24)
                font.bold: true
            }

            Rectangle {
                width: parent.width
                height: px(60)
                radius: px(12)
                color: "#0c1118"
                border.width: px(2)
                border.color: "#334258"

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: px(16)
                    text: kb.text
                    color: "#ffffff"
                    elide: Text.ElideLeft
                    font.pixelSize: px(24)
                }
            }

            Item {
                id: keyGrid
                width: parent.width
                height: px(5 * 62 + 4 * 8)

                readonly property real gap: px(8)
                readonly property real unitW: (width - 24 * gap) / 25
                readonly property real unitH: px(62)

                Repeater {
                    model: kb.keys

                    Rectangle {
                        required property var modelData
                        readonly property bool focused: Boolean(modelData.focused)
                        readonly property bool primary: modelData.kind === "primary"
                        readonly property bool actionKey: modelData.kind === "action"

                        x: modelData.col * (keyGrid.unitW + keyGrid.gap)
                        y: modelData.row * (keyGrid.unitH + keyGrid.gap)
                        width: modelData.colSpan * keyGrid.unitW + (modelData.colSpan - 1) * keyGrid.gap
                        height: modelData.rowSpan * keyGrid.unitH + (modelData.rowSpan - 1) * keyGrid.gap
                        radius: px(10)
                        color: primary
                               ? (focused ? root.activeFillColor : "#28406b")
                               : (focused ? root.activeFillColor : (actionKey ? "#252e3c" : "#1e2736"))
                        border.width: focused ? px(3) : px(1)
                        border.color: focused ? root.accentColor : "#3a4659"

                        Text {
                            anchors.centerIn: parent
                            text: modelData.display
                            color: "#f4f6fb"
                            font.pixelSize: px(modelData.colSpan >= 3 ? 18 : 21)
                            font.bold: focused || primary
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: kb.pressKey(modelData.key)
                        }
                    }
                }
            }

            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: "◀ ▶ ▲ ▼ / MOVER   ·   A / PULSAR   ·   B / CANCELAR"
                color: "#9aa6b8"
                font.pixelSize: px(15)
            }
        }
    }
}
