import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                     onClicked: glue.button("home") }
        FordButton { text: Theme.night ? "Day colours" : "Night colours"; implicitWidth: 220
                     onClicked: Theme.night = !Theme.night }
        Item { Layout.fillHeight: true }
    }
}
