// Reverse on the Car page (glue shows it while the car is in reverse): from the Car page's view,
// the car spins round to its front, the view flies through the car and out the back, and the
// rear camera fades in. Back to what was
// showing when reverse is released (glue).
//
// The camera is the composite rear camera on a USB capture stick (docs/future.md), the first
// video input. It starts at once, so its picture is ready by the time the fly-through ends.
import QtQuick
import QtQuick.Layouts
import QtMultimedia

Rectangle {
    id: page
    color: Theme.background
    readonly property var car: glue.car || ({})
    property bool showCamera: false
    Component.onDestruction: Theme.reverseEnded = Date.now()      // the Car page flies back

    CarModel {
        id: model3d
        anchors.fill: parent
        doors: car.doors || []
        tpms: car.tpms || ({})
        lights: car.lights || ({})
        lightPct: (glue.car.gauges || {}).light_pct !== undefined ? glue.car.gauges.light_pct : null
        speedMph: typeof car.speed_mph === "number" ? car.speed_mph : 0
        showcase: false
        opacity: page.showCamera ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 250 } }
        Component.onCompleted: { startFrom(Theme.carYaw, Theme.carPitch); flyThrough() }
        onFlyDone: page.showCamera = true
    }

    MediaDevices { id: devices }
    CaptureSession {
        camera: Camera {
            cameraDevice: devices.defaultVideoInput
            active: devices.videoInputs.length > 0
        }
        videoOutput: video
    }

    Item {
        anchors.fill: parent
        opacity: page.showCamera ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 250 } }

        Rectangle { anchors.fill: parent; color: "black" }
        VideoOutput {
            id: video
            anchors.fill: parent
            fillMode: VideoOutput.PreserveAspectCrop
        }

        // the parking aid's boxes over the picture (and Adjust mode, to line them up)
        ParkOverlay {
            id: park
            anchors.fill: parent
            distances: car.park || [null, null, null, null]
            onDoneAdjusting: adjusting = false
        }

        // No capture stick yet (or no signal): say so, the mirror's camera still works
        Text {
            visible: devices.videoInputs.length === 0
            anchors.centerIn: parent
            text: "No rear camera"
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: Theme.titleSize
        }
    }

    // Adjust: line the parking boxes up with the ground (parked only)
    FordButton {
        anchors { left: parent.left; bottom: parent.bottom; margins: Theme.margin }
        visible: page.showCamera && !park.adjusting && !(car.speed_mph >= 1)
        text: "Adjust"; implicitWidth: 100; implicitHeight: 40
        onClicked: park.adjusting = true
    }

    // Back: to the Car page with the same animation the other way (it stays away until reverse
    // is engaged again)
    FordButton {
        anchors { left: parent.left; top: parent.top; margins: Theme.margin }
        text: "Back"; implicitWidth: 100; implicitHeight: 40
        onClicked: glue.button("leave-reverse")
    }
}
