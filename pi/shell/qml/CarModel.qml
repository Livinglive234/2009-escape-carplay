// The car in 3D (plan §14): doors, liftgate, glass and hood swing open from `doors`, and the
// camera sweeps around the car to whatever opened: a continuous eased orbit, never a cut.
//
// The body is a stand-in built from boxes and cylinders until the real model goes in
// (Sketchfab "Ford Escape Hybrid" by David_Holiday, CC BY, split into parts; or a LIDAR scan).
// Coordinates: centimetres, car centred on the origin, front towards -Z, left towards -X.
import QtQuick
import QtQuick3D

Item {
    id: root
    property var doors: []                 // open: fl fr rl rr liftgate glass hood
    property bool showcase: false          // slow idle drift when nothing is open (Car page)
    function isOpen(d) { return doors.indexOf(d) >= 0 }

    // Where the camera goes for each door (yaw around the car; 0 = behind, -90 = left side).
    readonly property var doorYaw: ({ fl: -125, fr: 125, rl: -65, rr: 65,
                                      liftgate: 0, glass: 0, hood: 180 })
    readonly property real restYaw: 30
    readonly property real restPitch: -20

    // Target view: one opening -> face it; several -> look from above; none -> rest.
    function targetYaw() {
        if (doors.length === 1)
            return doorYaw[doors[0]] !== undefined ? doorYaw[doors[0]] : restYaw
        return doors.length > 1 ? 0 : restYaw
    }
    function targetPitch() { return doors.length > 1 ? -70 : (doors.length === 1 ? -14 : restPitch) }

    // Take the short way round from where the camera is now.
    function nearest(target, current) { return target + 360 * Math.round((current - target) / 360) }
    onDoorsChanged: {
        orbit.yaw = nearest(targetYaw(), orbit.yaw)
        orbit.pitch = targetPitch()
    }

    View3D {
        anchors.fill: parent
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }

        DirectionalLight { eulerRotation.x: -45; eulerRotation.y: 30; brightness: 1.2 }
        DirectionalLight { eulerRotation.x: -20; eulerRotation.y: 200; brightness: 0.5 }

        Node {
            id: orbit
            property real yaw: root.restYaw
            property real pitch: root.restPitch
            Behavior on yaw { NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            Behavior on pitch { NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            y: 60
            eulerRotation.y: yaw
            eulerRotation.x: pitch
            PerspectiveCamera { z: 900; fieldOfView: 35; clipNear: 10; clipFar: 5000 }
        }

        // Idle drift on the Car page
        SequentialAnimation {
            running: root.showcase && root.doors.length === 0
            loops: Animation.Infinite
            NumberAnimation { target: orbit; property: "yaw"; to: root.restYaw + 25; duration: 6000
                              easing.type: Easing.InOutSine }
            NumberAnimation { target: orbit; property: "yaw"; to: root.restYaw - 25; duration: 6000
                              easing.type: Easing.InOutSine }
        }

        component Paint: PrincipledMaterial { baseColor: "#8a96a8"; metalness: 0.6; roughness: 0.35 }
        component Glass: PrincipledMaterial { baseColor: "#1a2230"; metalness: 0.1; roughness: 0.1 }
        component Rubber: PrincipledMaterial { baseColor: "#111111"; roughness: 0.9 }

        // A swinging panel: `pivot` is the hinge, the panel hangs off it by `offset`.
        component Panel: Node {
            id: panel
            property vector3d size: Qt.vector3d(0.05, 0.6, 0.9)   // in 100 cm cube units
            property vector3d offset: Qt.vector3d(0, 0, 45)
            property real openY: 0
            property real openX: 0
            property bool open: false
            property real amount: open ? 1 : 0
            Behavior on amount { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
            eulerRotation.y: openY * amount
            eulerRotation.x: openX * amount
            Model {
                source: "#Cube"; position: panel.offset; scale: panel.size
                materials: Paint {}
            }
        }

        // Body and cabin
        Model { source: "#Cube"; y: 70; scale: Qt.vector3d(1.8, 0.7, 4.4); materials: Paint {} }
        Model { source: "#Cube"; y: 135; z: 25; scale: Qt.vector3d(1.66, 0.62, 2.7); materials: Glass {} }

        // Wheels
        Repeater3D {
            model: [Qt.vector3d(-86, 35, -135), Qt.vector3d(86, 35, -135),
                    Qt.vector3d(-86, 35, 140), Qt.vector3d(86, 35, 140)]
            Model {
                required property vector3d modelData
                source: "#Cylinder"; position: modelData
                eulerRotation.z: 90; scale: Qt.vector3d(0.7, 0.26, 0.7)
                materials: Rubber {}
            }
        }

        // Doors: hinge at the front edge; they swing out (left -Y, right +Y).
        Panel { position: Qt.vector3d(-92, 85, -85); offset: Qt.vector3d(0, 0, 47)
                openY: -62; open: root.isOpen("fl") }
        Panel { position: Qt.vector3d(92, 85, -85); offset: Qt.vector3d(0, 0, 47)
                openY: 62; open: root.isOpen("fr") }
        Panel { position: Qt.vector3d(-92, 85, 12); offset: Qt.vector3d(0, 0, 44)
                openY: -58; open: root.isOpen("rl") }
        Panel { position: Qt.vector3d(92, 85, 12); offset: Qt.vector3d(0, 0, 44)
                openY: 58; open: root.isOpen("rr") }
        // Liftgate: hinged at the roof's rear edge, swings up and back
        Panel { position: Qt.vector3d(0, 166, 160); offset: Qt.vector3d(0, -52, 4)
                size: Qt.vector3d(1.62, 1.04, 0.05); openX: -80
                open: root.isOpen("liftgate") }
        // Hood: hinged at the windscreen, swings up at the front
        Panel { position: Qt.vector3d(0, 106, -95); offset: Qt.vector3d(0, 0, -62)
                size: Qt.vector3d(1.7, 0.04, 1.22); openX: 50
                open: root.isOpen("hood") }
    }
}
