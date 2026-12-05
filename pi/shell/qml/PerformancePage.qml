// Performance (launch) screen: glue shows it from the Car page when the brake is held (or tapped)
// with the accelerator past 75%; only Back closes it. The car; dials for speed, RPM, engine load
// and electric assist; the hybrid battery's charge; and a 0-60 mph timer, shown once the car is
// stopped: armed while the brake is held, running from the moment it's released, stopped at
// 60 mph. Opened at a stop, the view is the front of the car until the brake is let go, then a low
// camera just out from the rear-right tire until 60 mph or 25 s, then an angled look down from that
// side. Opened above 5 mph, it's the look down without the timer until the car stops (under
// 2 mph); then the front and the timer, and the same rules again.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: page
    color: Theme.background
    readonly property var car: glue.car || ({})
    readonly property var g: car.gauges || ({})
    readonly property var lights: car.lights || ({})
    readonly property real speed: typeof car.speed_mph === "number" ? car.speed_mph : 0
    function num(v) { return typeof v === "number" ? v : NaN }

    // 0-60 mph timer: idle -> armed (brake held, stopped) -> running (brake released) -> done
    property string phase: "idle"
    // Opened while moving: just the dials until the car comes to a stop, then the timer too
    property bool timerShown: false       // set once as the page opens (a binding would hide it at speed)
    property double startedAt: 0
    property real elapsed: 0              // s on the clock
    property real result: NaN             // s, 0-60
    property real lastSpeed: 0
    property double lastAt: 0
    readonly property bool brake: !!lights.brake

    function update() {
        const now = Date.now()
        if (brake && speed < 1 && phase !== "running") {
            phase = "armed"; elapsed = 0
        } else if (!brake && phase === "armed") {
            phase = "running"; startedAt = now; result = NaN
        }
        if (phase === "running") {
            // crossing 60 between two readings: the moment it passed, in proportion
            if (lastSpeed < 60 && speed >= 60) {
                const f = (60 - lastSpeed) / Math.max(0.1, speed - lastSpeed)
                result = (lastAt + f * (now - lastAt) - startedAt) / 1000
                elapsed = result; phase = "done"
            } else if (speed < 1 && now - startedAt > 4000) {
                phase = "idle"                                      // never launched
            }
        }
        lastSpeed = speed; lastAt = now
    }
    // The camera: "front" (waiting at a stop), "chase" (by the rear tire, from the moment the brake
    // is let go until 60 mph or 25 s), "top" (the angled look down). Opened above 5 mph it starts
    // on "top" without the timer; once the car comes to a stop (under 2 mph) it goes to the front,
    // shows the timer, and the same rules start over.
    property string view: ""
    property bool movedSinceTop: false                 // over 5 mph since going to "top"
    function goView(v) {
        if (view === v || leaving) return
        view = v
        if (v === "front") model3d.glideTo(model3d.nearest(180, model3d.orbitYaw()), -5, 900, 35, 1200)
        else if (v === "chase") { model3d.chaseView(1100); chaseLimit.restart() }
        else { movedSinceTop = speed > 5; model3d.topView() }
        if (v !== "chase") chaseLimit.stop()
    }
    Timer { id: chaseLimit; interval: 25000; onTriggered: page.goView("top") }
    onSpeedChanged: {
        update()
        if (speed > 5) movedSinceTop = true
        if (view === "chase" && speed >= 60) goView("top")
        else if (view === "top" && movedSinceTop && speed < 2) { timerShown = true; goView("front") }
        else if (view === "front" && !brake && speed > 0.5) goView("chase")   // brake never held
    }
    onBrakeChanged: {
        update()
        if (!brake && view === "front") goView("chase")
    }
    Component.onCompleted: update()
    Timer {
        interval: 30; repeat: true; running: page.phase === "running"
        onTriggered: page.elapsed = (Date.now() - page.startedAt) / 1000
    }

    // In and out smoothly: the car starts full width at the Car page's view and spins to its front
    // as it slides over and the dials fade in; Back does the same the other way, then hands back to
    // the Car page at its view.
    property real split: 1                 // the car's share of the width: 1 on the Car page
    property bool leaving: false
    NumberAnimation on split { id: splitIn; to: 0.48; duration: 900; easing.type: Easing.InOutCubic; running: false }
    NumberAnimation on split { id: splitOut; to: 1; duration: 900; easing.type: Easing.InOutCubic; running: false }
    function leave() {
        if (leaving) return
        leaving = true
        splitOut.start()
        model3d.roadOn = false                              // the road fades as the view eases back
        Theme.carFromPerformance = true
        model3d.glideTo(model3d.nearest(Theme.carYaw, model3d.orbitYaw()), Theme.carPitch, 900, 35, 900)
    }

    CarModel {
        id: model3d
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 50 }
        width: parent.width * page.split
        doors: car.doors || []
        lights: page.lights
        lightPct: (glue.car.gauges || {}).light_pct !== undefined ? glue.car.gauges.light_pct : null
        speedMph: page.speed
        showcase: false
        Component.onCompleted: {
            startFrom(Theme.carYaw, Theme.carPitch)            // where the Car page was
            // opened above 5 mph, the angled look down; otherwise the front
            page.timerShown = page.speed <= 5
            page.goView(page.speed > 5 ? "top" : "front")
            splitIn.start()
        }
        onGlideDone: if (page.leaving) glue.button("leave-performance")
    }

    ColumnLayout {
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom
                  left: model3d.right; margins: Theme.margin; topMargin: 56 }
        opacity: Math.max(0, (1 - page.split) / 0.52)
        visible: opacity > 0.02
        spacing: 6

        Text { visible: page.timerShown
               text: "0–60 mph"; color: Theme.textDim; font.family: Theme.font; font.pixelSize: 18 }
        Text {
            visible: page.timerShown
            text: page.phase === "idle" ? "--.--" : page.elapsed.toFixed(2) + " s"
            color: page.phase === "done" ? "#7fe08a" : page.phase === "armed" ? "#ffb020" : Theme.text
            font.family: Theme.font; font.pixelSize: 42; font.bold: true
        }
        Text {
            visible: page.timerShown
            text: page.phase === "armed" ? "Ready: release the brake"
                : page.phase === "running" ? "Go"
                : page.phase === "done" ? "Done" : "Hold the brake to arm"
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: 16
        }
        // Speed, RPM, engine load and electric assist (the traction motor's power: + helping,
        // - regenerating)
        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 2
            rowSpacing: 0
            columnSpacing: 4
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Speed"; unit: "mph"; to: 120; value: page.speed }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "RPM"; to: 6000; warnAbove: 5000; value: page.num(page.g.rpm) }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Load"; unit: "%"; value: page.num(page.g.load_pct) }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Assist"; unit: "kW"; from: -30; to: 70
                   value: page.num(page.g.assist_kw) }
        }
        // Hybrid battery charge
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text { text: "Battery"; color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14 }
            Rectangle {
                Layout.fillWidth: true; height: 10; radius: 5; color: Theme.panel
                Rectangle {
                    height: parent.height; radius: 5; color: "#5aa9e6"
                    width: parent.width * Math.max(0, Math.min(1, (page.num(page.g.hybrid_soc_pct) || 0) / 100))
                }
            }
            Text { text: isNaN(page.num(page.g.hybrid_soc_pct)) ? "–" : page.g.hybrid_soc_pct.toFixed(0) + "%"
                   color: Theme.text; font.family: Theme.font; font.pixelSize: 14; Layout.preferredWidth: 64 }
        }
        // Pedals: accelerator travel and the brake
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text { text: "Accelerator"; color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14 }
            Rectangle {
                Layout.fillWidth: true; height: 10; radius: 5; color: Theme.panel
                Rectangle {
                    height: parent.height; radius: 5; color: "#7fe08a"
                    width: parent.width * Math.max(0, Math.min(1, (page.num(page.g.pedal_pct) || 0) / 100))
                }
            }
            Rectangle {
                width: 64; height: 22; radius: 4
                color: page.brake ? "#c8101c" : Theme.panel
                Text { anchors.centerIn: parent; text: "Brake"; color: "white"
                       font.family: Theme.font; font.pixelSize: 13 }
            }
        }
    }

    FordButton {
        anchors { left: parent.left; top: parent.top; margins: Theme.margin }
        text: "Back"; implicitWidth: 100; implicitHeight: 40
        onClicked: page.leave()
    }
}
