// Wi-Fi (plan §3): the saved networks that are in range. EscaPi never joins Wi-Fi on its own;
// tap Connect to join one. New networks are added from the desktop. glue drives NetworkManager.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    readonly property var w: glue.wifi || ({})
    readonly property var nets: w.networks || []
    // opening the page doesn't scan: the radio stays quiet until Scan (plan §3)
    Component.onCompleted: glue.wifiAction("list")

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: Theme.margin

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("settings") }       // opened from Settings
            Text {
                Layout.fillWidth: true
                text: "Wi-Fi"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            FordButton { text: w.scanning ? "Scanning…" : "Scan"; implicitWidth: 130; implicitHeight: 40
                         enabled: !w.scanning; onClicked: glue.wifiAction("scan") }
        }

        Text {
            Layout.fillWidth: true
            text: w.error ? w.error
                  : w.ip ? "Connected · " + w.ip
                  : !w.radio ? (w.scanned_ago !== null && w.scanned_ago !== undefined
                               ? "Wi-Fi radio off · last scan " + Math.round(w.scanned_ago / 60) + " min ago · Scan to look again"
                               : "Wi-Fi radio off · press Scan to look for saved networks")
                  : "Saved networks in range. EscaPi never joins Wi-Fi on its own."
            color: w.error ? "#ffb020" : Theme.textDim
            elide: Text.ElideRight
            font.family: Theme.font; font.pixelSize: 14
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: nets
            delegate: Rectangle {
                required property var modelData
                readonly property bool busy: w.busy === modelData.uuid
                width: ListView.view.width
                height: 64
                radius: Theme.radius
                color: Theme.panel
                border.color: modelData.active ? Theme.accent : Theme.buttonBorder

                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 10
                    Row {                                   // signal: four bars
                        spacing: 2
                        Layout.alignment: Qt.AlignVCenter
                        Repeater {
                            model: 4
                            Rectangle {
                                required property int index
                                width: 5; height: 6 + index * 5
                                anchors.bottom: parent.bottom
                                color: modelData.signal >= (index + 1) * 22 ? Theme.text : Theme.buttonBottom
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Text { text: modelData.ssid
                                   color: Theme.text; elide: Text.ElideRight; Layout.maximumWidth: parent.width - 24
                                   font.family: Theme.font; font.pixelSize: Theme.fontSize }
                            Item {                          // a padlock, drawn (no emoji font on the Pi)
                                visible: !!modelData.secure
                                implicitWidth: 12; implicitHeight: 16
                                Layout.alignment: Qt.AlignVCenter
                                Rectangle { x: 2; y: 0; width: 8; height: 10; radius: 4; color: "transparent"
                                            border.color: Theme.textDim; border.width: 2 }
                                Rectangle { y: 6; width: 12; height: 10; radius: 2; color: Theme.textDim }
                            }
                            Item { Layout.fillWidth: true }
                        }
                        Text { text: busy ? "Working…" : modelData.active ? "Connected" : "In range"
                               color: modelData.active ? Theme.accent : Theme.textDim
                               font.family: Theme.font; font.pixelSize: 14 }
                    }
                    FordButton {
                        text: modelData.active ? "Disconnect" : "Connect"
                        implicitWidth: 140; implicitHeight: 44
                        enabled: !w.busy
                        onClicked: glue.wifiAction(modelData.active ? "disconnect" : "connect", modelData.uuid)
                    }
                    FordButton {
                        text: forgetArmed ? "Sure?" : "Forget"
                        property bool forgetArmed: false
                        implicitWidth: 100; implicitHeight: 44
                        enabled: !w.busy
                        Timer { id: disarm; interval: 3000; onTriggered: parent.forgetArmed = false }
                        onClicked: {
                            if (!forgetArmed) { forgetArmed = true; disarm.restart(); return }
                            glue.wifiAction("forget", modelData.uuid)
                        }
                    }
                }
            }
            Text {
                anchors.centerIn: parent
                visible: nets.length === 0 && !w.scanning
                text: "No saved networks in range.\nAdd new ones from the desktop."
                horizontalAlignment: Text.AlignHCenter
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: Theme.fontSize
            }
        }
    }
}
