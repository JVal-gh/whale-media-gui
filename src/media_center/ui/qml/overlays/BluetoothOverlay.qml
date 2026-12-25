import QtQuick
import Whale.Overlays 1.0

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.04, 0.06, 0.09, 0.96)

    property string page: "main" // "main" | "info" | "prompt"
    property int deviceIndex: 0
    property int actionIndex: 0
    property int promptIndex: 0
    property bool onActions: false
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)
    property alias controller: bt

    signal closed()

    readonly property var actionSpecs: {
        var dev = (deviceIndex >= 0 && deviceIndex < bt.devices.length) ? bt.devices[deviceIndex] : null
        return [
            { id: "scan", label: bt.scanning ? "Detener búsqueda" : "Buscar", needsDevice: false },
            { id: "power", label: bt.powered ? "Apagar" : "Encender", needsDevice: false },
            { id: "discoverable", label: bt.discoverable ? "Ocultar" : "Visible", needsDevice: false },
            { id: "connect", label: (dev && dev.connected) ? "Desconectar" : "Conectar", needsDevice: true },
            { id: "pair", label: (dev && dev.paired) ? "Desemparejar" : "Emparejar", needsDevice: true },
            { id: "trust", label: (dev && dev.trusted) ? "Quitar confianza" : "Confiar", needsDevice: true },
            { id: "block", label: (dev && dev.blocked) ? "Desbloquear" : "Bloquear", needsDevice: true },
            { id: "remove", label: "Eliminar", needsDevice: true },
            { id: "info", label: "Información", needsDevice: true },
            { id: "back", label: "Volver", needsDevice: false }
        ]
    }

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function openSession() {
        page = "main"
        onActions = false
        actionIndex = 0
        deviceIndex = 0
        bt.start()
    }

    function moveFocus(dx, dy) {
        if (page === "prompt") {
            if ((dx !== 0 || dy !== 0) && bt.promptOptions.length > 0) {
                promptIndex = (promptIndex + ((dx !== 0 ? dx : dy) > 0 ? 1 : -1) + bt.promptOptions.length) % bt.promptOptions.length
            }
            return
        }
        if (page !== "main") return
        if (!onActions) {
            if (dx > 0) {
                onActions = true
            } else if (dy !== 0 && bt.devices.length > 0) {
                deviceIndex = Math.max(0, Math.min(bt.devices.length - 1, deviceIndex + (dy > 0 ? 1 : -1)))
            }
        } else {
            if (dx < 0 && actionIndex % 3 === 0) {
                onActions = false
            } else if (dx !== 0) {
                actionIndex = Math.max(0, Math.min(actionSpecs.length - 1, actionIndex + (dx > 0 ? 1 : -1)))
            } else if (dy !== 0) {
                actionIndex = Math.max(0, Math.min(actionSpecs.length - 1, actionIndex + (dy > 0 ? 3 : -3)))
            }
        }
    }

    function runActionSpec(spec) {
        if (spec.id === "back") {
            closed()
            return
        }
        bt.runAction(spec.id, deviceIndex)
    }

    function activateFocused() {
        if (page === "prompt") {
            if (promptIndex >= 0 && promptIndex < bt.promptOptions.length) {
                bt.acceptPrompt(bt.promptOptions[promptIndex])
            }
            page = "main"
            return
        }
        if (page === "info") {
            page = "main"
            return
        }
        if (!onActions) {
            onActions = true
            return
        }
        runActionSpec(actionSpecs[actionIndex])
    }

    function goBack() {
        if (page === "prompt") {
            bt.cancelPrompt()
            page = "main"
        } else if (page === "info") {
            page = "main"
        } else if (onActions) {
            onActions = false
        } else {
            closed()
        }
    }

    BluetoothController {
        id: bt
        objectName: "bluetoothController"
        onInfoChanged: {
            if (bt.infoTitle.length > 0) {
                root.page = "info"
            }
        }
        onPromptChanged: {
            if (bt.promptOptions.length > 0) {
                root.promptIndex = 0
                root.page = "prompt"
            } else if (root.page === "prompt") {
                root.page = "main"
            }
        }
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
            text: "MEDIA  /  BLUETOOTH"
            color: "#8fa2bf"
            font.pixelSize: px(15)
            font.letterSpacing: 1.2
        }

        Text {
            text: root.page === "info" ? bt.infoTitle : (root.page === "prompt" ? bt.promptTitle : "Bluetooth")
            color: "#f6f7fb"
            font.pixelSize: px(36)
            font.bold: true
        }

        Text {
            visible: root.page === "main"
            text: bt.statusText
            color: "#a9b3c5"
            font.pixelSize: px(18)
        }

        // Main view
        Row {
            visible: root.page === "main"
            width: parent.width
            height: Math.max(px(220), root.height - px(260))
            spacing: px(24)

            // Devices list
            Flickable {
                width: Math.floor(parent.width * 0.52)
                height: parent.height
                contentHeight: devCol.implicitHeight
                clip: true

                Column {
                    id: devCol
                    width: parent.width
                    spacing: px(8)

                    Repeater {
                        model: bt.devices

                        Rectangle {
                            required property int index
                            required property var modelData
                            readonly property bool focused: !root.onActions && root.deviceIndex === index

                            width: parent.width
                            height: px(58)
                            radius: px(12)
                            color: focused ? root.activeFillColor : "#1b2330"
                            border.width: focused ? px(3) : px(1)
                            border.color: focused ? root.accentColor : "#303b4f"

                            Column {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.margins: px(14)

                                Text {
                                    text: modelData.name
                                    color: "#f7f8fc"
                                    font.pixelSize: px(18)
                                    elide: Text.ElideRight
                                }
                                Text {
                                    visible: modelData.flags.length > 0
                                    text: modelData.flags
                                    color: "#a9b3c5"
                                    font.pixelSize: px(14)
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    root.onActions = false
                                    root.deviceIndex = index
                                }
                            }
                        }
                    }

                    Text {
                        visible: bt.devices.length === 0
                        text: "No hay dispositivos detectados."
                        color: "#a9b3c5"
                        font.pixelSize: px(18)
                    }
                }
            }

            // Action grid
            Grid {
                width: parent.width - Math.floor(parent.width * 0.52) - px(24)
                columns: 3
                spacing: px(10)

                Repeater {
                    model: root.actionSpecs

                    Rectangle {
                        required property int index
                        required property var modelData
                        readonly property bool focused: root.onActions && root.actionIndex === index
                        readonly property bool disabled: modelData.needsDevice && bt.devices.length === 0

                        width: Math.max(px(120), Math.floor((parent.width - 2 * px(10)) / 3))
                        height: px(58)
                        radius: px(12)
                        opacity: disabled ? 0.45 : 1.0
                        color: focused ? root.activeFillColor : "#1f2836"
                        border.width: focused ? px(3) : px(1)
                        border.color: focused ? root.accentColor : "#3a4659"

                        Text {
                            anchors.centerIn: parent
                            width: parent.width - px(12)
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: modelData.label
                            color: "#ffffff"
                            font.pixelSize: px(16)
                        }

                        MouseArea {
                            anchors.fill: parent
                            enabled: !disabled
                            onClicked: {
                                root.onActions = true
                                root.actionIndex = index
                                root.runActionSpec(modelData)
                            }
                        }
                    }
                }
            }
        }

        // Info view
        Column {
            visible: root.page === "info"
            spacing: px(8)

            Repeater {
                model: bt.infoLines

                Text {
                    required property string modelData
                    text: modelData
                    color: "#dce3ef"
                    font.pixelSize: px(18)
                }
            }
        }

        // Prompt view
        Row {
            visible: root.page === "prompt"
            spacing: px(16)

            Repeater {
                model: bt.promptOptions

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.promptIndex === index

                    width: px(200)
                    height: px(58)
                    radius: px(12)
                    color: focused ? root.activeFillColor : "#1f2836"
                    border.width: focused ? px(3) : px(2)
                    border.color: focused ? root.accentColor : "#3a4659"

                    Text {
                        anchors.centerIn: parent
                        text: modelData
                        color: "#ffffff"
                        font.pixelSize: px(19)
                    }

                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            root.promptIndex = index
                            root.activateFocused()
                        }
                    }
                }
            }
        }

        Text {
            text: "↑ ↓ / DISPOSITIVOS   ·   → / ACCIONES   ·   A / ABRIR   ·   B / VOLVER"
            color: "#9aa6b8"
            font.pixelSize: px(15)
        }
    }
}
