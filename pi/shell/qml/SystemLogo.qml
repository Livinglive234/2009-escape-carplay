// The Apple CarPlay or Android Auto logo with its name underneath. The logo comes from files
// the owner puts on the Pi (not in the repo: both are trademarks): <logoDir>/carplay.svg, then
// .png (android-auto.* likewise). With no file, only the name shows.
import QtQuick

Column {
    id: root
    property string kind: ""                    // carplay | android-auto
    property int logoHeight: 40
    // Name under a logo is small; with no logo file the name stands alone at full size.
    property int labelSize: img.visible ? Math.max(12, Math.min(Theme.fontSize, logoHeight * 0.35))
                                        : Theme.fontSize
    property color textColor: Theme.text
    property bool showLabel: true               // false: logo only (name still shows if no file)

    readonly property string base: kind === "android-auto" ? "android-auto" : "carplay"
    readonly property string name: kind === "android-auto" ? "Android Auto" : "Apple CarPlay"
    // Files that failed to load, by URL. Keyed by URL rather than an attempt counter so a change
    // of kind can't inherit the previous kind's progress, and updated via Qt.callLater because
    // changing the source from inside its own status change is a binding loop (Qt then never
    // tries the .png).
    property var failed: ({})
    readonly property string svgUrl: "file:" + logoDir + "/" + base + ".svg"
    readonly property string pngUrl: "file:" + logoDir + "/" + base + ".png"
    readonly property string url: kind === "" ? ""
                                : !failed[svgUrl] ? svgUrl : !failed[pngUrl] ? pngUrl : ""

    visible: kind !== ""
    spacing: 4

    Image {
        id: img
        anchors.horizontalCenter: parent.horizontalCenter
        height: status === Image.Ready ? root.logoHeight : 0
        fillMode: Image.PreserveAspectFit
        sourceSize.height: root.logoHeight * 2
        visible: status === Image.Ready
        source: root.url
        onStatusChanged: if (status === Image.Error) {
            const bad = root.url
            Qt.callLater(() => { const f = Object.assign({}, root.failed); f[bad] = true
                                 root.failed = f })
        }
    }
    Text {
        visible: root.showLabel || !img.visible
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.name
        color: root.textColor
        font.family: Theme.font
        font.pixelSize: root.labelSize
    }
}
