// Car (plan §14): the car in 3D. Tire pressures sit on the tires as they turn to face the screen;
// a low tire turns amber and the view swings to it when the page opens. Doors open on the model
// with a sweep to them; the lamps light up as the car's do. Lock / unlock once the body module's command is found.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: page
    // A door open above 5 mph: the Car page warns in place (glue doesn't switch to the
    // full-screen warning here): the background goes red and a caution sign shows top right.
    // Tapping it dismisses the warning until another door opens or the car stops.
    color: doorAlert ? "#3a0a0a" : Theme.background
    Behavior on color { ColorAnimation { duration: 300 } }
    readonly property var car: glue.car || ({})
    readonly property var openDoors: car.doors || []
    readonly property real speedNow: typeof car.speed_mph === "number" ? car.speed_mph : 0
    property bool alertDismissed: false
    readonly property bool doorAlert: openDoors.length > 0 && speedNow > 5 && !alertDismissed
    readonly property string doorKey: openDoors.slice().sort().join(",")
    property string lastDoorKey: ""
    onDoorKeyChanged: {
        // a newly opened door warns again
        if (openDoors.some(d => lastDoorKey.split(",").indexOf(d) < 0)) alertDismissed = false
        lastDoorKey = doorKey
    }
    onSpeedNowChanged: if (speedNow < 1) alertDismissed = false
    readonly property var tpms: car.tpms || ({})
    readonly property real lowPsi: 28

    CarModel {
        id: model3d
        anchors.fill: parent
        anchors.topMargin: 50
        doors: car.doors || []
        tpms: parent.tpms
        lights: car.lights || ({})
        lightPct: (glue.car.gauges || {}).light_pct !== undefined ? glue.car.gauges.light_pct : null
        speedMph: typeof car.speed_mph === "number" ? car.speed_mph : 0
        // back from the codes, the hood is up from the first frame (then shuts)
        openExtra: Theme.carFromCodes ? ["hood"] : []
        dtcs: car.dtcs || []
        mil: !!car.mil
        dtcIgnored: car.dtc_ignored || []
        // Tap the hood: it opens, the view moves in over the engine bay, then the codes page
        property bool toCodes: false
        onHoodTapped: if (!toCodes) {
            toCodes = true
            Theme.codesFromYaw = orbitYaw(); Theme.codesFromPitch = orbitPitch()
            openHoodView()
        }
        // the codes page fades in once the view is on the hood and it's nearly open
        Timer { id: toCodesTimer; interval: 900; onTriggered: glue.button("codes") }
        onToCodesChanged: if (toCodes) toCodesTimer.start()
        lowPsi: parent.lowPsi
        showTires: true
        showcase: true
        onPlateTapped: glue.button("rear-camera")
        Component.onCompleted: {
            if (Date.now() - Theme.reverseEnded < 1500) {      // back from reverse: fly back
                Theme.reverseEnded = 0
                fromCamera.opacity = 1
                fadeIn.start()
                flyBack(Theme.carYaw, Theme.carPitch)
            } else if (Theme.carFromCodes) {                   // back from the codes: hood shuts
                Theme.carFromCodes = false
                closeHoodView(Theme.codesFromYaw, Theme.codesFromPitch)
            } else if (Theme.carFromPerformance) {             // back from the launch screen
                Theme.carFromPerformance = false
                startFrom(Theme.carYaw, Theme.carPitch)
            } else
                showLowTire()                                  // opening the page: swing to a low tire
        }
    }

    // Back from reverse: the camera picture's black fades into the car
    Rectangle {
        id: fromCamera
        anchors.fill: parent
        color: "black"
        opacity: 0
        NumberAnimation on opacity { id: fadeIn; running: false; to: 0; duration: 250 }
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

    // the caution sign, top right, while a door is open above 5 mph
    Item {
        anchors { right: parent.right; top: parent.top; margins: Theme.margin }
        width: 64; height: 56
        visible: page.doorAlert
        Text {
            id: caution
            anchors.centerIn: parent
            text: "⚠"
            color: "#ffb020"; font.pixelSize: 48
            SequentialAnimation on opacity {
                running: page.doorAlert; loops: Animation.Infinite
                NumberAnimation { from: 1; to: 0.45; duration: 500 }
                NumberAnimation { from: 0.45; to: 1; duration: 500 }
            }
        }
        MouseArea { anchors.fill: parent; onClicked: page.alertDismissed = true }
    }
}
