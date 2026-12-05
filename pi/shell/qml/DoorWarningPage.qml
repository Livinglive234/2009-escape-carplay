// Door open while moving (plan §14): full screen over whatever was showing, CarPlay included.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: "#3a0a0a"
    readonly property var names: ({ fl: "Driver door", fr: "Passenger door",
                                    rl: "Rear left door", rr: "Rear right door",
                                    liftgate: "Liftgate", glass: "Liftgate glass", hood: "Hood" })
    readonly property var open: glue.car.doors || []

    SequentialAnimation on opacity {
        running: true; loops: 2
        NumberAnimation { from: 0.6; to: 1; duration: 250 }
    }

    ColumnLayout {
        anchors.centerIn: parent
        width: parent.width * 0.8
        spacing: Theme.margin * 2

        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: "⚠"
            color: "#ffb020"; font.pixelSize: 72
        }
        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: (open.length ? open.map(d => names[d] || d).join(", ") : "Door")
                  + (open.length > 1 ? " are open" : " is open")
            color: "white"; font.family: Theme.font; font.pixelSize: 34; font.bold: true
        }
        CarModel {
            doors: open
            speedMph: typeof glue.car.speed_mph === "number" ? glue.car.speed_mph : 0
            lights: glue.car.lights || ({})
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 360
            Layout.preferredHeight: 160
        }
        FordButton {
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 240; implicitHeight: 60
            text: "Dismiss"
            onClicked: glue.button("dismiss-door-warning")
        }
    }
}
