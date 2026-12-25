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
    property int colorBlock: 0
    property bool colorEditing: false
    property int colorFocus: 0
    property int paletteSelected: -1
    property int rgbIndex: 0
    property string draftHex: "#91ADFF"
    property string draftR: "145"
    property string draftG: "173"
    property string draftB: "255"
    property string colorError: ""
    property string colorSnapshot: ""
    property int snapshotPalette: -1
    property int particleFocusSide: 1
    property int prerenderConfirmIndex: 1
    property string updateConfirmMode: ""
    property int updateConfirmIndex: 1
    property int sudoFocusIndex: 1
    property string sudoDraftUser: ""
    property string sudoDraftPass: ""
    property string textKeyboardField: ""
    property real particleHoldDelta: 0.0
    property bool particleHoldInitial: true
    property bool _syncingColorFields: false
    property real scaleFactor: (typeof whale !== "undefined" && whale) ? whale.scaleFactor : 1.0
    property color accentColor: (typeof whale !== "undefined" && whale) ? whale.accentColor : "#91adff"
    property color activeFillColor: (typeof whale !== "undefined" && whale)
        ? whale.activeFillColor
        : Qt.rgba(root.accentColor.r * 0.35 + 0.12, root.accentColor.g * 0.35 + 0.14, root.accentColor.b * 0.35 + 0.18, 0.82)
    property alias controller: opts

    signal closed()
    signal themeApplied(string themeId)
    signal languageApplied(string lang)
    signal accentApplied(string colorHex)
    signal backgroundApplied(string mode, string path)
    signal particleScaleApplied(real scale)
    signal resyncRequested()
    signal volumeConfigRequested()
    signal failsafeToggled()
    signal logoutRequested()
    signal updateRestartRequested()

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
        { id: "keyboard", icon: "⌨", title: "Teclado", desc: "Comportamiento del teclado en pantalla" },
        { id: "updates", icon: "⇣", title: "Actualizaciones", desc: "Actualizar desde el repo o volver atrás" },
        { id: "logout", icon: "⇥", title: "Cerrar sesión", desc: "Cerrar la sesión del escritorio" }
    ]

    readonly property var interfaceItems: [
        { id: "themes", icon: "◈", title: "Temas", desc: "Selecciona el tema de la interfaz" },
        { id: "accent", icon: "◉", title: "Color de acento", desc: "Personaliza el color de la interfaz" },
        { id: "background", icon: "◉", title: "Fondo", desc: "Personaliza el fondo de la interfaz" },
        { id: "hw_accel", icon: opts.hardwareAcceleration ? "☑" : "☐", title: "Aceleración por hardware", desc: opts.rendererLabel },
        { id: "kiosk_overlay", icon: opts.kioskOverlayControls ? "☑" : "☐", title: "Menú flotante WebKit/Cog", desc: "Teclado y menú en pantalla" },
        { id: "show_network_identity", icon: opts.showNetworkIdentity ? "☑" : "☐", title: "Mostrar host e IP en inicio", desc: "Muestra el nombre del equipo y la IP en el menú principal" }
    ]

    readonly property var backgroundModes: [
        { id: "none", title: "Sin fondo", desc: "Fondo oscuro sólido sin animaciones", label: "Sin fondo" },
        { id: "particles", title: "Partículas", desc: "Partículas suaves en tiempo real", label: "Partículas" },
        { id: "image", title: "Imagen", desc: "Usa una imagen personalizada", label: "Imagen" },
        { id: "system", title: "Fondo del sistema", desc: "Muestra el fondo configurado en el escritorio", label: "Fondo del sistema" },
        { id: "particles_prerender", title: "Partículas prerender", desc: "Animación prerenderizada de menor consumo", label: "Partículas prerender" }
    ]

    readonly property var themeItems: [
        { id: "classic", title: "Classic", desc: "La interfaz de inicio actual en cuadrícula", label: "Classic  ·  La interfaz de inicio actual" },
        { id: "carousel", title: "Carrusel", desc: "Navegación fluida por una cinta horizontal", label: "Carrusel  ·  Navegación por una cinta horizontal" }
    ]

    readonly property var languageItems: [
        { id: "es", title: "Español", desc: "Interfaz y menús en español", label: "Español" },
        { id: "en", title: "Inglés", desc: "Interface and menus in English", label: "Inglés" }
    ]

    function px(value) {
        return Math.max(1, Math.round(value * scaleFactor))
    }

    function accentTint(alpha) {
        return Qt.rgba(root.accentColor.r, root.accentColor.g, root.accentColor.b, alpha)
    }

    function pageSubtitle() {
        switch (page) {
        case "interface": return "Ajusta el aspecto visual, el fondo y el comportamiento gráfico"
        case "themes": return "Elige cómo se organizan las aplicaciones en la pantalla principal"
        case "accent": return "Elige un tono de la paleta continua o introduce valores RGB / HEX"
        case "background": return "Selecciona el estilo de fondo detrás del menú"
        case "language": return "Selecciona el idioma de la interfaz"
        case "screen_sleep": return "Configura el tiempo de inactividad y la recuperación HDMI al despertar"
        case "keyboard": return "Configura el comportamiento del teclado en pantalla"
        case "mapping": return "Consulta la asignación actual de controles"
        case "storage": return "Selecciona el punto de montaje que quieres mostrar en el menú"
        case "updates": return "Comprueba nuevas versiones en el repositorio o revierte a la instalación anterior"
        case "about": return "Información de la aplicación y dependencias"
        default: return "Personaliza el centro multimedia"
        }
    }

    function setColorFields(value) {
        var rgb = opts.hexToRgb(value)
        if (rgb.length !== 3) {
            return false
        }
        _syncingColorFields = true
        colorError = ""
        draftHex = String(value).trim().toUpperCase()
        draftR = String(rgb[0])
        draftG = String(rgb[1])
        draftB = String(rgb[2])
        if (hexInput && hexInput.text !== draftHex) hexInput.text = draftHex
        if (rInput && rInput.text !== draftR) rInput.text = draftR
        if (gInput && gInput.text !== draftG) gInput.text = draftG
        if (bInput && bInput.text !== draftB) bInput.text = draftB
        _syncingColorFields = false
        return true
    }

    function previewHexColor(value) {
        if (_syncingColorFields) return
        var trimmed = String(value || "").trim()
        draftHex = trimmed
        var rgb = opts.hexToRgb(trimmed)
        if (rgb.length === 3) {
            _syncingColorFields = true
            colorError = ""
            draftR = String(rgb[0])
            draftG = String(rgb[1])
            draftB = String(rgb[2])
            if (rInput && rInput.text !== draftR) rInput.text = draftR
            if (gInput && gInput.text !== draftG) gInput.text = draftG
            if (bInput && bInput.text !== draftB) bInput.text = draftB
            _syncingColorFields = false
            opts.applyAccent(trimmed)
        }
    }

    function previewRgbColor() {
        if (_syncingColorFields) return
        var hex = opts.rgbToHex(draftR, draftG, draftB)
        if (hex !== "") {
            _syncingColorFields = true
            colorError = ""
            draftHex = hex
            if (hexInput && hexInput.text !== draftHex) hexInput.text = draftHex
            _syncingColorFields = false
            opts.applyAccent(hex)
        }
    }

    function syncHexColor() {
        var trimmed = String(draftHex || "").trim()
        if (opts.isValidHexColor(trimmed)) {
            setColorFields(trimmed)
            opts.applyAccent(trimmed)
            return true
        }
        colorError = "HEX inválido. Usa #RRGGBB."
        return false
    }

    function syncRgbColor() {
        var hex = opts.rgbToHex(draftR, draftG, draftB)
        if (hex !== "") {
            setColorFields(hex)
            opts.applyAccent(hex)
            return true
        }
        colorError = "RGB inválido. Usa valores de 0 a 255."
        return false
    }

    function useControllerKeyboard() {
        return typeof whale !== "undefined" && whale && Boolean(whale.controllerConnected)
    }

    function openFieldKeyboard(field, initialText, title) {
        textKeyboardField = field
        inlineKeyboard.open(String(initialText || ""), String(title || ""))
        inlineKeyboard.forceActiveFocus()
    }

    function focusRgbInput(idx) {
        rgbIndex = Math.max(0, Math.min(2, idx))
        if (useControllerKeyboard()) {
            root.forceActiveFocus()
            return
        }
        if (rgbIndex === 0 && rInput) rInput.forceActiveFocus()
        else if (rgbIndex === 1 && gInput) gInput.forceActiveFocus()
        else if (rgbIndex === 2 && bInput) bInput.forceActiveFocus()
    }

    function beginColorBlock(block, focusInput) {
        colorBlock = block
        colorEditing = true
        colorSnapshot = draftHex
        snapshotPalette = paletteSelected
        colorError = ""
        if (block === 0) {
            var nearest = opts.nearestAccentSwatch(draftHex)
            colorFocus = nearest
            paletteSelected = nearest
            listIndex = nearest
            if (focusInput !== false) root.forceActiveFocus()
        } else if (block === 1) {
            if (focusInput !== false) focusRgbInput(rgbIndex)
        } else if (block === 2) {
            if (focusInput !== false) {
                if (useControllerKeyboard()) {
                    openFieldKeyboard("hex", draftHex, "Color HEX (#RRGGBB)")
                } else if (hexInput) {
                    hexInput.forceActiveFocus()
                }
            }
        }
    }

    function finishColorBlock(cancel) {
        colorEditing = false
        var trimmed = String(draftHex || "").trim()
        if (colorError === "" && opts.isValidHexColor(trimmed)) {
            opts.applyAccent(trimmed)
        } else if (cancel) {
            setColorFields(colorSnapshot)
            paletteSelected = snapshotPalette
            colorFocus = snapshotPalette >= 0 ? snapshotPalette : 0
            listIndex = colorFocus
            colorError = ""
        }
        root.forceActiveFocus()
    }

    function confirmSwatch(index) {
        if (index < 0 || index >= opts.accentSwatches.length) return
        colorBlock = 0
        colorFocus = index
        paletteSelected = index
        listIndex = index
        setColorFields(opts.accentSwatches[index])
        applyDraftColor()
        finishColorBlock(false)
    }

    function applyDraftColor() {
        var trimmed = String(draftHex || "").trim()
        if (colorError !== "" || !opts.isValidHexColor(trimmed)) {
            colorError = "HEX inválido. Usa #RRGGBB."
            return false
        }
        colorError = ""
        opts.applyAccent(trimmed)
        return true
    }

    function resetDraftColor() {
        setColorFields(opts.defaultAccentColor)
        paletteSelected = opts.nearestAccentSwatch(opts.defaultAccentColor)
        colorFocus = paletteSelected
        listIndex = paletteSelected
        opts.resetAccent()
    }

    function moveAccentFocus(dx, dy) {
        if (!colorEditing) {
            var neighbors = {
                0: { right: 1 },
                1: { left: 0, right: 2, down: 3 },
                2: { left: 1, down: 5 },
                3: { left: 0, right: 4, up: 1 },
                4: { left: 3, right: 5, up: 1 },
                5: { left: 4, up: 2 }
            }
            var dir = dx > 0 ? "right" : (dx < 0 ? "left" : (dy > 0 ? "down" : "up"))
            var map = neighbors[colorBlock]
            if (map && map[dir] !== undefined) {
                colorBlock = map[dir]
            }
            return
        }
        if (colorBlock === 0) {
            var cols = opts.accentColumns
            var rows = opts.accentRows
            var row = Math.floor(colorFocus / cols)
            var col = colorFocus % cols
            if (dy !== 0) row = Math.max(0, Math.min(rows - 1, row + (dy > 0 ? 1 : -1)))
            if (dx !== 0) col = Math.max(0, Math.min(cols - 1, col + (dx > 0 ? 1 : -1)))
            var target = row * cols + col
            colorFocus = target
            paletteSelected = target
            listIndex = target
            setColorFields(opts.accentSwatches[target])
            applyDraftColor()
        } else if (colorBlock === 1 && dy !== 0) {
            focusRgbInput(rgbIndex + (dy > 0 ? 1 : -1))
        }
    }

    function openPage(targetPage) {
        page = targetPage
        listIndex = 0
        if (targetPage === "themes") {
            if (typeof whale !== "undefined" && whale && whale.activeTheme && opts.activeTheme !== whale.activeTheme) {
                opts.loadFromSettings()
            }
            listIndex = opts.activeTheme === "carousel" ? 1 : 0
        } else if (targetPage === "language") {
            listIndex = opts.language === "en" ? 1 : 0
        } else if (targetPage === "accent") {
            colorBlock = 0
            colorEditing = false
            colorError = ""
            setColorFields(opts.accentColor)
            paletteSelected = opts.nearestAccentSwatch(opts.accentColor)
            colorFocus = paletteSelected
            listIndex = paletteSelected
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
        } else if (targetPage === "updates") {
            updateConfirmMode = ""
            updateConfirmIndex = 1
            opts.refreshUpdateInfo()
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
        case "updates": return "Actualizaciones"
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
        } else if (id === "logout") {
            logoutRequested()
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
        } else if (id === "show_network_identity") {
            opts.setShowNetworkIdentity(!opts.showNetworkIdentity)
        } else {
            openPage(id)
        }
    }

    function hasParticleScaleControl() {
        return opts.backgroundMode === "particles" || opts.backgroundMode === "particles_prerender"
    }

    function currentListCount() {
        if (page === "themes") return themeItems.length
        if (page === "language") return languageItems.length
        if (page === "accent") return opts.accentSwatches.length
        if (page === "background") return backgroundModes.length + (hasParticleScaleControl() ? 1 : 0)
        if (page === "screen_sleep") return opts.screenSleepOptions.length + 1
        if (page === "storage") return opts.mountPoints.length + 2
        if (page === "mapping") return opts.mappingEntries.length
        if (page === "updates") return 4
        return 0
    }

    function moveFocus(dx, dy) {
        if (opts.prerendering || opts.updateBusy) {
            return
        }
        if (textKeyboardField !== "") {
            inlineKeyboard.moveFocus(dx, dy)
            return
        }
        if (opts.sudoPromptVisible) {
            if (sudoFocusIndex < 2) {
                if (dy > 0) sudoFocusIndex = sudoFocusIndex === 0 ? 1 : 3
                else if (dy < 0 && sudoFocusIndex === 1) sudoFocusIndex = 0
            } else {
                if (dy < 0) sudoFocusIndex = 1
                else if (dx !== 0) sudoFocusIndex = dx > 0 ? 3 : 2
            }
            return
        }
        if (updateConfirmMode !== "") {
            if (dx !== 0) updateConfirmIndex = dx > 0 ? 1 : 0
            return
        }
        if (opts.prerenderConfirmVisible) {
            if (dx !== 0) prerenderConfirmIndex = dx > 0 ? 1 : 0
            return
        }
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
        if (page === "accent") {
            moveAccentFocus(dx, dy)
            return
        }
        if (page === "screen_sleep") {
            var sleepCount = opts.screenSleepOptions.length
            var cols = 3
            if (listIndex >= sleepCount) {
                if (dy < 0) {
                    listIndex = Math.max(0, sleepCount - cols)
                }
                return
            }
            var sRow = Math.floor(listIndex / cols)
            var sCol = listIndex % cols
            var sMaxRow = Math.floor(Math.max(0, sleepCount - 1) / cols)
            if (dx !== 0) {
                sCol = Math.max(0, Math.min(cols - 1, sCol + (dx > 0 ? 1 : -1)))
                listIndex = Math.min(sleepCount - 1, sRow * cols + sCol)
            } else if (dy > 0) {
                if (sRow >= sMaxRow) {
                    listIndex = sleepCount
                } else {
                    listIndex = Math.min(sleepCount - 1, (sRow + 1) * cols + sCol)
                }
            } else if (dy < 0 && sRow > 0) {
                listIndex = (sRow - 1) * cols + sCol
            }
            return
        }
        if (page === "background" && hasParticleScaleControl() && listIndex === backgroundModes.length && dx !== 0 && dy === 0) {
            particleFocusSide = dx > 0 ? 1 : 0
            return
        }
        var count = currentListCount()
        if (count > 0 && (dx !== 0 || dy !== 0)) {
            var delta = dy !== 0 ? dy : dx
            listIndex = Math.max(0, Math.min(count - 1, listIndex + (delta > 0 ? 1 : -1)))
        }
    }

    function activateFocused() {
        if (opts.prerendering || opts.updateBusy) {
            return
        }
        if (textKeyboardField !== "") {
            inlineKeyboard.activateFocused()
            return
        }
        if (opts.sudoPromptVisible) {
            if (sudoFocusIndex === 0) {
                openFieldKeyboard("sudo_user", sudoDraftUser || opts.sudoUsername, "Usuario con sudo")
            } else if (sudoFocusIndex === 1) {
                openFieldKeyboard("sudo_pass", sudoDraftPass, "Contraseña de sudo")
            } else if (sudoFocusIndex === 2) {
                sudoDraftPass = ""
                opts.skipSudoAndRestart()
            } else {
                var passToSend = sudoDraftPass
                sudoDraftPass = ""
                opts.submitSudoUpdate(sudoDraftUser || opts.sudoUsername, passToSend)
            }
            return
        }
        if (updateConfirmMode !== "") {
            var mode = updateConfirmMode
            updateConfirmMode = ""
            if (updateConfirmIndex === 1) {
                if (mode === "apply") opts.applyUpdate()
                else if (mode === "rollback") opts.rollbackUpdate()
            }
            return
        }
        if (opts.prerenderConfirmVisible) {
            if (prerenderConfirmIndex === 1) {
                opts.confirmParticlePrerender()
            } else {
                opts.cancelParticlePrerender()
            }
            return
        }
        if (page === "options") {
            activateOption(optionsIndex)
        } else if (page === "interface") {
            activateInterface(interfaceIndex)
        } else if (page === "themes") {
            opts.applyTheme(themeItems[listIndex].id)
        } else if (page === "language") {
            opts.applyLanguage(languageItems[listIndex].id)
        } else if (page === "accent") {
            if (!colorEditing) {
                if (colorBlock === 3) {
                    applyDraftColor()
                } else if (colorBlock === 4) {
                    resetDraftColor()
                } else if (colorBlock === 5) {
                    goBack()
                } else {
                    beginColorBlock(colorBlock, true)
                }
            } else if (colorBlock === 0) {
                confirmSwatch(colorFocus)
            } else if (colorBlock === 1) {
                if (useControllerKeyboard()) {
                    if (rgbIndex === 0) openFieldKeyboard("r", draftR, "Rojo (0-255)")
                    else if (rgbIndex === 1) openFieldKeyboard("g", draftG, "Verde (0-255)")
                    else openFieldKeyboard("b", draftB, "Azul (0-255)")
                } else if (syncRgbColor()) {
                    finishColorBlock(false)
                }
            } else if (colorBlock === 2) {
                if (syncHexColor()) finishColorBlock(false)
            }
        } else if (page === "background") {
            if (hasParticleScaleControl() && listIndex === backgroundModes.length) {
                opts.stepParticleScale(particleFocusSide === 0 ? -0.25 : 0.25)
            } else {
                opts.applyBackground(backgroundModes[listIndex].id, opts.backgroundImage)
            }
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
        } else if (page === "updates") {
            if (listIndex === 0) {
                opts.checkForUpdates()
            } else if (listIndex === 1 && opts.updateAvailable && opts.canUpdate) {
                updateConfirmIndex = 1
                updateConfirmMode = "apply"
            } else if (listIndex === 2 && opts.hasRollback) {
                updateConfirmIndex = 1
                updateConfirmMode = "rollback"
            } else if (listIndex === 3) {
                opts.toggleUpdateChannel()
            }
        } else if (page === "about" || page === "mapping") {
            goBack()
        }
    }

    function goBack() {
        if (opts.prerendering || opts.updateBusy) {
            return
        }
        if (textKeyboardField !== "") {
            inlineKeyboard.goBack()
            return
        }
        if (opts.sudoPromptVisible) {
            sudoDraftPass = ""
            opts.skipSudoAndRestart()
            return
        }
        if (updateConfirmMode !== "") {
            updateConfirmMode = ""
            return
        }
        if (opts.prerenderConfirmVisible) {
            opts.cancelParticlePrerender()
            return
        }
        if (page === "accent" && colorEditing) {
            finishColorBlock(true)
            return
        }
        if (page === "options") {
            closed()
        } else if (page === "themes" || page === "accent" || page === "background") {
            page = "interface"
        } else {
            page = "options"
        }
    }

    Component.onCompleted: {
        if (typeof whale !== "undefined" && whale) {
            opts.persistSettings = true
            opts.loadFromSettings()
        }
    }

    OptionsController {
        id: opts
        objectName: "optionsController"
        onThemeApplied: themeId => root.themeApplied(themeId)
        onLanguageApplied: lang => root.languageApplied(lang)
        onAccentApplied: colorHex => root.accentApplied(colorHex)
        onBackgroundApplied: (mode, path) => root.backgroundApplied(mode, path)
        onParticleScaleApplied: scale => root.particleScaleApplied(scale)
        onUpdateRestartRequested: root.updateRestartRequested()
        onUpdateStateChanged: {
            if (opts.sudoPromptVisible && root.sudoDraftUser === "") {
                root.sudoDraftUser = opts.sudoUsername
                root.sudoDraftPass = ""
                root.sudoFocusIndex = 1
            } else if (!opts.sudoPromptVisible) {
                root.sudoDraftPass = ""
            }
        }
    }

    Timer {
        id: particleRepeatTimer
        interval: root.particleHoldInitial ? 350 : 110
        repeat: true
        onTriggered: {
            if (root.particleHoldDelta !== 0) {
                root.particleHoldInitial = false
                opts.stepParticleScaleDraft(root.particleHoldDelta)
            } else {
                stop()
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
            if (root.page === "background" && root.hasParticleScaleControl()
                    && root.listIndex === root.backgroundModes.length
                    && !opts.prerendering && !opts.prerenderConfirmVisible) {
                opts.stepParticleScaleDraft(root.particleFocusSide === 0 ? -0.25 : 0.25)
                event.accepted = true
                return
            }
            activateFocused()
            event.accepted = true
        } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
            goBack()
            event.accepted = true
        }
    }

    Keys.onReleased: event => {
        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)
                && !event.isAutoRepeat && opts.particleDraftActive) {
            opts.commitPendingParticleScale()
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

        Column {
            spacing: px(4)

            Text {
                text: root.pageTitle()
                color: "#f6f7fb"
                font.pixelSize: px(40)
                font.bold: true
            }

            Text {
                text: root.pageSubtitle()
                color: "#9aa8bf"
                font.pixelSize: px(16)
            }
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
                    color: focused ? root.activeFillColor : Qt.rgba(57 / 255, 68 / 255, 84 / 255, 163 / 255)
                    border.width: focused ? px(4) : px(2)
                    border.color: focused ? root.accentColor : "#30394a"
                    Behavior on color { ColorAnimation { duration: 150 } }
                    Behavior on border.color { ColorAnimation { duration: 150 } }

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
            objectName: "interfaceList"
            width: Math.min(parent.width, px(920))
            spacing: px(12)

            Repeater {
                model: root.interfaceItems

                Rectangle {
                    required property int index
                    required property var modelData
                    readonly property bool focused: root.interfaceIndex === index
                    readonly property bool isToggle: modelData.id === "hw_accel" || modelData.id === "kiosk_overlay" || modelData.id === "show_network_identity"
                    readonly property bool toggleOn: modelData.id === "hw_accel"
                                                     ? opts.hardwareAcceleration
                                                     : (modelData.id === "kiosk_overlay"
                                                        ? opts.kioskOverlayControls
                                                        : (modelData.id === "show_network_identity" ? opts.showNetworkIdentity : false))

                    width: parent.width
                    height: px(78)
                    radius: px(14)
                    color: focused ? root.activeFillColor : "#1d2533"
                    border.width: focused ? px(3) : px(1)
                    border.color: focused ? root.accentColor : "#30394a"
                    Behavior on color { ColorAnimation { duration: 150 } }
                    Behavior on border.color { ColorAnimation { duration: 150 } }

                    Item {
                        anchors.fill: parent
                        anchors.leftMargin: px(22)
                        anchors.rightMargin: px(22)

                        Rectangle {
                            id: ifaceIconBox
                            width: px(44)
                            height: px(44)
                            radius: px(12)
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            color: focused ? root.accentTint(0.24) : "#273144"

                            Text {
                                anchors.centerIn: parent
                                text: parent.parent.parent.isToggle ? (parent.parent.parent.toggleOn ? "●" : "○") : modelData.icon
                                color: root.accentColor
                                font.pixelSize: px(22)
                            }
                        }

                        Column {
                            anchors.left: ifaceIconBox.right
                            anchors.leftMargin: px(16)
                            anchors.right: ifaceTrailing.left
                            anchors.rightMargin: px(16)
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: px(2)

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
                                elide: Text.ElideRight
                            }
                        }

                        Item {
                            id: ifaceTrailing
                            width: px(64)
                            height: px(32)
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter

                            // Chevron for navigation entries
                            Text {
                                visible: !parent.parent.parent.isToggle
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                text: "›"
                                color: focused ? root.accentColor : "#8d99ae"
                                font.pixelSize: px(30)
                                font.bold: true
                            }

                            // Pill switch for boolean toggles
                            Rectangle {
                                visible: parent.parent.parent.isToggle
                                width: px(58)
                                height: px(30)
                                radius: height / 2
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                color: parent.parent.parent.toggleOn ? root.accentColor : "#364154"

                                Rectangle {
                                    width: px(22)
                                    height: px(22)
                                    radius: width / 2
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: parent.parent.parent.parent.toggleOn ? parent.width - width - px(4) : px(4)
                                    color: "#ffffff"
                                }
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

        // Themes / Language / Background selection lists
        Column {
            visible: root.page === "themes" || root.page === "language" || root.page === "background"
            objectName: root.page === "themes" ? "themeList" : (root.page === "language" ? "languageList" : "backgroundList")
            width: Math.min(parent.width, px(920))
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
                    height: px(78)
                    radius: px(14)
                    color: focused ? root.activeFillColor : (active ? root.accentTint(0.10) : "#1d2533")
                    border.width: focused ? px(3) : (active ? px(2) : px(1))
                    border.color: focused ? root.accentColor : (active ? root.accentTint(0.65) : "#30394a")

                    Item {
                        anchors.fill: parent
                        anchors.leftMargin: px(22)
                        anchors.rightMargin: px(22)

                        // Radio indicator clearly separated from navigation focus border
                        Rectangle {
                            id: radioIndicator
                            width: px(26)
                            height: px(26)
                            radius: width / 2
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            color: active ? root.accentColor : "transparent"
                            border.width: px(2)
                            border.color: active ? root.accentColor : "#6e7c94"

                            Rectangle {
                                visible: active
                                width: px(10)
                                height: px(10)
                                radius: width / 2
                                anchors.centerIn: parent
                                color: "#0d131d"
                            }
                        }

                        Column {
                            anchors.left: radioIndicator.right
                            anchors.leftMargin: px(18)
                            anchors.right: activeBadge.left
                            anchors.rightMargin: px(16)
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: px(2)

                            Text {
                                width: parent.width
                                text: modelData.title || modelData.label
                                color: "#ffffff"
                                font.pixelSize: px(21)
                                font.bold: active || focused
                                elide: Text.ElideRight
                            }

                            Text {
                                width: parent.width
                                text: modelData.desc || ""
                                visible: text.length > 0
                                color: "#a9b3c5"
                                font.pixelSize: px(14)
                                elide: Text.ElideRight
                            }
                        }

                        Rectangle {
                            id: activeBadge
                            visible: active
                            height: px(28)
                            width: activeBadgeText.implicitWidth + px(20)
                            radius: height / 2
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            color: root.accentTint(0.24)
                            border.width: 1
                            border.color: root.accentColor

                            Text {
                                id: activeBadgeText
                                anchors.centerIn: parent
                                text: "ACTIVO"
                                color: "#f6f7fb"
                                font.pixelSize: px(12)
                                font.bold: true
                                font.letterSpacing: 0.8
                            }
                        }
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

            // Conditional particle scale control (only for particles and particles_prerender)
            Rectangle {
                id: particleScaleControl
                objectName: "particleScaleControl"
                visible: root.page === "background" && root.hasParticleScaleControl()
                readonly property bool focused: root.listIndex === root.backgroundModes.length

                width: parent.width
                height: px(84)
                radius: px(14)
                color: focused ? root.activeFillColor : "#1d2533"
                border.width: focused ? px(3) : px(1)
                border.color: focused ? root.accentColor : "#30394a"

                Item {
                    anchors.fill: parent
                    anchors.leftMargin: px(22)
                    anchors.rightMargin: px(22)

                    Column {
                        anchors.left: parent.left
                        anchors.right: scaleControlsRow.left
                        anchors.rightMargin: px(16)
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: px(2)

                        Text {
                            width: parent.width
                            text: "Tamaño de partículas"
                            color: "#ffffff"
                            font.pixelSize: px(20)
                            font.bold: true
                            elide: Text.ElideRight
                        }

                        Text {
                            width: parent.width
                            text: opts.backgroundMode === "particles_prerender"
                                  ? "Sobrescribe los sprites prerenderizados del tema actual"
                                  : "Se aplica al instante sobre las partículas en tiempo real"
                            color: "#a9b3c5"
                            font.pixelSize: px(13)
                            elide: Text.ElideRight
                        }
                    }

                    Row {
                        id: scaleControlsRow
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: px(10)

                        Rectangle {
                            objectName: "particleScaleDecBtn"
                            width: px(46)
                            height: px(42)
                            radius: px(10)
                            readonly property bool btnFocused: particleScaleControl.focused && root.particleFocusSide === 0
                            color: btnFocused ? root.activeFillColor : "#273144"
                            border.width: btnFocused ? px(2) : 1
                            border.color: btnFocused ? root.accentColor : "#3e4c66"

                            Text {
                                anchors.centerIn: parent
                                text: "−"
                                color: "#ffffff"
                                font.pixelSize: px(24)
                                font.bold: true
                            }

                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onEntered: {
                                    root.listIndex = root.backgroundModes.length
                                    root.particleFocusSide = 0
                                }
                                onPressed: {
                                    root.listIndex = root.backgroundModes.length
                                    root.particleFocusSide = 0
                                    root.particleHoldDelta = -0.25
                                    root.particleHoldInitial = true
                                    opts.stepParticleScaleDraft(-0.25)
                                    particleRepeatTimer.restart()
                                }
                                onReleased: {
                                    particleRepeatTimer.stop()
                                    root.particleHoldDelta = 0
                                    opts.commitPendingParticleScale()
                                }
                                onCanceled: {
                                    particleRepeatTimer.stop()
                                    root.particleHoldDelta = 0
                                    opts.commitPendingParticleScale()
                                }
                            }
                        }

                        Rectangle {
                            width: px(84)
                            height: px(42)
                            radius: px(10)
                            color: "#151c27"
                            border.width: 1
                            border.color: "#3a465c"

                            Text {
                                objectName: "particleScaleLabel"
                                anchors.centerIn: parent
                                text: Math.round((opts.particleDraftActive || opts.prerenderConfirmVisible || opts.prerendering
                                                  ? opts.pendingParticleScale
                                                  : opts.particleScale) * 100) + "%"
                                color: root.accentColor
                                font.pixelSize: px(19)
                                font.bold: true
                            }
                        }

                        Rectangle {
                            objectName: "particleScaleIncBtn"
                            width: px(46)
                            height: px(42)
                            radius: px(10)
                            readonly property bool btnFocused: particleScaleControl.focused && root.particleFocusSide === 1
                            color: btnFocused ? root.activeFillColor : "#273144"
                            border.width: btnFocused ? px(2) : 1
                            border.color: btnFocused ? root.accentColor : "#3e4c66"

                            Text {
                                anchors.centerIn: parent
                                text: "+"
                                color: "#ffffff"
                                font.pixelSize: px(24)
                                font.bold: true
                            }

                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onEntered: {
                                    root.listIndex = root.backgroundModes.length
                                    root.particleFocusSide = 1
                                }
                                onPressed: {
                                    root.listIndex = root.backgroundModes.length
                                    root.particleFocusSide = 1
                                    root.particleHoldDelta = 0.25
                                    root.particleHoldInitial = true
                                    opts.stepParticleScaleDraft(0.25)
                                    particleRepeatTimer.restart()
                                }
                                onReleased: {
                                    particleRepeatTimer.stop()
                                    root.particleHoldDelta = 0
                                    opts.commitPendingParticleScale()
                                }
                                onCanceled: {
                                    particleRepeatTimer.stop()
                                    root.particleHoldDelta = 0
                                    opts.commitPendingParticleScale()
                                }
                            }
                        }
                    }
                }
            }
        }

        // Accent continuous color picker (24x17 HSV+grayscale + RGB + HEX)
        Row {
            visible: root.page === "accent"
            spacing: px(18)

            // Block 0: Continuous palette grid
            Rectangle {
                radius: px(6)
                color: "transparent"
                border.width: root.colorBlock === 0 ? (root.colorEditing ? px(1) : px(3)) : px(3)
                border.color: root.colorBlock === 0 ? root.accentColor : "transparent"
                implicitWidth: paletteFrame.width + px(10)
                implicitHeight: paletteFrame.height + px(10)

                Rectangle {
                    id: paletteFrame
                    anchors.centerIn: parent
                    color: "#ffffff"
                    width: paletteGrid.implicitWidth + px(6)
                    height: paletteGrid.implicitHeight + px(6)

                    Grid {
                        id: paletteGrid
                        anchors.centerIn: parent
                        columns: opts.accentColumns
                        spacing: px(2)

                        Repeater {
                            model: opts.accentSwatches

                            Rectangle {
                                required property int index
                                required property string modelData
                                readonly property bool isFocused: root.colorEditing && root.colorBlock === 0 && root.colorFocus === index
                                readonly property bool isSelected: root.paletteSelected === index

                                width: px(26)
                                height: px(26)
                                color: modelData
                                border.width: isFocused ? px(3) : (isSelected ? px(1) : 0)
                                border.color: "#263449"

                                Rectangle {
                                    visible: parent.isFocused
                                    anchors.fill: parent
                                    anchors.margins: px(3)
                                    color: "transparent"
                                    border.width: 1
                                    border.color: "#ffffff"
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: root.confirmSwatch(index)
                                }
                            }
                        }
                    }
                }
            }

            // Right column: RGB, HEX, Preview, Error, Actions
            Column {
                spacing: px(14)

                Row {
                    spacing: px(10)

                    // Block 1: RGB
                    Rectangle {
                        radius: px(6)
                        color: "transparent"
                        border.width: root.colorBlock === 1 ? (root.colorEditing ? px(1) : px(3)) : px(3)
                        border.color: root.colorBlock === 1 ? root.accentColor : "transparent"
                        implicitWidth: rgbCol.implicitWidth + px(16)
                        implicitHeight: rgbCol.implicitHeight + px(14)

                        Column {
                            id: rgbCol
                            anchors.centerIn: parent
                            spacing: px(6)

                            Text {
                                text: "RGB"
                                color: "#eef2fa"
                                font.pixelSize: px(18)
                                font.bold: true
                            }

                            Row {
                                spacing: px(6)
                                Text {
                                    width: px(18)
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "R"
                                    color: "#eef2fa"
                                    font.pixelSize: px(17)
                                }
                                Rectangle {
                                    width: px(78)
                                    height: px(34)
                                    radius: px(6)
                                    color: "#151c27"
                                    border.width: (rInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 0)) ? px(2) : 1
                                    border.color: (rInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 0)) ? root.accentColor : "#3a465c"

                                    TextInput {
                                        id: rInput
                                        objectName: "accentRInput"
                                        anchors.fill: parent
                                        anchors.leftMargin: px(8)
                                        anchors.rightMargin: px(8)
                                        verticalAlignment: TextInput.AlignVCenter
                                        color: "#f6f7fb"
                                        font.pixelSize: px(17)
                                        maximumLength: 3
                                        validator: IntValidator { bottom: 0; top: 255 }
                                        text: root.draftR
                                        onActiveFocusChanged: {
                                            if (activeFocus) {
                                                root.rgbIndex = 0
                                                if (!root.colorEditing || root.colorBlock !== 1) root.beginColorBlock(1, false)
                                            }
                                        }
                                        onTextEdited: {
                                            root.draftR = text
                                            root.previewRgbColor()
                                        }
                                        Keys.onPressed: event => {
                                            if (event.key === Qt.Key_Up) {
                                                root.focusRgbInput(0)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Down) {
                                                root.focusRgbInput(1)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                                if (root.syncRgbColor()) root.finishColorBlock(false)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
                                                root.finishColorBlock(true)
                                                event.accepted = true
                                            }
                                        }
                                    }
                                }
                            }

                            Row {
                                spacing: px(6)
                                Text {
                                    width: px(18)
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "G"
                                    color: "#eef2fa"
                                    font.pixelSize: px(17)
                                }
                                Rectangle {
                                    width: px(78)
                                    height: px(34)
                                    radius: px(6)
                                    color: "#151c27"
                                    border.width: (gInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 1)) ? px(2) : 1
                                    border.color: (gInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 1)) ? root.accentColor : "#3a465c"

                                    TextInput {
                                        id: gInput
                                        objectName: "accentGInput"
                                        anchors.fill: parent
                                        anchors.leftMargin: px(8)
                                        anchors.rightMargin: px(8)
                                        verticalAlignment: TextInput.AlignVCenter
                                        color: "#f6f7fb"
                                        font.pixelSize: px(17)
                                        maximumLength: 3
                                        validator: IntValidator { bottom: 0; top: 255 }
                                        text: root.draftG
                                        onActiveFocusChanged: {
                                            if (activeFocus) {
                                                root.rgbIndex = 1
                                                if (!root.colorEditing || root.colorBlock !== 1) root.beginColorBlock(1, false)
                                            }
                                        }
                                        onTextEdited: {
                                            root.draftG = text
                                            root.previewRgbColor()
                                        }
                                        Keys.onPressed: event => {
                                            if (event.key === Qt.Key_Up) {
                                                root.focusRgbInput(0)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Down) {
                                                root.focusRgbInput(2)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                                if (root.syncRgbColor()) root.finishColorBlock(false)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
                                                root.finishColorBlock(true)
                                                event.accepted = true
                                            }
                                        }
                                    }
                                }
                            }

                            Row {
                                spacing: px(6)
                                Text {
                                    width: px(18)
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "B"
                                    color: "#eef2fa"
                                    font.pixelSize: px(17)
                                }
                                Rectangle {
                                    width: px(78)
                                    height: px(34)
                                    radius: px(6)
                                    color: "#151c27"
                                    border.width: (bInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 2)) ? px(2) : 1
                                    border.color: (bInput.activeFocus || (root.colorEditing && root.colorBlock === 1 && root.rgbIndex === 2)) ? root.accentColor : "#3a465c"

                                    TextInput {
                                        id: bInput
                                        objectName: "accentBInput"
                                        anchors.fill: parent
                                        anchors.leftMargin: px(8)
                                        anchors.rightMargin: px(8)
                                        verticalAlignment: TextInput.AlignVCenter
                                        color: "#f6f7fb"
                                        font.pixelSize: px(17)
                                        maximumLength: 3
                                        validator: IntValidator { bottom: 0; top: 255 }
                                        text: root.draftB
                                        onActiveFocusChanged: {
                                            if (activeFocus) {
                                                root.rgbIndex = 2
                                                if (!root.colorEditing || root.colorBlock !== 1) root.beginColorBlock(1, false)
                                            }
                                        }
                                        onTextEdited: {
                                            root.draftB = text
                                            root.previewRgbColor()
                                        }
                                        Keys.onPressed: event => {
                                            if (event.key === Qt.Key_Up) {
                                                root.focusRgbInput(1)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Down) {
                                                root.focusRgbInput(2)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                                if (root.syncRgbColor()) root.finishColorBlock(false)
                                                event.accepted = true
                                            } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
                                                root.finishColorBlock(true)
                                                event.accepted = true
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Block 2: HEX
                    Rectangle {
                        radius: px(6)
                        color: "transparent"
                        border.width: root.colorBlock === 2 ? (root.colorEditing ? px(1) : px(3)) : px(3)
                        border.color: root.colorBlock === 2 ? root.accentColor : "transparent"
                        implicitWidth: hexCol.implicitWidth + px(16)
                        implicitHeight: hexCol.implicitHeight + px(14)

                        Column {
                            id: hexCol
                            anchors.centerIn: parent
                            spacing: px(6)

                            Text {
                                text: "HEX"
                                color: "#eef2fa"
                                font.pixelSize: px(18)
                                font.bold: true
                            }

                            Rectangle {
                                width: px(150)
                                height: px(34)
                                radius: px(6)
                                color: "#151c27"
                                border.width: (hexInput.activeFocus || (root.colorEditing && root.colorBlock === 2)) ? px(2) : 1
                                border.color: (hexInput.activeFocus || (root.colorEditing && root.colorBlock === 2)) ? root.accentColor : "#3a465c"

                                TextInput {
                                    id: hexInput
                                    objectName: "accentHexInput"
                                    anchors.fill: parent
                                    anchors.leftMargin: px(8)
                                    anchors.rightMargin: px(8)
                                    verticalAlignment: TextInput.AlignVCenter
                                    color: "#f6f7fb"
                                    font.pixelSize: px(17)
                                    maximumLength: 7
                                    text: root.draftHex
                                    onActiveFocusChanged: {
                                        if (activeFocus && (!root.colorEditing || root.colorBlock !== 2)) {
                                            root.beginColorBlock(2, false)
                                        }
                                    }
                                    onTextEdited: root.previewHexColor(text)
                                    Keys.onPressed: event => {
                                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                            if (root.syncHexColor()) root.finishColorBlock(false)
                                            event.accepted = true
                                        } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
                                            root.finishColorBlock(true)
                                            event.accepted = true
                                        }
                                    }
                                }

                                Text {
                                    visible: hexInput.text.length === 0
                                    anchors.left: parent.left
                                    anchors.leftMargin: px(8)
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "#RRGGBB"
                                    color: "#6b7890"
                                    font.pixelSize: px(16)
                                }
                            }
                        }
                    }
                }

                // Live color preview
                Row {
                    spacing: px(12)
                    Rectangle {
                        width: px(56)
                        height: px(32)
                        radius: px(6)
                        color: opts.isValidHexColor(root.draftHex) ? root.draftHex : opts.accentColor
                        border.width: px(2)
                        border.color: "#ffffff"
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: opts.isValidHexColor(root.draftHex) ? root.draftHex.toUpperCase() : "Color inválido"
                        color: "#dce3ef"
                        font.pixelSize: px(18)
                        font.bold: true
                    }
                }

                // Validation error
                Text {
                    visible: root.colorError !== ""
                    text: root.colorError
                    color: "#ff8c8c"
                    font.pixelSize: px(16)
                }

                // Blocks 3, 4, 5: Actions
                Row {
                    spacing: px(10)

                    Rectangle {
                        readonly property bool chosen: !root.colorEditing && root.colorBlock === 3
                        width: applyLabel.implicitWidth + px(28)
                        height: px(42)
                        radius: px(10)
                        color: chosen ? "#252f43" : "#1f2836"
                        border.width: chosen ? px(3) : px(2)
                        border.color: chosen ? root.accentColor : "#30394a"

                        Text {
                            id: applyLabel
                            anchors.centerIn: parent
                            text: "Aceptar"
                            color: "#ffffff"
                            font.pixelSize: px(16)
                            font.bold: true
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: { if (!root.colorEditing) root.colorBlock = 3 }
                            onClicked: root.applyDraftColor()
                        }
                    }

                    Rectangle {
                        readonly property bool chosen: !root.colorEditing && root.colorBlock === 4
                        width: resetLabel.implicitWidth + px(28)
                        height: px(42)
                        radius: px(10)
                        color: chosen ? "#252f43" : "#1f2836"
                        border.width: chosen ? px(3) : px(2)
                        border.color: chosen ? root.accentColor : "#30394a"

                        Text {
                            id: resetLabel
                            anchors.centerIn: parent
                            text: "Restablecer color original"
                            color: "#ffffff"
                            font.pixelSize: px(16)
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: { if (!root.colorEditing) root.colorBlock = 4 }
                            onClicked: root.resetDraftColor()
                        }
                    }

                    Rectangle {
                        readonly property bool chosen: !root.colorEditing && root.colorBlock === 5
                        width: backLabel.implicitWidth + px(28)
                        height: px(42)
                        radius: px(10)
                        color: chosen ? "#252f43" : "#1f2836"
                        border.width: chosen ? px(3) : px(2)
                        border.color: chosen ? root.accentColor : "#30394a"

                        Text {
                            id: backLabel
                            anchors.centerIn: parent
                            text: "Volver"
                            color: "#ffffff"
                            font.pixelSize: px(16)
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: { if (!root.colorEditing) root.colorBlock = 5 }
                            onClicked: root.goBack()
                        }
                    }
                }
            }
        }

        // Screen sleep page (3x2 card grid + separate DRM wake recovery switch)
        Column {
            visible: root.page === "screen_sleep"
            objectName: "screenSleepPage"
            width: Math.min(parent.width, px(960))
            spacing: px(22)

            Column {
                width: parent.width
                spacing: px(12)

                Text {
                    text: "APAGADO AUTOMÁTICO DE PANTALLA"
                    color: "#8fa2bf"
                    font.pixelSize: px(13)
                    font.bold: true
                    font.letterSpacing: 1.0
                }

                Grid {
                    objectName: "screenSleepGrid"
                    width: parent.width
                    columns: 3
                    columnSpacing: px(14)
                    rowSpacing: px(14)

                    Repeater {
                        model: opts.screenSleepOptions

                        Rectangle {
                            required property int index
                            required property var modelData
                            readonly property bool focused: root.listIndex === index
                            readonly property bool active: opts.screenSleepMinutes === modelData.minutes

                            width: Math.floor((parent.width - parent.columnSpacing * 2) / 3)
                            height: px(92)
                            radius: px(14)
                            color: focused ? root.activeFillColor : (active ? root.accentTint(0.11) : "#1d2533")
                            border.width: focused ? px(3) : (active ? px(2) : px(1))
                            border.color: focused ? root.accentColor : (active ? root.accentTint(0.65) : "#30394a")

                            Item {
                                anchors.fill: parent
                                anchors.margins: px(18)

                                Rectangle {
                                    width: px(22)
                                    height: px(22)
                                    radius: width / 2
                                    anchors.left: parent.left
                                    anchors.top: parent.top
                                    color: active ? root.accentColor : "transparent"
                                    border.width: px(2)
                                    border.color: active ? root.accentColor : "#6e7c94"

                                    Rectangle {
                                        visible: active
                                        width: px(8)
                                        height: px(8)
                                        radius: width / 2
                                        anchors.centerIn: parent
                                        color: "#0d131d"
                                    }
                                }

                                Rectangle {
                                    visible: active
                                    height: px(22)
                                    width: sleepBadgeText.implicitWidth + px(14)
                                    radius: height / 2
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    color: root.accentTint(0.24)
                                    border.width: 1
                                    border.color: root.accentColor

                                    Text {
                                        id: sleepBadgeText
                                        anchors.centerIn: parent
                                        text: "ACTIVO"
                                        color: "#f6f7fb"
                                        font.pixelSize: px(11)
                                        font.bold: true
                                        font.letterSpacing: 0.7
                                    }
                                }

                                Text {
                                    anchors.left: parent.left
                                    anchors.bottom: parent.bottom
                                    text: modelData.label
                                    color: "#ffffff"
                                    font.pixelSize: px(23)
                                    font.bold: active || focused
                                }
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
            }

            Column {
                width: parent.width
                spacing: px(12)

                Text {
                    text: "RECUPERACIÓN DE VÍDEO"
                    color: "#8fa2bf"
                    font.pixelSize: px(13)
                    font.bold: true
                    font.letterSpacing: 1.0
                }

                Rectangle {
                    objectName: "screenSleepDrmToggle"
                    readonly property bool focused: root.listIndex === opts.screenSleepOptions.length
                    width: parent.width
                    height: px(82)
                    radius: px(14)
                    color: focused ? root.activeFillColor : "#1d2533"
                    border.width: focused ? px(3) : px(1)
                    border.color: focused ? root.accentColor : "#30394a"

                    Item {
                        anchors.fill: parent
                        anchors.leftMargin: px(22)
                        anchors.rightMargin: px(22)

                        Column {
                            anchors.left: parent.left
                            anchors.right: drmSwitch.left
                            anchors.rightMargin: px(16)
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: px(3)

                            Text {
                                width: parent.width
                                text: "Recuperación DRM (HDMI 2.0) al despertar"
                                color: "#ffffff"
                                font.pixelSize: px(20)
                                font.bold: true
                                elide: Text.ElideRight
                            }

                            Text {
                                width: parent.width
                                text: "Restablece el enlace de pantalla al salir del modo de reposo"
                                color: "#a9b3c5"
                                font.pixelSize: px(14)
                                elide: Text.ElideRight
                            }
                        }

                        Rectangle {
                            id: drmSwitch
                            width: px(60)
                            height: px(32)
                            radius: height / 2
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            color: opts.drmWakeReset ? root.accentColor : "#364154"

                            Rectangle {
                                width: px(24)
                                height: px(24)
                                radius: width / 2
                                anchors.verticalCenter: parent.verticalCenter
                                x: opts.drmWakeReset ? parent.width - width - px(4) : px(4)
                                color: "#ffffff"
                            }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.listIndex = opts.screenSleepOptions.length
                        onClicked: {
                            root.listIndex = opts.screenSleepOptions.length
                            root.activateFocused()
                        }
                    }
                }
            }
        }

        // Keyboard page
        Rectangle {
            visible: root.page === "keyboard"
            objectName: "keyboardToggle"
            width: Math.min(parent.width, px(920))
            height: px(86)
            radius: px(14)
            color: root.accentTint(0.18)
            border.width: px(3)
            border.color: root.accentColor

            Item {
                anchors.fill: parent
                anchors.leftMargin: px(22)
                anchors.rightMargin: px(22)

                Column {
                    anchors.left: parent.left
                    anchors.right: kbSwitch.left
                    anchors.rightMargin: px(16)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: px(3)

                    Text {
                        width: parent.width
                        text: "Cerrar el teclado automáticamente al pulsar Aceptar"
                        color: "#ffffff"
                        font.pixelSize: px(20)
                        font.bold: true
                        elide: Text.ElideRight
                    }

                    Text {
                        width: parent.width
                        text: "Si está desactivado, el teclado permanece abierto para seguir escribiendo"
                        color: "#a9b3c5"
                        font.pixelSize: px(14)
                        elide: Text.ElideRight
                    }
                }

                Rectangle {
                    id: kbSwitch
                    width: px(60)
                    height: px(32)
                    radius: height / 2
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    color: opts.keyboardCloseOnAccept ? root.accentColor : "#364154"

                    Rectangle {
                        width: px(24)
                        height: px(24)
                        radius: width / 2
                        anchors.verticalCenter: parent.verticalCenter
                        x: opts.keyboardCloseOnAccept ? parent.width - width - px(4) : px(4)
                        color: "#ffffff"
                    }
                }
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
                    color: focused ? root.activeFillColor : "#1f2836"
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

        // Updates page
        Column {
            visible: root.page === "updates"
            objectName: "updatesPage"
            width: Math.min(parent.width, px(920))
            spacing: px(12)

            Rectangle {
                width: parent.width
                height: summaryCol.implicitHeight + px(28)
                radius: px(14)
                color: "#1b2432"
                border.width: 1
                border.color: "#30394a"

                Column {
                    id: summaryCol
                    anchors.fill: parent
                    anchors.margins: px(14)
                    spacing: px(6)

                    Row {
                        width: parent.width
                        spacing: px(24)

                        Text {
                            objectName: "installedVersionText"
                            text: "Versión instalada: " + (opts.installedVersion !== "" ? ("v" + opts.installedVersion) : "desconocida")
                            color: "#f6f7fb"
                            font.pixelSize: px(18)
                            font.bold: true
                        }

                        Text {
                            objectName: "previousVersionText"
                            text: "Anterior disponible: " + (opts.hasRollback ? (opts.previousVersion !== "" ? ("v" + opts.previousVersion) : "sí") : "ninguna")
                            color: opts.hasRollback ? "#b9c8e8" : "#7e8a9e"
                            font.pixelSize: px(16)
                        }
                    }

                    Text {
                        visible: !opts.canUpdate && opts.updateBlockedReason !== ""
                        width: parent.width
                        text: opts.updateBlockedReason
                        color: "#f0c36d"
                        font.pixelSize: px(15)
                        wrapMode: Text.Wrap
                    }

                    Text {
                        visible: opts.updateStatusText !== ""
                        objectName: "updateStatusText"
                        width: parent.width
                        text: opts.updateStatusText
                        color: "#9be0b5"
                        font.pixelSize: px(15)
                        wrapMode: Text.Wrap
                    }

                    Text {
                        visible: opts.updateSystemWarning !== ""
                        width: parent.width
                        text: opts.updateSystemWarning
                        color: "#f0c36d"
                        font.pixelSize: px(14)
                        wrapMode: Text.Wrap
                    }

                    Text {
                        visible: opts.updateErrorText !== ""
                        objectName: "updateErrorText"
                        width: parent.width
                        text: opts.updateErrorText
                        color: "#ff9b9b"
                        font.pixelSize: px(15)
                        wrapMode: Text.Wrap
                    }
                }
            }

            // 0: Check for updates
            Rectangle {
                objectName: "updateCheckBtn"
                readonly property bool focused: root.listIndex === 0
                width: parent.width
                height: px(64)
                radius: px(12)
                color: focused ? root.activeFillColor : "#1f2836"
                border.width: focused ? px(3) : 1
                border.color: focused ? root.accentColor : "#30394a"

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: px(18)
                    anchors.right: parent.right
                    anchors.rightMargin: px(18)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: px(2)

                    Text {
                        text: "Buscar actualizaciones"
                        color: "#ffffff"
                        font.pixelSize: px(19)
                        font.bold: true
                    }
                    Text {
                        text: "Consulta si hay una nueva versión en GitHub sin bloquear la interfaz"
                        color: "#a9b3c5"
                        font.pixelSize: px(14)
                        elide: Text.ElideRight
                        width: parent.width
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onEntered: root.listIndex = 0
                    onClicked: {
                        root.listIndex = 0
                        opts.checkForUpdates()
                    }
                }
            }

            // 1: Apply available update
            Rectangle {
                id: updateApplyBtn
                objectName: "updateApplyBtn"
                readonly property bool focused: root.listIndex === 1
                readonly property bool enabledAction: opts.updateAvailable && opts.canUpdate
                width: parent.width
                height: px(64)
                radius: px(12)
                opacity: enabledAction ? 1.0 : 0.55
                color: focused ? root.activeFillColor : "#1f2836"
                border.width: focused ? px(3) : 1
                border.color: focused ? root.accentColor : "#30394a"

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: px(18)
                    anchors.right: parent.right
                    anchors.rightMargin: px(18)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: px(2)

                    Text {
                        text: opts.updateAvailable
                              ? ("Actualizar a " + opts.availableVersion)
                              : "Actualizar versión"
                        color: "#ffffff"
                        font.pixelSize: px(19)
                        font.bold: true
                    }
                    Text {
                        text: updateApplyBtn.enabledAction
                              ? "Descarga, valida sintaxis y conserva copia para rollback automático"
                              : (!opts.canUpdate ? "No disponible en esta instalación" : "No hay ninguna actualización pendiente")
                        color: "#a9b3c5"
                        font.pixelSize: px(14)
                        elide: Text.ElideRight
                        width: parent.width
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onEntered: root.listIndex = 1
                    onClicked: {
                        root.listIndex = 1
                        if (parent.enabledAction) {
                            root.updateConfirmIndex = 1
                            root.updateConfirmMode = "apply"
                        }
                    }
                }
            }

            // 2: Rollback to previous version (always visible)
            Rectangle {
                objectName: "updateRollbackBtn"
                readonly property bool focused: root.listIndex === 2
                width: parent.width
                height: px(64)
                radius: px(12)
                opacity: opts.hasRollback ? 1.0 : 0.55
                color: focused ? root.activeFillColor : "#1f2836"
                border.width: focused ? px(3) : 1
                border.color: focused ? root.accentColor : "#30394a"

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: px(18)
                    anchors.right: parent.right
                    anchors.rightMargin: px(18)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: px(2)

                    Text {
                        text: opts.hasRollback && opts.previousVersion !== ""
                              ? ("Volver a la versión anterior (v" + opts.previousVersion + ")")
                              : "Volver a la versión anterior"
                        color: "#ffffff"
                        font.pixelSize: px(19)
                        font.bold: true
                    }
                    Text {
                        text: opts.hasRollback
                              ? "Restaura la instalación previa sin necesidad de conexión"
                              : "Aún no hay una copia anterior guardada en este dispositivo"
                        color: "#a9b3c5"
                        font.pixelSize: px(14)
                        elide: Text.ElideRight
                        width: parent.width
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onEntered: root.listIndex = 2
                    onClicked: {
                        root.listIndex = 2
                        if (opts.hasRollback) {
                            root.updateConfirmIndex = 1
                            root.updateConfirmMode = "rollback"
                        }
                    }
                }
            }

            // 3: Channel toggle
            Rectangle {
                objectName: "updateChannelBtn"
                readonly property bool focused: root.listIndex === 3
                width: parent.width
                height: px(64)
                radius: px(12)
                color: focused ? root.activeFillColor : "#1f2836"
                border.width: focused ? px(3) : 1
                border.color: focused ? root.accentColor : "#30394a"

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: px(18)
                    anchors.right: parent.right
                    anchors.rightMargin: px(18)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: px(2)

                    Text {
                        text: opts.updateChannel === "branch"
                              ? ("Canal: Rama " + opts.updateBranch)
                              : (opts.updateChannel === "tags"
                                 ? "Canal: Tags (v*)"
                                 : "Canal: Releases oficiales")
                        color: "#ffffff"
                        font.pixelSize: px(19)
                        font.bold: true
                    }
                    Text {
                        text: "Pulsa para alternar entre Releases, Tags (v*) y rama de desarrollo"
                        color: "#a9b3c5"
                        font.pixelSize: px(14)
                        elide: Text.ElideRight
                        width: parent.width
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onEntered: root.listIndex = 3
                    onClicked: {
                        root.listIndex = 3
                        opts.toggleUpdateChannel()
                    }
                }
            }
        }

        // About page
        Column {
            visible: root.page === "about"
            width: Math.min(parent.width, px(920))
            spacing: px(10)

            Text { text: "Versión: " + (opts.installedVersion !== "" ? opts.installedVersion : "0.0.14.4"); color: "#f7f8fc"; font.pixelSize: px(22) }
            Text { text: "Creador: JVal-gh · Colaboración: Codex, Claude y Gemini/Antigravity"; color: "#dce3ef"; font.pixelSize: px(20) }
            Text { text: "Licencia: GPLv3"; color: "#dce3ef"; font.pixelSize: px(20) }
            Text { text: "Dependencias: Python 3.11+, PySide6, evdev, XFCE, BlueZ, systemd"; color: "#a9b3c5"; font.pixelSize: px(18) }
        }

        Text {
            text: root.page === "accent"
                  ? "◀ ▶ ▲ ▼ / ELEGIR BLOQUE    ·    A / ENTRAR O FIJAR    ·    B / VOLVER"
                  : "◀ ▶ ▲ ▼ / NAVEGAR   ·   A / ABRIR O APLICAR   ·   B / VOLVER"
            color: "#9aa6b8"
            font.pixelSize: px(15)
        }
    }

    // Confirmation modal for prerendered particle resize
    Rectangle {
        id: prerenderConfirmDialog
        objectName: "prerenderConfirmDialog"
        visible: opts.prerenderConfirmVisible
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.05, 0.08, 0.80)
        z: 50

        Rectangle {
            width: Math.min(parent.width - px(96), px(620))
            height: confirmCol.implicitHeight + px(56)
            radius: px(18)
            anchors.centerIn: parent
            color: "#1b2432"
            border.width: px(2)
            border.color: root.accentColor

            Column {
                id: confirmCol
                anchors.fill: parent
                anchors.margins: px(28)
                spacing: px(18)

                Text {
                    text: "Prerenderizar partículas"
                    color: "#f6f7fb"
                    font.pixelSize: px(26)
                    font.bold: true
                }

                Text {
                    width: parent.width
                    text: "Para cambiar el tamaño a " + Math.round(opts.pendingParticleScale * 100)
                          + "% es necesario prerenderizar las partículas sobrescribiendo las del tema actual (sin crear ficheros adicionales). ¿Deseas continuar?"
                    color: "#c8d2e3"
                    font.pixelSize: px(17)
                    wrapMode: Text.Wrap
                }

                Row {
                    anchors.right: parent.right
                    spacing: px(12)

                    Rectangle {
                        id: prerenderCancelBtn
                        objectName: "prerenderCancelBtn"
                        readonly property bool focused: root.prerenderConfirmIndex === 0
                        width: cancelLbl.implicitWidth + px(36)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: cancelLbl
                            anchors.centerIn: parent
                            text: "Cancelar"
                            color: "#ffffff"
                            font.pixelSize: px(17)
                            font.bold: prerenderCancelBtn.focused
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.prerenderConfirmIndex = 0
                            onClicked: opts.cancelParticlePrerender()
                        }
                    }

                    Rectangle {
                        objectName: "prerenderAcceptBtn"
                        readonly property bool focused: root.prerenderConfirmIndex === 1
                        width: acceptLbl.implicitWidth + px(36)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: acceptLbl
                            anchors.centerIn: parent
                            text: "Aceptar"
                            color: "#ffffff"
                            font.pixelSize: px(17)
                            font.bold: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.prerenderConfirmIndex = 1
                            onClicked: opts.confirmParticlePrerender()
                        }
                    }
                }
            }
        }
    }

    // Progress overlay while prerendering particles
    Rectangle {
        id: prerenderProgressOverlay
        objectName: "prerenderProgressOverlay"
        visible: opts.prerendering
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.05, 0.08, 0.84)
        z: 60

        Rectangle {
            width: Math.min(parent.width - px(96), px(560))
            height: progCol.implicitHeight + px(56)
            radius: px(18)
            anchors.centerIn: parent
            color: "#1b2432"
            border.width: px(2)
            border.color: root.accentColor

            Column {
                id: progCol
                anchors.fill: parent
                anchors.margins: px(28)
                spacing: px(16)

                Text {
                    text: "Prerenderizando partículas…"
                    color: "#f6f7fb"
                    font.pixelSize: px(24)
                    font.bold: true
                }

                Rectangle {
                    width: parent.width
                    height: px(16)
                    radius: height / 2
                    color: "#2b3648"

                    Rectangle {
                        objectName: "prerenderProgressBar"
                        width: Math.max(0, Math.min(1, opts.prerenderProgress)) * parent.width
                        height: parent.height
                        radius: height / 2
                        color: root.accentColor
                    }
                }

                Text {
                    objectName: "prerenderProgressText"
                    text: Math.round(Math.max(0, Math.min(1, opts.prerenderProgress)) * 100) + "% completado"
                    color: "#c8d2e3"
                    font.pixelSize: px(16)
                }
            }
        }
    }

    // Confirmation modal for applying an update or rolling back
    Rectangle {
        id: updateConfirmOverlay
        objectName: "updateConfirmOverlay"
        visible: root.updateConfirmMode !== ""
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.05, 0.08, 0.80)
        z: 55

        Rectangle {
            width: Math.min(parent.width - px(96), px(580))
            height: updConfirmCol.implicitHeight + px(56)
            radius: px(18)
            anchors.centerIn: parent
            color: "#1b2432"
            border.width: px(2)
            border.color: root.accentColor

            Column {
                id: updConfirmCol
                anchors.fill: parent
                anchors.margins: px(28)
                spacing: px(16)

                Text {
                    text: root.updateConfirmMode === "rollback"
                          ? "Confirmar rollback"
                          : "Confirmar actualización"
                    color: "#f6f7fb"
                    font.pixelSize: px(24)
                    font.bold: true
                }

                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: root.updateConfirmMode === "rollback"
                          ? ("Se restaurará la instalación anterior" + (opts.previousVersion !== "" ? (" (v" + opts.previousVersion + ")") : "") + " y Whale se reiniciará. Tus ajustes y tiles se conservan.")
                          : ("Se instalará " + opts.availableVersion + " guardando copia de la versión actual para rollback y Whale se reiniciará.")
                    color: "#c8d2e3"
                    font.pixelSize: px(17)
                }

                Row {
                    anchors.right: parent.right
                    spacing: px(14)

                    Rectangle {
                        id: updateCancelBtn
                        objectName: "updateCancelBtn"
                        readonly property bool focused: root.updateConfirmIndex === 0
                        width: updCancelLbl.implicitWidth + px(36)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: updCancelLbl
                            anchors.centerIn: parent
                            text: "Cancelar"
                            color: "#ffffff"
                            font.pixelSize: px(17)
                            font.bold: updateCancelBtn.focused
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.updateConfirmIndex = 0
                            onClicked: root.updateConfirmMode = ""
                        }
                    }

                    Rectangle {
                        objectName: "updateAcceptBtn"
                        readonly property bool focused: root.updateConfirmIndex === 1
                        width: updAcceptLbl.implicitWidth + px(36)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: updAcceptLbl
                            anchors.centerIn: parent
                            text: "Aceptar"
                            color: "#ffffff"
                            font.pixelSize: px(17)
                            font.bold: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.updateConfirmIndex = 1
                            onClicked: {
                                var mode = root.updateConfirmMode
                                root.updateConfirmMode = ""
                                if (mode === "apply") opts.applyUpdate()
                                else if (mode === "rollback") opts.rollbackUpdate()
                            }
                        }
                    }
                }
            }
        }
    }

    // Busy overlay while checking, downloading, or rolling back
    Rectangle {
        id: updateBusyOverlay
        objectName: "updateBusyOverlay"
        visible: opts.updateBusy
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.05, 0.08, 0.84)
        z: 65

        Rectangle {
            width: Math.min(parent.width - px(96), px(520))
            height: updBusyCol.implicitHeight + px(56)
            radius: px(18)
            anchors.centerIn: parent
            color: "#1b2432"
            border.width: px(2)
            border.color: root.accentColor

            Column {
                id: updBusyCol
                anchors.fill: parent
                anchors.margins: px(28)
                spacing: px(12)

                Text {
                    text: "Actualizaciones"
                    color: "#f6f7fb"
                    font.pixelSize: px(22)
                    font.bold: true
                }

                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: opts.updateBusyText !== "" ? opts.updateBusyText : "Procesando…"
                    color: "#c8d2e3"
                    font.pixelSize: px(17)
                }
            }
        }
    }

    // Sudo authentication modal when an update changes system files
    Rectangle {
        id: updateSudoOverlay
        objectName: "updateSudoOverlay"
        visible: opts.sudoPromptVisible
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.05, 0.08, 0.84)
        z: 60

        Rectangle {
            width: Math.min(parent.width - px(96), px(620))
            height: sudoCol.implicitHeight + px(56)
            radius: px(18)
            anchors.centerIn: parent
            color: "#1b2432"
            border.width: px(2)
            border.color: root.accentColor

            Column {
                id: sudoCol
                anchors.fill: parent
                anchors.margins: px(28)
                spacing: px(14)

                Text {
                    text: "Privilegios de sudo"
                    color: "#f6f7fb"
                    font.pixelSize: px(24)
                    font.bold: true
                }

                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: opts.sudoPromptMessage !== "" ? opts.sudoPromptMessage : "Esta actualización incluye cambios de sistema que requieren sudo."
                    color: "#c8d2e3"
                    font.pixelSize: px(16)
                }

                // 0: Username
                Rectangle {
                    objectName: "sudoUserField"
                    readonly property bool focused: root.sudoFocusIndex === 0
                    width: parent.width
                    height: px(54)
                    radius: px(10)
                    color: focused ? root.activeFillColor : "#121822"
                    border.width: focused ? px(3) : 1
                    border.color: focused ? root.accentColor : "#3e4c66"

                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: px(16)
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Usuario:  " + (root.sudoDraftUser !== "" ? root.sudoDraftUser : opts.sudoUsername)
                        color: "#ffffff"
                        font.pixelSize: px(17)
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.sudoFocusIndex = 0
                        onClicked: {
                            root.sudoFocusIndex = 0
                            root.openFieldKeyboard("sudo_user", root.sudoDraftUser || opts.sudoUsername, "Usuario con sudo")
                        }
                    }
                }

                // 1: Password (masked)
                Rectangle {
                    objectName: "sudoPassField"
                    readonly property bool focused: root.sudoFocusIndex === 1
                    width: parent.width
                    height: px(54)
                    radius: px(10)
                    color: focused ? root.activeFillColor : "#121822"
                    border.width: focused ? px(3) : 1
                    border.color: focused ? root.accentColor : "#3e4c66"

                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: px(16)
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.sudoDraftPass.length > 0
                              ? ("Contraseña:  " + "•".repeat(root.sudoDraftPass.length))
                              : "Contraseña:  (pulsa para escribir)"
                        color: root.sudoDraftPass.length > 0 ? "#ffffff" : "#9aa6b8"
                        font.pixelSize: px(17)
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onEntered: root.sudoFocusIndex = 1
                        onClicked: {
                            root.sudoFocusIndex = 1
                            root.openFieldKeyboard("sudo_pass", root.sudoDraftPass, "Contraseña de sudo")
                        }
                    }
                }

                Text {
                    visible: opts.sudoErrorText !== ""
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: opts.sudoErrorText
                    color: "#ff9b9b"
                    font.pixelSize: px(15)
                }

                Row {
                    anchors.right: parent.right
                    spacing: px(14)

                    Rectangle {
                        id: sudoSkipBtn
                        objectName: "sudoSkipBtn"
                        readonly property bool focused: root.sudoFocusIndex === 2
                        width: sudoSkipLbl.implicitWidth + px(32)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: sudoSkipLbl
                            anchors.centerIn: parent
                            text: "Omitir y reiniciar"
                            color: "#ffffff"
                            font.pixelSize: px(16)
                            font.bold: sudoSkipBtn.focused
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.sudoFocusIndex = 2
                            onClicked: {
                                root.sudoDraftPass = ""
                                opts.skipSudoAndRestart()
                            }
                        }
                    }

                    Rectangle {
                        id: sudoApplyBtn
                        objectName: "sudoApplyBtn"
                        readonly property bool focused: root.sudoFocusIndex === 3
                        width: sudoApplyLbl.implicitWidth + px(32)
                        height: px(46)
                        radius: px(10)
                        color: focused ? root.activeFillColor : "#273144"
                        border.width: focused ? px(3) : 1
                        border.color: focused ? root.accentColor : "#3e4c66"

                        Text {
                            id: sudoApplyLbl
                            anchors.centerIn: parent
                            text: "Aplicar con sudo"
                            color: "#ffffff"
                            font.pixelSize: px(16)
                            font.bold: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: root.sudoFocusIndex = 3
                            onClicked: {
                                var passToSend = root.sudoDraftPass
                                root.sudoDraftPass = ""
                                opts.submitSudoUpdate(root.sudoDraftUser || opts.sudoUsername, passToSend)
                            }
                        }
                    }
                }
            }
        }
    }

    TextKeyboardOverlay {
        id: inlineKeyboard
        objectName: "optionsInlineKeyboard"
        anchors.fill: parent
        z: 70
        visible: root.textKeyboardField !== ""
        scaleFactor: root.scaleFactor
        accentColor: root.accentColor
        onAccepted: value => {
            var field = root.textKeyboardField
            root.textKeyboardField = ""
            if (field === "hex") {
                root.draftHex = String(value || "").trim()
                if (hexInput && hexInput.text !== root.draftHex) hexInput.text = root.draftHex
                if (root.syncHexColor()) root.finishColorBlock(false)
            } else if (field === "r") {
                root.draftR = String(value || "").trim()
                if (rInput && rInput.text !== root.draftR) rInput.text = root.draftR
                root.syncRgbColor()
            } else if (field === "g") {
                root.draftG = String(value || "").trim()
                if (gInput && gInput.text !== root.draftG) gInput.text = root.draftG
                root.syncRgbColor()
            } else if (field === "b") {
                root.draftB = String(value || "").trim()
                if (bInput && bInput.text !== root.draftB) bInput.text = root.draftB
                root.syncRgbColor()
            } else if (field === "sudo_user") {
                root.sudoDraftUser = String(value || "").trim()
            } else if (field === "sudo_pass") {
                root.sudoDraftPass = String(value || "")
            }
            root.forceActiveFocus()
        }
        onCancelled: {
            var field = root.textKeyboardField
            root.textKeyboardField = ""
            if (field === "hex") {
                root.finishColorBlock(true)
            }
            root.forceActiveFocus()
        }
    }
}
