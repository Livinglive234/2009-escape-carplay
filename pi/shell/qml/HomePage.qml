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
            FordButton {                    // Settings: a cog, drawn (no icon font on the Pi)
                implicitWidth: 52; implicitHeight: 40
                onClicked: glue.button("settings")
                Canvas {
                    anchors.centerIn: parent
                    width: 26; height: 26
                    onPaint: {
                        const c = getContext("2d"), r = width / 2, teeth = 8
                        c.reset(); c.translate(r, r); c.fillStyle = Theme.text
                        c.beginPath()
                        for (let i = 0; i < teeth * 2; i++) {
                            const a0 = i * Math.PI / teeth, a1 = (i + 1) * Math.PI / teeth
                            const rr = i % 2 ? r * 0.72 : r
                            c.arc(0, 0, rr, a0, a1)
                        }
                        c.closePath(); c.fill()
                        c.globalCompositeOperation = "destination-out"
                        c.beginPath(); c.arc(0, 0, r * 0.32, 0, 2 * Math.PI); c.fill()
                    }
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 3
            rowSpacing: Theme.margin
            columnSpacing: Theme.margin

            FordButton {
                // The connected phone's system: logo, name underneath. With no phone, both (dimmed).
                Layout.fillWidth: true; Layout.fillHeight: true
                enabled: glue.connectedPhone !== ""
                onClicked: glue.button("carplay")
                Row {
                    anchors.centerIn: parent
                    spacing: 16
                    SystemLogo {
                        kind: glue.kind !== "" ? glue.kind : "carplay"
                        logoHeight: glue.kind !== "" ? 64 : 40
                        labelSize: glue.kind !== "" ? Theme.fontSize : 14
                    }
                    SystemLogo {
                        kind: glue.kind === "" ? "android-auto" : ""
                        logoHeight: 40
                        labelSize: 14
                    }
                }
            }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Music"; onClicked: glue.button("music") }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Car"; onClicked: glue.button("car") }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Gauges"; onClicked: glue.button("gauges") }
            FordButton {
                // the desktop: parked only (glue checks too)
                readonly property bool parked: !(glue.car.speed_mph >= 1)
                Layout.fillWidth: true; Layout.fillHeight: true
                enabled: parked
                text: parked ? "Desktop" : "Desktop\n(park first)"
                onClicked: glue.button("desktop")
            }
            FordButton { Layout.fillWidth: true; Layout.fillHeight: true
                         text: "Radar"; onClicked: glue.button("radar") }
        }
    }
}
