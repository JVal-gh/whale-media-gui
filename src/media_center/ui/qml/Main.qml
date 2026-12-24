import QtQuick

Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#141a24"
    property int headerIndex: -1
    property string notice: ""
    property bool sleeping: false
    property bool closing: false
    property url overlaySource
    readonly property bool overlayOpen: overlayLoader.item !== null
    signal systemAction(string action)
    signal curtainBlack()

    BackgroundLayer {
        objectName: "backgroundLayer"
        anchors.fill: parent
        suspended: whale.suspended
        accentColor: whale.accentColor
    }

    Item {
        anchors.fill: parent
        anchors.margins: Math.round(44 * whale.scaleFactor)
        enabled: !root.overlayOpen && !root.sleeping && !root.closing
        SystemHeader {
            id: header
            objectName: "systemHeader"
            anchors.top: parent.top
            width: parent.width
            height: 64 * scaleFactor
            scaleFactor: whale.scaleFactor
            selected: root.headerIndex
            z: 1
            onActionRequested: action => root.systemAction(action)
        }
        Loader {
            id: home
            objectName: "homeLoader"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: whale.activeTheme === "classic" ? parent.height - header.height - 26 * whale.scaleFactor
                                                     : Math.min(parent.height - header.height, 330 * whale.scaleFactor)
            source: whale.activeTheme === "classic" ? "ClassicGridView.qml" : "CarouselView.qml"
        }
    }
    Item {
        anchors.fill: parent
        visible: root.overlayOpen
        MouseArea { anchors.fill: parent }
        Loader {
            id: overlayLoader
            objectName: "overlayLoader"
            anchors.fill: parent
            source: root.overlaySource
            onLoaded: item.forceActiveFocus()
            onItemChanged: if (!item) Qt.callLater(home.forceActiveFocus)
        }
    }
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 20 * whale.scaleFactor
        visible: root.notice.length > 0
        width: Math.min(parent.width * 0.9, message.implicitWidth + 32)
        height: message.contentHeight + 20
        radius: 8
        color: "#252c39"
        Text {
            id: message
            width: parent.width - 32
            anchors.centerIn: parent
            wrapMode: Text.Wrap
            text: root.notice
            color: "white"
            font.pixelSize: 18 * whale.scaleFactor
        }
    }
    Rectangle {
        id: curtain
        objectName: "systemCurtain"
        anchors.fill: parent
        color: "black"
        visible: opacity > 0
        opacity: root.sleeping || root.closing ? 1 : 0
        Behavior on opacity {
            enabled: root.closing
            NumberAnimation {
                duration: 180
                onRunningChanged: if (!running && root.closing && curtain.opacity === 1) root.curtainBlack()
            }
        }
    }
}
