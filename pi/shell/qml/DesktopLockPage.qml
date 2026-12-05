// The desktop's passcode (plan §3): 4 to 8 digits. The first time, it's set here (entered twice);
// after that it unlocks the desktop. Also opened from Settings to change it (mode "change").
// glue checks the code, keeps only a hash, and locks the keypad after repeated wrong tries.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: page
    color: Theme.background
    property string mode: glue.page === "desktop-lock" ? "open" : "change"
    readonly property var d: glue.desktop || ({})
    readonly property bool setting: mode === "open" && !d.passcode_set
    // steps: "enter" (unlock / current code), "new", "confirm"
    property string step: setting ? "new" : "enter"
    property string entry: ""
    property string current: ""
    property string first: ""
    property string message: ""
    signal done()                       // change mode: back to Settings

    Component.onCompleted: glue.desktopAction("status")
    onSettingChanged: { step = setting ? "new" : "enter"; entry = ""; first = "" }

    readonly property string title: step === "new" ? (setting ? "Set a desktop passcode" : "New passcode")
                                   : step === "confirm" ? "Enter it again"
                                   : mode === "change" ? "Current passcode" : "Desktop passcode"

    Connections {
        target: glue
        function onDesktopChanged() {
            const r = glue.desktop
            if (r.error) { page.message = r.error; page.reset() }
            else if (r.ok && page.mode === "change") { page.message = "Passcode changed"; page.done() }
        }
    }

    function reset() { entry = ""; first = ""; current = ""; step = setting ? "new" : "enter" }

    function submit() {
        if (entry.length < 4) { message = "4 to 8 digits"; return }
        message = ""
        if (step === "enter") {
            if (mode === "open") glue.desktopAction("unlock", entry)
            else { current = entry; step = "new" }
            entry = ""
        } else if (step === "new") {
            first = entry; entry = ""; step = "confirm"
        } else {
            if (entry !== first) { message = "They don't match; try again"; first = ""; entry = ""; step = "new"; return }
            if (mode === "open") glue.desktopAction("set", entry)
            else glue.desktopAction("change", current, entry)
            entry = ""
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.margin
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            FordButton { text: "Back"; implicitWidth: 100; implicitHeight: 40
                         onClicked: page.mode === "open" ? glue.button("leave-desktop-lock") : page.done() }
            Text {
                Layout.fillWidth: true
                text: page.title
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            Item { implicitWidth: 100 }
        }

        Text {                                           // the dots
            Layout.alignment: Qt.AlignHCenter
            text: page.entry.length ? "●".repeat(page.entry.length) : " "
            color: Theme.text; font.pixelSize: 30; font.letterSpacing: 6
        }
        Text {
            Layout.alignment: Qt.AlignHCenter
            text: d.locked_for > 0 && page.mode === "open" ? "Too many tries: wait and try again"
                  : page.message || (page.setting ? "4 to 8 digits. You'll need it every time." : " ")
            color: page.message || d.locked_for > 0 ? "#ffb020" : Theme.textDim
            font.family: Theme.font; font.pixelSize: 14
        }

        GridLayout {                                     // the keypad
            Layout.alignment: Qt.AlignHCenter
            Layout.fillHeight: true
            columns: 3
            rowSpacing: 6; columnSpacing: 6
            Repeater {
                model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "OK"]
                FordButton {
                    required property string modelData
                    text: modelData
                    implicitWidth: 110
                    Layout.fillHeight: true
                    Layout.minimumHeight: 44
                    onClicked: {
                        if (modelData === "⌫") page.entry = page.entry.slice(0, -1)
                        else if (modelData === "OK") page.submit()
                        else if (page.entry.length < 8) page.entry += modelData
                    }
                }
            }
        }
    }
}
