import QtQuick

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.04, 0.06, 0.09, 0.96)

    property string stage: "confirm" // "confirm" | "running" | "done"
    property bool succeeded: false
    property int selectedIndex: 0
    property string titleText: "¿Resincronizar el mando Xbox?"
    property string detailText: "Pon el otro mando Xbox en modo de sincronización. Si falla el cambio, se intentará recuperar el mando anterior."
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)

    signal resyncRequested()
    signal cancelled()
    signal finished(bool succeeded)

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function showConfirm() {
        stage = "confirm"
        succeeded = false
        selectedIndex = 0
        titleText = "¿Resincronizar el mando Xbox?"
        detailText = "Pon el otro mando Xbox en modo de sincronización. Si falla el cambio, se intentará recuperar el mando anterior."
    }

    function showProgress(message) {
        stage = "running"
        succeeded = false
        titleText = "Resincronizando mando Xbox"
        detailText = message || "Comprobando el dispositivo Bluetooth…"
    }

    function showComplete(success, message) {
        stage = "done"
        succeeded = Boolean(success)
        selectedIndex = 0
        titleText = succeeded ? "Resincronización completada" : "No se pudo resincronizar"
        detailText = message || ""
        if (succeeded) {
            checkPop.restart()
        }
    }

    function moveFocus(dx, dy) {
        if (stage === "confirm" && (dx !== 0 || dy !== 0)) {
            selectedIndex = (dx !== 0 ? dx : dy) > 0 ? 1 : 0
        }
    }

    function activateFocused() {
        if (stage === "confirm") {
            if (selectedIndex === 1) {
                showProgress("Comprobando el dispositivo Bluetooth…")
                resyncRequested()
            } else {
                cancelled()
            }
        } else if (stage === "done") {
            finished(succeeded)
        }
    }

    function goBack() {
        if (stage === "running") {
            return
        }
        if (stage === "confirm") {
            cancelled()
        } else {
            finished(succeeded)
        }
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Left || event.key === Qt.Key_Up) {
            moveFocus(-1, 0)
            event.accepted = true
        } else if (event.key === Qt.Key_Right || event.key === Qt.Key_Down) {
            moveFocus(1, 0)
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
        anchors.centerIn: parent
        width: parent.width - px(160)
        spacing: px(24)

        Text {
            id: checkMark
            anchors.horizontalCenter: parent.horizontalCenter
            visible: root.stage === "done" && root.succeeded
            text: "✓"
            color: "#49d783"
            font.pixelSize: px(68)
            font.bold: true
            scale: 1.0

            NumberAnimation {
                id: checkPop
                target: checkMark
                property: "scale"
                from: 0.2
                to: 1.0
                duration: 320
                easing.type: Easing.OutCubic
            }
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: root.titleText
            color: "#f7f8fc"
            font.pixelSize: px(44)
            font.bold: true
        }

        Text {
            width: Math.min(parent.width, px(920))
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: root.detailText
            color: "#b7c1d0"
            font.pixelSize: px(22)
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: px(20)
            visible: root.stage !== "running"

            Repeater {
                model: root.stage === "confirm"
                       ? ["Cancelar", "Continuar"]
                       : [root.succeeded ? "Finalizado" : "Volver"]

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.selectedIndex === index

                    width: px(230)
                    height: px(68)
                    radius: px(14)
                    color: focused ? root.activeFillColor : "#394454"
                    border.width: focused ? px(3) : px(2)
                    border.color: focused ? root.accentColor : "#536176"

                    Text {
                        anchors.centerIn: parent
                        text: modelData
                        color: "#ffffff"
                        font.pixelSize: px(22)
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.selectedIndex = index
                        onClicked: {
                            root.selectedIndex = index
                            root.activateFocused()
                        }
                    }
                }
            }
        }
    }
}
