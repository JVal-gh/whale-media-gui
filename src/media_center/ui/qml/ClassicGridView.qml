import QtQuick

Item {
    id: root
    width: 1280
    height: 600

    readonly property int selected: whale ? whale.selectedIndex : 0
    readonly property bool tilesFocused: whale ? whale.tilesFocused : true
    readonly property bool suspended: whale ? whale.suspended : false
    readonly property real scaleFactor: whale ? whale.scaleFactor : 1.0
    readonly property color accent: whale ? whale.accentColor : "#91adff"
    readonly property color activeFill: whale ? whale.activeFillColor : "#344968"
    readonly property int iconRevision: whale ? whale.iconRevision : 0

    ThemeMetrics {
        id: metrics
        objectName: "themeMetrics"
        classic: true
        scaleFactor: root.scaleFactor
        accent: root.accent
        activeFill: root.activeFill
    }

    readonly property real gap: metrics.gridGap
    readonly property int totalTiles: tileModel ? tileModel.count : 0
    readonly property int extraRows: Math.max(2, Math.ceil(Math.max(1, totalTiles - 1) / 3))
    readonly property real unitWidth: Math.max(1, (width - 3 * gap) / 5)
    readonly property real heroWidth: unitWidth * 2
    readonly property real rowHeight: Math.max(1, (height - (extraRows - 1) * gap) / extraRows)

    focus: true
    Keys.onLeftPressed: whale.move(-1, 0)
    Keys.onRightPressed: whale.move(1, 0)
    Keys.onUpPressed: whale.move(0, -1)
    Keys.onDownPressed: whale.move(0, 1)
    Keys.onReturnPressed: whale.activateTile(root.selected)
    Keys.onEnterPressed: whale.activateTile(root.selected)

    Repeater {
        id: cardsRepeater
        model: tileModel

        delegate: Rectangle {
            required property int index
            required property string name
            required property string description
            required property string iconSource
            required property bool isHero
            objectName: "tileCard" + index

            readonly property int gridRow: index === 0 ? 0 : Math.floor((index - 1) / 3)
            readonly property int gridCol: index === 0 ? 0 : ((index - 1) % 3) + 1
            readonly property bool focusedCard: index === root.selected && root.tilesFocused
            // In shorter cards, put the icon beside the text rather than
            // squeezing the typography vertically.
            readonly property bool compact: height < metrics.stackedCardMinHeight
            readonly property int paddingX: compact ? metrics.compactPadding : metrics.cardPaddingX

            x: index === 0 ? 0 : root.heroWidth + root.gap + (gridCol - 1) * (root.unitWidth + root.gap)
            y: gridRow * (root.rowHeight + root.gap)
            width: index === 0 ? root.heroWidth : root.unitWidth
            height: index === 0 ? (root.rowHeight * 2 + root.gap) : root.rowHeight

            radius: metrics.cardRadius
            color: focusedCard
                ? metrics.activeFill
                : metrics.inactiveFill
            border.color: focusedCard
                ? metrics.accent
                : (isHero ? metrics.heroBorder : metrics.inactiveBorder)
            border.width: focusedCard ? metrics.focusedBorderWidth : metrics.borderWidth

            Behavior on color { enabled: !root.suspended; ColorAnimation { duration: 180 } }
            Behavior on border.color { enabled: !root.suspended; ColorAnimation { duration: 180 } }

            Image {
                id: tileIcon
                objectName: "tileIcon"
                readonly property bool loaded: status === Image.Ready
                x: parent.paddingX
                y: parent.compact ? Math.max(0, (parent.height - height) / 2) : metrics.cardPaddingY
                source: iconSource
                sourceSize.width: metrics.iconSourceSize
                sourceSize.height: metrics.iconSourceSize
                width: metrics.iconSize
                height: metrics.iconSize
                fillMode: Image.PreserveAspectFit
                cache: false
            }

            Column {
                id: tileText
                objectName: "tileText"
                x: parent.compact ? (tileIcon.x + tileIcon.width + metrics.compactPadding) : parent.paddingX
                width: Math.max(0, parent.width - x - parent.paddingX)
                y: parent.compact
                    ? Math.max(0, (parent.height - height) / 2)
                    : Math.max(0, parent.height - height - metrics.cardPaddingY)
                spacing: metrics.cardSpacing

                Text {
                    width: parent.width
                    text: name
                    color: metrics.titleColor
                    font.bold: true
                    font.pixelSize: metrics.cardTitlePx
                    elide: Text.ElideRight
                }

                Text {
                    width: parent.width
                    text: description
                    color: metrics.descColor
                    font.pixelSize: metrics.cardDescPx
                    wrapMode: Text.WordWrap
                    maximumLineCount: parent.parent.compact && parent.parent.height < metrics.compactTwoLineMinHeight ? 1 : 2
                    elide: Text.ElideRight
                }
            }

            MouseArea {
                anchors.fill: parent
                onClicked: whale.activateTile(index)
            }
        }
    }
}
