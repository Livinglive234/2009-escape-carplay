// Trouble codes, opened by tapping the Car page's hood: the engine bay behind (hood up), the codes
// fading in over it. Scan reads the codes now (it also runs as the page opens). Each code can be
// cleared or ignored (ignored codes stay listed, dimmed, and don't light the hood); Clear all
// clears every code. Back fades the list away and the Car page shuts the hood.
//
// Clearing: one code is asked of the engine computer directly; a module that only clears all its
// codes at once says so, and the page shows that.
import QtQuick
import QtQuick.Layouts
import "DtcNames.js" as Names

Rectangle {
    id: page
    color: Theme.background
    readonly property var car: glue.car || ({})
    readonly property var ignored: car.dtc_ignored || []
    // active codes first, ignored ones after
    readonly property var codes: {
        const all = (car.dtcs || []).map(d => ({ code: d.code, kind: d.kind,
                                                 ignored: ignored.indexOf(d.code) >= 0 }))
        return all.filter(d => !d.ignored).concat(all.filter(d => d.ignored))
    }
    property string note: ""
    Timer { id: noteTimer; interval: 4000; onTriggered: page.note = "" }
    function say(text) { note = text; noteTimer.restart() }

    // Scan: read the codes now; the page says how it went
    property bool scanning: false
    function scan() { scanning = true; scanTimeout.restart(); glue.dtc("read") }
    Timer { id: scanTimeout; interval: 8000
            onTriggered: if (page.scanning) { page.scanning = false; page.say("No answer from the car") } }
    Component.onCompleted: { scan(); slideIn.start() }
    Connections {
        target: glue
        function onDtcResult(r) {
            if (r.action === "read") {
                page.scanning = false; scanTimeout.stop()
                page.say(r.count ? "Scan done: " + r.count + (r.count === 1 ? " code" : " codes") : "Scan done: no codes")
                return
            }
            if (r.action !== "clear") return
            if (r.refused)
                page.say("This module can only clear all of its codes at once: use Clear all")
            else if (r.ok)
                page.say(r.code ? r.code + " cleared" : "All codes cleared")
            else
                page.say("The car didn't answer the clear")
        }
    }

    CarModel {
        id: model3d
        anchors.fill: parent
        showcase: false
        openExtra: ["hood"]                           // up from the first frame
        doors: car.doors || []
        lights: car.lights || ({})
        Component.onCompleted: bayStill()             // where the Car page left it: hood up
    }

    // The list, sliding up over the engine bay
    // The list fades in over the engine bay (rising a little), and out again on Back
    property real slide: 0
    NumberAnimation on slide { id: slideIn; to: 1; duration: 350; easing.type: Easing.OutCubic; running: false }
    NumberAnimation on slide { id: slideOut; to: 0; duration: 300; easing.type: Easing.InCubic; running: false
        onFinished: { Theme.carFromCodes = true; glue.button("car") } }

    Rectangle {
        id: sheet
        anchors { left: parent.left; right: parent.right; margins: Theme.margin }
        height: parent.height * 0.74
        y: parent.height - height - Theme.margin + (1 - page.slide) * 30
        opacity: 0.96 * page.slide
        radius: Theme.radius * 2
        color: Theme.panel
        border.color: Theme.buttonBorder

        ColumnLayout {
            anchors { fill: parent; margins: Theme.margin }
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: page.scanning ? "Scanning…" : page.codes.length ? "Trouble codes" : "No trouble codes"
                    color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
                }
                FordButton {
                    text: page.scanning ? "Scanning…" : "Scan"
                    enabled: !page.scanning
                    implicitWidth: 120; implicitHeight: 40
                    onClicked: page.scan()
                }
                FordButton {
                    id: clearAll
                    visible: page.codes.length > 0
                    property bool armed: false
                    text: armed ? "Tap again to clear all" : "Clear all"
                    implicitWidth: armed ? 230 : 130; implicitHeight: 40
                    onClicked: {
                        if (!armed) { armed = true; disarm.restart(); return }
                        armed = false
                        glue.dtc("clear", "")
                    }
                    Timer { id: disarm; interval: 3000; onTriggered: clearAll.armed = false }
                }
            }
            Rectangle {                                     // the check engine light
                visible: !!page.car.mil
                Layout.fillWidth: true; implicitHeight: 30; radius: Theme.radius
                color: "#5a3a00"
                Text { anchors.centerIn: parent; text: "Check engine light is on"
                       color: "#ffb020"; font.family: Theme.font; font.pixelSize: 16; font.bold: true }
            }
            Text {
                // always takes its line, so the list doesn't jump under a finger as notes come and go
                Layout.preferredHeight: 18
                text: page.note
                color: "#ffb020"; font.family: Theme.font; font.pixelSize: 14
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: page.codes
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width
                    height: 64
                    radius: Theme.radius
                    color: Theme.background
                    opacity: modelData.ignored ? 0.5 : 1
                    RowLayout {
                        anchors { fill: parent; leftMargin: 12; rightMargin: 8 }
                        spacing: 10
                        Text { text: modelData.code; color: Theme.text; font.family: Theme.font
                               font.pixelSize: 24; font.bold: true; Layout.preferredWidth: 86 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true; elide: Text.ElideRight
                                text: Names.describe(modelData.code) || "No description here"
                                color: Theme.text; font.family: Theme.font; font.pixelSize: 15
                            }
                            Text {
                                text: (modelData.kind === "pending" ? "Pending"
                                       : modelData.kind === "permanent" ? "Permanent (clears itself once fixed)"
                                       : "Stored") + (modelData.ignored ? " · ignored" : "")
                                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
                            }
                        }
                        FordButton {
                            text: "Clear"; implicitWidth: 80; implicitHeight: 40
                            visible: modelData.kind !== "permanent"
                            onClicked: glue.dtc("clear", modelData.code)
                        }
                        FordButton {
                            text: modelData.ignored ? "Unignore" : "Ignore"
                            implicitWidth: 100; implicitHeight: 40
                            onClicked: glue.dtc(modelData.ignored ? "unignore" : "ignore", modelData.code)
                        }
                    }
                }
            }
        }
    }

    FordButton {
        anchors { left: parent.left; top: parent.top; margins: Theme.margin }
        text: "Back"; implicitWidth: 100; implicitHeight: 40
        onClicked: if (!slideOut.running) slideOut.start()
    }

    // The 12 V battery: its voltage now (OBD module voltage), top right
    Row {
        anchors { right: parent.right; top: parent.top; margins: Theme.margin; topMargin: Theme.margin + 8 }
        spacing: 8
        readonly property real volts: typeof page.car.gauges === "object" && typeof page.car.gauges.volts === "number"
                                       ? page.car.gauges.volts : NaN
        // low under 12.2 V with the engine off, high over 15 V
        readonly property color tone: isNaN(volts) ? Theme.textDim : volts < 12.2 ? "#ffb020"
                                      : volts > 15 ? "#ff6040" : Theme.text
        Item {
            width: 34; height: 22
            anchors.verticalCenter: parent.verticalCenter
            Rectangle { x: 6; y: 0; width: 6; height: 4; radius: 1; color: parent.parent.tone }   // terminals
            Rectangle { x: 22; y: 0; width: 6; height: 4; radius: 1; color: parent.parent.tone }
            Rectangle { y: 3; width: 34; height: 19; radius: 3; color: "transparent"
                        border.color: parent.parent.tone; border.width: 2
                Text { anchors.centerIn: parent; text: "–  +"; color: parent.border.color
                       font.family: Theme.font; font.pixelSize: 11; font.bold: true } }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: isNaN(parent.volts) ? "– V" : parent.volts.toFixed(1) + " V"
            color: parent.tone; font.family: Theme.font; font.pixelSize: 22; font.bold: true
            style: Text.Outline; styleColor: "#000000"
        }
    }
}
