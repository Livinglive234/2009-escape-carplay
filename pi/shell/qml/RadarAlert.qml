// A watched wireless device nearby (plan §3, wireless radar): a banner across the top of the
// screen with a short chime, over any screen including CarPlay. Its own window so it can sit
// over FastCarPlay's, like the volume popup (labwc rule on the title "escapi-radar-alert").
// Goes away after a few seconds, or on a tap (which opens the radar page).
import QtQuick
import QtQuick.Window
import QtMultimedia

Window {
    id: win
    title: "escapi-radar-alert"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: 560
    height: 64
    visible: false
    x: transientParent ? transientParent.x + (transientParent.width - width) / 2 : 0
    y: transientParent ? transientParent.y + 8 : 0

    property var alert: ({})

    Connections {
        target: glue
        function onRadarAlert(a) {
            console.info("radar alert:", a.label, a.kind, a.rssi)
            win.alert = a
            win.visible = true
            hide.restart()
            chime.play()
        }
    }
    Timer { id: hide; interval: 6000; onTriggered: win.visible = false }

    // a short two-tone chime, made on the fly (no sound file to ship)
    SoundEffect {
        id: chime
        source: "qrc:/Shell/radar-chime.wav"
        volume: 0.6
    }

    Rectangle {
        anchors.fill: parent
        radius: 10
        color: "#e01a0606"
        border.color: "#ff4d4d"; border.width: 2
        Row {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left; anchors.leftMargin: 14
            spacing: 12
            Rectangle {
                width: 14; height: 14; radius: 7; color: "#ff4d4d"
                anchors.verticalCenter: parent.verticalCenter
                SequentialAnimation on opacity {
                    loops: Animation.Infinite; running: win.visible
                    NumberAnimation { to: 0.2; duration: 400 }
                    NumberAnimation { to: 1; duration: 400 }
                }
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter
                Text {
                    text: (win.alert.label || "Watched device") + " nearby"
                    color: "white"; font.family: Theme.font; font.pixelSize: 20; font.bold: true
                }
                Text {
                    text: (win.alert.kind === "ble" ? "Bluetooth" : win.alert.kind === "ap" ? "Wi-Fi network" : "Wi-Fi device")
                          + (win.alert.name ? " · " + win.alert.name : "")
                          + " · " + win.alert.rssi + " dBm"
                    color: "#ffb0b0"; font.family: Theme.font; font.pixelSize: 13
                }
            }
        }
        MouseArea {
            anchors.fill: parent
            onClicked: { win.visible = false; glue.button("radar") }
        }
    }
}
