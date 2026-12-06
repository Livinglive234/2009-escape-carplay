import QtQuick
import QtQuick.Window

Window {
    id: win
    width: panelWidth
    height: panelHeight + (devMode ? dev.height : 0)
    visible: true
    color: Theme.background
    title: "shell"
    flags: devMode ? Qt.Window : Qt.FramelessWindowHint

    // The panel area: everything the driver sees.
    Item {
        id: panel
        width: panelWidth
        height: panelHeight

        Loader {
            anchors.fill: parent
            source: {
                switch (glue.page) {
                case "carplay": return "CarPlayPage.qml"
                case "factory-view": return "FactoryView.qml"
                case "phones": return "PhonesPage.qml"
                case "pairing": return "PairingPage.qml"
                case "music": return "MusicPage.qml"
                case "settings": return "SettingsPage.qml"
                case "gauges": return "GaugesPage.qml"
                case "car": return "CarPage.qml"
                case "door-warning": return "DoorWarningPage.qml"
                case "reverse": return "ReversePage.qml"
                case "performance": return "PerformancePage.qml"
                case "codes": return "CodesPage.qml"
                case "wifi": return "WifiPage.qml"
                case "hv-battery": return "HvBatteryPage.qml"
                case "radar": return "RadarPage.qml"
                case "desktop-lock": return "DesktopLockPage.qml"
                case "desktop": return "DesktopPage.qml"
                default: return "HomePage.qml"
                }
            }
        }

        Text {
            visible: !glue.connected
            anchors { right: parent.right; top: parent.top; margins: 6 }
            text: "glue not connected"
            color: "#ff7070"
            font.pixelSize: 14
        }
    }

    // Its own always-on-top window, so it shows over the CarPlay window too.
    VolumePopup {}
    RadarAlert {}

    DevBar {
        id: dev
        visible: devMode
        anchors.top: panel.bottom
        width: panelWidth
    }
}
