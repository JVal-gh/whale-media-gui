import QtQuick

Rectangle {
    id: root
    width: 1280
    height: 330
    color: "transparent"

    readonly property int selected: whale ? whale.selectedIndex : 0
    readonly property bool tilesFocused: whale ? whale.tilesFocused : true
    readonly property bool reordering: whale ? whale.reordering : false
    readonly property bool suspended: whale ? whale.suspended : false
    readonly property real scaleFactor: whale ? whale.scaleFactor : 1.0
    readonly property color accent: whale ? whale.accentColor : "#91adff"
    readonly property color activeFill: whale ? whale.activeFillColor : "#344968"
    readonly property int iconRevision: whale ? whale.iconRevision : 0
    property bool settled: false

    ThemeMetrics {
        id: metrics
        objectName: "themeMetrics"
        scaleFactor: root.scaleFactor
        accent: root.accent
        activeFill: root.activeFill
    }

    Timer {
        running: true
        interval: 100
        onTriggered: root.settled = true
    }

    readonly property real ribbonTarget: metrics.ribbonMargin - selected * metrics.ribbonStride

    Component.onCompleted: {
        slide.stop()
        ribbon.x = ribbonTarget
    }

    onSuspendedChanged: {
        if (suspended && slide.running) {
            slide.pause()
        } else if (!suspended && slide.paused) {
            slide.resume()
        }
    }

    onRibbonTargetChanged: {
        if (!ribbon || !slide)
            return
        if (suspended || !settled) {
            slide.stop()
            ribbon.x = ribbonTarget
        } else {
            slide.stop()
            slide.to = ribbonTarget
            slide.start()
        }
    }

    clip: true
    focus: true
    Keys.onLeftPressed: whale.move(-1, 0)
    Keys.onRightPressed: whale.move(1, 0)
    Keys.onReturnPressed: whale.activateTile(root.selected)
    Keys.onEnterPressed: whale.activateTile(root.selected)
    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_E) {
            whale.toggleReorder()
            event.accepted = true
        }
    }

    Row {
        id: ribbon
        objectName: "strip"
        x: metrics.ribbonMargin
        anchors.bottom: parent.bottom
        anchors.bottomMargin: metrics.ribbonMargin
        spacing: metrics.ribbonSpacing

        NumberAnimation {
            id: slide
            target: ribbon
            property: "x"
            duration: 240
            easing.type: Easing.OutCubic
        }

        Repeater {
            model: tileModel
            delegate: Item {
                required property int index
                required property string name
                required property string description
                required property string iconSource

                readonly property bool active: index === root.selected
                readonly property bool focusedCard: active && root.tilesFocused

                width: active ? (root.reordering ? metrics.reorderTileWidth : metrics.selectedTileWidth) : metrics.tileWidth
                height: metrics.selectedTileHeight

                Rectangle {
                    objectName: "tileCard" + index
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: parent.active ? (root.reordering ? metrics.reorderTileHeight : metrics.selectedTileHeight) : metrics.tileHeight
                    radius: metrics.cardRadius
                    color: root.reordering && parent.active
                        ? metrics.reorderFill
                        : parent.focusedCard
                            ? metrics.activeFill
                            : metrics.inactiveFill
                    border.color: root.reordering && parent.active
                        ? metrics.reorderBorder
                        : parent.focusedCard
                            ? metrics.accent
                            : metrics.inactiveBorder
                    border.width: parent.focusedCard || (root.reordering && parent.active) ? metrics.focusedBorderWidth : metrics.borderWidth

                    // Width follows the Row's delegate immediately, preventing cards
                    // from overlapping neighbours during the selection animation.
                    Behavior on height { enabled: !root.suspended; NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
                    Behavior on color { enabled: !root.suspended; ColorAnimation { duration: 300 } }
                    Behavior on border.color { enabled: !root.suspended; ColorAnimation { duration: 300 } }

                    Image {
                        objectName: "tileIcon"
                        readonly property bool loaded: status === Image.Ready
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.leftMargin: metrics.cardPaddingX
                        anchors.topMargin: metrics.cardPaddingY
                        source: iconSource
                        sourceSize.width: metrics.iconSourceSize
                        sourceSize.height: metrics.iconSourceSize
                        width: metrics.iconSize
                        height: metrics.iconSize
                        fillMode: Image.PreserveAspectFit
                        cache: false
                    }

                    Column {
                        objectName: "tileText"
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.leftMargin: metrics.cardPaddingX
                        anchors.rightMargin: metrics.cardPaddingX
                        anchors.bottomMargin: metrics.cardPaddingY
                        spacing: metrics.cardSpacing

                        Text {
                            text: name
                            color: metrics.titleColor
                            font.bold: true
                            font.pixelSize: metrics.cardTitlePx
                            elide: Text.ElideRight
                            width: parent.width
                        }

                        Text {
                            text: description
                            color: metrics.descColor
                            font.pixelSize: metrics.cardDescPx
                            elide: Text.ElideRight
                            width: parent.width
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        onClicked: whale.activateTile(index)
                    }
                }
            }
        }
    }
}
