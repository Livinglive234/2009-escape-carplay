// Gauges (plan §14): from OBD and MS-CAN. Each dial shows "–" until its value arrives; values
// the car doesn't report stay blank.
import QtQuick
import QtQuick.Layouts

Rectangle {
    color: Theme.background
    readonly property var g: glue.car.gauges || ({})
    function v(name) { return g[name] !== undefined ? g[name] : NaN }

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
                text: "Gauges"
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text; font.family: Theme.font; font.pixelSize: Theme.titleSize
            }
            Item { implicitWidth: 100 }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 4
            rowSpacing: 0
            columnSpacing: 4
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Speed"; unit: "km/h"; to: 200
                   value: glue.car.speed_kph !== undefined && glue.car.speed_kph !== null
                          ? glue.car.speed_kph : v("speed_kph") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "RPM"; to: 6000; value: v("rpm"); warnAbove: 5000 }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Hybrid battery"; unit: "%"; value: v("hybrid_soc_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Coolant"; unit: "°C"; from: 40; to: 120; value: v("coolant_c")
                   warnAbove: 105 }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Load"; unit: "%"; value: v("load_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Battery"; unit: "V"; from: 10; to: 16; decimals: 1; value: v("volts") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Fuel"; unit: "%"; value: v("fuel_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Intake"; unit: "°C"; from: -20; to: 80; value: v("intake_c") }
        }
    }
}
