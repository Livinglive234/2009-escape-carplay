// The volume popup (plan §7, Volume). Glue opens it when the radio's volume changes while our
// screens are up (wheel or the radio's knob). The main bar moves the radio with Vol presses;
// "More" opens nav and Siri levels, relative to the main volume and mixed on the Pi. During a
// call the main bar is the call volume (remembered for the next call).
//
// Its own window so it sits on top of the CarPlay window as well as ours; labwc keeps it on top
// and places it (window rule on the title "escapi-volume", pi/system/labwc/rc.xml).
import QtQuick
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: win
    title: "escapi-volume"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: 520
    height: box.implicitHeight
    visible: false

    property int level: 0
    property int maxLevel: 30
    property bool call: false
    property real nav: 1
    property real siri: 1
    property bool expanded: false

    function keepOpen() { hide.restart() }

    Connections {
        target: glue
        function onVolume(info) {
            win.level = info.level !== undefined && info.level !== null ? info.level : win.level
            win.maxLevel = info.max || win.maxLevel
            win.call = !!info.call
            win.nav = info.nav !== undefined ? info.nav : win.nav
            win.siri = info.siri !== undefined ? info.siri : win.siri
            if (!win.visible)
                win.expanded = false
            win.visible = true
            win.keepOpen()
        }
    }

    Timer { id: hide; interval: 4000; onTriggered: win.visible = false }

    Rectangle {
        id: box
        width: parent.width
        implicitHeight: col.implicitHeight + 2 * Theme.margin
        radius: Theme.radius * 2
        color: Theme.panel
        border.color: Theme.buttonBorder
        opacity: 0.97

        // Any touch inside keeps it open.
        MouseArea { anchors.fill: parent; onPressed: (m) => { win.keepOpen(); m.accepted = false } }

        ColumnLayout {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.margin }
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                Text { text: win.call ? "Call volume" : "Volume"; color: Theme.text
                       font.family: Theme.font; font.pixelSize: Theme.fontSize }
                Item { Layout.fillWidth: true }
                Text { text: win.level; color: Theme.text
                       font.family: Theme.font; font.pixelSize: Theme.titleSize }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                FordButton { text: "−"; implicitWidth: 56; implicitHeight: 44
                             onClicked: { win.keepOpen(); glue.setVolume(Math.max(0, win.level - 1)) } }
                LevelSlider {
                    Layout.fillWidth: true
                    from: 0; to: win.maxLevel; stepSize: 1
                    value: win.level
                    onMoved: win.keepOpen()
                    onReleased: (v) => { win.keepOpen(); glue.setVolume(Math.round(v)) }
                }
                FordButton { text: "+"; implicitWidth: 56; implicitHeight: 44
                             onClicked: { win.keepOpen(); glue.setVolume(Math.min(win.maxLevel, win.level + 1)) } }
                FordButton { text: win.expanded ? "Less" : "More"; implicitWidth: 80; implicitHeight: 44
                             onClicked: { win.keepOpen(); win.expanded = !win.expanded } }
            }

            // Relative levels, mixed on the Pi: 100% = as loud as the main volume
            GridLayout {
                visible: win.expanded
                Layout.fillWidth: true
                columns: 3
                columnSpacing: 10
                Text { text: "Navigation"; color: Theme.text
                       font.family: Theme.font; font.pixelSize: 17 }
                LevelSlider {
                    Layout.fillWidth: true
                    value: win.nav
                    onMoved: win.keepOpen()
                    onReleased: (v) => { win.keepOpen(); win.nav = v; glue.setRelativeVolume("nav", v) }
                }
                Text { text: Math.round(win.nav * 100) + "%"; color: Theme.textDim
                       font.family: Theme.font; font.pixelSize: 15; Layout.preferredWidth: 48 }
                Text { text: "Siri / Assistant"; color: Theme.text
                       font.family: Theme.font; font.pixelSize: 17 }
                LevelSlider {
                    Layout.fillWidth: true
                    value: win.siri
                    onMoved: win.keepOpen()
                    onReleased: (v) => { win.keepOpen(); win.siri = v; glue.setRelativeVolume("siri", v) }
                }
                Text { text: Math.round(win.siri * 100) + "%"; color: Theme.textDim
                       font.family: Theme.font; font.pixelSize: 15; Layout.preferredWidth: 48 }
            }
        }
    }
}
