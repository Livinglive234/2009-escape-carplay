// Developer bar (--dev): stands in for what the car reports, for laptop testing.
import QtQuick
import QtQuick.Layouts

Rectangle {
    height: 48
    color: "#222"
    RowLayout {
        anchors.fill: parent
        anchors.margins: 6
        spacing: 6
        Repeater {
            model: [
                { label: "Ford boot done", act: () => glue.fordBootDone() },
                { label: "SYNC on", act: () => glue.syncScreen(true) },
                { label: "SYNC off", act: () => glue.syncScreen(false) },
                { label: "Tap SYNC button", act: () => glue.syncButtonTap() }
            ]
            delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: area.pressed ? "#555" : "#333"
                radius: 4
                Text { anchors.centerIn: parent; text: modelData.label; color: "#ddd"
                       font.pixelSize: 13 }
                MouseArea { id: area; anchors.fill: parent; onClicked: modelData.act() }
            }
        }
    }
}
