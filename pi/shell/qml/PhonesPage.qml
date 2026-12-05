// Paired phones: connected and in-range marked; tap to switch, forget, pair a new one.
// Listed in priority order (glue connects the first one in range with Auto on); arrows reorder.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    Component.onCompleted: glue.phone("inrange")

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
                text: "Phones"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            FordButton { text: "Pair new"; implicitWidth: 130; implicitHeight: 40
                         onClicked: glue.button("pairing") }
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: glue.phones
            delegate: Rectangle {
                required property var modelData
                required property int index
                readonly property bool isConnected: modelData.connected
                readonly property bool near: modelData.inrange
                readonly property bool isConnecting: glue.connecting === modelData.address
                width: ListView.view.width
                height: 64
                radius: Theme.radius
                color: Theme.panel
                border.color: isConnected ? Theme.accent : Theme.buttonBorder

                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    ColumnLayout {
                        spacing: 2
                        FordButton { text: "▲"; implicitWidth: 44; implicitHeight: 26
                                     enabled: index > 0
                                     onClicked: glue.movePhone(modelData.address, index - 1) }
                        FordButton { text: "▼"; implicitWidth: 44; implicitHeight: 26
                                     enabled: index < glue.phones.length - 1
                                     onClicked: glue.movePhone(modelData.address, index + 1) }
                    }
                    SystemLogo {                    // which system this phone uses, once known
                        kind: modelData.kind
                        logoHeight: 32
                        labelSize: 12
                        showLabel: false
                        Layout.preferredWidth: 80       // same column width on every row
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Text { text: modelData.name; color: Theme.text
                               font.family: Theme.font; font.pixelSize: Theme.fontSize }
                        Text {
                            text: isConnected ? "Connected"
                                  : isConnecting ? "Connecting…"
                                  : (near ? "In range" : "Not in range")
                            color: isConnected ? Theme.accent : Theme.textDim
                            font.family: Theme.font; font.pixelSize: 14
                        }
                    }
                    FordButton {
                        text: isConnected ? "Disconnect" : "Connect"
                        implicitWidth: 140; implicitHeight: 44
                        enabled: isConnected || near
                        onClicked: isConnected ? glue.phone("disconnect")
                                               : glue.phone("connect", modelData.address)
                    }
                    FordButton {
                        text: modelData.autoconnect ? "Auto: on" : "Auto: off"
                        implicitWidth: 120; implicitHeight: 44
                        onClicked: glue.setAutoconnect(modelData.address, !modelData.autoconnect)
                    }
                    FordButton {
                        text: "Forget"; implicitWidth: 100; implicitHeight: 44
                        onClicked: glue.phone("forget", modelData.address)
                    }
                }
            }
        }
    }
}
