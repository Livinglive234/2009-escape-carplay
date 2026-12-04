// Paired phones: connected and in-range marked; tap to switch, forget, pair a new one.
// Priority order and the per-phone autoconnect flag come with glue's phone policy.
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
                         onClicked: glue.button("home") }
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
            model: glue.paired
            delegate: Rectangle {
                required property var modelData
                readonly property bool isConnected: modelData.name === glue.connectedPhone
                readonly property bool near: glue.inRange.indexOf(modelData.address) >= 0
                width: ListView.view.width
                height: 64
                radius: Theme.radius
                color: Theme.panel
                border.color: isConnected ? Theme.accent : Theme.buttonBorder

                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    ColumnLayout {
                        Layout.fillWidth: true
                        Text { text: modelData.name; color: Theme.text
                               font.family: Theme.font; font.pixelSize: Theme.fontSize }
                        Text {
                            text: isConnected ? "Connected" : (near ? "In range" : "Not in range")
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
                        text: "Forget"; implicitWidth: 100; implicitHeight: 44
                        onClicked: glue.phone("forget", modelData.address)
                    }
                }
            }
        }
    }
}
