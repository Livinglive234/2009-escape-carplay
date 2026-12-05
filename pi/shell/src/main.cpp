// The shell: every screen of our own (docs/pi-software.md §4).
//
//   shell [--socket PATH] [--dev] [--size WxH]
//
// --dev shows a bar of buttons standing in for things the car will report (Ford boot done,
// SYNC screen on/off, a tap on the SYNC-screen button), for running on a laptop.

#include <QCommandLineParser>
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickWindow>
#include <QtQml/qqml.h>

#include "glueclient.h"
#include "musicplayer.h"
#include "carparts.h"

int main(int argc, char *argv[])
{
    QGuiApplication app(argc, argv);
    app.setApplicationName("shell");
    app.setDesktopFileName("escapi-shell");     // Wayland app_id: glue focuses windows by it

    QCommandLineParser parser;
    parser.addHelpOption();
    QCommandLineOption socketOpt("socket", "glue's shell socket", "path", "/run/glue/shell.sock");
    QCommandLineOption devOpt("dev", "show the developer bar");
    QCommandLineOption logoOpt("logos", "folder with carplay.svg/png and android-auto.svg/png",
                               "dir", "/data/escapi/logos");
    QCommandLineOption musicOpt("music", "where the USB stick is mounted", "dir",
                                "/media/escapi-usb");
    QCommandLineOption carOpt("car", "the Car page's model (made by pi/tools/car-model)", "file",
                              "/data/escapi/car/escape.carparts");
    QCommandLineOption sizeOpt("size", "window size (panel resolution)", "WxH", "800x480");
    parser.addOptions({socketOpt, devOpt, logoOpt, musicOpt, carOpt, sizeOpt});
    parser.process(app);

    const QStringList size = parser.value(sizeOpt).split('x');
    GlueClient glue(parser.value(socketOpt));
    MusicPlayer music(parser.value(musicOpt));
    QObject::connect(&music, &MusicPlayer::nowPlaying, &glue, &GlueClient::music);
    QObject::connect(&glue, &GlueClient::musicKey, &music, &MusicPlayer::key);
    QObject::connect(&glue, &GlueClient::musicPause, &music, &MusicPlayer::pause);

    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("glue", &glue);
    engine.rootContext()->setContextProperty("music", &music);
    engine.rootContext()->setContextProperty("carModelFile", parser.value(carOpt));
    qmlRegisterType<CarParts>("Escapi", 1, 0, "CarParts");
    qmlRegisterType<CarMesh>("Escapi", 1, 0, "CarMesh");
    engine.rootContext()->setContextProperty("logoDir", parser.value(logoOpt));
    engine.rootContext()->setContextProperty("devMode", parser.isSet(devOpt));
    engine.rootContext()->setContextProperty("panelWidth", size.value(0).toInt());
    engine.rootContext()->setContextProperty("panelHeight", size.value(1).toInt());
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed, &app,
                     [] { QCoreApplication::exit(1); }, Qt::QueuedConnection);
    engine.addImportPath("qrc:/");      // the Shell module is embedded at qrc:/Shell, wherever the binary is
    engine.loadFromModule("Shell", "Main");

    // "Ready" once the first full frame is on screen.
    if (auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().value(0))) {
        QObject::connect(window, &QQuickWindow::frameSwapped, &glue, &GlueClient::ready,
                         Qt::SingleShotConnection);
    }
    return app.exec();
}
