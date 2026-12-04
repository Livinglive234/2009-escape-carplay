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
                // The connected phone's system as its logo; with no phone, both (dimmed).
                Layout.fillWidth: true; Layout.fillHeight: true
                enabled: glue.connectedPhone !== ""
                onClicked: glue.button("carplay")
                Column {
                    anchors.centerIn: parent
                    spacing: 6
                    SystemLogo {
                        anchors.horizontalCenter: parent.horizontalCenter
                        kind: glue.kind !== "" ? glue.kind : "carplay"
                        logoHeight: glue.kind !== "" ? 64 : 36
                    }
                    SystemLogo {
                        anchors.horizontalCenter: parent.horizontalCenter
                        kind: glue.kind === "" ? "android-auto" : ""
                        logoHeight: 36
                    }
                }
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
