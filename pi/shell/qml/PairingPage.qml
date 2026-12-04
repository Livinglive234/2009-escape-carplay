import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    Component.onCompleted: glue.phone("pair")

    ColumnLayout {
        anchors.centerIn: parent
        width: parent.width * 0.8
        spacing: 20
        Text {
            Layout.fillWidth: true
            text: "Pair a phone"
            horizontalAlignment: Text.AlignHCenter
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: "iPhone (Apple CarPlay): Settings > General > CarPlay > Available Cars.\n"
                  + "Android: Bluetooth settings, then accept Android Auto on the phone."
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: Theme.fontSize
        }
        FordButton { Layout.alignment: Qt.AlignHCenter; text: "Done"
                     onClicked: glue.button("phones") }
    }
}
