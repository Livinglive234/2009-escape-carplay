// The car in 3D (plan §14): doors, liftgate, glass and hood swing open from `doors`, and the
// camera sweeps around the car to whatever opened: a continuous eased orbit, never a cut.
//
// The car is the part file from pi/tools/car-model (cut from the DMI Escape Hybrid model, kept on
// the Pi only: it isn't ours to share), or a stand-in built from boxes when that file is missing.
// Coordinates: centimetres, car centred on the origin, front towards -Z, left towards -X.
import QtQuick
import QtQuick3D
import Escapi

Item {
    id: root
    property var doors: []                 // open: fl fr rl rr liftgate glass hood
    property bool showcase: false          // slow idle drift when nothing is open (Car page)
    property var tpms: ({})                // wheel -> {psi, temp_c}
    property bool showTyres: false         // pressures on the tyres as they face the screen
    property real lowPsi: 28
    function isOpen(d) { return doors.indexOf(d) >= 0 }
    function isLow(w) { return tpms[w] !== undefined && tpms[w].psi < lowPsi }
    readonly property var lowTyres: ["fl", "fr", "rl", "rr"].filter(w => isLow(w))

    // Each wheel: where it sits and where the camera goes to face it
    CarParts { id: carParts; source: typeof carModelFile !== "undefined" ? carModelFile : "" }
    readonly property bool realCar: carParts.loaded
    function wheelPos(w, fallback) { return realCar ? carParts.pivot("tyre_" + w) : fallback }
    readonly property var wheels: ({
        fl: { pos: wheelPos("fl", Qt.vector3d(-86, 35, -135)), yaw: -105 },
        fr: { pos: wheelPos("fr", Qt.vector3d(86, 35, -135)), yaw: 105 },
        rl: { pos: wheelPos("rl", Qt.vector3d(-86, 35, 140)), yaw: -75 },
        rr: { pos: wheelPos("rr", Qt.vector3d(86, 35, 140)), yaw: 75 } })
    // How each moving part opens: the door it belongs to and its swing (degrees). A part that
    // `rides` on another (the liftgate's flip-up glass) also swings with it, round that one's hinge.
    readonly property var swings: ({
        door_fl: { door: "fl", y: -62 }, door_fr: { door: "fr", y: 62 },
        door_rl: { door: "rl", y: -58 }, door_rr: { door: "rr", y: 58 },
        liftgate: { door: "liftgate", x: -80 }, hood: { door: "hood", x: 50 },
        glass: { door: "glass", rides: "liftgate", x: -60 } })
    // How squarely a wheel faces the camera, 0..1 (left wheels face -X, right +X)
    function facing(w) {
        const side = w === "fl" || w === "rl" ? -1 : 1
        return Math.max(0, side * Math.sin(orbit.yaw * Math.PI / 180))
    }
    // Swing round to the first low tyre (the Car page calls this when it opens)
    function showLowTyre() {
        if (doors.length === 0 && lowTyres.length > 0) {
            orbit.yaw = nearest(wheels[lowTyres[0]].yaw, orbit.yaw)
            orbit.pitch = -12
        }
    }

    // Where the camera goes for each door (yaw around the car; 0 = behind, -90 = left side).
    readonly property var doorYaw: ({ fl: -125, fr: 125, rl: -65, rr: 65,
                                      liftgate: 0, glass: 0, hood: 180 })
    readonly property real restYaw: 0
    readonly property real restPitch: -20

    // Target view: one opening -> face it; several -> look from above; none -> rest.
    function targetYaw() {
        if (doors.length === 0 && lowTyres.length > 0)
            return wheels[lowTyres[0]].yaw           // a low tyre stays in view
        if (doors.length === 1)
            return doorYaw[doors[0]] !== undefined ? doorYaw[doors[0]] : restYaw
        return doors.length > 1 ? 0 : restYaw
    }
    function targetPitch() {
        if (doors.length > 1) return -70
        if (doors.length === 1) return -14
        return lowTyres.length ? -12 : restPitch
    }

    // Take the short way round from where the camera is now.
    function nearest(target, current) { return target + 360 * Math.round((current - target) / 360) }
    onLowTyresChanged: if (doors.length === 0) { orbit.yaw = nearest(targetYaw(), orbit.yaw)
                                                 orbit.pitch = lowTyres.length ? -12 : restPitch }
    onDoorsChanged: {
        orbit.yaw = nearest(targetYaw(), orbit.yaw)
        orbit.pitch = targetPitch()
    }

    component Paint: PrincipledMaterial { baseColor: "#8a96a8"; metalness: 0.6; roughness: 0.35 }
    component Glass: PrincipledMaterial { baseColor: "#1a2230"; metalness: 0.1; roughness: 0.1 }
    component Rubber: PrincipledMaterial { roughness: 0.9 }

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

    View3D {
        id: view
        anchors.fill: parent
        camera: cam             // explicit: mapFrom3DScene (tyre labels) needs it, rendering doesn't
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }

        DirectionalLight { eulerRotation.x: -45; eulerRotation.y: 30; brightness: 1.2 }
        DirectionalLight { eulerRotation.x: -20; eulerRotation.y: 200; brightness: 0.5 }
        // Fill lights so the sides facing away aren't black
        DirectionalLight { eulerRotation.x: -10; eulerRotation.y: -110; brightness: 0.45 }
        DirectionalLight { eulerRotation.x: -10; eulerRotation.y: 110; brightness: 0.45 }

        Node {
            id: orbit
            property real yaw: root.restYaw
            property real pitch: root.restPitch
            Behavior on yaw { NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            Behavior on pitch { NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            y: 60
            eulerRotation.y: yaw
            eulerRotation.x: pitch
            PerspectiveCamera { id: cam; z: 900; fieldOfView: 35; clipNear: 10; clipFar: 5000 }
        }

        // Idle drift on the Car page
        SequentialAnimation {
            // Swings far enough each way for both sides' tyres to come round to the screen.
            running: root.showcase && root.doors.length === 0 && root.lowTyres.length === 0
            loops: Animation.Infinite
            NumberAnimation { target: orbit; property: "yaw"; to: root.restYaw + 80; duration: 9000
                              easing.type: Easing.InOutSine }
            NumberAnimation { target: orbit; property: "yaw"; to: root.restYaw - 80; duration: 9000
                              easing.type: Easing.InOutSine }
        }

        // The real car, part by part: each part's node sits at its hinge and swings from there.
        Node {
            visible: root.realCar
            Repeater3D {
                model: root.realCar ? carParts.parts : []
                Node {
                    id: partNode
                    required property string modelData
                    readonly property var swing: root.swings[modelData]
                    // The part it rides on, if that's in the model: this node then sits on that
                    // part's hinge and swings with it; `own` adds the part's own swing.
                    readonly property string host: swing && swing.rides
                                                   && carParts.parts.indexOf(swing.rides) >= 0 ? swing.rides : ""
                    readonly property var hostSwing: host ? root.swings[host] : null
                    property real amount: swing && root.isOpen(swing.door) ? 1 : 0
                    Behavior on amount { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
                    property real hostAmount: hostSwing && root.isOpen(hostSwing.door) ? 1 : 0
                    Behavior on hostAmount { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
                    function turn(s, axis, a) { return s && s[axis] ? s[axis] * a : 0 }
                    position: carParts.pivot(host || modelData)
                    eulerRotation.y: host ? turn(hostSwing, "y", hostAmount) : turn(swing, "y", amount)
                    eulerRotation.x: host ? turn(hostSwing, "x", hostAmount) : turn(swing, "x", amount)
                    readonly property bool tyre: modelData.startsWith("tyre_")
                    readonly property bool low: tyre && root.isLow(modelData.substring(5))
                    Node {
                        id: own
                        position: partNode.host ? carParts.pivot(partNode.modelData).minus(carParts.pivot(partNode.host))
                                                : Qt.vector3d(0, 0, 0)
                        eulerRotation.y: partNode.host ? partNode.turn(partNode.swing, "y", partNode.amount) : 0
                        eulerRotation.x: partNode.host ? partNode.turn(partNode.swing, "x", partNode.amount) : 0
                        Repeater3D {
                            model: carParts.entries.filter(e => e.part === partNode.modelData)
                            Model {
                                required property var modelData
                                geometry: CarMesh { parts: carParts; index: modelData.index }
                                materials: PrincipledMaterial {
                                    baseColor: partNode.low ? "#ffb020" : modelData.color
                                    Behavior on baseColor { ColorAnimation { duration: 600 } }
                                    opacity: modelData.color.a
                                    alphaMode: modelData.color.a < 1 ? PrincipledMaterial.Blend
                                                                     : PrincipledMaterial.Opaque
                                    // Paint: glossy metallic with clear coat; chrome and alloy: mirror-like;
                                    // glass and lenses: smooth; everything else: satin plastic.
                                    readonly property string m: modelData.material
                                    readonly property bool shiny: ["Chrome", "Metal_alu", "Metal",
                                        "Jante", "Feux_chrome", "Phare"].indexOf(m) >= 0
                                    readonly property bool glass: m.startsWith("Vitre") || m === "Phare_vitre"
                                    metalness: m === "Body" ? 0.45 : shiny ? 1.0 : 0.0
                                    roughness: m === "Body" ? 0.28 : shiny ? 0.18 : glass ? 0.05 : 0.65
                                    clearcoatAmount: m === "Body" ? 0.8 : 0
                                    clearcoatRoughnessAmount: 0.05
                                    cullMode: Material.NoCulling
                                }
                            }
                        }
                    }
                }
            }
        }

        // Stand-in, when there's no model file
        Node {
        visible: !root.realCar
        // Body and cabin
        Model { source: "#Cube"; y: 70; scale: Qt.vector3d(1.8, 0.7, 4.4); materials: Paint {} }
        Model { source: "#Cube"; y: 135; z: 25; scale: Qt.vector3d(1.66, 0.62, 2.7); materials: Glass {} }

        // Wheels
        // Wheels: black, amber when the tyre is low
        Repeater3D {
            model: ["fl", "fr", "rl", "rr"]
            Model {
                required property string modelData
                source: "#Cylinder"; position: root.wheels[modelData].pos
                eulerRotation.z: 90; scale: Qt.vector3d(0.7, 0.26, 0.7)
                materials: Rubber {
                    baseColor: root.isLow(modelData) ? "#ffb020" : "#111111"
                    Behavior on baseColor { ColorAnimation { duration: 600 } }
                }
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

    // Pressures on the tyres: each label sits on its wheel on screen, and fades in as that side of
    // the car turns towards the screen.
    Repeater {
        model: root.showTyres ? ["fl", "fr", "rl", "rr"] : []
        Column {
            required property string modelData
            readonly property var t: root.tpms[modelData]
            readonly property point at: {
                orbit.yaw; orbit.pitch; view.width; view.height      // re-evaluate as the view moves
                const p = view.mapFrom3DScene(root.wheels[modelData].pos.plus(Qt.vector3d(0, 55, 0)))
                return Qt.point(p.x, p.y)
            }
            x: at.x - width / 2
            y: at.y - height
            opacity: Math.min(1, Math.max(0, (root.facing(modelData) - 0.45) * 3))
            visible: opacity > 0
            spacing: 0
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: t !== undefined ? t.psi.toFixed(0) + " psi" : "– psi"
                color: root.isLow(modelData) ? "#ffb020" : Theme.text
                font.family: Theme.font; font.pixelSize: 24; font.bold: root.isLow(modelData)
                style: Text.Outline; styleColor: "#000000"
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: t !== undefined && t.temp_c !== undefined
                text: visible ? t.temp_c.toFixed(0) + " °C" : ""
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
                style: Text.Outline; styleColor: "#000000"
            }
        }
    }
}
