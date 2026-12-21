import QtQuick
import QtQuick.Window

Window {
    id: root
    width: 960
    height: 540
    visible: true
    visibility: Window.FullScreen
    color: "#10151b"
    title: "Whale · Qt Quick compatibility test"
    property int selected: 0

    Item {
        anchors.fill: parent
        focus: true
        Keys.onLeftPressed: root.selected = Math.max(0, root.selected - 1)
        Keys.onRightPressed: root.selected = Math.min(2, root.selected + 1)
        Keys.onEscapePressed: Qt.quit()
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                root.selected = (root.selected + 1) % 3
                event.accepted = true
            }
        }
        Text {
            x: root.width * 0.06
            y: root.height * 0.12
            text: "Whale · Qt Quick test"
            color: "white"
            font.pixelSize: Math.max(20, root.height * 0.045)
        }
        Row {
            anchors.left: parent.left
            anchors.leftMargin: root.width * 0.06
            anchors.bottom: parent.bottom
            anchors.bottomMargin: root.height * 0.22
            spacing: root.width * 0.015
            Repeater {
                model: ["Tile 1", "Tile 2", "Tile 3"]
                Rectangle {
                    required property int index
                    required property string modelData
                    property bool active: index === root.selected
                    width: root.width * (active ? 0.23 : 0.16)
                    height: root.height * (active ? 0.30 : 0.19)
                    anchors.bottom: parent.bottom
                    radius: root.height * 0.018
                    color: active ? "#344968" : "#26303b"
                    border.color: active ? "#88a9ff" : "#667389"
                    border.width: 3
                    Behavior on width { NumberAnimation { duration: 250 } }
                    Behavior on height { NumberAnimation { duration: 250 } }
                    Text {
                        anchors.centerIn: parent
                        text: parent.modelData
                        color: "white"
                        font.pixelSize: Math.max(16, root.height * 0.03)
                    }
                    MouseArea { anchors.fill: parent; onClicked: root.selected = parent.index }
                }
            }
        }
        Text {
            anchors.left: parent.left
            anchors.leftMargin: root.width * 0.06
            anchors.bottom: parent.bottom
            anchors.bottomMargin: root.height * 0.07
            text: "← →  Seleccionar    Enter  Avanzar    Esc  Salir"
            color: "#b5c3d6"
            font.pixelSize: Math.max(14, root.height * 0.022)
        }
    }
}
