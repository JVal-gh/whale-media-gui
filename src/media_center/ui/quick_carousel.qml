import QtQuick

Rectangle {
    id: root
    width: 1280
    height: 330
    color: "transparent"
    property var cards: []
    property int selected: 0
    property bool reordering: false
    property color accent: "#88a9ff"
    property color activeFill: "#344968"
    property int iconRevision: 0
    property real scaleFactor: 1
    signal activate(int index)
    signal move(int amount)
    signal reorder()

    clip: true
    focus: true
    Keys.onLeftPressed: move(-1)
    Keys.onRightPressed: move(1)
    Keys.onReturnPressed: activate(selected)
    Keys.onEnterPressed: activate(selected)
    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_E) {
            reorder()
            event.accepted = true
        }
    }

    Row {
        id: ribbon
        x: 12 * root.scaleFactor - root.selected * (278 * root.scaleFactor)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12 * root.scaleFactor
        spacing: 18 * root.scaleFactor
        Behavior on x { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        Repeater {
            model: root.cards
            delegate: Item {
                required property var modelData
                required property int index
                property bool active: index === root.selected
                width: (active ? (root.reordering ? 342 : 380) : 260) * root.scaleFactor
                height: 270 * root.scaleFactor
                Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: (parent.active ? (root.reordering ? 243 : 270) : 190) * root.scaleFactor
                radius: 22 * root.scaleFactor
                color: root.reordering && active ? "#55401b" : active ? root.activeFill : "#394454"
                border.color: root.reordering && active ? "#ffd36b" : active ? root.accent : "#667389"
                border.width: active ? 4 : 3
                Behavior on width { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
                Behavior on height { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
                Behavior on color { ColorAnimation { duration: 300 } }
                Behavior on border.color { ColorAnimation { duration: 300 } }
                Image {
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.margins: 24 * root.scaleFactor
                    source: "image://tileicons/" + modelData.appIndex + "?v=" + root.iconRevision
                    sourceSize.width: 40
                    sourceSize.height: 40
                    width: 32 * root.scaleFactor
                    height: 32 * root.scaleFactor
                    fillMode: Image.PreserveAspectFit
                    cache: false
                }
                Column {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.margins: 24 * root.scaleFactor
                    spacing: 5 * root.scaleFactor
                    Text { text: modelData.name; color: "white"; font.bold: true; font.pixelSize: 24 * root.scaleFactor; elide: Text.ElideRight; width: parent.width }
                    Text { text: modelData.description; color: "#a9b3c5"; font.pixelSize: 15 * root.scaleFactor; elide: Text.ElideRight; width: parent.width }
                }
                MouseArea { anchors.fill: parent; onClicked: root.activate(index) }
                }
            }
        }
    }
}
