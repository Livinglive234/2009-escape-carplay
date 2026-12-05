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
    // Default place on X11 (no labwc rule): centered low over the main window. On the Pi, labwc's
    // MoveTo rule places it. (WSLg parks Qt.Tool windows off screen regardless.)
    x: transientParent ? transientParent.x + (transientParent.width - width) / 2 : 0
    y: transientParent ? transientParent.y + transientParent.height - height - 70 : 0

    property int level: 0
    property int maxLevel: 30
    property bool call: false
    property real nav: 1
    property real siri: 1
    property bool expanded: false
    property int wanted: -1              // level asked for with the popup, until the radio gets there

    function keepOpen() { hide.restart() }
    // Ask glue for a level and show it at once: glue steps the radio there, and further taps
    // build on what's shown rather than on the last reading (which lags the presses).
    function setMain(v) {
        keepOpen()
        level = Math.max(0, Math.min(maxLevel, v))
        wanted = level
        glue.setVolume(level)
    }

    Connections {
        target: glue
        function onVolume(info) {
            const show = info.show !== false
            if (!show && !win.visible)
                return                       // glue's own steps (e.g. call volume): don't open
            const lvl = info.level !== undefined && info.level !== null ? info.level : win.level
            // While glue steps toward what was asked here, keep showing the target, not each step.
            if (show || win.wanted < 0 || lvl === win.wanted) {
                win.level = lvl
                win.wanted = -1
            }
            win.maxLevel = info.max || win.maxLevel
            win.call = !!info.call
            win.nav = info.nav !== undefined ? info.nav : win.nav
            win.siri = info.siri !== undefined ? info.siri : win.siri
            if (!show)
                return
            if (!win.visible)
                win.expanded = false
            win.visible = true
            win.keepOpen()
        }
    }

    Timer { id: hide; interval: 4000; onTriggered: { win.visible = false; win.wanted = -1 } }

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
                             onClicked: win.setMain(win.level - 1) }
                LevelSlider {
                    Layout.fillWidth: true
                    from: 0; to: win.maxLevel; stepSize: 1
                    value: win.level
                    onMoved: win.keepOpen()
                    onReleased: (v) => win.setMain(Math.round(v))
                }
                FordButton { text: "+"; implicitWidth: 56; implicitHeight: 44
                             onClicked: win.setMain(win.level + 1) }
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
