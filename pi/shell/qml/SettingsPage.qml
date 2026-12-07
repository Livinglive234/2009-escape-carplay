// Settings: what glue keeps on /data (it echoes each change back), plus the shell's own colors.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background

    component SettingRow: Rectangle {
        id: row
        property string label
        property string detail
        property bool on
        property bool available: true
        signal toggled()
        Layout.fillWidth: true
        implicitHeight: 64
        radius: Theme.radius
        color: Theme.panel
        border.color: Theme.buttonBorder
        opacity: available ? 1 : 0.5
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 12; anchors.rightMargin: 8
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text { Layout.fillWidth: true; elide: Text.ElideRight
                       text: row.label; color: Theme.text
                       font.family: Theme.font; font.pixelSize: Theme.fontSize }
                Text { Layout.fillWidth: true; elide: Text.ElideRight
                       text: row.detail; color: Theme.textDim
                       font.family: Theme.font; font.pixelSize: 13 }
            }
            FordButton {
                implicitWidth: 100; implicitHeight: 44
                enabled: row.available
                text: row.on ? "On" : "Off"
                onClicked: row.toggled()
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("home") }
            Text {
                Layout.fillWidth: true
                text: "Settings"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            Item { implicitWidth: 100 }
        }

        Flickable {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentHeight: rows.implicitHeight
            ColumnLayout {
                id: rows
                width: parent.width
                spacing: 8

                SettingRow {
                    label: "Show phone at start-up"
                    detail: "Open Apple CarPlay / Android Auto when a phone connects after the radio starts"
                    on: glue.settings.startup_autoshow === true
                    onToggled: glue.setSetting("startup_autoshow", !on)
                }
                SettingRow {
                    label: "Show calls on screen"
                    detail: "Bring up the phone's call screen when a call starts"
                    on: glue.settings.call_screen === true
                    onToggled: glue.setSetting("call_screen", !on)
                }
                SettingRow {
                    label: "Navigation prompts on any source"
                    detail: glue.navAvailable
                            ? "Switch to SYNC for a prompt, then back to the radio, CD or SiriusXM"
                            : "Needs instant source switching, not available yet"
                    available: glue.navAvailable
                    on: glue.navAvailable && glue.settings.nav_cut_in === true
                    onToggled: glue.setSetting("nav_cut_in", !on)
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    FordButton { text: "Phones"; Layout.fillWidth: true; implicitHeight: 48
                                 onClicked: glue.button("phones") }
                    FordButton { text: "Wi-Fi"; Layout.fillWidth: true; implicitHeight: 48
                                 onClicked: glue.button("wifi") }
                    FordButton { text: "Desktop passcode"; Layout.fillWidth: true; implicitHeight: 48
                                 enabled: glue.desktop.passcode_set === true
                                 onClicked: passcodeChange.active = true }
                }
                SettingRow {
                    label: "Rear camera on any screen"
                    detail: "In reverse, show the rear camera from any screen, not only the Car page"
                    on: glue.settings.reverse_any_screen === true
                    onToggled: glue.setSetting("reverse_any_screen", !on)
                }
                SettingRow {
                    label: "Radar alerts"
                    detail: "A chime and a banner when a watched device (Axon, Cradlepoint, Flock...) is near"
                    on: glue.settings.radar_alerts === true
                    onToggled: glue.setSetting("radar_alerts", !on)
                }
                SettingRow {
                    label: "Show car hotspots on the radar"
                    detail: "Ford, GM, Tesla and other car makers' Wi-Fi hotspots and modules (never alerts)"
                    on: glue.settings.radar_show_cars === true
                    onToggled: glue.setSetting("radar_show_cars", !on)
                }
                SettingRow {
                    label: "Label private-address devices on the radar"
                    detail: "Devices that hide their address show as \"Private address\"; off shows their own name instead"
                    on: glue.settings.radar_private_label !== false
                    onToggled: glue.setSetting("radar_private_label", !on)
                }
                SettingRow {
                    label: "Night colors"
                    detail: "Until the headlight signal is read from the car"
                    on: Theme.night
                    onToggled: Theme.night = !Theme.night
                }
            }
        }

        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: "EscaPi " + (glue.version !== "" ? glue.version : "")
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
        }
    }

    // change the desktop passcode (current, new, again), over the page
    Loader {
        id: passcodeChange
        anchors.fill: parent
        active: false
        sourceComponent: DesktopLockPage { mode: "change"; onDone: closer.start() }
        Timer { id: closer; interval: 1200; onTriggered: passcodeChange.active = false }
    }
}
