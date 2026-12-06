// A button drawn like the factory ones. The same component draws the SYNC-screen button.
import QtQuick

Rectangle {
    id: root
    property alias text: label.text
    property bool checked: false       // a selected option (filters, tabs): drawn lit
    signal clicked()

    implicitWidth: 160
    implicitHeight: 56
    radius: Theme.radius
    border.color: Theme.buttonBorder
    border.width: 1
    opacity: enabled ? 1 : 0.4
    gradient: Gradient {
        GradientStop { position: 0; color: area.pressed || root.checked ? Theme.buttonPressed : Theme.buttonTop }
        GradientStop { position: 1; color: area.pressed ? Theme.buttonPressed : root.checked ? Theme.accent : Theme.buttonBottom }
    }

    Text {
        id: label
        anchors.centerIn: parent
        width: parent.width - 12
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap         // long labels ("Apple CarPlay / Android Auto") take two lines
        maximumLineCount: 2
        elide: Text.ElideRight
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: Theme.fontSize
    }

    MouseArea {
        id: area
        anchors.fill: parent
        onClicked: root.clicked()
    }
}
