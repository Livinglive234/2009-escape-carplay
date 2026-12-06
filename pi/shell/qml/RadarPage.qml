// Wireless radar (plan §3): nearby Wi-Fi and Bluetooth devices heard by the radar node, placed by
// signal strength (stronger = nearer the middle). One antenna gives no direction, so each device
// keeps a fixed angle from its address; its dot's tail shows whether it's getting stronger
// (inward) or weaker. Watched makers (the watch list) are red and listed first; car makers'
// hotspots (purple) show only with Settings → Show car hotspots. Tap a dot or a
// row for its details. Receive only: nothing here transmits.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: page
    color: Theme.background
    readonly property var r: glue.radar || ({})
    property string filter: "all"            // all | watched | wifi | ble
    property string picked: ""               // kind/mac
    Component.onCompleted: glue.radarWatch(true)
    Component.onDestruction: glue.radarWatch(false)

    readonly property var shown: (r.devices || []).filter(d =>
        filter === "all" || (filter === "watched" && d.category === "watch")
        || (filter === "cars" && d.category === "car")
        || (filter === "wifi" && d.kind !== "ble") || (filter === "ble" && d.kind === "ble"))
    readonly property var pickedDev: shown.find(d => d.kind + "/" + d.mac === picked) || null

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
        return d.label ? d.label : d.vendor ? d.vendor : d.randomized ? "Private address" : "Unknown maker"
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
                model: r.show_cars ? [["all", "All"], ["watched", "Watch"], ["cars", "Cars"], ["wifi", "Wi-Fi"], ["ble", "BT"]]
                                   : [["all", "All"], ["watched", "Watch"], ["wifi", "Wi-Fi"], ["ble", "BT"]]
                FordButton {
                    required property var modelData
                    text: modelData[1]
                    // each as wide as its word needs, so five still fit beside the title
                    implicitWidth: ({ all: 52, watched: 78, cars: 62, wifi: 66, ble: 50 })[modelData[0]]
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
                Rectangle {                          // the car, in the middle
                    anchors.centerIn: parent
                    width: 10; height: 18; radius: 3; color: Theme.accent
                }
                Repeater {
                    model: page.shown
                    Item {
                        required property var modelData
                        readonly property real a: page.angle(modelData.mac)
                        readonly property real d: page.radius(modelData.rssi, scope.rad)
                        readonly property bool sel: page.picked === modelData.kind + "/" + modelData.mac
                        x: scope.width / 2 + Math.cos(a) * d - 8
                        y: scope.height / 2 + Math.sin(a) * d - 8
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
                            rotation: (parent.a * 180 / Math.PI) + (modelData.trend > 0 ? 0 : 180)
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
                    text: (r.count || 0) + " nearby · " + (r.watched || 0) + " watched"
                          + (r.show_cars ? " · " + (r.cars || 0) + " cars" : "") + (r.alerts === false ? " · alerts off" : "")
                    color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13
                }
                Rectangle {                           // details of the picked one
                    visible: page.pickedDev !== null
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
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 3
                    model: page.shown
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
