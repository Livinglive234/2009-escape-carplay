// Rear parking aid boxes over the camera picture (plan §14), Taurus-style: the ground behind the
// bumper split into one column per sensor (outer left, inner left, inner right, outer right) and
// rows by distance; the box where a sensor sees something lights up, red close, amber, then
// green further out. Drawn in perspective: the ground rectangle (bumper width x range) is mapped
// onto four corner points on the picture.
//
// Adjust mode (the camera page's Adjust button, parked): drag the four corners onto the ground
// as the camera shows it (a tape measure or chalk marks behind the car help), and set the bumper
// width, the range and the distance bands. Saved through glue to /data, so trial and error on
// the car carries over.
import QtQuick
import QtQuick.Layouts

Item {
    id: ov
    property var distances: [null, null, null, null]     // inches per sensor, null = nothing
    property bool adjusting: false
    signal doneAdjusting()

    // calibration, with defaults until it's been adjusted on the car
    readonly property var defaults: ({
        nearL: [0.18, 0.92], nearR: [0.82, 0.92],     // bumper corners on the picture (0..1)
        farL: [0.36, 0.42], farR: [0.64, 0.42],       // the far edge of the range
        width_in: 72,                                  // bumper width covered
        range_in: 72,                                  // how far back the boxes reach
        bands_in: [12, 24, 40, 72]                     // band edges: red, amber, green, green
    })
    property var cal: Object.assign({}, defaults, glue.parkCal || {})
    Connections { target: glue; function onParkCalChanged() { if (!ov.adjusting) ov.cal = Object.assign({}, ov.defaults, glue.parkCal) } }

    // --- perspective: unit square (u across, v back) -> picture (Heckbert's square-to-quad) ---
    function homography(c) {
        const p = [c.nearL, c.nearR, c.farR, c.farL].map(q => [q[0] * width, q[1] * height])
        const [x0, y0] = p[0], [x1, y1] = p[1], [x2, y2] = p[2], [x3, y3] = p[3]
        const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3
        const dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3
        const den = dx1 * dy2 - dx2 * dy1
        const g = den ? (dx3 * dy2 - dx2 * dy3) / den : 0
        const h = den ? (dx1 * dy3 - dx3 * dy1) / den : 0
        return { a: x1 - x0 + g * x1, b: x3 - x0 + h * x3, c: x0,
                 d: y1 - y0 + g * y1, e: y3 - y0 + h * y3, f: y0, g: g, h: h }
    }
    function project(H, u, v) {
        const w = H.g * u + H.h * v + 1
        return [(H.a * u + H.b * v + H.c) / w, (H.d * u + H.e * v + H.f) / w]
    }
    function band(d) {               // which band a distance falls in, or -1
        if (typeof d !== "number") return -1
        const b = cal.bands_in
        for (let i = 0; i < b.length; i++) if (d <= b[i]) return i
        return -1
    }
    readonly property var colors: ["#ff3030", "#ffb020", "#4cd964", "#4cd964"]

    onDistancesChanged: canvas.requestPaint()
    onCalChanged: canvas.requestPaint()
    onAdjustingChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            const H = ov.homography(ov.cal), b = ov.cal.bands_in, R = ov.cal.range_in
            const cols = 4, gap = 0.015
            for (let s = 0; s < cols; s++) {
                const hit = ov.band(ov.distances[s])
                for (let i = 0; i < b.length; i++) {
                    const v0 = (i ? b[i - 1] : 0) / R, v1 = Math.min(b[i] / R, 1)
                    if (v0 >= 1) break
                    const u0 = s / cols + gap, u1 = (s + 1) / cols - gap
                    const q = [[u0, v0 + gap], [u1, v0 + gap], [u1, v1 - gap], [u0, v1 - gap]]
                              .map(p => ov.project(H, p[0], p[1]))
                    ctx.beginPath()
                    q.forEach((p, k) => k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))
                    ctx.closePath()
                    const lit = hit === i
                    if (lit) {
                        ctx.fillStyle = ov.colors[i]
                        ctx.globalAlpha = 0.75
                        ctx.fill()
                    }
                    ctx.globalAlpha = lit ? 1 : (ov.adjusting ? 0.9 : 0.35)
                    ctx.strokeStyle = lit ? "#ffffff" : ov.colors[i]
                    ctx.lineWidth = lit ? 3 : 1.5
                    ctx.stroke()
                    ctx.globalAlpha = 1
                }
            }
            if (ov.adjusting) {              // the range's outline and its band distances
                ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 1; ctx.setLineDash([6, 4])
                const o = [[0, 0], [1, 0], [1, 1], [0, 1]].map(p => ov.project(H, p[0], p[1]))
                ctx.beginPath(); o.forEach((p, k) => k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))
                ctx.closePath(); ctx.stroke(); ctx.setLineDash([])
                ctx.fillStyle = "#ffffff"; ctx.font = "13px sans-serif"
                for (const e of b) {
                    if (e > R) continue
                    const p = ov.project(H, 1, e / R)
                    ctx.fillText(e + " in", p[0] + 6, p[1] + 4)
                }
            }
        }
    }

    // --- Adjust mode: corner handles and the numbers ---
    Repeater {
        model: ov.adjusting ? ["nearL", "nearR", "farR", "farL"] : []
        Rectangle {
            required property string modelData
            width: 34; height: 34; radius: 17
            color: "#803d8bff"; border.color: "white"; border.width: 2
            x: ov.cal[modelData][0] * ov.width - width / 2
            y: ov.cal[modelData][1] * ov.height - height / 2
            MouseArea {
                anchors.fill: parent
                drag.target: parent
                onPositionChanged: {
                    const c = Object.assign({}, ov.cal)
                    c[parent.modelData] = [Math.max(0, Math.min(1, (parent.x + parent.width / 2) / ov.width)),
                                           Math.max(0, Math.min(1, (parent.y + parent.height / 2) / ov.height))]
                    ov.cal = c
                }
            }
        }
    }

    // the settings panel: on the right to start; "Move" swaps sides when it covers a corner
    property bool panelLeft: false
    Rectangle {
        visible: ov.adjusting
        x: ov.panelLeft ? Theme.margin : ov.width - width - Theme.margin
        y: ov.panelLeft ? 60 : Theme.margin
        Behavior on x { NumberAnimation { duration: 200 } }
        width: 250; height: panel.implicitHeight + 16
        radius: Theme.radius; color: "#d00b1424"
        ColumnLayout {
            id: panel
            anchors { fill: parent; margins: 8 }
            spacing: 4
            RowLayout {
                Layout.fillWidth: true
                Text { text: "Line the boxes up"; color: Theme.text; Layout.fillWidth: true
                       font.family: Theme.font; font.pixelSize: 14; font.bold: true }
                FordButton { text: ov.panelLeft ? "Move ▶" : "◀ Move"; implicitWidth: 86; implicitHeight: 28
                             onClicked: ov.panelLeft = !ov.panelLeft }
            }
            component Stepper: RowLayout {
                property string label
                property int value
                property int step: 2
                signal changed(int v)
                Layout.fillWidth: true
                Text { text: label; color: Theme.textDim; Layout.fillWidth: true
                       font.family: Theme.font; font.pixelSize: 13 }
                FordButton { text: "−"; implicitWidth: 34; implicitHeight: 30; onClicked: changed(value - step) }
                Text { text: value + " in"; color: Theme.text; horizontalAlignment: Text.AlignHCenter
                       Layout.preferredWidth: 52; font.family: Theme.font; font.pixelSize: 14 }
                FordButton { text: "+"; implicitWidth: 34; implicitHeight: 30; onClicked: changed(value + step) }
            }
            function setCal(k, v) { const c = Object.assign({}, ov.cal); c[k] = v; ov.cal = c }
            function setBand(i, v) {
                const b = ov.cal.bands_in.slice()
                b[i] = Math.max(i ? b[i - 1] + 2 : 2, Math.min(v, i < b.length - 1 ? b[i + 1] - 2 : 240))
                setCal("bands_in", b)
            }
            Stepper { label: "Bumper width"; value: ov.cal.width_in; onChanged: v => panel.setCal("width_in", Math.max(24, v)) }
            Stepper { label: "Range"; value: ov.cal.range_in; step: 4; onChanged: v => panel.setCal("range_in", Math.max(24, v)) }
            Stepper { label: "Red to"; value: ov.cal.bands_in[0]; onChanged: v => panel.setBand(0, v) }
            Stepper { label: "Amber to"; value: ov.cal.bands_in[1]; onChanged: v => panel.setBand(1, v) }
            Stepper { label: "Green to"; value: ov.cal.bands_in[2]; onChanged: v => panel.setBand(2, v) }
            Stepper { label: "Far green to"; value: ov.cal.bands_in[3]; step: 4; onChanged: v => panel.setBand(3, v) }
            RowLayout {
                Layout.fillWidth: true
                FordButton { text: "Defaults"; Layout.fillWidth: true; implicitHeight: 34
                             onClicked: ov.cal = Object.assign({}, ov.defaults) }
                FordButton { text: "Save"; Layout.fillWidth: true; implicitHeight: 34
                             onClicked: { glue.setParkCal(ov.cal); ov.doneAdjusting() } }
            }
        }
    }
}
