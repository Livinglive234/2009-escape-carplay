// Music from the USB stick: the list on the left, now playing and the controls on the right.
// "Send to SYNC" hands the console port to SYNC; "Back to Pi" returns it (the Pi can't see the
// stick while SYNC has it).
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background

    function mmss(ms) {
        const s = Math.max(0, Math.floor(ms / 1000))
        return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0")
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: Theme.margin

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("home") }
            Text {
                Layout.fillWidth: true
                text: "Music"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            FordButton { text: "Send to SYNC"; implicitWidth: 150; implicitHeight: 40
                         onClicked: glue.button("send-to-sync") }
            FordButton { text: "Back to Pi"; implicitWidth: 130; implicitHeight: 40
                         onClicked: glue.button("back-to-pi") }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.margin

            // Track list
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 3
                radius: Theme.radius
                color: Theme.panel
                border.color: Theme.buttonBorder

                Text {
                    anchors.centerIn: parent
                    visible: !music.available
                    text: "No USB stick"
                    color: Theme.textDim; font.family: Theme.font; font.pixelSize: Theme.fontSize
                }
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 4
                    clip: true
                    visible: music.available
                    model: music.tracks
                    currentIndex: music.current
                    highlightMoveDuration: 0
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 48
                        radius: 4
                        color: index === music.current ? Theme.buttonPressed : "transparent"
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: parent.left; anchors.right: parent.right
                            anchors.leftMargin: 10; anchors.rightMargin: 10
                            Text { width: parent.width; elide: Text.ElideRight
                                   text: modelData.title; color: Theme.text
                                   font.family: Theme.font; font.pixelSize: 17 }
                            Text { width: parent.width; elide: Text.ElideRight
                                   visible: modelData.folder !== "" && modelData.folder !== "."
                                   text: modelData.folder
                                   color: index === music.current ? Theme.text : Theme.textDim
                                   font.family: Theme.font; font.pixelSize: 13 }
                        }
                        MouseArea { anchors.fill: parent; onClicked: music.play(index) }
                    }
                }
            }

            // Now playing
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 2
                spacing: 6

                Text { Layout.fillWidth: true; elide: Text.ElideRight
                       text: music.current >= 0 ? music.title : "Nothing playing"
                       color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.fontSize + 2 }
                Text { Layout.fillWidth: true; elide: Text.ElideRight
                       text: music.artist; visible: text !== ""
                       color: Theme.textDim; font.family: Theme.font; font.pixelSize: 16 }
                Text { Layout.fillWidth: true; elide: Text.ElideRight
                       text: music.album; visible: text !== ""
                       color: Theme.textDim; font.family: Theme.font; font.pixelSize: 16 }

                Item { Layout.fillHeight: true }

                // Progress
                Rectangle {
                    Layout.fillWidth: true
                    height: 6; radius: 3
                    color: Theme.panel
                    border.color: Theme.buttonBorder
                    Rectangle {
                        height: parent.height; radius: 3
                        color: Theme.accent
                        width: music.duration > 0
                               ? parent.width * Math.min(1, music.position / music.duration) : 0
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: mmss(music.position); color: Theme.textDim
                           font.family: Theme.font; font.pixelSize: 13 }
                    Item { Layout.fillWidth: true }
                    Text { text: music.duration > 0 ? mmss(music.duration) : ""
                           color: Theme.textDim; font.family: Theme.font; font.pixelSize: 13 }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    FordButton { Layout.fillWidth: true; implicitHeight: 56
                                 enabled: music.available; onClicked: music.prev()
                                 MediaIcon { anchors.centerIn: parent; kind: "prev" } }
                    FordButton { Layout.fillWidth: true; implicitHeight: 56
                                 enabled: music.available; onClicked: music.toggle()
                                 MediaIcon { anchors.centerIn: parent
                                             kind: music.playing ? "pause" : "play" } }
                    FordButton { Layout.fillWidth: true; implicitHeight: 56
                                 enabled: music.available; onClicked: music.next()
                                 MediaIcon { anchors.centerIn: parent; kind: "next" } }
                }
            }
        }
    }
}
