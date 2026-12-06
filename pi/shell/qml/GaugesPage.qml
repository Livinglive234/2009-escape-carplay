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
            FordButton { text: "Battery"; implicitWidth: 100; implicitHeight: 40
                         onClicked: glue.button("hv-battery") }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 4
            rowSpacing: 0
            columnSpacing: 4
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Speed"; unit: "mph"; to: 120
                   value: glue.car.speed_mph !== undefined && glue.car.speed_mph !== null
                          ? glue.car.speed_mph : v("speed_mph") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "RPM"; to: 6000; value: v("rpm"); warnAbove: 5000 }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Hybrid battery"; unit: "%"; value: v("hybrid_soc_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Coolant"; unit: "°F"; from: 100; to: 250; value: v("coolant_f")
                   warnAbove: 221 }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Load"; unit: "%"; value: v("load_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Battery"; unit: "V"; from: 10; to: 16; decimals: 1; value: v("volts") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Fuel"; unit: "%"; value: v("fuel_pct") }
            Dial { Layout.fillWidth: true; Layout.fillHeight: true
                   label: "Intake"; unit: "°F"; from: 0; to: 180; value: v("intake_f") }
        }
    }
}
