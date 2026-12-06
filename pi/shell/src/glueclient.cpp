#include "glueclient.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

static constexpr int kProtocol = 1;

GlueClient::GlueClient(const QString &path, QObject *parent)
    : QObject(parent), m_path(path)
{
    m_retry.setInterval(500);
    connect(&m_retry, &QTimer::timeout, this, &GlueClient::tryConnect);

    connect(&m_socket, &QLocalSocket::connected, this, [this] {
        m_retry.stop();
        send({{"t", "hello"}, {"v", kProtocol}});
        if (m_wantReady)
            send({{"t", "ready"}});
        emit connectedChanged();
    });
    connect(&m_socket, &QLocalSocket::disconnected, this, [this] {
        m_buffer.clear();
        emit connectedChanged();
        m_retry.start();
    });
    connect(&m_socket, &QLocalSocket::errorOccurred, this, [this] {
        if (!m_retry.isActive())
            m_retry.start();
    });
    connect(&m_socket, &QLocalSocket::readyRead, this, [this] {
        m_buffer += m_socket.readAll();
        int nl;
        while ((nl = m_buffer.indexOf('\n')) >= 0) {
            const QByteArray line = m_buffer.left(nl).trimmed();
            m_buffer.remove(0, nl + 1);
            if (!line.isEmpty())
                onLine(line);
        }
    });

    tryConnect();
}

void GlueClient::tryConnect()
{
    if (m_socket.state() == QLocalSocket::UnconnectedState)
        m_socket.connectToServer(m_path);
}

void GlueClient::send(const QJsonObject &obj)
{
    if (!connected())
        return;
    m_socket.write(QJsonDocument(obj).toJson(QJsonDocument::Compact) + '\n');
}

void GlueClient::onLine(const QByteArray &line)
{
    const QJsonObject msg = QJsonDocument::fromJson(line).object();
    const QString t = msg.value("t").toString();

    if (t == "hello") {
        if (msg.value("v").toInt() != kProtocol)
            qWarning("glue speaks protocol %d, shell %d", msg.value("v").toInt(), kProtocol);
    } else if (t == "page") {
        const QString page = msg.value("name").toString();
        if (page != m_page) {
            m_page = page;
            emit pageChanged();
        }
    } else if (t == "overlay") {
        const bool on = msg.value("on").toBool();
        if (on != m_overlay) {
            m_overlay = on;
            emit overlayChanged();
        }
    } else if (t == "settings") {
        m_settings = msg.value("values").toObject().toVariantMap();
        m_navAvailable = msg.value("nav_available").toBool();
        m_version = msg.value("version").toString();
        emit settingsChanged();
    } else if (t == "car") {
        m_car = msg.toVariantMap();
        emit carChanged();
    } else if (t == "wifi") {
        m_wifi = msg.toVariantMap();
        emit wifiChanged();
    } else if (t == "radar") {
        m_radar = msg.toVariantMap();
        emit radarChanged();
    } else if (t == "radar-alert") {
        emit radarAlert(msg.toVariantMap());
    } else if (t == "park-cal") {
        m_parkCal = msg.value("values").toObject().toVariantMap();
        emit parkCalChanged();
    } else if (t == "hv") {
        m_hv = msg.toVariantMap();
        if (msg.contains("history"))
            m_hvHistory = msg.value("history").toArray().toVariantList();
        emit hvChanged();
    } else if (t == "desktop") {
        m_desktop = msg.toVariantMap();
        emit desktopChanged();
    } else if (t == "volume") {
        emit volume(msg.toVariantMap());
    } else if (t == "dtc-result") {
        emit dtcResult(msg.toVariantMap());
    } else if (t == "music-key") {
        emit musicKey(msg.value("key").toString());
    } else if (t == "music-pause") {
        emit musicPause();
    } else if (t == "phones") {
        m_phones = msg.value("phones").toArray().toVariantList();
        m_connecting = msg.value("connecting").toString();
        const QString kind = msg.value("kind").toString();
        m_kind = kind;
        m_projection = kind == "android-auto" ? QStringLiteral("Android Auto")
                     : kind == "carplay"      ? QStringLiteral("Apple CarPlay") : QString();
        m_connectedPhone = msg.value("connected").toString();
        m_dongle = msg.value("dongle").toBool();
        emit phonesChanged();
    }
}

void GlueClient::ready()
{
    m_wantReady = true;   // resent on every reconnect
    if (!m_readySent && connected()) {
        m_readySent = true;
        send({{"t", "ready"}});
    }
}

void GlueClient::button(const QString &name) { send({{"t", "button"}, {"name", name}}); }

void GlueClient::phone(const QString &action, const QString &address)
{
    QJsonObject msg{{"t", "phone"}, {"action", action}};
    if (!address.isEmpty())
        msg.insert("address", address);
    send(msg);
}

void GlueClient::setAutoconnect(const QString &address, bool on)
{
    send({{"t", "phone"}, {"action", "autoconnect"}, {"address", address}, {"on", on}});
}

void GlueClient::movePhone(const QString &address, int to)
{
    send({{"t", "phone"}, {"action", "move"}, {"address", address}, {"to", to}});
}

void GlueClient::music(const QString &title, const QString &artist, const QString &album,
                       qint64 durationMs, qint64 positionMs, bool playing)
{
    send({{"t", "music"}, {"title", title}, {"artist", artist}, {"album", album},
          {"duration_ms", durationMs}, {"position_ms", positionMs}, {"playing", playing}});
}

void GlueClient::setVolume(int level)
{
    send({{"t", "volume-set"}, {"main", level}});
}

void GlueClient::setRelativeVolume(const QString &which, double value)
{
    send({{"t", "volume-set"}, {which, value}});
}

void GlueClient::setSetting(const QString &name, bool value)
{
    send({{"t", "setting"}, {"name", name}, {"value", value}});
}

void GlueClient::dtc(const QString &action, const QString &code)
{
    send({{"t", "dtc"}, {"action", action}, {"code", code}});
}

void GlueClient::wifiAction(const QString &action, const QString &uuid)
{
    send({{"t", "wifi"}, {"action", action}, {"uuid", uuid}});
}

void GlueClient::desktopAction(const QString &action, const QString &code, const QString &newCode)
{
    send({{"t", "desktop"}, {"action", action}, {"code", code}, {"new", newCode}});
}

void GlueClient::setParkCal(const QVariantMap &values)
{
    send({{"t", "park-cal"}, {"values", QJsonObject::fromVariantMap(values)}});
}

void GlueClient::radarWatch(bool on) { send({{"t", "radar"}, {"action", "watch"}, {"on", on}}); }

void GlueClient::radarAction(const QString &action, const QString &kind, const QString &mac)
{
    send({{"t", "radar"}, {"action", action}, {"kind", kind}, {"mac", mac}});
}

void GlueClient::hvWatch(bool on) { send({{"t", "hv"}, {"action", "watch"}, {"on", on}}); }

void GlueClient::syncScreen(bool on) { send({{"t", "sync-screen"}, {"on", on}}); }
void GlueClient::syncButtonTap() { send({{"t", "sync-button"}}); }
void GlueClient::fordBootDone() { send({{"t", "ford-boot-done"}}); }
