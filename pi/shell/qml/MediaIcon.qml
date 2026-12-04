// Transport icons drawn as shapes: ⏮ ⏸ ⏭ aren't in every font (DejaVu/Liberation draw them as
// empty boxes), so these don't depend on one.
import QtQuick

Canvas {
    id: root
    property string kind: "play"                // prev | play | pause | next
    property color color: Theme.text
    implicitWidth: 28
    implicitHeight: 24

    onKindChanged: requestPaint()
    onColorChanged: requestPaint()

    onPaint: {
        const c = getContext("2d")
        const w = width, h = height
        c.reset()
        c.fillStyle = root.color
        const tri = (x0, x1) => { c.beginPath(); c.moveTo(x0, 0); c.lineTo(x1, h / 2)
                                  c.lineTo(x0, h); c.closePath(); c.fill() }
        const bar = w * 0.14
        switch (root.kind) {
        case "play":  tri(w * 0.2, w * 0.9); break
        case "pause": c.fillRect(w * 0.2, 0, w * 0.22, h); c.fillRect(w * 0.58, 0, w * 0.22, h); break
        case "next":  tri(0, w - bar); c.fillRect(w - bar, 0, bar, h); break
        case "prev":  c.fillRect(0, 0, bar, h); tri(w, bar); break
        }
    }
}
