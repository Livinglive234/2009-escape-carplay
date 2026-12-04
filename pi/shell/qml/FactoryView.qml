// The captured factory picture, with our button on SYNC screens. The capture (TC358743, V4L2)
// and the per-frame SYNC detector come later; until then this is a stand-in. The button's
// label is the software's name, drawn like any other SYNC button.
import QtQuick

Rectangle {
    color: "#101820"

    Text {
        anchors.centerIn: parent
        text: "Factory picture (capture)"
        color: "#556"
        font.pixelSize: 18
    }

    FordButton {
        visible: glue.overlay
        text: "Escape Pi"          // placeholder until the software is named
        implicitWidth: 150
        implicitHeight: 48
        // Over a spot that's dead on every SYNC screen; position from the screen photos.
        anchors { right: parent.right; top: parent.top; margins: 10 }
        onClicked: glue.syncButtonTap()  // on the car the tap comes from the I/O node instead
    }
}
