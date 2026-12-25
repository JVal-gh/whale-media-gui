import QtQuick
import Whale.Overlays 1.0

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.04, 0.06, 0.09, 0.96)

    property string page: "list" // "list" | "editor" | "browser" | "confirm_delete" | "save_problem" | "icon_picker" | "keyboard"
    property int listIndex: 0
    property int actionIndex: 0
    property int editorIndex: 0
    property int browserIndex: 0
    property string editingField: ""
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)
    property alias controller: mgr

    signal saveRequested(var items)
    signal reloadRequested()
    signal closed()

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function loadTiles(items) {
        mgr.loadTiles(items)
        listIndex = 0
        page = "list"
    }

    function showSaveProblem(title, detail, canReload) {
        mgr.showSaveProblem(title, detail, Boolean(canReload))
        page = "save_problem"
    }

    function openFieldEditor(field, title) {
        if (field === "icon") {
            page = "icon_picker"
            return
        }
        editingField = field
        inlineKeyboard.open(String(mgr.draft[field] || ""), title)
        page = "keyboard"
    }

    function moveFocus(dx, dy) {
        if (page === "icon_picker") {
            inlineIconPicker.moveFocus(dx, dy)
            return
        }
        if (page === "keyboard") {
            inlineKeyboard.moveFocus(dx, dy)
            return
        }
        if (page === "list") {
            if (dy !== 0 && mgr.tiles.length > 0) {
                listIndex = Math.max(0, Math.min(mgr.tiles.length - 1, listIndex + (dy > 0 ? 1 : -1)))
            }
            if (dx !== 0) {
                actionIndex = Math.max(0, Math.min(4, actionIndex + (dx > 0 ? 1 : -1)))
            }
            return
        }
        if (page === "editor") {
            var delta = dy !== 0 ? dy : dx
            if (delta !== 0) {
                editorIndex = Math.max(0, Math.min(9, editorIndex + (delta > 0 ? 1 : -1)))
            }
            return
        }
        if (page === "browser") {
            if (dy !== 0 && mgr.fileEntries.length > 0) {
                browserIndex = Math.max(0, Math.min(mgr.fileEntries.length - 1, browserIndex + (dy > 0 ? 1 : -1)))
            }
        }
    }

    function activateFocused() {
        if (page === "icon_picker") {
            inlineIconPicker.activateFocused()
            return
        }
        if (page === "keyboard") {
            inlineKeyboard.activateFocused()
            return
        }
        if (page === "list") {
            if (actionIndex === 0) {
                mgr.startAdd()
                editorIndex = 0
                page = "editor"
            } else if (actionIndex === 1) {
                if (mgr.startEdit(listIndex)) {
                    editorIndex = 0
                    page = "editor"
                }
            } else if (actionIndex === 2) {
                if (!mgr.isLocked(listIndex) && mgr.tiles.length > 1) {
                    page = "confirm_delete"
                }
            } else if (actionIndex === 3) {
                mgr.requestSave()
            } else {
                closed()
            }
            return
        }
        if (page === "editor") {
            if (editorIndex === 0) openFieldEditor("name", "Nombre")
            else if (editorIndex === 1) openFieldEditor("description", "Descripción")
            else if (editorIndex === 2) openFieldEditor("icon", "Icono")
            else if (editorIndex === 3) openFieldEditor("value", "Comando o ejecutable")
            else if (editorIndex === 4) mgr.toggleDraftType()
            else if (editorIndex === 5) {
                mgr.openBrowser("")
                browserIndex = 0
                page = "browser"
            } else if (editorIndex === 6) {
                mgr.setDraftFlag("background", !Boolean(mgr.draft.background))
            } else if (editorIndex === 7) {
                mgr.setDraftFlag("kiosk", !Boolean(mgr.draft.kiosk))
            } else if (editorIndex === 8) {
                if (mgr.saveDraft()) {
                    page = "list"
                }
            } else {
                page = "list"
            }
            return
        }
        if (page === "browser") {
            if (mgr.openBrowserEntry(browserIndex)) {
                page = "editor"
            } else {
                browserIndex = 0
            }
            return
        }
        if (page === "confirm_delete") {
            mgr.deleteTile(listIndex)
            listIndex = Math.max(0, Math.min(mgr.tiles.length - 1, listIndex))
            page = "list"
            return
        }
        if (page === "save_problem") {
            page = "list"
        }
    }

    function goBack() {
        if (page === "icon_picker") {
            page = "editor"
        } else if (page === "keyboard") {
            page = "editor"
        } else if (page === "browser") {
            page = "editor"
        } else if (page === "editor" || page === "confirm_delete" || page === "save_problem") {
            page = "list"
        } else {
            closed()
        }
    }

    TileManagerController {
        id: mgr
        objectName: "tileManagerController"
        onSaveRequested: items => root.saveRequested(items)
        onReloadRequested: root.reloadRequested()
    }

    Keys.onPressed: event => {
        if (page === "icon_picker" || page === "keyboard") {
            return
        }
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

    // List / Editor / Browser / Confirm / Problem container
    Column {
        visible: root.page !== "icon_picker" && root.page !== "keyboard"
        anchors.fill: parent
        anchors.leftMargin: px(64)
        anchors.rightMargin: px(64)
        anchors.topMargin: px(44)
        anchors.bottomMargin: px(34)
        spacing: px(16)

        Text {
            text: "MEDIA  /  GESTIONAR TILES"
            color: "#8fa2bf"
            font.pixelSize: px(15)
            font.letterSpacing: 1.2
        }

        Text {
            text: root.page === "editor"
                  ? "Editar tile"
                  : (root.page === "browser"
                     ? "Explorar archivos"
                     : (root.page === "confirm_delete"
                        ? "Eliminar tile"
                        : (root.page === "save_problem" ? mgr.problemTitle : "Gestionar tiles")))
            color: "#f6f7fb"
            font.pixelSize: px(36)
            font.bold: true
        }

        // LIST PAGE
        Column {
            visible: root.page === "list"
            width: parent.width
            spacing: px(14)

            Flickable {
                width: parent.width
                height: Math.max(px(180), root.height - px(280))
                contentHeight: tileCol.implicitHeight
                clip: true

                Column {
                    id: tileCol
                    width: parent.width
                    spacing: px(8)

                    Repeater {
                        model: mgr.tiles

                        Rectangle {
                            required property int index
                            required property var modelData
                            readonly property bool selected: root.listIndex === index

                            width: parent.width
                            height: px(58)
                            radius: px(12)
                            color: selected ? "#252f43" : "#1b2330"
                            border.width: selected ? px(3) : px(1)
                            border.color: selected ? root.accentColor : "#303b4f"

                            Row {
                                anchors.fill: parent
                                anchors.leftMargin: px(18)
                                anchors.rightMargin: px(18)
                                spacing: px(14)

                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.iconLabel || "▣"
                                    color: root.accentColor
                                    font.pixelSize: px(20)
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.name + (modelData.locked ? "  ·  Protegido" : "")
                                    color: "#f7f8fc"
                                    font.pixelSize: px(19)
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                onClicked: root.listIndex = index
                            }
                        }
                    }
                }
            }

            Row {
                spacing: px(12)

                Repeater {
                    model: ["Añadir", "Editar", "Eliminar", "Guardar cambios", "Cancelar"]

                    Rectangle {
                        required property int index
                        required property string modelData
                        readonly property bool focused: root.actionIndex === index

                        height: px(52)
                        width: actionLabel.implicitWidth + px(36)
                        radius: px(12)
                        color: focused ? root.activeFillColor : "#202a3a"
                        border.width: focused ? px(3) : px(1)
                        border.color: focused ? root.accentColor : "#3a4659"

                        Text {
                            id: actionLabel
                            anchors.centerIn: parent
                            text: modelData
                            color: "#ffffff"
                            font.pixelSize: px(18)
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                root.actionIndex = index
                                root.activateFocused()
                            }
                        }
                    }
                }
            }
        }

        // EDITOR PAGE
        Column {
            visible: root.page === "editor"
            width: Math.min(parent.width, px(920))
            spacing: px(10)

            Repeater {
                model: [
                    "Nombre  ·  " + (mgr.draft.name || ""),
                    "Descripción  ·  " + (mgr.draft.description || ""),
                    "Icono  ·  " + (mgr.draft.icon || "▣"),
                    "Acción  ·  " + (mgr.draft.value || ""),
                    "Tipo  ·  " + (mgr.draft.type || "command"),
                    "Explorar ejecutables",
                    (mgr.draft.background ? "☑  " : "☐  ") + "Mantener Media Center de fondo",
                    (mgr.draft.kiosk ? "☑  " : "☐  ") + "Kiosco web (WPE/Cog)",
                    "Aceptar",
                    "Cancelar"
                ]

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.editorIndex === index

                    width: parent.width
                    height: px(48)
                    radius: px(10)
                    color: focused ? root.activeFillColor : "#1c2432"
                    border.width: focused ? px(3) : px(1)
                    border.color: focused ? root.accentColor : "#303b4f"

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        anchors.leftMargin: px(16)
                        text: modelData
                        color: "#ffffff"
                        font.pixelSize: px(18)
                    }

                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            root.editorIndex = index
                            root.activateFocused()
                        }
                    }
                }
            }

            Text {
                visible: mgr.commandError.length > 0
                width: parent.width
                wrapMode: Text.Wrap
                text: mgr.commandError
                color: "#ff8585"
                font.pixelSize: px(17)
            }
        }

        // BROWSER PAGE
        Column {
            visible: root.page === "browser"
            width: parent.width
            spacing: px(12)

            Text {
                text: mgr.currentDirectory
                color: "#a9b3c5"
                font.pixelSize: px(17)
            }

            Flickable {
                width: parent.width
                height: Math.max(px(180), root.height - px(280))
                contentHeight: fileCol.implicitHeight
                clip: true

                Column {
                    id: fileCol
                    width: parent.width
                    spacing: px(6)

                    Repeater {
                        model: mgr.fileEntries

                        Rectangle {
                            required property int index
                            required property var modelData
                            readonly property bool focused: root.browserIndex === index

                            width: parent.width
                            height: px(46)
                            radius: px(10)
                            color: focused ? root.activeFillColor : "#1b2330"
                            border.width: focused ? px(2) : px(1)
                            border.color: focused ? root.accentColor : "#303b4f"

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.leftMargin: px(16)
                                text: (modelData.isDir ? "▣  " : "▸  ") + modelData.name
                                color: "#f6f7fb"
                                font.pixelSize: px(18)
                            }

                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    root.browserIndex = index
                                    root.activateFocused()
                                }
                            }
                        }
                    }
                }
            }
        }

        // CONFIRM DELETE PAGE
        Column {
            visible: root.page === "confirm_delete"
            spacing: px(16)

            Text {
                text: "¿Quieres eliminar el tile seleccionado?"
                color: "#dce3ef"
                font.pixelSize: px(22)
            }

            Row {
                spacing: px(14)

                Rectangle {
                    width: px(180)
                    height: px(54)
                    radius: px(12)
                    color: "#252f43"
                    border.width: px(2)
                    border.color: root.accentColor
                    Text { anchors.centerIn: parent; text: "Cancelar"; color: "white"; font.pixelSize: px(18) }
                    MouseArea { anchors.fill: parent; onClicked: root.page = "list" }
                }

                Rectangle {
                    width: px(180)
                    height: px(54)
                    radius: px(12)
                    color: "#5b2a2a"
                    border.width: px(2)
                    border.color: "#ff6b6b"
                    Text { anchors.centerIn: parent; text: "Eliminar"; color: "white"; font.pixelSize: px(18) }
                    MouseArea { anchors.fill: parent; onClicked: root.activateFocused() }
                }
            }
        }

        // SAVE PROBLEM PAGE
        Column {
            visible: root.page === "save_problem"
            spacing: px(16)

            Text {
                width: Math.min(parent.width, px(900))
                wrapMode: Text.Wrap
                text: mgr.problemDetail
                color: "#dce3ef"
                font.pixelSize: px(20)
            }

            Row {
                spacing: px(14)

                Rectangle {
                    width: px(260)
                    height: px(54)
                    radius: px(12)
                    color: "#252f43"
                    border.width: px(2)
                    border.color: root.accentColor
                    Text { anchors.centerIn: parent; text: "Volver a mis cambios"; color: "white"; font.pixelSize: px(18) }
                    MouseArea { anchors.fill: parent; onClicked: root.page = "list" }
                }

                Rectangle {
                    visible: mgr.canReloadOnProblem
                    width: px(260)
                    height: px(54)
                    radius: px(12)
                    color: "#3a2d2d"
                    border.width: px(2)
                    border.color: "#ffd36b"
                    Text { anchors.centerIn: parent; text: "Descartar y recargar"; color: "white"; font.pixelSize: px(18) }
                    MouseArea { anchors.fill: parent; onClicked: mgr.requestReload() }
                }
            }
        }
    }

    IconPickerOverlay {
        id: inlineIconPicker
        anchors.fill: parent
        visible: root.page === "icon_picker"
        scaleFactor: root.scaleFactor
        accentColor: root.accentColor
        onIconSelected: icon => {
            mgr.setDraftField("icon", icon)
            root.page = "editor"
        }
        onCancelled: root.page = "editor"
    }

    TextKeyboardOverlay {
        id: inlineKeyboard
        anchors.fill: parent
        visible: root.page === "keyboard"
        scaleFactor: root.scaleFactor
        accentColor: root.accentColor
        onAccepted: value => {
            if (root.editingField.length > 0) {
                mgr.setDraftField(root.editingField, value)
            }
            root.page = "editor"
        }
        onCancelled: root.page = "editor"
    }
}
