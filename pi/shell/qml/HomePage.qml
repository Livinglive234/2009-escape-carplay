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
            Text {
                text: glue.connectedPhone ? glue.connectedPhone : "No phone"
                color: Theme.textDim
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
            }
            Item { Layout.fillWidth: true }
            FordButton { text: "Factory"; implicitWidth: 120; implicitHeight: 40
                         onClicked: glue.button("factory") }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 3
            rowSpacing: Theme.margin
            columnSpacing: Theme.margin

            FordButton {
                Layout.fillWidth: true; Layout.fillHeight: true
                text: glue.projection !== "" ? glue.projection : "Apple CarPlay / Android Auto"  // nbsp: wrap only at the slash
                enabled: glue.connectedPhone !== ""
                onClicked: glue.button("carplay")
            }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Music"; onClicked: glue.button("music") }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Phones"; onClicked: glue.button("phones") }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Settings"; onClicked: glue.button("settings") }
        }
    }
}
