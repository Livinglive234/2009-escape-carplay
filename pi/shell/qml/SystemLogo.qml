// The Apple CarPlay or Android Auto logo, from files the owner puts on the Pi (not in the repo:
// both are trademarks). Looks for <logoDir>/carplay.svg, then .png (android-auto.* likewise);
// with no file it shows the name as text instead.
import QtQuick

Item {
    id: root
    property string kind: ""                    // carplay | android-auto
    property int logoHeight: 40
    property color textColor: Theme.text

    readonly property string base: kind === "android-auto" ? "android-auto" : "carplay"
    readonly property string name: kind === "android-auto" ? "Android Auto" : "Apple CarPlay"
    property int attempt: 0                     // 0: svg, 1: png, 2: give up, show text

    visible: kind !== ""
    implicitHeight: logoHeight
    implicitWidth: attempt < 2 && img.status === Image.Ready ? img.width : fallback.implicitWidth
    onKindChanged: attempt = 0

    Image {
        id: img
        anchors.centerIn: parent
        height: root.logoHeight
        fillMode: Image.PreserveAspectFit
        sourceSize.height: root.logoHeight * 2
        visible: status === Image.Ready
        source: root.kind === "" || root.attempt >= 2 ? ""
              : "file:" + logoDir + "/" + root.base + (root.attempt === 0 ? ".svg" : ".png")
        onStatusChanged: if (status === Image.Error) root.attempt++
    }
    Text {
        id: fallback
        anchors.centerIn: parent
        visible: !img.visible
        text: root.name
        color: root.textColor
        font.family: Theme.font
        font.pixelSize: Math.min(Theme.fontSize, root.logoHeight * 0.6)
    }
}
