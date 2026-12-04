// USB stick music (player itself comes with the iPod path). "Send to SYNC" hands the console
// port to SYNC; "Back to Pi" returns it (the Pi can't see the port while SYNC has it).
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background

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
                text: "Music"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
        }
        Text {
            Layout.fillWidth: true
            Layout.fillHeight: true
            text: "No USB stick"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: Theme.fontSize
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: Theme.margin
            FordButton { text: "Send to SYNC"; implicitWidth: 200
                         onClicked: glue.button("send-to-sync") }
            FordButton { text: "Back to Pi"; implicitWidth: 200
                         onClicked: glue.button("back-to-pi") }
        }
    }
}
