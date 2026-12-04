// On the Pi, FastCarPlay's own window is in front while CarPlay shows (glue moves the focus).
// This page is what the shell shows underneath, and stands in for it on a laptop.
import QtQuick

Rectangle {
    color: "black"
    Text {
        anchors.centerIn: parent
        text: (glue.projection !== "" ? glue.projection : "Phone") + " (FastCarPlay window)"
        color: "#666"
        font.pixelSize: 18
    }
}
