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
            anchors.bottom: whale.activeTheme === "classic" ? parent.bottom : undefined
            anchors.verticalCenter: whale.activeTheme === "carousel" ? parent.verticalCenter : undefined
            height: whale.activeTheme === "classic" ? parent.height - header.height - 26 * whale.scaleFactor
                                                     : Math.min(parent.height - header.height, 330 * whale.scaleFactor)
            source: whale.activeTheme === "classic" ? "ClassicGridView.qml" : "CarouselView.qml"
        }
        Column {
            id: networkIdentityWidget
            objectName: "networkIdentityWidget"
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            spacing: Math.round(2 * whale.scaleFactor)
            visible: whale.showNetworkIdentity
            z: 1

            Text {
                id: hostIdentityLabel
                objectName: "hostIdentityLabel"
                text: whale.hostIdentityText
                color: "#dce3ef"
                font.pixelSize: Math.round(15 * whale.scaleFactor)
                font.weight: Font.DemiBold
            }

            Text {
                id: networkAddressLabel
                objectName: "networkAddressLabel"
                text: whale.networkAddressText
                color: "#9aa6b8"
                font.pixelSize: Math.round(13 * whale.scaleFactor)
            }
        }
        Row {
            id: controllerStatusWidget
            objectName: "controllerStatusWidget"
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            spacing: Math.round(6 * whale.scaleFactor)
            z: 1

            Text {
                id: controllerStatusLabel
                objectName: "controllerStatusLabel"
                anchors.verticalCenter: parent.verticalCenter
                text: whale.controllerStatusText
                color: whale.controllerConnected ? "#b8c9ff" : "#8d98aa"
                font.pixelSize: Math.round(14 * whale.scaleFactor)
                font.weight: Font.DemiBold
            }

            Item {
                id: controllerBatteryIndicator
                objectName: "controllerBatteryIndicator"
                readonly property int level: whale.controllerBattery
                readonly property color batteryColor: level < 0 ? "#8996aa"
                                                    : level <= 20 ? "#ef6262"
                                                    : level <= 50 ? "#e9b64d"
                                                    : "#69d69b"
                visible: whale.controllerConnected
                width: Math.round(82 * whale.scaleFactor)
                height: Math.round(22 * whale.scaleFactor)
                anchors.verticalCenter: parent.verticalCenter

                Rectangle {
                    x: Math.round(1 * whale.scaleFactor)
                    y: Math.round(5 * whale.scaleFactor)
                    width: Math.round(28 * whale.scaleFactor)
                    height: Math.round(12 * whale.scaleFactor)
                    radius: Math.round(3 * whale.scaleFactor)
                    color: "transparent"
                    border.width: Math.max(1, Math.round(1.5 * whale.scaleFactor))
                    border.color: controllerBatteryIndicator.batteryColor

                    Rectangle {
                        x: Math.round(2 * whale.scaleFactor)
                        y: Math.round(2 * whale.scaleFactor)
                        height: parent.height - Math.round(4 * whale.scaleFactor)
                        width: controllerBatteryIndicator.level > 0
                               ? Math.max(0, (parent.width - Math.round(4 * whale.scaleFactor)) * controllerBatteryIndicator.level / 100)
                               : 0
                        radius: Math.max(1, Math.round(1.5 * whale.scaleFactor))
                        color: controllerBatteryIndicator.batteryColor
                    }
                }

                Rectangle {
                    x: Math.round(30 * whale.scaleFactor)
                    y: Math.round(8 * whale.scaleFactor)
                    width: Math.max(1, Math.round(2 * whale.scaleFactor))
                    height: Math.round(6 * whale.scaleFactor)
                    color: controllerBatteryIndicator.batteryColor
                }

                Text {
                    x: Math.round(37 * whale.scaleFactor)
                    anchors.verticalCenter: parent.verticalCenter
                    text: controllerBatteryIndicator.level < 0 ? "—" : controllerBatteryIndicator.level + "%"
                    color: controllerBatteryIndicator.batteryColor
                    font.pixelSize: Math.round(13 * whale.scaleFactor)
                }
            }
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
