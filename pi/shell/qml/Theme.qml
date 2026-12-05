// Look of every screen. Placeholder values until the factory screens are photographed
// (build-checklist step 4): fonts, colors, button shapes and the status bar get copied
// from those photos, day and night.
pragma Singleton
import QtQuick

QtObject {
    property bool night: false

    readonly property color background: night ? "#05070c" : "#0b1424"
    readonly property color panel: night ? "#0d1420" : "#16243d"
    readonly property color buttonTop: night ? "#2a3446" : "#4a5a78"
    readonly property color buttonBottom: night ? "#141a24" : "#1e2a40"
    readonly property color buttonPressed: "#6f8bb8"
    readonly property color buttonBorder: night ? "#3a4456" : "#8a9ab8"
    readonly property color text: night ? "#b8c4d8" : "#eef2f8"
    readonly property color textDim: "#8090a8"
    readonly property color accent: "#3d8bff"

    readonly property string font: "Arial"     // replace with the Ford UI font's closest match
    readonly property int fontSize: 20
    readonly property int titleSize: 24
    readonly property int radius: 6
    readonly property int statusBarHeight: 32
    readonly property int margin: 12

    // The Car page's last view of the car (CarModel), so the reverse screen picks up from it
    property real carYaw: 0
    property real carPitch: -20
    property double reverseEnded: 0        // when the reverse screen closed (ms), for the way back
    property bool carFromPerformance: false   // the Car page opens at the launch screen's last view
    property bool carFromCodes: false         // ...or at the engine bay, shutting the hood
    property real codesFromYaw: 0             // the Car page's view before the hood was tapped
    property real codesFromPitch: -20
}
