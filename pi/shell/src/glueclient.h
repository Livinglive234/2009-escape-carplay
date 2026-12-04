// Link to the glue service: JSON lines over a Unix socket (see docs/pi-software.md §3).
#pragma once

#include <QLocalSocket>
#include <QObject>
#include <QTimer>
#include <QVariantList>

class GlueClient : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)
    Q_PROPERTY(QString page READ page NOTIFY pageChanged)
    Q_PROPERTY(bool overlay READ overlay NOTIFY overlayChanged)
    Q_PROPERTY(QVariantList paired READ paired NOTIFY phonesChanged)
    Q_PROPERTY(QStringList inRange READ inRange NOTIFY phonesChanged)
    Q_PROPERTY(QString connectedPhone READ connectedPhone NOTIFY phonesChanged)
    Q_PROPERTY(bool dongle READ dongle NOTIFY phonesChanged)

public:
    explicit GlueClient(const QString &path, QObject *parent = nullptr);

    bool connected() const { return m_socket.state() == QLocalSocket::ConnectedState; }
    QString page() const { return m_page; }
    bool overlay() const { return m_overlay; }
    QVariantList paired() const { return m_paired; }
    QStringList inRange() const { return m_inRange; }
    QString connectedPhone() const { return m_connectedPhone; }
    bool dongle() const { return m_dongle; }

    // Shell -> glue
    Q_INVOKABLE void ready();                       // first full frame rendered
    Q_INVOKABLE void button(const QString &name);   // factory, a page name, send-to-sync...
    Q_INVOKABLE void phone(const QString &action, const QString &address = QString());
    Q_INVOKABLE void syncScreen(bool on);           // until the C++ detector exists
    Q_INVOKABLE void syncButtonTap();
    Q_INVOKABLE void fordBootDone();

signals:
    void connectedChanged();
    void pageChanged();
    void overlayChanged();
    void phonesChanged();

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
    QVariantList m_paired;
    QStringList m_inRange;
    QString m_connectedPhone;
    bool m_dongle = false;
};
