import QtQuick

// Instantiated per view so each controller retains its own scale and palette.
QtObject {
    property real scaleFactor: 1.0
    property color accent: "#91adff"
    property color activeFill: "#344968"
    property bool classic: false

    function px(value) { return Math.max(1, Math.round(value * scaleFactor)) }

    // Keep these dimensions fractional: the Row and its target must agree.
    readonly property real tileWidth: 260 * scaleFactor
    readonly property real tileHeight: 190 * scaleFactor
    readonly property real selectedTileWidth: 380 * scaleFactor
    readonly property real selectedTileHeight: 270 * scaleFactor
    readonly property real reorderTileWidth: 342 * scaleFactor
    readonly property real reorderTileHeight: 243 * scaleFactor
    readonly property real ribbonSpacing: 18 * scaleFactor
    readonly property real ribbonStride: tileWidth + ribbonSpacing
    readonly property real ribbonMargin: 12 * scaleFactor
    readonly property int gridGap: px(18)
    readonly property int cardRadius: px(22)
    readonly property int cardPaddingX: px(classic ? 26 : 24)
    readonly property int cardPaddingY: px(classic ? 22 : 24)
    readonly property int cardSpacing: px(classic ? 10 : 5)
    readonly property int cardTitlePx: Math.max(16, px(24))
    readonly property int cardDescPx: Math.max(12, px(15))
    readonly property int iconSize: px(32)
    readonly property int iconSourceSize: px(40)
    readonly property int compactPadding: px(12)
    readonly property int compactTwoLineMinHeight: Math.ceil(1.4 * cardTitlePx + 2.8 * cardDescPx + cardSpacing + 2 * compactPadding)
    readonly property int stackedCardMinHeight: Math.ceil(2 * cardPaddingY + iconSize + 1.4 * cardTitlePx + 2.8 * cardDescPx + cardSpacing + compactPadding)

    readonly property color inactiveFill: Qt.rgba(57 / 255, 68 / 255, 84 / 255, 163 / 255)
    readonly property color inactiveBorder: classic ? "#252c39" : "#667389"
    readonly property color heroBorder: "#3a4b69"
    readonly property color reorderFill: "#55401b"
    readonly property color reorderBorder: "#ffd36b"
    readonly property color titleColor: classic ? "#f6f7fb" : "white"
    readonly property color descColor: classic ? "#adb7c7" : "#a9b3c5"
    readonly property int borderWidth: px(classic ? 2 : 3)
    readonly property int focusedBorderWidth: px(classic ? 3 : 4)
}
