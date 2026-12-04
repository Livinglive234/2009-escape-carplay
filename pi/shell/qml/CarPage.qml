// Car (plan §14): the car in 3D with the tyre pressures by each wheel; doors open on the model
// with a sweep to them; lock / unlock once the body module's command is found.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    readonly property var car: glue.car || ({})
    readonly property var tpms: car.tpms || ({})
    readonly property real lowPsi: 28

    component Tyre: Column {
        property string wheel
        property string title
        readonly property var t: tpms[wheel]
        readonly property bool low: t !== undefined && t.psi < lowPsi
        spacing: 2
        Text { text: title; color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14 }
        Text {
            text: t !== undefined ? t.psi.toFixed(0) + " psi" : "– psi"
            color: low ? "#ffb020" : Theme.text
            font.family: Theme.font; font.pixelSize: 26
        }
        Text { visible: t !== undefined && t.temp_c !== undefined
               text: t !== undefined && t.temp_c !== undefined ? t.temp_c.toFixed(0) + " °C" : ""
               color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14 }
    }

    CarModel {
        anchors.fill: parent
        anchors.topMargin: 50
        doors: car.doors || []
        showcase: true
    }

    // Tyres in the corners, laid out like the car from behind
    Tyre { wheel: "fl"; title: "Front left"; anchors { left: parent.left; top: parent.top
                                                       margins: Theme.margin; topMargin: 64 } }
    Tyre { wheel: "fr"; title: "Front right"; anchors { right: parent.right; top: parent.top
                                                        margins: Theme.margin; topMargin: 64 } }
    Tyre { wheel: "rl"; title: "Rear left"; anchors { left: parent.left; bottom: parent.bottom
                                                      margins: Theme.margin; bottomMargin: 72 } }
    Tyre { wheel: "rr"; title: "Rear right"; anchors { right: parent.right; bottom: parent.bottom
                                                       margins: Theme.margin; bottomMargin: 72 } }

    RowLayout {
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.margin }
        FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                     onClicked: glue.button("home") }
        Text {
            Layout.fillWidth: true
            text: "Car"
            horizontalAlignment: Text.AlignHCenter
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
        }
        Item { implicitWidth: 100 }
    }

    // Locks: off until the body module's lock command is found (plan §14)
    RowLayout {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom
                  margins: Theme.margin }
        spacing: Theme.margin
        FordButton { text: "Lock"; implicitWidth: 140; implicitHeight: 48; enabled: false }
        Text {
            text: car.locked === true ? "Locked" : car.locked === false ? "Unlocked" : ""
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: 16
        }
        FordButton { text: "Unlock"; implicitWidth: 140; implicitHeight: 48; enabled: false }
    }
}
