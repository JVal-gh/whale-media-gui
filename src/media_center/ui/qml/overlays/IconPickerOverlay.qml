import QtQuick
import Whale.Overlays 1.0

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.04, 0.06, 0.09, 0.96)

    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)
    property int focusIndex: 0
    property int categoryIndex: 0
    property int columns: 10
    property alias controller: picker

    signal iconSelected(string icon)
    signal cancelled()

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function setQuery(text) {
        picker.setQuery(text)
        focusIndex = 0
    }

    function moveFocus(dx, dy) {
        var count = picker.icons.length
        if (count === 0) return
        if (dx !== 0) {
            focusIndex = Math.max(0, Math.min(count - 1, focusIndex + (dx > 0 ? 1 : -1)))
        }
        if (dy !== 0) {
            focusIndex = Math.max(0, Math.min(count - 1, focusIndex + (dy > 0 ? columns : -columns)))
        }
    }

    function activateFocused() {
        var items = picker.icons
        if (focusIndex >= 0 && focusIndex < items.length) {
            picker.selectIcon(items[focusIndex].value)
        }
    }

    function goBack() {
        cancelled()
    }

    IconPickerController {
        id: picker
        objectName: "iconPickerController"
        onIconSelected: value => root.iconSelected(value)
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Left) {
            moveFocus(-1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Right) {
            moveFocus(1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Up) {
            moveFocus(0, -1)
            event.accepted = true
        } else if (event.key === Qt.Key_Down) {
            moveFocus(0, 1)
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
        anchors.fill: parent
        anchors.leftMargin: px(64)
        anchors.rightMargin: px(64)
        anchors.topMargin: px(44)
        anchors.bottomMargin: px(34)
        spacing: px(16)

        Text {
            text: "MEDIA  /  GESTIONAR TILES  /  ICONO"
            color: "#8fa2bf"
            font.pixelSize: px(15)
            font.letterSpacing: 1.2
        }

        Text {
            text: "Seleccionar icono"
            color: "#f6f7fb"
            font.pixelSize: px(36)
            font.bold: true
        }

        // Category strip
        Flickable {
            width: parent.width
            height: px(46)
            contentWidth: catRow.implicitWidth
            clip: true

            Row {
                id: catRow
                spacing: px(10)

                Repeater {
                    model: picker.categories

                    Rectangle {
                        required property int index
                        required property string modelData
                        readonly property bool active: picker.selectedCategory === modelData

                        height: px(40)
                        width: catText.implicitWidth + px(28)
                        radius: px(10)
                        color: active ? "#252f43" : "#1c2432"
                        border.width: active ? px(3) : px(1)
                        border.color: active ? root.accentColor : "#38465c"

                        Text {
                            id: catText
                            anchors.centerIn: parent
                            text: modelData
                            color: active ? "#ffffff" : "#c7d1e0"
                            font.pixelSize: px(16)
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                root.categoryIndex = index
                                root.focusIndex = 0
                                picker.selectCategory(modelData)
                            }
                        }
                    }
                }
            }
        }

        // Search summary
        Text {
            text: picker.query.length > 0
                  ? ("Filtro: \"" + picker.query + "\"  ·  " + picker.icons.length + " resultados")
                  : (picker.selectedCategory + "  ·  " + picker.icons.length + " iconos")
            color: "#a9b3c5"
            font.pixelSize: px(16)
        }

        // Icon grid
        Flickable {
            width: parent.width
            height: Math.max(px(120), parent.height - px(210))
            contentHeight: iconGrid.implicitHeight
            clip: true

            Grid {
                id: iconGrid
                width: parent.width
                columns: root.columns
                spacing: px(10)

                Repeater {
                    model: picker.icons

                    Rectangle {
                        required property int index
                        required property var modelData
                        readonly property bool focused: root.focusIndex === index

                        width: Math.max(px(64), Math.floor((iconGrid.width - (root.columns - 1) * px(10)) / root.columns))
                        height: px(68)
                        radius: px(12)
                        color: focused ? root.activeFillColor : "#1b2330"
                        border.width: focused ? px(3) : px(1)
                        border.color: focused ? root.accentColor : "#303b4f"

                        Text {
                            anchors.centerIn: parent
                            width: parent.width - px(8)
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: modelData.label
                            color: "#f7f8fc"
                            font.pixelSize: px(modelData.isBrand ? 13 : 26)
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.focusIndex = index
                            onClicked: {
                                root.focusIndex = index
                                picker.selectIcon(modelData.value)
                            }
                        }
                    }
                }
            }
        }

        Text {
            text: "◀ ▶ ▲ ▼ / MOVER   ·   A / SELECCIONAR   ·   B / VOLVER"
            color: "#9aa6b8"
            font.pixelSize: px(15)
        }
    }
}
