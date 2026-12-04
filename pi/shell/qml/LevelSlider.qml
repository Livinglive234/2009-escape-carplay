// A horizontal slider for the volume popup: tap or drag; reports the value on release.
import QtQuick

Item {
    id: root
    property real from: 0
    property real to: 1
    property real value: 0
    property real stepSize: 0            // 0 = continuous
    property bool live: false            // also report while dragging
    signal moved(real value)
    signal released(real value)
    implicitHeight: 44

    function valueAt(x) {
        let v = from + (to - from) * Math.max(0, Math.min(1, x / width))
        if (stepSize > 0)
            v = Math.round(v / stepSize) * stepSize
        return v
    }
    readonly property real shown: area.pressed ? valueAt(area.mouseX) : value

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width; height: 8; radius: 4
        color: Theme.panel
        border.color: Theme.buttonBorder
        Rectangle {
            height: parent.height; radius: 4
            color: Theme.accent
            width: parent.width * (root.to > root.from ? (root.shown - root.from) / (root.to - root.from) : 0)
        }
    }
    Rectangle {
        width: 26; height: 26; radius: 13
        anchors.verticalCenter: parent.verticalCenter
        x: (parent.width - width) * (root.to > root.from ? (root.shown - root.from) / (root.to - root.from) : 0)
        color: Theme.buttonTop
        border.color: Theme.buttonBorder
    }
    MouseArea {
        id: area
        anchors.fill: parent
        onPositionChanged: if (pressed) root.moved(root.valueAt(mouseX))
        onReleased: root.released(root.valueAt(mouseX))
    }
}
