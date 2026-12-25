import QtQuick
import Whale.Background 1.0

Item {
    id: root

    property alias mode: surface.mode
    property alias imagePath: surface.imagePath
    property alias accentColor: surface.accentColor
    property alias particleScale: surface.particleScale
    property alias suspended: surface.suspended
    property alias persistSettings: surface.persistSettings

    function apply(mode, path) {
        surface.apply(mode, path === undefined ? "" : path)
    }

    function loadFromSettings() {
        surface.loadFromSettings()
    }

    function refreshSystem(force) {
        surface.refreshSystem(Boolean(force))
    }

    WhaleBackgroundItem {
        id: surface
        objectName: "backgroundSurface"
        anchors.fill: parent
    }
}
