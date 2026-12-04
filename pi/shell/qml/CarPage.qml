// Car (plan §14): the car in 3D. Tyre pressures sit on the tyres as they turn to face the screen;
// a low tyre turns amber and the view swings to it when the page opens. Doors open on the model
// with a sweep to them. Lock / unlock once the body module's command is found.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    readonly property var car: glue.car || ({})
    readonly property var tpms: car.tpms || ({})
    readonly property real lowPsi: 28

    CarModel {
        id: model3d
        anchors.fill: parent
        anchors.topMargin: 50
        doors: car.doors || []
        tpms: parent.tpms
        lowPsi: parent.lowPsi
        showTyres: true
        showcase: true
        Component.onCompleted: showLowTyre()       // opening the page: swing to a low tyre
    }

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
