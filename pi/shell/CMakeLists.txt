cmake_minimum_required(VERSION 3.21)
project(shell VERSION 0.1 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 6.4 REQUIRED COMPONENTS Quick Network)
qt_standard_project_setup(REQUIRES 6.4)

qt_add_executable(shell
    src/main.cpp
    src/glueclient.cpp src/glueclient.h
)

set_source_files_properties(qml/Theme.qml PROPERTIES QT_QML_SINGLETON_TYPE TRUE)

qt_add_qml_module(shell
    URI Shell
    VERSION 1.0
    QML_FILES
        qml/Main.qml
        qml/Theme.qml
        qml/FordButton.qml
        qml/HomePage.qml
        qml/PhonesPage.qml
        qml/PairingPage.qml
        qml/MusicPage.qml
        qml/SettingsPage.qml
        qml/CarPlayPage.qml
        qml/FactoryView.qml
        qml/DevBar.qml
)

target_link_libraries(shell PRIVATE Qt6::Quick Qt6::Network)
install(TARGETS shell RUNTIME DESTINATION bin)
