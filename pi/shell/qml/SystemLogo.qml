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
    property int attempt: 0                     // 0: svg, 1: png, 2: no file

    visible: kind !== ""
    spacing: 4
    onKindChanged: attempt = 0

    Image {
        id: img
        anchors.horizontalCenter: parent.horizontalCenter
        height: status === Image.Ready ? root.logoHeight : 0
        fillMode: Image.PreserveAspectFit
        sourceSize.height: root.logoHeight * 2
        visible: status === Image.Ready
        source: root.kind === "" || root.attempt >= 2 ? ""
              : "file:" + logoDir + "/" + root.base + (root.attempt === 0 ? ".svg" : ".png")
        onStatusChanged: if (status === Image.Error) root.attempt++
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
