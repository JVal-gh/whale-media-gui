import QtQuick
import Whale.Overlays 1.0

Rectangle {
    id: root
    focus: true
    color: Qt.rgba(0.05, 0.07, 0.10, 0.96)

    property string page: "options"
    property int optionsIndex: 0
    property int interfaceIndex: 0
    property int listIndex: 0
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property alias controller: opts

    signal closed()
    signal themeApplied(string themeId)
    signal languageApplied(string lang)
    signal accentApplied(string colorHex)
    signal backgroundApplied(string mode, string path)
    signal resyncRequested()
    signal volumeConfigRequested()
    signal failsafeToggled()

    readonly property var optionItems: [
        { id: "interface", icon: "◈", title: "Interfaz", desc: "Temas y color de acento" },
        { id: "resync", icon: "⌁", title: "Mando XBOX", desc: "Resincronizar o cambiar mando" },
        { id: "storage", icon: "▣", title: "Discos", desc: "Configura el indicador de espacio" },
        { id: "mapping", icon: "✥", title: "Mapeo", desc: "Consultar controles de escritorio" },
        { id: "volume", icon: "▣", title: "Volumen de automontaje", desc: "Configura el montaje automático" },
        { id: "language", icon: "◎", title: "Idioma", desc: "Selecciona el idioma de la interfaz" },
        { id: "about", icon: "?", title: "Acerca de", desc: "Información de Whale Media GUI" },
        { id: "failsafe", icon: "↻", title: opts.x11Failsafe ? "Volver a Whale" : "Modo seguro X11", desc: opts.x11Failsafe ? "Volver al modo original" : "Forzar el modo X11-Fallback" },
        { id: "screen_sleep", icon: "☽", title: "Pantalla", desc: "Apagado automático de pantalla" },
        { id: "keyboard", icon: "⌨", title: "Teclado", desc: "Comportamiento del teclado en pantalla" }
    ]

    readonly property var interfaceItems: [
        { id: "themes", icon: "◈", title: "Temas", desc: "Selecciona el tema de la interfaz" },
        { id: "accent", icon: "◉", title: "Color de acento", desc: "Personaliza el color de la interfaz" },
        { id: "background", icon: "◉", title: "Fondo", desc: "Personaliza el fondo de la interfaz" },
        { id: "hw_accel", icon: opts.hardwareAcceleration ? "☑" : "☐", title: "Aceleración por hardware", desc: opts.rendererLabel },
        { id: "kiosk_overlay", icon: opts.kioskOverlayControls ? "☑" : "☐", title: "Menú flotante WebKit/Cog", desc: "Teclado y menú en pantalla" }
    ]

    readonly property var backgroundModes: [
        { id: "none", label: "Sin fondo" },
        { id: "particles", label: "Partículas" },
        { id: "image", label: "Imagen" },
        { id: "system", label: "Fondo del sistema" },
        { id: "particles_prerender", label: "Partículas prerender" }
    ]

    readonly property var themeItems: [
        { id: "classic", label: "Classic  ·  La interfaz de inicio actual" },
        { id: "carousel", label: "Carrusel  ·  Navegación por una cinta horizontal" }
    ]

    readonly property var languageItems: [
        { id: "es", label: "Español" },
        { id: "en", label: "Inglés" }
    ]

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function openPage(targetPage) {
        page = targetPage
        listIndex = 0
        if (targetPage === "themes") {
            listIndex = opts.activeTheme === "carousel" ? 1 : 0
        } else if (targetPage === "language") {
            listIndex = opts.language === "en" ? 1 : 0
        } else if (targetPage === "accent") {
            var idx = opts.accentSwatches.indexOf(opts.accentColor)
            listIndex = idx >= 0 ? idx : 0
        } else if (targetPage === "background") {
            for (var i = 0; i < backgroundModes.length; ++i) {
                if (backgroundModes[i].id === opts.backgroundMode) {
                    listIndex = i
                    break
                }
            }
        } else if (targetPage === "screen_sleep") {
            for (var j = 0; j < opts.screenSleepOptions.length; ++j) {
                if (opts.screenSleepOptions[j].minutes === opts.screenSleepMinutes) {
                    listIndex = j
                    break
                }
            }
        } else if (targetPage === "storage") {
            opts.refreshMounts()
        } else if (targetPage === "mapping") {
            opts.refreshMapping()
        }
    }

    function pageTitle() {
        switch (page) {
        case "interface": return "Interfaz"
        case "themes": return "Temas"
        case "accent": return "Color de acento"
        case "background": return "Fondo"
        case "language": return "Idioma"
        case "screen_sleep": return "Pantalla"
        case "keyboard": return "Teclado"
        case "mapping": return "Mapeo del mando"
        case "storage": return "Almacenamiento"
        case "about": return "Whale Media GUI"
        default: return "Opciones"
        }
    }

    function activateOption(index) {
        optionsIndex = index
        var id = optionItems[index].id
        if (id === "resync") {
            resyncRequested()
        } else if (id === "volume") {
            volumeConfigRequested()
        } else if (id === "failsafe") {
            failsafeToggled()
        } else {
            openPage(id)
        }
    }

    function activateInterface(index) {
        interfaceIndex = index
        var id = interfaceItems[index].id
        if (id === "hw_accel") {
            opts.setHardwareAcceleration(!opts.hardwareAcceleration)
        } else if (id === "kiosk_overlay") {
            opts.setKioskOverlayControls(!opts.kioskOverlayControls)
        } else {
            openPage(id)
        }
    }

    function currentListCount() {
        if (page === "themes") return themeItems.length
        if (page === "language") return languageItems.length
        if (page === "accent") return opts.accentSwatches.length
        if (page === "background") return backgroundModes.length
        if (page === "screen_sleep") return opts.screenSleepOptions.length + 1
        if (page === "storage") return opts.mountPoints.length + 2
        if (page === "mapping") return opts.mappingEntries.length
        return 0
    }

    function moveFocus(dx, dy) {
        if (page === "options") {
            var row = Math.floor(optionsIndex / 4)
            var col = optionsIndex % 4
            var maxRow = Math.floor((optionItems.length - 1) / 4)
            if (dy !== 0) row = Math.max(0, Math.min(maxRow, row + (dy > 0 ? 1 : -1)))
            if (dx !== 0) col = Math.max(0, Math.min(3, col + (dx > 0 ? 1 : -1)))
            optionsIndex = Math.min(optionItems.length - 1, row * 4 + col)
            return
        }
        if (page === "interface") {
            var deltaI = dx !== 0 ? dx : dy
            interfaceIndex = Math.max(0, Math.min(interfaceItems.length - 1, interfaceIndex + (deltaI > 0 ? 1 : -1)))
            return
        }
        var count = currentListCount()
        if (count > 0 && (dx !== 0 || dy !== 0)) {
            var delta = dy !== 0 ? dy : dx
            listIndex = Math.max(0, Math.min(count - 1, listIndex + (delta > 0 ? 1 : -1)))
        }
    }

    function activateFocused() {
        if (page === "options") {
            activateOption(optionsIndex)
        } else if (page === "interface") {
            activateInterface(interfaceIndex)
        } else if (page === "themes") {
            opts.applyTheme(themeItems[listIndex].id)
        } else if (page === "language") {
            opts.applyLanguage(languageItems[listIndex].id)
        } else if (page === "accent") {
            opts.applyAccent(opts.accentSwatches[listIndex])
        } else if (page === "background") {
            opts.applyBackground(backgroundModes[listIndex].id, opts.backgroundImage)
        } else if (page === "screen_sleep") {
            if (listIndex < opts.screenSleepOptions.length) {
                opts.applyScreenSleep(opts.screenSleepOptions[listIndex].minutes)
            } else {
                opts.setDrmWakeReset(!opts.drmWakeReset)
            }
        } else if (page === "keyboard") {
            opts.setKeyboardCloseOnAccept(!opts.keyboardCloseOnAccept)
        } else if (page === "storage") {
            var mountCount = opts.mountPoints.length
            if (listIndex === mountCount) {
                opts.saveStorage(opts.storagePath, !opts.storageVisible)
            } else if (listIndex === mountCount + 1) {
                opts.saveStorage(opts.storagePath, opts.storageVisible)
                page = "options"
            } else if (mountCount > 0) {
                opts.saveStorage(opts.mountPoints[listIndex], opts.storageVisible)
            }
        } else if (page === "about" || page === "mapping") {
            goBack()
        }
    }

    function goBack() {
        if (page === "options") {
            closed()
        } else if (page === "themes" || page === "accent" || page === "background") {
            page = "interface"
        } else {
            page = "options"
        }
    }

    OptionsController {
        id: opts
        objectName: "optionsController"
        onThemeApplied: themeId => root.themeApplied(themeId)
        onLanguageApplied: lang => root.languageApplied(lang)
        onAccentApplied: colorHex => root.accentApplied(colorHex)
        onBackgroundApplied: (mode, path) => root.backgroundApplied(mode, path)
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
        spacing: px(20)

        Text {
            text: root.page === "options" ? "MEDIA  /  OPCIONES" : ("MEDIA  /  OPCIONES  /  " + root.pageTitle().toUpperCase())
            color: "#8fa2bf"
            font.pixelSize: px(15)
            font.letterSpacing: 1.2
        }

        Text {
            text: root.pageTitle()
            color: "#f6f7fb"
            font.pixelSize: px(40)
            font.bold: true
        }

        // Main options grid (4 columns)
        Grid {
            visible: root.page === "options"
            columns: 4
            spacing: px(16)

            Repeater {
                model: root.optionItems

                Rectangle {
                    required property int index
                    required property var modelData
                    readonly property bool focused: root.optionsIndex === index

                    width: px(260)
                    height: px(150)
                    radius: px(18)
                    color: focused ? "#252f43" : Qt.rgba(57 / 255, 68 / 255, 84 / 255, 163 / 255)
                    border.width: focused ? px(4) : px(2)
                    border.color: focused ? root.accentColor : "#30394a"

                    Column {
                        anchors.fill: parent
                        anchors.margins: px(18)
                        spacing: px(6)

                        Text {
                            text: modelData.icon
                            color: focused ? root.accentColor : "#cdd6e4"
                            font.pixelSize: px(28)
                        }
                        Text {
                            width: parent.width
                            text: modelData.title
                            color: "#ffffff"
                            font.pixelSize: px(20)
                            font.bold: true
                            elide: Text.ElideRight
                        }
                        Text {
                            width: parent.width
                            text: modelData.desc
                            color: "#a9b3c5"
                            font.pixelSize: px(14)
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.optionsIndex = index
                        onClicked: root.activateOption(index)
                    }
                }
            }
        }

        // Interface page
        Column {
            visible: root.page === "interface"
            width: Math.min(parent.width, px(860))
            spacing: px(12)

            Repeater {
                model: root.interfaceItems

                Rectangle {
                    required property int index
                    required property var modelData
                    readonly property bool focused: root.interfaceIndex === index

                    width: parent.width
                    height: px(74)
                    radius: px(14)
                    color: focused ? "#252f43" : "#1f2836"
                    border.width: focused ? px(3) : px(2)
                    border.color: focused ? root.accentColor : "#30394a"

                    Row {
                        anchors.fill: parent
                        anchors.leftMargin: px(20)
                        anchors.rightMargin: px(20)
                        spacing: px(16)

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.icon
                            color: root.accentColor
                            font.pixelSize: px(24)
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            Text {
                                text: modelData.title
                                color: "#ffffff"
                                font.pixelSize: px(20)
                                font.bold: true
                            }
                            Text {
                                text: modelData.desc
                                color: "#a9b3c5"
                                font.pixelSize: px(14)
                            }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.interfaceIndex = index
                        onClicked: root.activateInterface(index)
                    }
                }
            }
        }

        // Themes / Language / Background list
        Column {
            visible: root.page === "themes" || root.page === "language" || root.page === "background"
            width: Math.min(parent.width, px(860))
            spacing: px(12)

            Repeater {
                model: root.page === "themes"
                       ? root.themeItems
                       : (root.page === "language" ? root.languageItems : root.backgroundModes)

                Rectangle {
                    required property int index
                    required property var modelData
                    readonly property bool focused: root.listIndex === index
                    readonly property bool active: (root.page === "themes" && opts.activeTheme === modelData.id)
                                                   || (root.page === "language" && opts.language === modelData.id)
                                                   || (root.page === "background" && opts.backgroundMode === modelData.id)

                    width: parent.width
                    height: px(64)
                    radius: px(14)
                    color: focused ? "#252f43" : (active ? "#203048" : "#1f2836")
                    border.width: focused ? px(3) : px(2)
                    border.color: focused ? root.accentColor : (active ? "#5c7bb8" : "#30394a")

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        anchors.leftMargin: px(20)
                        text: (active ? "●  " : "") + modelData.label
                        color: "#ffffff"
                        font.pixelSize: px(20)
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.listIndex = index
                        onClicked: {
                            root.listIndex = index
                            root.activateFocused()
                        }
                    }
                }
            }
        }

        // Accent color swatches
        Flow {
            visible: root.page === "accent"
            width: Math.min(parent.width, px(860))
            spacing: px(14)

            Repeater {
                model: opts.accentSwatches

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.listIndex === index

                    width: px(96)
                    height: px(96)
                    radius: px(14)
                    color: modelData
                    border.width: focused ? px(5) : (opts.accentColor === modelData ? px(3) : px(1))
                    border.color: focused ? "#ffffff" : "#1a2230"

                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            root.listIndex = index
                            opts.applyAccent(modelData)
                        }
                    }
                }
            }
        }

        // Screen sleep page
        Column {
            visible: root.page === "screen_sleep"
            width: Math.min(parent.width, px(860))
            spacing: px(10)

            Repeater {
                model: opts.screenSleepOptions

                Rectangle {
                    required property int index
                    required property var modelData
                    readonly property bool focused: root.listIndex === index
                    readonly property bool active: opts.screenSleepMinutes === modelData.minutes

                    width: parent.width
                    height: px(56)
                    radius: px(12)
                    color: focused ? "#252f43" : "#1f2836"
                    border.width: focused ? px(3) : px(2)
                    border.color: focused ? root.accentColor : (active ? "#5c7bb8" : "#30394a")

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        anchors.leftMargin: px(20)
                        text: (active ? "●  " : "") + modelData.label
                        color: "#ffffff"
                        font.pixelSize: px(19)
                    }
                }
            }

            Rectangle {
                readonly property bool focused: root.listIndex === opts.screenSleepOptions.length
                width: parent.width
                height: px(56)
                radius: px(12)
                color: focused ? "#252f43" : "#1f2836"
                border.width: focused ? px(3) : px(2)
                border.color: focused ? root.accentColor : "#30394a"

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.leftMargin: px(20)
                    text: (opts.drmWakeReset ? "☑  " : "☐  ") + "Recuperación DRM (HDMI 2.0) al despertar"
                    color: "#ffffff"
                    font.pixelSize: px(19)
                }
            }
        }

        // Keyboard page
        Rectangle {
            visible: root.page === "keyboard"
            width: Math.min(parent.width, px(860))
            height: px(68)
            radius: px(14)
            color: "#252f43"
            border.width: px(3)
            border.color: root.accentColor

            Text {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: px(20)
                text: (opts.keyboardCloseOnAccept ? "☑  " : "☐  ") + "Cerrar el teclado automáticamente al pulsar Aceptar"
                color: "#ffffff"
                font.pixelSize: px(20)
            }

            MouseArea {
                anchors.fill: parent
                onClicked: opts.setKeyboardCloseOnAccept(!opts.keyboardCloseOnAccept)
            }
        }

        // Mapping page
        Column {
            visible: root.page === "mapping"
            width: Math.min(parent.width, px(920))
            spacing: px(8)

            Repeater {
                model: opts.mappingEntries

                Text {
                    required property var modelData
                    text: modelData.control + "   ·   " + modelData.description
                    color: "#dce3ef"
                    font.pixelSize: px(18)
                }
            }
        }

        // Storage page
        Column {
            visible: root.page === "storage"
            width: Math.min(parent.width, px(860))
            spacing: px(10)

            Repeater {
                model: opts.mountPoints

                Rectangle {
                    required property int index
                    required property string modelData
                    readonly property bool focused: root.listIndex === index

                    width: parent.width
                    height: px(48)
                    radius: px(10)
                    color: focused ? "#252f43" : "#1f2836"
                    border.width: focused ? px(3) : px(1)
                    border.color: focused ? root.accentColor : "#30394a"

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        anchors.leftMargin: px(16)
                        text: (opts.storagePath === modelData ? "●  " : "") + modelData
                        color: "#ffffff"
                        font.pixelSize: px(18)
                    }
                }
            }

            Text {
                visible: opts.mountPoints.length === 0
                text: "No se han detectado puntos de montaje."
                color: "#a9b3c5"
                font.pixelSize: px(18)
            }

            Text {
                text: (opts.storageVisible ? "☑  " : "☐  ") + "Visible en menú"
                color: root.listIndex === opts.mountPoints.length ? root.accentColor : "#ffffff"
                font.pixelSize: px(19)
            }

            Text {
                text: "[ Guardar ]"
                color: root.listIndex === opts.mountPoints.length + 1 ? root.accentColor : "#dce3ef"
                font.pixelSize: px(19)
                font.bold: true
            }
        }

        // About page
        Column {
            visible: root.page === "about"
            width: Math.min(parent.width, px(920))
            spacing: px(10)

            Text { text: "Versión: 0.0.14.1"; color: "#f7f8fc"; font.pixelSize: px(22) }
            Text { text: "Creador: JVal-gh · Colaboración: Codex, Claude y Gemini/Antigravity"; color: "#dce3ef"; font.pixelSize: px(20) }
            Text { text: "Licencia: GPLv3"; color: "#dce3ef"; font.pixelSize: px(20) }
            Text { text: "Dependencias: Python 3.11+, PySide6, evdev, XFCE, BlueZ, systemd"; color: "#a9b3c5"; font.pixelSize: px(18) }
        }

        Text {
            text: "◀ ▶ ▲ ▼ / NAVEGAR   ·   A / ABRIR O APLICAR   ·   B / VOLVER"
            color: "#9aa6b8"
            font.pixelSize: px(15)
        }
    }
}
