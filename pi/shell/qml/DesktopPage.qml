// Behind the desktop session (plan §3): the desktop's own window has the screen; this only shows
// for a moment while it starts, or if it can't. Logging out of the desktop, or the car moving
// off, brings Home back.
import QtQuick

Rectangle {
    color: "black"
    Column {
        anchors.centerIn: parent
        spacing: 12
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Desktop"
            color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Log out of the desktop to come back. Driving off logs it out."
            color: Theme.textDim; font.family: Theme.font; font.pixelSize: 14
        }
    }
}
