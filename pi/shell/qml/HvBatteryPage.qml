// Hybrid battery health (plan §14), from the battery's control module (BECM) the way FORScan
// reads it. Top: state of charge, pack voltage, current, power, block spread (delta) and
// temperatures. Middle: every block, as its difference from the average (or, once there's been
// enough driving to estimate it, its internal resistance); tap a block for its numbers. Bottom:
// the spread over time, at rest and under load, from the history glue keeps on /data.
//
// Spread colors are rough guides for NiMH blocks at rest, not Ford's limits.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: page
    color: Theme.background
    readonly property var hv: glue.hv || ({})
    readonly property var v: hv.values || ({})
    readonly property var blocks: v.block_v || []
    readonly property var dev: v.block_dev_mv || []
    readonly property var res: v.resistance_mohm || []
    property bool showResistance: false
    property int picked: -1

    Component.onCompleted: glue.hvWatch(true)
    Component.onDestruction: glue.hvWatch(false)

    function num(x, digits) { return typeof x === "number" ? x.toFixed(digits) : "–" }
    function spreadColor(mv) {
        if (typeof mv !== "number") return Theme.text
        return mv < 150 ? "#4cd964" : mv < 300 ? "#ffb020" : "#ff4d4d"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("gauges") }
            Text {
                Layout.fillWidth: true
                text: "Hybrid battery"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            Text {
                Layout.preferredWidth: 100
                horizontalAlignment: Text.AlignRight
                text: !hv.configured ? "not set up" : !hv.car_on ? "car off"
                      : hv.source === "sim" ? "simulated" : "BECM"
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
            }
        }

        // --- the numbers ---
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: [
                    { label: "Charge", value: num(v.soc_pct, 1), unit: "%" },
                    { label: "Pack", value: num(v.pack_v, 1), unit: "V" },
                    { label: "Current", value: num(v.current_a, 1), unit: "A",
                      note: typeof v.current_a === "number" ? (v.current_a > 1 ? "out" : v.current_a < -1 ? "in" : "rest") : "" },
                    { label: "Power", value: num(v.power_kw, 1), unit: "kW" },
                    { label: "Spread", value: num(v.delta_mv, 0), unit: "mV", color: spreadColor(v.delta_mv) },
                    { label: "Temp", value: typeof v.temp_min_f === "number"
                          ? v.temp_min_f.toFixed(0) + "–" + v.temp_max_f.toFixed(0) : "–", unit: "°F" }
                ]
                Rectangle {
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 62
                    radius: Theme.radius
                    color: Theme.panel
                    Column {
                        anchors.centerIn: parent
                        spacing: 1
                        Text { anchors.horizontalCenter: parent.horizontalCenter
                               text: modelData.label + (modelData.note ? " · " + modelData.note : "")
                               color: Theme.textDim; font.family: Theme.font; font.pixelSize: 12 }
                        Row {
                            anchors.horizontalCenter: parent.horizontalCenter
                            spacing: 3
                            Text { text: modelData.value; color: modelData.color || Theme.text
                                   font.family: Theme.font; font.pixelSize: 22; font.bold: true }
                            Text { text: modelData.unit; color: Theme.textDim; anchors.baseline: parent.children[0].baseline
                                   font.family: Theme.font; font.pixelSize: 12 }
                        }
                    }
                }
            }
        }

        // --- the blocks ---
        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: picked >= 0 && picked < blocks.length
                      ? "Block " + (picked + 1) + ": " + num(blocks[picked], 3) + " V, "
                        + (dev[picked] >= 0 ? "+" : "") + num(dev[picked], 0) + " mV from average"
                        + (typeof res[picked] === "number" ? ", " + res[picked].toFixed(1) + " mΩ" : "")
                      : blocks.length
                        ? blocks.length + " blocks · lowest " + (v.block_min.i + 1) + " (" + num(v.block_min.v, 3)
                          + " V) · highest " + (v.block_max.i + 1) + " (" + num(v.block_max.v, 3) + " V)"
                        : (hv.configured ? "Waiting for the battery module…" : "")
                color: Theme.textDim; elide: Text.ElideRight
                font.family: Theme.font; font.pixelSize: 13
            }
            FordButton {
                text: showResistance ? "Resistance" : "Voltage"
                implicitWidth: 120; implicitHeight: 30
                enabled: res.length > 0
                onClicked: showResistance = !showResistance
            }
        }

        Rectangle {
            id: chart
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: Theme.radius
            color: Theme.panel
            clip: true
            // voltage: bars up/down from the average, scaled to the biggest difference (at least
            // ±50 mV); resistance: bars up from zero, scaled to the biggest
            readonly property var series: showResistance ? res : dev
            // The scale follows the second-biggest bar (x2.5), not the biggest, so one very bad
            // block can't flatten the other 24: a bar past the scale is drawn to the edge,
            // clipped (a notch at its end) with its value written on it.
            readonly property real span: {
                const xs = series.filter(x => typeof x === "number").map(Math.abs).sort((a, b) => b - a)
                const floor = showResistance ? 1 : 50
                if (xs.length === 0) return floor
                const second = xs.length > 1 ? xs[1] : xs[0]
                return Math.max(floor, Math.min(xs[0], second * 2.5))
            }
            readonly property real base: showResistance ? height - 18 : height / 2

            Rectangle { x: 0; width: parent.width; height: 1; y: chart.base
                        color: Theme.buttonBorder; opacity: 0.6 }
            Row {
                anchors.fill: parent
                anchors.leftMargin: 6; anchors.rightMargin: 6
                spacing: 2
                Repeater {
                    model: chart.series.length
                    Item {
                        required property int index
                        readonly property var x0: chart.series[index]
                        readonly property bool worst: !showResistance && blocks.length > 0 && index === v.block_min.i
                        width: (chart.width - 12 - 2 * (chart.series.length - 1)) / Math.max(1, chart.series.length)
                        height: chart.height
                        readonly property real room: showResistance ? chart.base - 6 : chart.height / 2 - 18
                        readonly property bool clipped: typeof x0 === "number" && Math.abs(x0) > chart.span
                        Rectangle {
                            id: bar
                            readonly property real h: typeof x0 === "number"
                                ? Math.min(Math.abs(x0) / chart.span, 1) * parent.room : 0
                            width: parent.width
                            height: Math.max(2, h)
                            y: showResistance || x0 >= 0 ? chart.base - height : chart.base
                            radius: 2
                            color: page.picked === index ? "#ffffff"
                                   : worst ? "#ff4d4d"
                                   : showResistance ? Theme.accent
                                   : Math.abs(x0) > 100 ? "#ffb020" : "#4cd964"
                            Behavior on height { NumberAnimation { duration: 300 } }
                        }
                        // clipped: a notch cut into the bar's far end, and its value inside the bar next to it
                        Rectangle {
                            visible: parent.clipped
                            width: bar.width; height: 3
                            color: chart.color
                            y: showResistance || x0 >= 0 ? bar.y + 5 : bar.y + bar.height - 8
                        }
                        Text {
                            visible: parent.clipped
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: showResistance || x0 >= 0 ? bar.y + 10 : bar.y + bar.height - 8 - height - 2   // inside the bar, past the notch
                            text: typeof x0 === "number" ? Math.round(x0) : ""
                            color: Theme.text; font.pixelSize: 10; font.bold: true
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.bottom: parent.bottom
                            visible: chart.series.length <= 30 && (index % (parent.width < 18 ? 2 : 1) === 0)
                            text: index + 1
                            color: Theme.textDim; font.pixelSize: 10
                        }
                        MouseArea { anchors.fill: parent
                                    onClicked: page.picked = page.picked === index ? -1 : index }
                    }
                }
            }
            Text {
                anchors.centerIn: parent
                visible: chart.series.length === 0
                width: parent.width - 40
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
                text: showResistance ? "Resistance needs a range of currents: drive a while."
                      : hv.configured ? "No block voltages yet."
                      : "Not set up yet: add the battery module's values from your FORScan captures to /data/glue/becm.json (see pi/glue/glue/hvbattery.py)."
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14
            }
        }

        // --- the spread over time ---
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 70
            radius: Theme.radius
            color: Theme.panel
            Canvas {
                id: trend
                anchors.fill: parent
                anchors.margins: 6
                readonly property var hist: glue.hvHistory || []
                onHistChanged: requestPaint()
                onWidthChanged: requestPaint()
                onPaint: {
                    const c = getContext("2d")
                    c.clearRect(0, 0, width, height)
                    const pts = hist.filter(h => typeof h.delta_mv === "number")
                    if (pts.length < 2) return
                    const top = Math.max(150, ...pts.map(p => p.delta_mv))
                    const t0 = pts[0].t, t1 = pts[pts.length - 1].t
                    const xs = t => (t1 > t0 ? (t - t0) / (t1 - t0) : 0) * width
                    const ys = mv => height - mv / top * (height - 14)
                    for (const [state, col] of [["rest", "#4cd964"], ["load", "#ffb020"]]) {
                        const sel = pts.filter(p => p.state === state)
                        c.strokeStyle = col; c.lineWidth = 2; c.beginPath()
                        sel.forEach((p, i) => i ? c.lineTo(xs(p.t), ys(p.delta_mv)) : c.moveTo(xs(p.t), ys(p.delta_mv)))
                        c.stroke()
                    }
                }
            }
            Text {
                anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 6
                text: (glue.hvHistory || []).length > 1
                      ? "Spread over time  ·  green at rest, amber under load"
                      : "Spread over time: builds up while driving (once a minute)"
                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 11
            }
        }
    }
}
