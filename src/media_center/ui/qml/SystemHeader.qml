import QtQuick

Item {
    id: header
    required property real scaleFactor
    property int selected: -1
    signal actionRequested(string action)
    readonly property var actions: ["options", "close", "logout", "sleep", "reboot", "poweroff"]
    readonly property var captions: ["Opciones", "Cerrar Media Center", "Cerrar sesión", "Suspender pantalla", "Reiniciar", "Apagar"]
    readonly property var symbols: ["⚙", "×", "⇥", "☽", "↻", "⏻"]
    property date now: new Date()
    Timer {
        interval: 1000
        repeat: true
        running: header.visible && !whale.suspended
        onTriggered: header.now = new Date()
    }
    Text {
        text: "Whale"
        color: "white"
        font.pixelSize: 28 * header.scaleFactor
    }
    Column {
        anchors.right: controls.left
        anchors.rightMargin: 24 * header.scaleFactor
        Text {
            anchors.right: parent.right
            text: Qt.formatTime(header.now, "HH:mm")
            color: "white"
            font.pixelSize: 30 * header.scaleFactor
        }
        Text {
            anchors.right: parent.right
            text: header.selected >= 0 ? header.captions[header.selected] : ""
            color: "#adb7c7"
            font.pixelSize: 16 * header.scaleFactor
        }
    }
    Column {
        id: controls
        anchors.right: parent.right
        HoverHandler { id: hover }
        Repeater {
            model: header.actions
            delegate: Rectangle {
                required property int index
                required property string modelData
                visible: index === 0 || header.selected >= 0 || hover.hovered
                width: 60 * header.scaleFactor
                height: 54 * header.scaleFactor
                radius: 8 * header.scaleFactor
                color: header.selected === index || mouse.containsMouse ? whale.activeFillColor : "#252c39"
                Accessible.name: header.captions[index]
                Accessible.role: Accessible.Button
                Accessible.onPressAction: header.actionRequested(modelData)
                Text {
                    anchors.centerIn: parent
                    text: header.symbols[index]
                    color: "white"
                    font.pixelSize: 24 * header.scaleFactor
                }
                MouseArea {
                    id: mouse
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: header.actionRequested(modelData)
                }
            }
        }
    }
}
