// A round gauge: arc scale, smooth needle (eased between samples), value and label below it.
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

    // The value and label sit below the dial, so nothing crowds the arc's ends
    readonly property real dialSize: Math.max(40, Math.min(width, height - texts.height))
    Canvas {
        id: canvas
        anchors { top: parent.top; horizontalCenter: parent.horizontalCenter }
        width: root.dialSize; height: root.dialSize
        onPaint: {
            const ctx = getContext("2d")
            const w = width, h = height, r = Math.min(w, h) / 2 - 8
            const cx = w / 2, cy = h / 2
            const rad = (d) => d * Math.PI / 180
            ctx.reset()
            ctx.lineCap = "round"
            // scale
            ctx.lineWidth = Math.max(5, r * 0.1)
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
                ctx.moveTo(cx + Math.cos(a) * r * 0.15, cy + Math.sin(a) * r * 0.15)
                ctx.lineTo(cx + Math.cos(a) * (r - 12), cy + Math.sin(a) * (r - 12))
                ctx.stroke()
            }
        }
        onWidthChanged: requestPaint()
    }
    Column {
        id: texts
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: root.known ? root.value.toFixed(root.decimals) : "–"
               color: Theme.text; font.family: Theme.font
               // scales with the dial, up to the size the Gauges page uses
               font.pixelSize: Math.round(Math.min(26, Math.max(14, root.width * 0.15))) }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: root.label + (root.unit ? " (" + root.unit + ")" : "")
               width: Math.min(implicitWidth, root.width); elide: Text.ElideRight
               horizontalAlignment: Text.AlignHCenter
               color: Theme.textDim; font.family: Theme.font
               font.pixelSize: Math.round(Math.min(13, Math.max(10, root.width * 0.075))) }
    }
    Connections { target: Theme; function onNightChanged() { canvas.requestPaint() } }
}
