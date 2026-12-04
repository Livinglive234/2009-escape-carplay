// A round gauge: arc scale, smooth needle (eased between samples), value and label.
import QtQuick

Item {
    id: root
    property string label
    property string unit
    property real value: NaN
    property real from: 0
    property real to: 100
    property int decimals: 0
    property real warnAbove: NaN       // amber past this
    readonly property bool known: !isNaN(value)

    property real shown: known ? Math.max(from, Math.min(to, value)) : from
    Behavior on shown { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
    onShownChanged: canvas.requestPaint()

    implicitWidth: 180
    implicitHeight: 180

    readonly property real startAngle: 135      // degrees, clockwise from +x
    readonly property real sweep: 270

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            const w = width, h = height, r = Math.min(w, h) / 2 - 10
            const cx = w / 2, cy = h / 2
            const rad = (d) => d * Math.PI / 180
            ctx.reset()
            ctx.lineCap = "round"
            // scale
            ctx.lineWidth = 8
            ctx.strokeStyle = Theme.panel
            ctx.beginPath()
            ctx.arc(cx, cy, r, rad(root.startAngle), rad(root.startAngle + root.sweep))
            ctx.stroke()
            // filled part
            const f = (root.shown - root.from) / (root.to - root.from)
            const warn = !isNaN(root.warnAbove) && root.known && root.value > root.warnAbove
            ctx.strokeStyle = warn ? "#ffb020" : Theme.accent
            ctx.beginPath()
            ctx.arc(cx, cy, r, rad(root.startAngle), rad(root.startAngle + root.sweep * f))
            ctx.stroke()
            // needle
            if (root.known) {
                const a = rad(root.startAngle + root.sweep * f)
                ctx.lineWidth = 3
                ctx.strokeStyle = Theme.text
                ctx.beginPath()
                ctx.moveTo(cx + Math.cos(a) * r * 0.25, cy + Math.sin(a) * r * 0.25)
                ctx.lineTo(cx + Math.cos(a) * (r - 14), cy + Math.sin(a) * (r - 14))
                ctx.stroke()
            }
        }
    }
    Column {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: parent.height * 0.18
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: root.known ? root.value.toFixed(root.decimals) : "–"
               color: Theme.text; font.family: Theme.font; font.pixelSize: 26 }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: root.label + (root.unit ? " (" + root.unit + ")" : "")
               color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13 }
    }
    Connections { target: Theme; function onNightChanged() { canvas.requestPaint() } }
}
