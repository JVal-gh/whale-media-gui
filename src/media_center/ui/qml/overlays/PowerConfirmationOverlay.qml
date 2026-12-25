import QtQuick

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.04, 0.06, 0.09, 0.94)

    property string action: "reboot"
    property int selectedIndex: 0
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)

    signal confirmed(string action)
    signal cancelled()

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function questionText() {
        switch (action) {
        case "poweroff": return "¿Quieres apagar el equipo?"
        case "close": return "¿Quieres cerrar Media Center?"
        case "logout": return "¿Quieres cerrar la sesión?"
        default: return "¿Quieres reiniciar el equipo?"
        }
    }

    function confirmLabel() {
        switch (action) {
        case "poweroff": return "Apagar"
        case "close": return "Cerrar"
        case "logout": return "Cerrar sesión"
        default: return "Reiniciar"
        }
    }

    function moveFocus(dx, dy) {
        if (dx !== 0 || dy !== 0) {
            selectedIndex = 1 - selectedIndex
        }
    }

    function activateFocused() {
        if (selectedIndex === 0) {
            cancelled()
        } else {
            confirmed(action)
        }
    }

    function goBack() {
        cancelled()
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Left || event.key === Qt.Key_Up) {
            moveFocus(-1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Right || event.key === Qt.Key_Down) {
            moveFocus(1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            activateFocused()
            event.accepted = true
        } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
            goBack()
            event.accepted = true
        }
    }

    Column {
        anchors.centerIn: parent
        width: parent.width - px(160)
        spacing: px(28)

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: root.questionText()
            color: "#f7f8fc"
            font.pixelSize: px(48)
            font.bold: true
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "Se cerrará la sesión actual."
            color: "#a3adbd"
            font.pixelSize: px(22)
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: px(20)

            Repeater {
                model: ["Cancelar", root.confirmLabel()]

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.selectedIndex === index

                    width: px(240)
                    height: px(72)
                    radius: px(16)
                    color: focused ? root.activeFillColor : Qt.rgba(57 / 255, 68 / 255, 84 / 255, 163 / 255)
                    border.width: focused ? px(4) : px(3)
                    border.color: focused ? root.accentColor : "#3a4353"

                    Text {
                        anchors.centerIn: parent
                        text: modelData
                        color: focused ? "#ffffff" : "#e8ecf5"
                        font.pixelSize: px(22)
                        font.bold: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.selectedIndex = index
                        onClicked: {
                            root.selectedIndex = index
                            root.activateFocused()
                        }
                    }
                }
            }
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "◀ ▶ / ELEGIR   ·   A / CONFIRMAR   ·   B / CANCELAR"
            color: "#9aa6b8"
            font.pixelSize: px(16)
        }
    }
}
