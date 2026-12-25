import QtQuick

Item {
    id: header
    required property real scaleFactor
    property int selected: -1
    signal actionRequested(string action)
    readonly property var actions: ["options", "close", "sleep", "reboot", "poweroff"]
    readonly property var captions: ["Opciones", "Cerrar Media Center", "Suspender pantalla", "Reiniciar", "Apagar"]
    readonly property var symbols: ["⚙", "×", "☽", "↻", "⏻"]
    readonly property bool suspended: whale ? whale.suspended : false
    property int hoveredIndex: -1
    readonly property bool expanded: header.selected >= 0 || header.hoveredIndex >= 0 || controlsHover.hovered
    property real expandProgress: 0.0
    readonly property int activeCaptionIndex: header.hoveredIndex >= 0 ? header.hoveredIndex : header.selected
    readonly property string targetCaption: activeCaptionIndex >= 0 && activeCaptionIndex < header.captions.length
        ? header.captions[activeCaptionIndex]
        : ""
    property string displayedCaption: ""
    property date now: new Date()

    ThemeMetrics {
        id: metrics
        scaleFactor: header.scaleFactor
        accent: whale ? whale.accentColor : "#91adff"
        activeFill: whale ? whale.activeFillColor : "#344968"
    }

    function formatClockDate(dt) {
        var weekdays = ["DOM", "LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB"]
        var months = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
        var day = dt.getDate()
        var dayStr = (day < 10 ? "0" : "") + day
        return Qt.formatTime(dt, "HH:mm") + "   ·   " + weekdays[dt.getDay()] + " " + dayStr + " " + months[dt.getMonth()]
    }

    function dropdownOpacity(index) {
        if (index === 0)
            return 1.0
        var step = 45
        var span = 120
        var local = Math.max(0.0, Math.min(1.0, (header.expandProgress * 300 - (index - 1) * step) / span))
        return local * local * (3 - 2 * local)
    }

    NumberAnimation {
        id: expandAnimation
        target: header
        property: "expandProgress"
        duration: 300
        easing.type: Easing.Linear
    }

    onExpandedChanged: {
        var target = expanded ? 1.0 : 0.0
        expandAnimation.stop()
        if (suspended) {
            expandProgress = target
            return
        }
        expandAnimation.from = expandProgress
        expandAnimation.to = target
        expandAnimation.duration = Math.max(1, Math.round(300 * Math.abs(target - expandProgress)))
        expandAnimation.start()
    }

    NumberAnimation {
        id: captionAnimation
        target: captionText
        property: "opacity"
        duration: 170
        easing.type: Easing.InOutCubic
    }

    onTargetCaptionChanged: {
        captionAnimation.stop()
        if (suspended) {
            displayedCaption = targetCaption
            captionText.opacity = targetCaption.length > 0 ? 1.0 : 0.0
            return
        }
        if (targetCaption.length > 0) {
            displayedCaption = targetCaption
            captionAnimation.from = 0.0
            captionAnimation.to = 1.0
        } else {
            captionAnimation.from = captionText.opacity
            captionAnimation.to = 0.0
        }
        captionAnimation.start()
    }

    onSuspendedChanged: {
        if (suspended) {
            expandAnimation.stop()
            expandProgress = expanded ? 1.0 : 0.0
            captionAnimation.stop()
            displayedCaption = targetCaption
            captionText.opacity = targetCaption.length > 0 ? 1.0 : 0.0
        }
    }

    Component.onCompleted: {
        expandProgress = expanded ? 1.0 : 0.0
        displayedCaption = targetCaption
        captionText.opacity = targetCaption.length > 0 ? 1.0 : 0.0
    }

    Timer {
        interval: 1000
        repeat: true
        running: header.visible && !header.suspended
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
            objectName: "headerClock"
            anchors.right: parent.right
            text: header.formatClockDate(header.now)
            color: "white"
            font.pixelSize: 28 * header.scaleFactor
        }
        Text {
            id: captionText
            objectName: "headerCaption"
            anchors.right: parent.right
            text: header.displayedCaption
            color: "#adb7c7"
            font.pixelSize: 16 * header.scaleFactor
        }
    }
    Column {
        id: controls
        objectName: "headerControls"
        anchors.right: parent.right
        spacing: Math.round(6 * header.scaleFactor)
        HoverHandler {
            id: controlsHover
            enabled: header.expanded
        }
        Repeater {
            model: header.actions
            delegate: Item {
                id: slot
                required property int index
                required property string modelData
                readonly property real fadeValue: header.dropdownOpacity(index)
                readonly property bool isDropdown: index > 0
                readonly property bool focused: header.selected === index
                readonly property bool hovered: mouse.containsMouse
                readonly property bool active: focused || hovered
                readonly property bool expandedInactiveGear: index === 0 && header.expanded && !active
                readonly property bool highlighted: active || expandedInactiveGear

                objectName: "headerAction" + index
                width: Math.round(60 * header.scaleFactor)
                height: Math.round(54 * header.scaleFactor)
                visible: !isDropdown || fadeValue > 0.001
                enabled: !isDropdown || header.expanded
                opacity: fadeValue

                Rectangle {
                    id: face
                    objectName: "headerButton" + slot.index
                    anchors.fill: parent
                    anchors.margins: slot.active
                        ? 0
                        : (slot.expandedInactiveGear ? Math.round(2 * header.scaleFactor) : Math.round(3 * header.scaleFactor))
                    transform: Translate {
                        y: slot.isDropdown ? Math.round((1.0 - slot.fadeValue) * -8 * header.scaleFactor) : 0
                    }
                    radius: Math.round(14 * header.scaleFactor)
                    color: slot.active
                        ? metrics.activeFill
                        : (slot.expandedInactiveGear ? Qt.darker(metrics.activeFill, 1.45) : metrics.inactiveFill)
                    border.color: slot.active
                        ? metrics.accent
                        : (slot.expandedInactiveGear ? Qt.darker(metrics.accent, 1.7) : "#30394a")
                    border.width: slot.active
                        ? Math.max(2, Math.round(3 * header.scaleFactor))
                        : Math.max(1, Math.round(2 * header.scaleFactor))

                    Behavior on anchors.margins { enabled: !header.suspended; NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                    Behavior on color { enabled: !header.suspended; ColorAnimation { duration: 160 } }
                    Behavior on border.color { enabled: !header.suspended; ColorAnimation { duration: 160 } }
                    Behavior on border.width { enabled: !header.suspended; NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

                    Text {
                        anchors.centerIn: parent
                        text: header.symbols[slot.index]
                        color: slot.active ? "#ffffff" : (slot.expandedInactiveGear ? "#cfd8e8" : "#eef1f7")
                        font.pixelSize: Math.round(24 * header.scaleFactor)
                        Behavior on color { enabled: !header.suspended; ColorAnimation { duration: 160 } }
                    }
                }

                Accessible.name: header.captions[slot.index]
                Accessible.role: Accessible.Button
                Accessible.onPressAction: header.actionRequested(slot.modelData)

                MouseArea {
                    id: mouse
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: slot.enabled
                    onEntered: header.hoveredIndex = slot.index
                    onExited: if (header.hoveredIndex === slot.index) header.hoveredIndex = -1
                    onClicked: header.actionRequested(slot.modelData)
                }
            }
        }
    }
}
