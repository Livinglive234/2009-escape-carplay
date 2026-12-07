// Wireless radar (plan §3): nearby Wi-Fi and Bluetooth devices heard by the radar node, placed by
// signal strength (stronger = nearer the middle). One antenna gives no direction, so each device
// keeps a fixed angle from its address; its dot's tail shows whether it's getting stronger
// (inward) or weaker. Watched makers (the watch list) are red and listed first; car makers'
// hotspots (purple) show only with Settings → Show car hotspots. Tap a dot or a
// row for its details. Receive only: nothing here transmits.
//
// Hunting: with the directional antenna's node plugged in, the top of the radar is where the
// antenna points. Glue compares each device's signal on it with the main node's and gives an
// angle from the beam (0) to behind it (180); left or right isn't known, so each device keeps
// a side. Lock onto a device (its details) for a big signal meter and a beep that speeds up as
// the antenna points closer; the hunting node then stays on that device's channel.
import QtQuick
import QtQuick.Layouts
import QtMultimedia

Rectangle {
    id: page
    color: Theme.background
    readonly property var r: glue.radar || ({})
    property string filter: "all"            // all | watched | wifi | ble
    property string picked: ""               // kind/mac
    property bool showIgnored: false         // the list of ignored devices, to restore them
    Component.onCompleted: glue.radarWatch(true)
    Component.onDestruction: glue.radarWatch(false)

    readonly property var shown: (r.devices || []).filter(d =>
        filter === "all" || (filter === "watched" && d.category === "watch")
        || (filter === "cars" && d.category === "car")
        || (filter === "private" && d.randomized === true)
        || (filter === "wifi" && d.kind !== "ble") || (filter === "ble" && d.kind === "ble"))
    readonly property var pickedDev: shown.find(d => d.kind + "/" + d.mac === picked) || null
    readonly property var hunt: r.hunt || ({})
    readonly property bool hunting: hunt.up === true
    readonly property var lock: hunt.lock || null
    readonly property var lockedDev: lock ? (r.devices || []).find(d => d.kind === lock.kind && d.mac === lock.mac) || null : null
    // screen angle (radians, 0 = up, clockwise): hunting, from glue's angle off the beam and the
    // device's own side; otherwise the stable angle from its address
    function place(d) {
        const a = angle(d.mac)
        if (hunting && typeof d.angle === "number")
            return (a < Math.PI ? 1 : -1) * d.angle * Math.PI / 180
        return a
    }
    // the hunt meter: the directional signal (or the main one), -100 .. -30 dBm
    readonly property real huntLevel: lockedDev
        ? Math.max(0, Math.min(1, ((typeof lockedDev.dir_rssi === "number" ? lockedDev.dir_rssi : lockedDev.rssi) + 100) / 70)) : 0
    SoundEffect { id: beep; source: "qrc:/Shell/hunt-beep.wav"; volume: 0.5 }
    Timer {
        running: page.lockedDev !== null && page.hunting
        repeat: true
        interval: 1100 - 1000 * page.huntLevel          // faster as the signal gets stronger
        onTriggered: beep.play()
    }

    function angle(mac) {                    // a stable angle per device, from its address
        let h = 0
        for (let i = 0; i < mac.length; i++) h = (h * 31 + mac.charCodeAt(i)) >>> 0
        return (h % 3600) / 3600 * 2 * Math.PI
    }
    function radius(rssi, R) {               // -30 dBm at the middle, -100 at the edge
        return Math.max(0, Math.min(1, (-30 - rssi) / 70)) * R
    }
    function watched(d) { return d.category === "watch" }
    function kindName(k) { return k === "ap" ? "Wi-Fi network" : k === "client" ? "Wi-Fi device" : "Bluetooth" }
    function who(d) {
        if (d.label) return d.label
        if (d.vendor) return d.vendor
        if (!d.randomized) return "Unknown maker"
        // a private address: "Private address", or (setting off) the device's own name, else its address
        return glue.settings.radar_private_label !== false ? "Private address" : (d.name || d.mac)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("home") }
            Text {
                Layout.fillWidth: true
                text: "Radar"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            Repeater {
                model: r.show_cars ? [["all", "All"], ["watched", "Watch"], ["cars", "Cars"], ["wifi", "Wi-Fi"], ["ble", "BT"], ["private", "Private"]]
                                   : [["all", "All"], ["watched", "Watch"], ["wifi", "Wi-Fi"], ["ble", "BT"], ["private", "Private"]]
                FordButton {
                    required property var modelData
                    text: modelData[1]
                    // each as wide as its word needs, so six still fit beside the title
                    implicitWidth: ({ all: 52, watched: 78, cars: 62, wifi: 66, ble: 50, private: 80 })[modelData[0]]
                    implicitHeight: 36
                    checked: page.filter === modelData[0]
                    onClicked: page.filter = modelData[0]
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8

            // --- the radar ---
            Item {
                id: scope
                Layout.fillHeight: true
                Layout.preferredWidth: height
                readonly property real rad: Math.min(width, height) / 2 - 6
                Canvas {
                    id: rings
                    anchors.fill: parent
                    onPaint: {
                        const c = getContext("2d"), cx = width / 2, cy = height / 2
                        c.reset()
                        c.strokeStyle = Theme.buttonBorder; c.globalAlpha = 0.5
                        for (const f of [0.25, 0.5, 0.75, 1]) {
                            c.beginPath(); c.arc(cx, cy, scope.rad * f, 0, 2 * Math.PI); c.stroke()
                        }
                        c.beginPath(); c.moveTo(cx - scope.rad, cy); c.lineTo(cx + scope.rad, cy)
                        c.moveTo(cx, cy - scope.rad); c.lineTo(cx, cy + scope.rad); c.stroke()
                        c.globalAlpha = 1; c.fillStyle = Theme.textDim; c.font = "10px sans-serif"
                        for (const [f, l] of [[0.25, "-48"], [0.5, "-65"], [0.75, "-83"]])
                            c.fillText(l, cx + 3, cy - scope.rad * f - 2)
                    }
                    Component.onCompleted: requestPaint()
                    onWidthChanged: requestPaint()
                }
                Canvas {                             // hunting: the antenna's beam, straight up
                    anchors.fill: parent
                    visible: page.hunting
                    onVisibleChanged: requestPaint()
                    onWidthChanged: requestPaint()
                    onPaint: {
                        const c = getContext("2d"), cx = width / 2, cy = height / 2, w = 25 * Math.PI / 180
                        c.reset()
                        c.fillStyle = "#33ffb020"
                        c.beginPath(); c.moveTo(cx, cy)
                        c.arc(cx, cy, scope.rad, -Math.PI / 2 - w, -Math.PI / 2 + w)
                        c.closePath(); c.fill()
                    }
                }
                Text {
                    visible: page.hunting
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.top
                    text: "antenna ▲"
                    color: "#ffb020"; font.family: Theme.font; font.pixelSize: 11
                }
                Rectangle {                          // the car (or the antenna), in the middle
                    anchors.centerIn: parent
                    width: 10; height: 18; radius: 3; color: Theme.accent
                }
                Repeater {
                    model: page.shown
                    Item {
                        required property var modelData
                        readonly property real a: page.place(modelData)
                        readonly property real d: page.radius(modelData.rssi, scope.rad)
                        readonly property bool sel: page.picked === modelData.kind + "/" + modelData.mac
                        x: scope.width / 2 + Math.sin(a) * d - 8
                        y: scope.height / 2 - Math.cos(a) * d - 8
                        width: 16; height: 16
                        Behavior on x { NumberAnimation { duration: 800 } }
                        Behavior on y { NumberAnimation { duration: 800 } }
                        // trend tail: points outward when it's getting stronger (it came from further out)
                        Rectangle {
                            visible: Math.abs(modelData.trend) >= 1.5
                            width: Math.min(18, Math.abs(modelData.trend) * 3); height: 2
                            x: 8; y: 7
                            color: page.watched(modelData) ? "#ff4d4d" : modelData.category === "car" ? "#c08cff" : Theme.textDim
                            transformOrigin: Item.Left
                            rotation: (parent.a * 180 / Math.PI) - 90 + (modelData.trend > 0 ? 0 : 180)
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: page.watched(modelData) ? 12 : 8; height: width; radius: width / 2
                            color: page.watched(modelData) ? "#ff4d4d" : modelData.category === "car" ? "#c08cff"
                                   : modelData.kind === "ble" ? "#4fb3ff" : "#4cd964"
                            opacity: Math.max(0.35, 1 - modelData.age / 60)
                            border.color: "white"; border.width: parent.sel ? 2 : 0
                            SequentialAnimation on scale {
                                running: modelData.category === "watch"
                                loops: Animation.Infinite
                                NumberAnimation { to: 1.4; duration: 600 }
                                NumberAnimation { to: 1.0; duration: 600 }
                            }
                        }
                        MouseArea { anchors.fill: parent; anchors.margins: -6
                                    onClicked: page.picked = parent.sel ? "" : modelData.kind + "/" + modelData.mac }
                    }
                }
                Text {
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: 40
                    visible: !r.node
                    text: "No radar node"
                    color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14
                }
            }

            // --- the list, or the picked device ---
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4
                Text {
                    text: (page.hunting ? "Hunting · " : "") + (r.count || 0) + " nearby · " + (r.watched || 0) + " watched"
                          + (r.show_cars ? " · " + (r.cars || 0) + " cars" : "") + (r.alerts === false ? " · alerts off" : "")
                    color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
                }
                Row {
                    spacing: 6
                    FordButton {                      // everything strong right now: the phones, dongle and SYNC in this car
                        text: "Ignore all near"
                        implicitWidth: 130; implicitHeight: 30
                        visible: !page.showIgnored
                        onClicked: glue.radarAction("ignore-near", "", "")
                    }
                    FordButton {
                        text: page.showIgnored ? "Back to the list" : "Ignored (" + (r.ignored || []).length + ")"
                        implicitWidth: 130; implicitHeight: 30
                        enabled: page.showIgnored || (r.ignored || []).length > 0
                        onClicked: page.showIgnored = !page.showIgnored
                    }
                    FordButton {
                        text: "Restore all"
                        implicitWidth: 100; implicitHeight: 30
                        visible: page.showIgnored
                        onClicked: { glue.radarAction("ignore-clear", "", ""); page.showIgnored = false }
                    }
                }
                ListView {                            // the ignored ones, to restore
                    visible: page.showIgnored
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 3
                    model: r.ignored || []
                    delegate: Rectangle {
                        required property var modelData
                        width: ListView.view.width
                        height: 34
                        radius: 4
                        color: Theme.panel
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 6; anchors.rightMargin: 6
                            spacing: 6
                            Text { Layout.fillWidth: true; elide: Text.ElideRight
                                   text: modelData.text + (modelData.name ? " · " + modelData.name : "") + "  " + modelData.mac
                                   color: Theme.text; font.family: Theme.font; font.pixelSize: 12 }
                            FordButton { text: "Restore"; implicitWidth: 80; implicitHeight: 26
                                         onClicked: glue.radarAction("unignore", "", modelData.mac) }
                        }
                    }
                }
                Rectangle {                           // details of the picked one
                    visible: page.pickedDev !== null && !page.showIgnored
                    Layout.fillWidth: true
                    implicitHeight: detail.implicitHeight + 12
                    radius: Theme.radius; color: Theme.panel
                    border.color: page.pickedDev && page.watched(page.pickedDev) ? "#ff4d4d" : Theme.buttonBorder
                    Column {
                        id: detail
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 6 }
                        spacing: 2
                        readonly property var d: page.pickedDev || ({})
                        Text { text: page.pickedDev ? page.who(detail.d) : ""; color: Theme.text; width: parent.width
                               elide: Text.ElideRight; font.family: Theme.font; font.pixelSize: 16; font.bold: true }
                        Text { text: page.pickedDev ? page.kindName(detail.d.kind) + (detail.d.name ? " · " + detail.d.name : "")
                                     + (detail.d.ch ? " · ch " + detail.d.ch : "") : ""
                               color: Theme.textDim; width: parent.width; elide: Text.ElideRight
                               font.family: Theme.font; font.pixelSize: 13 }
                        Text { text: page.pickedDev ? detail.d.mac + (detail.d.label && detail.d.vendor ? " · " + detail.d.vendor : "")
                                     + (detail.d.mfg !== null && detail.d.mfg !== undefined ? " · company " + detail.d.mfg : "") : ""
                               color: Theme.textDim; width: parent.width; elide: Text.ElideRight
                               font.family: "monospace"; font.pixelSize: 12 }
                        Text { text: page.pickedDev ? detail.d.rssi + " dBm" + (detail.d.trend > 1 ? " · getting stronger"
                                     : detail.d.trend < -1 ? " · getting weaker" : "") + " · seen " + detail.d.seen_for + " s" : ""
                               color: Theme.text; font.family: Theme.font; font.pixelSize: 13 }
                        Row {
                            spacing: 6
                            FordButton {
                                readonly property bool isLocked: page.lock !== null && detail.d.mac === page.lock.mac
                                                                 && detail.d.kind === page.lock.kind
                                text: isLocked ? "Unlock" : "Lock on"
                                implicitWidth: 110; implicitHeight: 32
                                onClicked: isLocked ? glue.radarAction("unlock", "", "")
                                                    : glue.radarAction("lock", detail.d.kind, detail.d.mac)
                            }
                            FordButton {
                                text: "Ignore"
                                visible: !page.watched(detail.d)        // a watch-list hit is never hidden
                                implicitWidth: 90; implicitHeight: 32
                                onClicked: { glue.radarAction("ignore", detail.d.kind, detail.d.mac); page.picked = "" }
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: !page.hunting ? "plug in the hunting antenna to point at it"
                                      : typeof detail.d.angle === "number"
                                        ? (detail.d.angle < 30 ? "in the beam" : detail.d.angle > 140 ? "behind the antenna"
                                           : "off to the side (" + detail.d.angle + "°)")
                                        : "waiting for both antennas"
                                color: Theme.textDim; font.family: Theme.font; font.pixelSize: 12
                            }
                        }
                        Canvas {                      // signal over the last half minute
                            width: parent.width; height: 30
                            readonly property var h: detail.d.history || []
                            onHChanged: requestPaint()
                            onPaint: {
                                const c = getContext("2d"); c.reset()
                                if (h.length < 2) return
                                c.strokeStyle = Theme.accent; c.lineWidth = 2; c.beginPath()
                                h.forEach((v, i) => {
                                    const x = i / (h.length - 1) * width, y = height - (v + 100) / 70 * height
                                    i ? c.lineTo(x, y) : c.moveTo(x, y)
                                })
                                c.stroke()
                            }
                        }
                    }
                }
                Rectangle {                           // hunting a locked device: the meter
                    visible: page.hunting && page.lockedDev !== null
                    Layout.fillWidth: true
                    implicitHeight: 54
                    radius: Theme.radius; color: Theme.panel; border.color: "#ffb020"
                    Rectangle {
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 4 }
                        width: (parent.width - 8) * page.huntLevel
                        radius: Theme.radius - 2
                        color: page.huntLevel > 0.7 ? "#ff4d4d" : page.huntLevel > 0.4 ? "#ffb020" : "#4cd964"
                        Behavior on width { NumberAnimation { duration: 250 } }
                    }
                    Text {
                        anchors.centerIn: parent
                        text: page.lockedDev ? page.who(page.lockedDev) + "  "
                              + (typeof page.lockedDev.dir_rssi === "number" ? page.lockedDev.dir_rssi : page.lockedDev.rssi) + " dBm"
                              : ""
                        color: "white"; style: Text.Outline; styleColor: "black"
                        font.family: Theme.font; font.pixelSize: 18; font.bold: true
                    }
                }
                ListView {
                    id: deviceList
                    visible: !page.showIgnored
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 3
                    model: page.shown
                    // The list refreshes every second, which resets the view to the top: remember
                    // where the user scrolled to and put it back after each refresh.
                    property real userY: 0
                    onContentYChanged: if (dragging || flicking || moving) userY = contentY
                    onModelChanged: {
                        const y = userY
                        Qt.callLater(() => { deviceList.contentY = Math.max(0, Math.min(y, deviceList.contentHeight - deviceList.height)) })
                    }
                    delegate: Rectangle {
                        required property var modelData
                        width: ListView.view.width
                        height: 34
                        radius: 4
                        color: page.picked === modelData.kind + "/" + modelData.mac ? Theme.buttonTop : Theme.panel
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 6; anchors.rightMargin: 6
                            spacing: 6
                            Rectangle { width: 8; height: 8; radius: 4
                                        color: page.watched(modelData) ? "#ff4d4d" : modelData.category === "car" ? "#c08cff" : modelData.kind === "ble" ? "#4fb3ff" : "#4cd964" }
                            Text { Layout.fillWidth: true; elide: Text.ElideRight
                                   text: page.who(modelData) + (modelData.name ? " · " + modelData.name : "")
                                   color: page.watched(modelData) ? "#ff8080" : modelData.category === "car" ? "#d8b8ff" : Theme.text
                                   font.family: Theme.font; font.pixelSize: 13; font.bold: modelData.category === "watch" }
                            Text { text: modelData.rssi + (modelData.trend > 1 ? " ▲" : modelData.trend < -1 ? " ▼" : "")
                                   color: Theme.textDim; font.family: Theme.font; font.pixelSize: 12 }
                        }
                        MouseArea { anchors.fill: parent
                                    onClicked: page.picked = page.picked === modelData.kind + "/" + modelData.mac
                                               ? "" : modelData.kind + "/" + modelData.mac }
                    }
                }
            }
        }
    }
}
