// The car in 3D (plan §14): doors, liftgate, glass and hood swing open from `doors`, and the
// camera sweeps around the car to whatever opened: a continuous eased orbit, never a cut.
//
// The car is the part file from pi/tools/car-model (cut from the DMI Escape Hybrid model, kept on
// the Pi only: it isn't ours to share), or a stand-in built from boxes when that file is missing.
// Coordinates: centimeters, car centered on the origin, front towards -Z, left towards -X.
import QtQuick
import QtQuick3D
import QtQuick3D.Helpers
import Escapi

Item {
    id: root
    property var doors: []                 // open: fl fr rl rr liftgate glass hood
    property bool showcase: false          // slow idle drift when nothing is open (Car page)
    property var tpms: ({})                // wheel -> {psi, temp_f}
    property bool showTires: false         // pressures on the tires: low ones always, others on a tap
    property string tappedTire: ""         // the tire tapped last (its pressure shows for a while)
    Timer { id: tireTimer; interval: 5000; onTriggered: root.tappedTire = "" }
    property real lowPsi: 28
    property var lights: ({})
    property real speedMph: 0              // the car's speed: wheels turn and the road rolls by
    // How much daylight the car's light sensor sees, 0 (dark) .. 100 (full day); unknown = day.
    // The road is lit by it, and by the car's own lamps (more visible as it gets dark).
    property var lightPct: null
    readonly property real daylight: typeof lightPct === "number" ? Math.max(0, Math.min(1, lightPct / 100)) : 1
    // how much the lamps' light shows (on the road, the beams): full in the dark, fading above 40%
    // daylight, gone by 65% (as in road.frag)
    readonly property real lampDaylight: {
        const t = Math.max(0, Math.min(1, (daylight - 0.4) / 0.25))
        return Math.pow(1 - t * t * (3 - 2 * t), 3)      // eased hard toward the end, as the road
    }
    // where a lamp is in the scene (its part's reference point), or far away if the model has none
    function lampAt(name) {
        return carParts.parts.indexOf(name) >= 0 ? carParts.pivot(name) : Qt.vector3d(0, -1e5, 0)
    }

    // Rolling (plan §14): the tires turn at the car's real speed (factory P235/70R16: 28.9 in
    // across, 90.9 in round) and the road scrolls under the car at the same speed. Backward in
    // reverse. Speed changes ease, so it rolls to a stop rather than freezing.
    readonly property real tireInches: 90.9
    property real rollMph: speedMph
    Behavior on rollMph { NumberAnimation { duration: 700; easing.type: Easing.OutQuad } }
    readonly property real direction: lights.reverse ? -1 : 1
    property real wheelAngle: 0            // degrees, about the axles
    property real travel: 0                // cm of road gone by (wrapped; the road repeats)
    FrameAnimation {
        running: root.rollMph > 0.01
        onTriggered: {
            const dt = Math.min(frameTime, 0.1)
            root.travel = (root.travel + root.direction * root.rollMph * 44.704 * dt + 10971) % 10971
            // Real speed, but never more than about a third of a spoke (72° apart) per frame:
            // beyond that the eye loses the spokes and the wheel seems to stutter or run backward
            // (the wagon-wheel effect), so faster than that it's just a fast, smooth spin.
            const turn = Math.min(root.rollMph * 17.6 / root.tireInches * 360 * dt, 24)
            root.wheelAngle = (root.wheelAngle - root.direction * turn) % 360
        }
    }
    // The road shows once the car moves, and fades a few seconds after it stops
    property bool roadOn: false
    onSpeedMphChanged: if (speedMph > 0.5) { roadOn = true; roadOff.stop() } else roadOff.restart()
    Timer { id: roadOff; interval: 4000; onTriggered: root.roadOn = root.speedMph > 0.5 }
    Component.onCompleted: roadOn = speedMph > 0.5      // a page opened while driving
    // which way the road stretches: ahead of the car going forward, behind it in reverse
    property real roadForward: lights.reverse ? 0 : 1
    Behavior on roadForward { NumberAnimation { duration: 900; easing.type: Easing.InOutCubic } }
    property real roadShown: roadOn ? 1 : 0
    Behavior on roadShown { NumberAnimation { duration: root.roadOn ? 600 : 900 } }
    // Interior lights (map, dome, cargo lamps): on with the car's dome signal (lights.dome), fading
    // in and out as the car's do.
    readonly property bool interiorOn: !!lights.dome
    function isInterior(name) { return /(^|_)(dome|map|cargo|trunk)(_|$)/.test(name) && /_lamp/.test(name) }
    property real interior: interiorOn ? 1 : 0
    Behavior on interior { NumberAnimation { duration: root.interiorOn ? 400 : 1200 } }
    property bool smooth: true             // camera moves ease (off while jumping to a start view)
    // The Car page hands its view on (Theme), so the reverse screen can start from it
    Component.onDestruction: if (showcase) {
        Theme.carYaw = orbit.yaw + orbit.drift + orbit.userYaw
        Theme.carPitch = orbitPitch()
    }              // park low high fog brake reverse turn_l turn_r -> bool
    function isOpen(d) { return doors.indexOf(d) >= 0 || openExtra.indexOf(d) >= 0 }
    property var openExtra: []             // opened by the page, not the car (the hood, for codes)

    // Trouble codes on the hood: it pulses orange slowly while there are codes, and stays solid
    // orange (with the view turned to it) for a check engine light code. Ignored codes don't count.
    property var dtcs: []
    property bool mil: false
    property var dtcIgnored: []
    readonly property var activeCodes: dtcs.filter(d => dtcIgnored.indexOf(d.code) < 0)
    readonly property string hoodAlert: mil && activeCodes.some(d => d.kind !== "pending") ? "solid"
                                      : activeCodes.length ? "pulse" : ""
    property real hoodPulse: 0
    SequentialAnimation on hoodPulse {
        running: root.hoodAlert === "pulse"
        loops: Animation.Infinite
        NumberAnimation { from: 0.15; to: 1; duration: 1400; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0.15; duration: 1400; easing.type: Easing.InOutSine }
    }
    readonly property real hoodGlow: hoodAlert === "solid" ? 1 : hoodAlert === "pulse" ? hoodPulse : 0
    signal hoodTapped()

    // Lamps (parts named by build_car.py): how bright each is now (1 = full). As the car does it:
    // - the headlamp switch is off, parking, low beam or high beam (high wins, then low, then parking);
    // - with parking, low or high: parking lamps, brake lamps and front turn signals glow low;
    //   low and high beam light the same lamp (high a little brighter); fogs with parking or low only;
    // - a turn signal flashes between full and its resting level (off, or low with lights on), front
    //   and rear (the brake lamps are the rear turn signals); hazards flash both sides;
    // - braking: brake lamps full (a flashing side keeps flashing) and the third brake light on;
    // - reverse lamps with reverse.
    property bool blink: false
    readonly property bool turning: !!(lights.turn_l || lights.turn_r)
    Timer { interval: 370; repeat: true; running: root.turning
            onTriggered: root.blink = !root.blink; onRunningChanged: root.blink = running }
    readonly property string headlamps: lights.high ? "high" : lights.low ? "low" : lights.park ? "park" : "off"
    function lampLevel(name) {
        if (isInterior(name)) return interior
        const L = lights
        const on = headlamps !== "off"
        const rest = on ? 0.3 : 0                       // brake lamps and signals with lights on
        const side = /_l(_lamp)?$/.test(name) ? "l" : /_r(_lamp)?$/.test(name) ? "r" : ""
        const flashing = side && L["turn_" + side]
        const kind = name.replace(/^(liftgate|glass|hood|door_[fr][lr])_/, "").replace(/_lamp$/, "")
                         .replace(/_[lr]$/, "")
        if (/^(liftgate|glass)_brake_lamp$/.test(name)) return L.brake ? 1 : 0
        if (kind === "brake") return flashing ? (blink ? 1 : rest) : L.brake ? 1 : rest
        const dim = on ? 0.12 : 0                       // front signals and parking lamps, resting
        if (kind === "signal") return flashing ? (blink ? 1 : dim) : dim
        if (kind === "parking") return dim
        if (kind === "beam") return headlamps === "high" ? 1.3 : headlamps === "low" ? 1 : 0
        if (kind === "fog") return L.fog && (headlamps === "low" || headlamps === "park") ? 0.9 : 0
        if (kind === "reverse") return L.reverse ? 1 : 0

        return 0
    }
    function lampColor(name) {
        if (isInterior(name)) return Qt.vector3d(1.0, 0.86, 0.62)   // warm bulbs
        if (/brake/.test(name)) return Qt.vector3d(1.0, 0.08, 0.05)
        if (/signal|parking/.test(name)) return Qt.vector3d(1.0, 0.55, 0.08)
        return Qt.vector3d(1.0, 0.96, 0.88)            // beams, fogs, reverse: white
    }
    // Only the lamps themselves light up: the front lamp objects and the rear *_lamp parts (not the
    // lenses round them)
    function isLamp(name) { return /_lamp(_[lr])?$/.test(name) || /^(beam|parking|signal|fog)_[lr]$/.test(name) }
    function glowGain(name) { return isInterior(name) ? 2 : 6 }
    function isLow(w) { return tpms[w] !== undefined && tpms[w].psi < lowPsi }
    readonly property var lowTires: ["fl", "fr", "rl", "rr"].filter(w => isLow(w))

    // Each wheel: where it sits and where the camera goes to face it
    CarParts { id: carParts; source: typeof carModelFile !== "undefined" ? carModelFile : "" }
    readonly property bool realCar: carParts.loaded
    function wheelPos(w, fallback) { return realCar ? carParts.pivot("tire_" + w) : fallback }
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
        return Math.max(0, side * Math.sin((orbit.yaw + orbit.drift + orbit.userYaw) * Math.PI / 180))
    }
    // Swing round to the first low tire (the Car page calls this when it opens)
    function showLowTire() {             // and a check engine code's hood
        if (doors.length === 0 && (lowTires.length > 0 || hoodAlert === "solid")) {
            orbit.yaw = nearest(targetYaw(), orbit.yaw)
            orbit.pitch = targetPitch()
        }
    }

    // Where the camera goes for each door (yaw around the car; 0 = behind, -90 = left side).
    readonly property var doorYaw: ({ fl: -125, fr: 125, rl: -65, rr: 65,
                                      liftgate: 0, glass: 0, hood: 180 })
    readonly property real restYaw: 0
    readonly property real restPitch: -20

    // Target view: one opening -> face it; several -> look from above; none -> rest.
    function targetYaw() {
        if (doors.length === 0 && lowTires.length > 0)
            return wheels[lowTires[0]].yaw           // a low tire stays in view
        if (doors.length === 0 && hoodAlert === "solid")
            return 180                               // a check engine code: the hood in view
        if (doors.length === 1)
            return doorYaw[doors[0]] !== undefined ? doorYaw[doors[0]] : restYaw
        return doors.length > 1 ? 0 : restYaw
    }
    function targetPitch() {
        if (doors.length > 1) return -70
        if (doors.length === 1) return -14
        if (lowTires.length) return -12
        return hoodAlert === "solid" ? -26 : restPitch
    }

    // Take the short way round from where the camera is now.
    function nearest(target, current) { return target + 360 * Math.round((current - target) / 360) }

    // Reverse (ReversePage): spin round to the front of the car, then fly the camera straight
    // through it and out the back, looking where the rear camera looks. About 1.75 s in all.
    signal flyDone()
    property real flyYaw: 180
    // Start from a given view (no easing into it), e.g. where the Car page was.
    function startFrom(yaw, pitch) {
        smooth = false
        orbit.drift = 0; orbit.driftPitch = 0; orbit.userYaw = 0; orbit.userPitch = 0
        orbit.yaw = yaw; orbit.pitch = pitch
        smoothOn.restart()
    }
    Timer { id: smoothOn; interval: 450; onTriggered: root.smooth = true }
    // The engine bay, hood up (codes page): open the hood and move in over it; and back out.
    readonly property var bayView: ({ pitch: -40, z: 430, fov: 46 })
    function setView(yaw, pitch, z, fov) {
        startFrom(yaw, pitch); cam.z = z; cam.fieldOfView = fov
    }
    function openHoodView() {
        openExtra = ["hood"]
        glideTo(nearest(180, orbitYaw()), bayView.pitch, bayView.z, bayView.fov, 1100)
    }
    function bayStill() {                     // already there (the codes page itself)
        openExtra = ["hood"]
        setView(180, bayView.pitch, bayView.z, bayView.fov)
    }
    function closeHoodView(toYaw, toPitch) {  // from the bay, hood shutting, back to a view
        bayStill()
        closeTo = Qt.vector2d(toYaw, toPitch)
        hoodShut.restart()
    }
    property vector2d closeTo
    Timer {                                   // once the page and its parts are up and easing
        id: hoodShut; interval: 500
        onTriggered: { root.openExtra = []; root.glideTo(root.closeTo.x, root.closeTo.y, 900, 35, 1200) }
    }

    function flyThrough() {
        flyYaw = nearest(180, orbit.yaw)
        fly.restart()
    }
    // Launch screen (PerformancePage): the front of the car; once it moves, swing round to a low
    // camera mounted a little out from the rear-right tire, looking forward along the car's side.
    function frontView() { startFrom(180, -5) }
    function orbitYaw() { return orbit.yaw + orbit.drift + orbit.userYaw }
    function orbitPitch() { return Math.max(-80, Math.min(5, orbit.pitch + orbit.userPitch + orbit.driftPitch)) }
    function chaseView() {
        chaseYaw = nearest(26, orbit.yaw)
        chase.restart()
    }
    property real chaseYaw: 34
    SequentialAnimation {
        id: chase
        ParallelAnimation {
            NumberAnimation { target: orbit; property: "yaw"; to: root.chaseYaw; duration: 1500; easing.type: Easing.InOutCubic }
            NumberAnimation { target: orbit; property: "pitch"; to: -3; duration: 1500; easing.type: Easing.InOutCubic }
            NumberAnimation { target: cam; property: "z"; to: 380; duration: 1500; easing.type: Easing.InOutCubic }
            NumberAnimation { target: cam; property: "fieldOfView"; to: 52; duration: 1500; easing.type: Easing.InOutCubic }
        }
    }
    // ...and at 60 mph, rise to an angled look down at the car from behind on that side
    function topView() {
        chase.stop()
        glideTo(nearest(20, orbit.yaw), -24, 620, 38, 1600)
    }

    // Glide the camera to a view (yaw, pitch, distance, field of view) over ms; glideDone after.
    signal glideDone()
    property real gYaw: 0
    property real gPitch: 0
    property real gZ: 900
    property real gFov: 35
    property int gMs: 900
    function glideTo(yaw, pitch, z, fov, ms) {
        chase.stop(); glide.stop(); driftHome.stop(); userBack.stop()
        const wasSmooth = smooth
        smooth = false                         // fold the drift and finger turns into the view
        orbit.yaw = orbitYaw(); orbit.pitch = orbitPitch()
        orbit.drift = 0; orbit.driftPitch = 0; orbit.userYaw = 0; orbit.userPitch = 0
        smooth = wasSmooth
        yaw = nearest(yaw, orbit.yaw)
        gYaw = yaw; gPitch = pitch; gZ = z; gFov = fov; gMs = ms
        glide.start()
    }
    SequentialAnimation {
        id: glide
        ParallelAnimation {
            NumberAnimation { target: orbit; property: "yaw"; to: root.gYaw; duration: root.gMs; easing.type: Easing.InOutCubic }
            NumberAnimation { target: orbit; property: "pitch"; to: root.gPitch; duration: root.gMs; easing.type: Easing.InOutCubic }
            NumberAnimation { target: cam; property: "z"; to: root.gZ; duration: root.gMs; easing.type: Easing.InOutCubic }
            NumberAnimation { target: cam; property: "fieldOfView"; to: root.gFov; duration: root.gMs; easing.type: Easing.InOutCubic }
        }
        ScriptAction { script: root.glideDone() }
    }

    // Back from reverse (CarPage): the same the other way: from behind the car, fly back through
    // it to the front, then spin round to the view the Car page had.
    property real backYaw: 0
    property real backPitch: -20
    property bool flying: fly.running || back.running || glide.running
    function flyBack(toYaw, toPitch) {
        startFrom(180, -6)
        cam.z = -700; cam.fieldOfView = 70
        backYaw = nearest(toYaw, 180); backPitch = toPitch
        back.restart()
    }
    SequentialAnimation {
        id: back
        ParallelAnimation {
            NumberAnimation { target: cam; property: "z"; to: 900; duration: 900; easing.type: Easing.OutCubic }
            NumberAnimation { target: cam; property: "fieldOfView"; to: 35; duration: 900; easing.type: Easing.OutCubic }
        }
        PauseAnimation { duration: 150 }
        ParallelAnimation {
            NumberAnimation { target: orbit; property: "yaw"; to: root.backYaw; duration: 700; easing.type: Easing.InOutCubic }
            NumberAnimation { target: orbit; property: "pitch"; to: root.backPitch; duration: 700; easing.type: Easing.InOutCubic }
        }
    }
    SequentialAnimation {
        id: fly
        // spin round to the front of the car
        ParallelAnimation {
            NumberAnimation { target: orbit; property: "yaw"; to: root.flyYaw; duration: 700; easing.type: Easing.InOutCubic }
            NumberAnimation { target: orbit; property: "pitch"; to: -6; duration: 700; easing.type: Easing.InOutCubic }
        }
        PauseAnimation { duration: 150 }
        // then straight through the car and out the back
        ParallelAnimation {
            NumberAnimation { target: cam; property: "z"; to: -700; duration: 900; easing.type: Easing.InCubic }
            NumberAnimation { target: cam; property: "fieldOfView"; to: 70; duration: 900; easing.type: Easing.InCubic }
        }
        ScriptAction { script: root.flyDone() }
    }
    // Glue sends the whole car state on every change (a light, the speed...), so `doors` and
    // `lowTires` arrive as new lists each time: only move the camera when what's in them changes.
    readonly property string lowKey: lowTires.join(",")
    readonly property string doorKey: doors.slice().sort().join(",")
    onLowKeyChanged: if (doors.length === 0) { userBack.restart(); orbit.yaw = nearest(targetYaw(), orbit.yaw)
                                               orbit.pitch = targetPitch() }
    onHoodAlertChanged: if (doors.length === 0 && lowTires.length === 0 && showcase && !flying) {
        userBack.restart(); orbit.yaw = nearest(targetYaw(), orbit.yaw); orbit.pitch = targetPitch() }
    onDoorKeyChanged: {
        userBack.restart()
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

    // The road gets a view of its own under the car's (same camera), so the car, its beams and
    // its glass always draw over it, never sorted against it.
    View3D {
        id: roadView
        anchors.fill: parent
        camera: roadCam
        // the same color handling as the car's view (its glow aside), so the road matches it
        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }
        PerspectiveCamera {
            id: roadCam
            position: cam.scenePosition
            rotation: cam.sceneRotation
            fieldOfView: cam.fieldOfView
            clipNear: cam.clipNear; clipFar: cam.clipFar
        }
        // The road under the car (road.vert / road.frag), on the ground the tires stand on
        Model {
            // hidden whenever the view drops to the road or below it (dragged down under it)
            readonly property real groundY: carParts.boundsMin("tire_fl").y
            visible: root.realCar && root.roadShown > 0.01 && cam.scenePosition.y > groundY + 3
            source: "#Rectangle"                       // 100 x 100 in its XY plane
            eulerRotation.x: -90
            position: Qt.vector3d(0, groundY + 0.5, 0)
            scale: Qt.vector3d(5, 60, 1)               // a strip 5 m wide, 30 m each way
            materials: CustomMaterial {
                property real travel: root.travel
                property real shown: root.roadShown
                property real forward: root.roadForward
                // the light on it: the day (light sensor) and the car's lamps where they are
                property real daylight: root.daylight
                property real head: root.lampLevel("beam_l") > 0 ? 1 : 0
                property real high: root.headlamps === "high" ? 1 : 0
                property real fog: root.lampLevel("fog_l") > 0 ? 1 : 0
                property real tailLv: root.lampLevel("brake_l_lamp")
                property real tailRv: root.lampLevel("brake_r_lamp")
                property real rev: root.lampLevel("reverse_l_lamp")
                property real sigLv: root.lampLevel("signal_l")
                property real sigRv: root.lampLevel("signal_r")
                property vector3d headL: root.lampAt("beam_l")
                property vector3d headR: root.lampAt("beam_r")
                property vector3d fogL: root.lampAt("fog_l")
                property vector3d fogR: root.lampAt("fog_r")
                property vector3d tailL: root.lampAt("brake_l_lamp")
                property vector3d tailR: root.lampAt("brake_r_lamp")
                property vector3d revL: root.lampAt("reverse_l_lamp")
                property vector3d revR: root.lampAt("reverse_r_lamp")
                property vector3d sigL: root.lampAt("signal_l")
                property vector3d sigR: root.lampAt("signal_r")
                shadingMode: CustomMaterial.Unshaded
                vertexShader: "road.vert"
                fragmentShader: "road.frag"
                sourceBlend: CustomMaterial.SrcAlpha
                destinationBlend: CustomMaterial.OneMinusSrcAlpha
                cullMode: Material.NoCulling
            }
        }
    }

    View3D {
        id: view
        anchors.fill: parent
        camera: cam             // explicit: mapFrom3DScene (tire labels) needs it, rendering doesn't
        // Bloom, so lit lamps shine: only what is brighter than 4 (the lit lamps, not paint or chrome highlights) blooms.
        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
            glowEnabled: true
            glowHDRMinimumValue: 4.0
            glowIntensity: 0.3
            glowStrength: 0.5
            glowBloom: 0.0
            glowBlendMode: ExtendedSceneEnvironment.GlowBlendMode.Additive
            glowLevel: ExtendedSceneEnvironment.GlowLevel.One | ExtendedSceneEnvironment.GlowLevel.Two
        }

        // Soft daylight, like an overcast sky: one light from above and in front, and an even
        // ambient fill so the far sides aren't black (no ring of side lights glaring off the paint).
        // ...as bright as the day is (the light sensor): full sun by day, dim and a little cool at
        // night, when the car's own lamps stand out
        DirectionalLight { eulerRotation.x: -60; eulerRotation.y: 20
                           brightness: 0.85 * (0.3 + 0.7 * root.daylight)
                           color: Qt.rgba(0.82 + 0.18 * root.daylight, 0.86 + 0.14 * root.daylight, 1, 1)
                           ambientColor: Qt.rgba(0.25 * (0.4 + 0.6 * root.daylight), 0.255 * (0.4 + 0.6 * root.daylight),
                                                 0.26 * (0.45 + 0.55 * root.daylight), 1) }
        DirectionalLight { eulerRotation.x: -15; eulerRotation.y: 200; brightness: 0.2 * (0.4 + 0.6 * root.daylight) }

        // The interior lights' glow in the cabin: at each interior lamp the model marks (Blender
        // objects map_lamp_l, passenger_dome_lamp...), else one under the middle of the roof.
        Repeater3D {
            model: {
                if (!root.realCar) return []
                const marked = carParts.parts.filter(p => root.isInterior(p))
                if (marked.length) return marked.map(p => carParts.pivot(p))
                const top = carParts.boundsMax("body").y
                return [Qt.vector3d(0, top - 16, -20)]
            }
            PointLight {
                required property vector3d modelData
                position: modelData
                visible: root.interior > 0.01
                color: Qt.rgba(1.0, 0.85, 0.6, 1)
                brightness: 3 * root.interior          // dim courtesy bulbs: light the cabin, not the car outside
                constantFade: 1; linearFade: 0; quadraticFade: 5
                castsShadow: false
            }
        }

        Node {
            id: orbit
            property real yaw: root.restYaw
            property real pitch: root.restPitch
            property real drift: 0
            property real driftPitch: 0         // the idle's height changes
            // Where a finger has turned the view (drag on the Car page), on top of the rest; eases
            // back a while after the last touch, or when a door or a tire takes the view.
            property real userYaw: 0
            property real userPitch: 0
            Behavior on yaw { enabled: root.smooth; NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            Behavior on pitch { enabled: root.smooth; NumberAnimation { duration: 1200; easing.type: Easing.InOutCubic } }
            y: 60
            eulerRotation.y: yaw + drift + userYaw
            eulerRotation.x: Math.max(-80, Math.min(5, pitch + userPitch + driftPitch))
            PerspectiveCamera { id: cam; z: 900; fieldOfView: 35; clipNear: 10; clipFar: 5000 }
        }

        // Idle on the Car page: every so often the camera moves to another spot round the car (and a
        // little higher or lower), then holds there a while. Its own offsets on top of the camera's
        // view, so the idle and the camera's moves (to a door, a tire, back to rest) never fight
        // over one property; when the idle stops, they ease back to nothing.
        component Spot: SequentialAnimation {
            property real yaw
            property real lift                  // degrees of pitch: + lower, - higher
            ParallelAnimation {
                NumberAnimation { target: orbit; property: "drift"; to: yaw; duration: 4200
                                  easing.type: Easing.InOutSine }
                NumberAnimation { target: orbit; property: "driftPitch"; to: lift; duration: 4200
                                  easing.type: Easing.InOutSine }
            }
            PauseAnimation { duration: 6500 }
        }
        SequentialAnimation {
            running: root.showcase && root.doors.length === 0 && root.lowTires.length === 0
                     && root.hoodAlert !== "solid" && root.openExtra.length === 0
                     && !root.touched && !root.flying
            loops: Animation.Infinite
            // far enough each way for both sides' tires to come round to the screen
            Spot { yaw: 62; lift: 6 }
            Spot { yaw: 18; lift: -8 }
            Spot { yaw: -75; lift: 4 }
            Spot { yaw: -30; lift: -5 }
            Spot { yaw: 0; lift: 0 }
            onRunningChanged: running ? driftHome.stop() : driftHome.restart()
        }
        ParallelAnimation {
            id: driftHome
            NumberAnimation { target: orbit; property: "drift"; to: 0; duration: 1200; easing.type: Easing.InOutCubic }
            NumberAnimation { target: orbit; property: "driftPitch"; to: 0; duration: 1200; easing.type: Easing.InOutCubic }
        }

        // The real car, part by part: each part's node sits at its hinge and swings from there.
        Node {
            visible: root.realCar
            Repeater3D {
                model: root.realCar ? carParts.parts.filter(p => !/_(ring|circ)$/.test(p)) : []   // rings: markers only
                Node {
                    id: partNode
                    required property string modelData
                    // A lamp on a moving part ("liftgate_brake_lamp") rides on it
                    readonly property string prefix: (modelData.match(/^(liftgate|glass|hood|door_[fr][lr])_.*_lamp$/) || [])[1] || ""
                    readonly property var swing: root.swings[modelData] || (prefix ? { rides: prefix } : undefined)
                    // The part it rides on, if that's in the model: this node then sits on that
                    // part's hinge and swings with it; `own` adds the part's own swing.
                    readonly property string host: swing && swing.rides
                                                   && carParts.parts.indexOf(swing.rides) >= 0 ? swing.rides : ""
                    readonly property var hostSwing: host ? root.swings[host] : null
                    property real amount: swing && root.isOpen(swing.door) ? 1 : 0
                    Behavior on amount { enabled: root.smooth
                                         NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
                    property real hostAmount: hostSwing && root.isOpen(hostSwing.door) ? 1 : 0
                    Behavior on hostAmount { enabled: root.smooth
                                             NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
                    function turn(s, axis, a) { return s && s[axis] ? s[axis] * a : 0 }
                    position: carParts.pivot(host || modelData)
                    eulerRotation.y: host ? turn(hostSwing, "y", hostAmount) : turn(swing, "y", amount)
                    eulerRotation.x: modelData.startsWith("tire_") ? root.wheelAngle
                                     : host ? turn(hostSwing, "x", hostAmount) : turn(swing, "x", amount)
                    readonly property bool tire: modelData.startsWith("tire_")
                    readonly property bool low: tire && root.isLow(modelData.substring(5))
                    readonly property bool lamp: root.isLamp(modelData)
                    readonly property real glow: lamp ? root.lampLevel(modelData) : 0
                    readonly property vector3d glowColor: root.lampColor(modelData)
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
                                readonly property string partName: partNode.modelData   // for taps
                                pickable: true
                                geometry: CarMesh { parts: carParts; index: modelData.index }
                                materials: PrincipledMaterial {
                                    // a low tire: the rubber turns amber, the wheel stays as it is
                                    baseColor: partNode.low && modelData.material === "Tire" ? "#ffb020"
                                             : partNode.modelData === "hood" && root.hoodGlow > 0 && modelData.material === "Body"
                                               ? Qt.tint(modelData.color, Qt.rgba(1, 0.45, 0, 0.55 * root.hoodGlow))
                                               : modelData.color
                                    Behavior on baseColor { ColorAnimation { duration: 600 } }
                                    opacity: modelData.color.a
                                    alphaMode: modelData.color.a < 1 ? PrincipledMaterial.Blend
                                                                     : PrincipledMaterial.Opaque
                                    // Paint: glossy metallic with clear coat; chrome and alloy: mirror-like;
                                    // glass and lenses: smooth; everything else: satin plastic.
                                    readonly property string m: modelData.material
                                    readonly property bool shiny: ["Chrome", "Aluminum", "Metal",
                                        "Wheel", "TailChrome", "Headlight"].indexOf(m) >= 0
                                    readonly property bool glass: /Glass$/.test(m) || m === "HeadlightLens"
                                    // satin paint, so its color reads true; chrome bright but not mirror-black
                                    metalness: m === "Body" ? 0.05 : shiny ? 0.6 : 0.0
                                    roughness: m === "Body" ? 0.5 : shiny ? 0.3 : glass ? 0.1 : 0.75
                                    specularAmount: m === "Body" ? 0.3 : glass ? 0.6 : 0.2
                                    clearcoatAmount: m === "Body" ? 0.15 : 0
                                    clearcoatRoughnessAmount: 0.3
                                    cullMode: Material.NoCulling
                                emissiveFactor: partNode.modelData === "hood" && root.hoodGlow > 0
                                    ? Qt.vector3d(1.0, 0.38, 0.0).times(0.9 * root.hoodGlow)     // codes: orange
                                    : partNode.glowColor.times(partNode.glow * root.glowGain(partNode.modelData))
                                }
                            }
                        }
                    }
                }
            }

            // Headlight beams: the only lamps that throw light. Each is an open funnel of light from
            // the lamp's ring (beam_l_ring / beam_r_ring, a circle drawn round the lens in Blender;
            // else the lamp's front face), widening ahead of the car and fading smoothly with
            // distance (beam.vert / beam.frag). Low beam dips toward the road; high reaches further.
            Repeater3D {
                model: root.realCar ? ["l", "r"].filter(s => carParts.parts.indexOf("beam_" + s) >= 0) : []
                Node {
                    id: beam
                    required property string modelData
                    readonly property string lamp: "beam_" + modelData
                    readonly property string ring: carParts.parts.indexOf(lamp + "_ring") >= 0 ? lamp + "_ring"
                                                 : carParts.parts.indexOf(lamp + "_circ") >= 0 ? lamp + "_circ" : lamp
                    readonly property vector3d rmin: carParts.boundsMin(ring)
                    readonly property vector3d rmax: carParts.boundsMax(ring)
                    // the ring's center, on its front face; its radius from its width and height
                    readonly property vector3d start: Qt.vector3d((rmin.x + rmax.x) / 2, (rmin.y + rmax.y) / 2, rmin.z)
                    readonly property real r0: Math.max(2, Math.max(rmax.x - rmin.x, rmax.y - rmin.y) / 2)
                    readonly property real level: root.lampLevel(lamp)
                    readonly property bool high: root.headlamps === "high"
                    readonly property real len: high ? 450 : 340
                    readonly property real r1: r0 + len * Math.tan((high ? 9 : 13) * Math.PI / 180)
                    position: start
                    eulerRotation.x: high ? 0 : -10       // low beam aimed down at the road, high level
                    // fade in and out rather than pop
                    property real shown: level > 0 ? Math.min(level, 1) : 0
                    Behavior on shown { NumberAnimation { duration: 350 } }
                    visible: shown > 0.01
                    // Behind the ring: from the lamp itself (narrow), widening only up to the ring's
                    // circle at the ring; past the ring it spreads out ahead of the car.
                    readonly property vector3d lampAt: carParts.pivot(lamp)
                    readonly property real back: Math.max(0, lampAt.z - start.z)        // lamp behind the ring
                    readonly property real lx: ring !== lamp ? lampAt.x - start.x : 0
                    readonly property real ly: ring !== lamp ? lampAt.y - start.y : 0
                    Model {
                        geometry: ProceduralMesh {
                            readonly property int n: 32
                            // three circles: the lamp (behind), the ring, the far end
                            positions: {
                                const out = []
                                for (let i = 0; i <= n; ++i) {
                                    const a = 2 * Math.PI * i / n, c = Math.cos(a), s = Math.sin(a)
                                    out.push(Qt.vector3d(beam.lx + 0.35 * beam.r0 * c, beam.ly + 0.35 * beam.r0 * s, beam.back))
                                    out.push(Qt.vector3d(beam.r0 * c, beam.r0 * s, 0))
                                    out.push(Qt.vector3d(beam.r1 * c, beam.r1 * s, -beam.len))
                                }
                                return out
                            }
                            normals: {
                                const out = []
                                for (let i = 0; i <= n; ++i) {
                                    const a = 2 * Math.PI * i / n
                                    const v = Qt.vector3d(Math.cos(a), Math.sin(a), 0)
                                    out.push(v); out.push(v); out.push(v)
                                }
                                return out
                            }
                            indexes: {
                                const out = []
                                for (let i = 0; i < n; ++i) {
                                    const a = 3 * i, b = 3 * (i + 1)
                                    out.push(a, a + 1, b, b, a + 1, b + 1)              // lamp to ring
                                    out.push(a + 1, a + 2, b + 1, b + 1, a + 2, b + 2)  // ring onward
                                }
                                return out
                            }
                        }
                        materials: CustomMaterial {
                            // fading out in daylight as their light on the road does
                            property real strength: ((beam.high ? 0.3 : 0.17) * beam.shown) * root.lampDaylight
                            property vector3d lampPos: beam.lampAt
                            property real beamLen: beam.len + beam.back
                            // cut off at the road while it's there; with no road, the whole beam
                            property real groundY: root.roadShown > 0.01 ? carParts.boundsMin("tire_fl").y : -1e6
                            property vector3d beamColor: Qt.vector3d(1.0, 0.95, 0.85)
                            shadingMode: CustomMaterial.Unshaded
                            vertexShader: "beam.vert"
                            fragmentShader: "beam.frag"
                            sourceBlend: CustomMaterial.One
                            destinationBlend: CustomMaterial.One
                            cullMode: Material.NoCulling
                            depthDrawMode: Material.NeverDepthDraw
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
        // Wheels: black, amber when the tire is low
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

    // Pressures on the tires: each label sits on its wheel on screen, and fades in as that side of
    // the car turns towards the screen.
    Repeater {
        model: root.showTires ? ["fl", "fr", "rl", "rr"] : []
        Column {
            required property string modelData
            readonly property var t: root.tpms[modelData]
            readonly property point at: {
                orbit.yaw; orbit.drift; orbit.userYaw; orbit.userPitch; orbit.pitch; view.width; view.height      // re-evaluate as the view moves
                const p = view.mapFrom3DScene(root.wheels[modelData].pos.plus(Qt.vector3d(0, 55, 0)))
                return Qt.point(p.x, p.y)
            }
            x: at.x - width / 2
            y: at.y - height
            readonly property bool wanted: root.isLow(modelData) || root.tappedTire === modelData
            // a tapped pressure goes for good once the tire turns away (it doesn't come back round)
            onVisibleChanged: if (!visible && root.tappedTire === modelData) root.tappedTire = ""
            opacity: wanted ? Math.min(1, Math.max(0, (root.facing(modelData) - 0.45) * 3)) : 0
            Behavior on opacity { NumberAnimation { duration: 200 } }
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
                visible: t !== undefined && t.temp_f !== undefined
                text: visible ? t.temp_f.toFixed(0) + " °F" : ""
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
                style: Text.Outline; styleColor: "#000000"
            }
        }
    }

    // Touch (Car page): drag to turn the car round and tilt the view; tap a tire for its pressure.
    property bool touched: false
    Timer { id: idle; interval: 8000; onTriggered: { root.touched = false; userBack.restart() } }
    ParallelAnimation {
        id: userBack
        NumberAnimation { target: orbit; property: "userYaw"; to: 0; duration: 1200; easing.type: Easing.InOutCubic }
        NumberAnimation { target: orbit; property: "userPitch"; to: 0; duration: 1200; easing.type: Easing.InOutCubic }
    }
    DragHandler {
        id: drag
        enabled: root.showcase
        target: null
        property point last
        onActiveChanged: if (active) {
            userBack.stop(); driftHome.stop()
            orbit.userYaw += orbit.drift          // take over from the idle where it is
            orbit.userPitch += orbit.driftPitch
            orbit.drift = 0; orbit.driftPitch = 0
            root.touched = true
            idle.stop()
            last = centroid.position
        } else {
            // keep the turn within half a turn of the rest, so easing back never spins round
            // as many times as the car was spun
            orbit.userYaw = ((orbit.userYaw % 360) + 540) % 360 - 180
            idle.restart()
        }
        onCentroidChanged: if (active) {
            const p = centroid.position
            orbit.userYaw -= (p.x - last.x) * 0.35
            orbit.userPitch = Math.max(-60, Math.min(20, orbit.userPitch - (p.y - last.y) * 0.25))
            last = p
        }
    }
    // Tap the rear license plate (the rear camera sits just above it) for the rear camera
    signal plateTapped()
    TapHandler {
        enabled: root.showcase
        onTapped: (point) => {
            const r = view.pick(point.position.x, point.position.y)
            const hit = r.objectHit
            if (!hit || !hit.partName)
                return
            const p = r.scenePosition
            if (p.z > 140 && Math.abs(p.x) < 50 && p.y > 70 && p.y < 135) {
                root.plateTapped()
            } else if (hit.partName === "hood"
                       || (p.z < -60 && p.y > 75 && Math.abs(p.x) < 95 && hit.partName === "body")) {
                // the hood, or the car's front top round it (easier to hit than its edges)
                root.hoodTapped()
            } else if (root.showTires && hit.partName.startsWith("tire_")) {
                root.tappedTire = hit.partName.substring(5)
                tireTimer.restart()
            }
        }
    }
}
