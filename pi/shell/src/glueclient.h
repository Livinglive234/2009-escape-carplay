// Link to the glue service: JSON lines over a Unix socket (see docs/pi-software.md §3).
#pragma once

#include <QLocalSocket>
#include <QObject>
#include <QTimer>
#include <QVariantList>
#include <QVariantMap>

class GlueClient : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)
    Q_PROPERTY(QString page READ page NOTIFY pageChanged)
    Q_PROPERTY(bool overlay READ overlay NOTIFY overlayChanged)
    // Each phone: {address, name, autoconnect, inrange, connected}, highest priority first
    Q_PROPERTY(QVariantList phones READ phones NOTIFY phonesChanged)
    Q_PROPERTY(QString connecting READ connecting NOTIFY phonesChanged)
    // "Apple CarPlay" or "Android Auto" for the connected phone, else empty
    Q_PROPERTY(QString projection READ projection NOTIFY phonesChanged)
    Q_PROPERTY(QString kind READ kind NOTIFY phonesChanged)   // carplay | android-auto | ""
    Q_PROPERTY(QString connectedPhone READ connectedPhone NOTIFY phonesChanged)
    Q_PROPERTY(bool dongle READ dongle NOTIFY phonesChanged)
    Q_PROPERTY(QVariantMap settings READ settings NOTIFY settingsChanged)      // name -> bool
    Q_PROPERTY(bool navAvailable READ navAvailable NOTIFY settingsChanged)
    Q_PROPERTY(QString version READ version NOTIFY settingsChanged)
    // The car: {doors: [...], speed_mph, tpms: {fl: {psi, temp_f}}, locked, gauges: {...}}
    Q_PROPERTY(QVariantMap car READ car NOTIFY carChanged)
    // Wi-Fi page: {networks: [{name, uuid, ssid, signal, secure, active}] or null while scanning,
    // scanning, busy (uuid), error, ip}
    Q_PROPERTY(QVariantMap wifi READ wifi NOTIFY wifiChanged)
    // Desktop passcode: {passcode_set, locked_for, error, ok}
    Q_PROPERTY(QVariantMap desktop READ desktop NOTIFY desktopChanged)
    // Hybrid battery: {configured, source, missing, values: {soc_pct, pack_v, current_a, block_v,
    // delta_mv, ...}, car_on, history (on first send / watch)}
    Q_PROPERTY(QVariantMap hv READ hv NOTIFY hvChanged)
    // The parking boxes' calibration on the camera picture (ParkOverlay.qml's fields)
    Q_PROPERTY(QVariantMap parkCal READ parkCal NOTIFY parkCalChanged)
    // Wireless radar, while its page is open: {node, alerts, min_rssi, watched, count, devices}
    Q_PROPERTY(QVariantMap radar READ radar NOTIFY radarChanged)
    Q_PROPERTY(QVariantList hvHistory READ hvHistory NOTIFY hvChanged)

public:
    explicit GlueClient(const QString &path, QObject *parent = nullptr);

    bool connected() const { return m_socket.state() == QLocalSocket::ConnectedState; }
    QString page() const { return m_page; }
    bool overlay() const { return m_overlay; }
    QVariantList phones() const { return m_phones; }
    QString connecting() const { return m_connecting; }
    QString projection() const { return m_projection; }
    QString kind() const { return m_kind; }
    QString connectedPhone() const { return m_connectedPhone; }
    bool dongle() const { return m_dongle; }
    QVariantMap settings() const { return m_settings; }
    bool navAvailable() const { return m_navAvailable; }
    QString version() const { return m_version; }
    QVariantMap car() const { return m_car; }
    QVariantMap wifi() const { return m_wifi; }
    QVariantMap desktop() const { return m_desktop; }
    QVariantMap hv() const { return m_hv; }
    QVariantMap parkCal() const { return m_parkCal; }
    QVariantMap radar() const { return m_radar; }
    QVariantList hvHistory() const { return m_hvHistory; }

    // Shell -> glue
    Q_INVOKABLE void ready();                       // first full frame rendered
    Q_INVOKABLE void button(const QString &name);   // factory, a page name, send-to-sync...
    Q_INVOKABLE void phone(const QString &action, const QString &address = QString());
    Q_INVOKABLE void setAutoconnect(const QString &address, bool on);
    Q_INVOKABLE void movePhone(const QString &address, int to);   // new priority index
    Q_INVOKABLE void syncScreen(bool on);           // until the C++ detector exists
    Q_INVOKABLE void syncButtonTap();
    Q_INVOKABLE void fordBootDone();
    Q_INVOKABLE void setSetting(const QString &name, bool value);
    // Trouble codes: action read | clear | ignore | unignore; code like "P0420", or "" for all
    Q_INVOKABLE void dtc(const QString &action, const QString &code = QString());
    // Wi-Fi: scan | connect | disconnect | forget (a saved connection's uuid)
    Q_INVOKABLE void wifiAction(const QString &action, const QString &uuid = QString());
    // Desktop passcode: status | set | unlock | change (code = current, newCode for change)
    Q_INVOKABLE void desktopAction(const QString &action, const QString &code = QString(),
                                   const QString &newCode = QString());
    Q_INVOKABLE void hvWatch(bool on);
    Q_INVOKABLE void setParkCal(const QVariantMap &values);
    Q_INVOKABLE void radarWatch(bool on);         // the radar page is open: send the list
    // hunting: lock onto a device (kind, mac), or "unlock"
    Q_INVOKABLE void radarAction(const QString &action, const QString &kind, const QString &mac);            // the battery page is open: poll fast
    Q_INVOKABLE void setVolume(int level);                          // radio level, by Vol presses
    Q_INVOKABLE void setRelativeVolume(const QString &which, double value);   // nav | siri, 0..1
    // The Pi's music player, for glue (SYNC's display and the iPod track)
    void music(const QString &title, const QString &artist, const QString &album,
               qint64 durationMs, qint64 positionMs, bool playing);

signals:
    void dtcResult(const QVariantMap &result);      // {action, code, ok, refused}
    void connectedChanged();
    void pageChanged();
    void overlayChanged();
    void phonesChanged();
    void settingsChanged();
    void carChanged();
    void wifiChanged();
    void desktopChanged();
    void hvChanged();
    void parkCalChanged();
    void radarChanged();
    void radarAlert(const QVariantMap &alert);    // a watched device: {label, kind, vendor, name, rssi}
    void musicKey(const QString &key);     // SYNC's play controls, when the Pi's player is active
    void musicPause();                     // the phone started playing media
    // The radio's volume changed on our screens: {level, max, call, nav, siri}
    void volume(const QVariantMap &info);

private:
    void send(const QJsonObject &obj);
    void onLine(const QByteArray &line);
    void tryConnect();

    QString m_path;
    QLocalSocket m_socket;
    QTimer m_retry;
    QByteArray m_buffer;
    bool m_readySent = false;
    bool m_wantReady = false;

    QString m_page = QStringLiteral("home");
    bool m_overlay = false;
    QVariantList m_phones;
    QString m_connecting;
    QString m_projection;
    QString m_kind;
    QString m_connectedPhone;
    bool m_dongle = false;
    QVariantMap m_settings;
    bool m_navAvailable = false;
    QString m_version;
    QVariantMap m_car;
    QVariantMap m_wifi;
    QVariantMap m_desktop;
    QVariantMap m_hv;
    QVariantMap m_parkCal;
    QVariantMap m_radar;
    QVariantList m_hvHistory;
};
