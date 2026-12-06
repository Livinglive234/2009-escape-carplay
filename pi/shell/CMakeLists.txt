cmake_minimum_required(VERSION 3.21)
project(shell VERSION 0.1 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 6.4 REQUIRED COMPONENTS Quick Network Multimedia Quick3D)
qt_standard_project_setup(REQUIRES 6.4)

qt_add_executable(shell
    src/main.cpp
    src/glueclient.cpp src/glueclient.h
    src/musicplayer.cpp src/musicplayer.h
    src/carparts.cpp src/carparts.h
)

set_source_files_properties(qml/Theme.qml PROPERTIES QT_QML_SINGLETON_TYPE TRUE)

# Serve the QML from the module root (qrc:/Shell/X.qml, next to its qmldir) rather than
# qrc:/Shell/qml/, so the implicit same-directory import sees Theme as the singleton.
file(GLOB SHELL_QML RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} qml/*.qml)
foreach(f IN LISTS SHELL_QML)
    get_filename_component(name ${f} NAME)
    set_source_files_properties(${f} PROPERTIES QT_RESOURCE_ALIAS ${name})
endforeach()

# Shaders for CustomMaterials, served next to the QML that uses them (qrc:/Shell/beam.frag)
set_source_files_properties(qml/beam.vert PROPERTIES QT_RESOURCE_ALIAS beam.vert)
set_source_files_properties(qml/beam.frag PROPERTIES QT_RESOURCE_ALIAS beam.frag)
set_source_files_properties(qml/road.vert PROPERTIES QT_RESOURCE_ALIAS road.vert)
set_source_files_properties(qml/road.frag PROPERTIES QT_RESOURCE_ALIAS road.frag)
set_source_files_properties(qml/DtcNames.js PROPERTIES QT_RESOURCE_ALIAS DtcNames.js)
set_source_files_properties(qml/radar-chime.wav PROPERTIES QT_RESOURCE_ALIAS radar-chime.wav)
set_source_files_properties(qml/hunt-beep.wav PROPERTIES QT_RESOURCE_ALIAS hunt-beep.wav)

qt_add_qml_module(shell
    URI Shell
    VERSION 1.0
    QML_FILES
        qml/Main.qml
        qml/Theme.qml
        qml/FordButton.qml
        qml/SystemLogo.qml
        qml/VolumePopup.qml
        qml/LevelSlider.qml
        qml/GaugesPage.qml
        qml/Dial.qml
        qml/CarPage.qml
        qml/CarModel.qml
        qml/DoorWarningPage.qml
        qml/HomePage.qml
        qml/PhonesPage.qml
        qml/PairingPage.qml
        qml/MusicPage.qml
        qml/SettingsPage.qml
        qml/CarPlayPage.qml
        qml/FactoryView.qml
        qml/DevBar.qml
        qml/MediaIcon.qml
        qml/ReversePage.qml
        qml/PerformancePage.qml
        qml/CodesPage.qml
        qml/WifiPage.qml
        qml/HvBatteryPage.qml
        qml/ParkOverlay.qml
        qml/RadarPage.qml
        qml/RadarAlert.qml
        qml/DesktopLockPage.qml
        qml/DesktopPage.qml
        qml/DtcNames.js
    RESOURCES
        qml/beam.vert
        qml/beam.frag
        qml/road.vert
        qml/road.frag
        qml/radar-chime.wav
        qml/hunt-beep.wav
)

# macOS filesystems ignore case: the binary "shell" would collide with the QML module's "Shell"
# folder in the build tree, so put the binary in bin/ there.
if(APPLE)
    set_target_properties(shell PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
endif()

target_link_libraries(shell PRIVATE Qt6::Quick Qt6::Network Qt6::Multimedia Qt6::Quick3D)
install(TARGETS shell RUNTIME DESTINATION bin)
