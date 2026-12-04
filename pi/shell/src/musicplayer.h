// Plays music from the USB stick (Pi mode of the console port). Plays through PipeWire's default
// sink, which is the emulated iPod, so it comes out of SYNC/USB like CarPlay audio.
// Tells glue what's playing; glue sends it SYNC's play controls and pauses it when the phone
// starts playing media (see docs/pi-software.md §3, shell link).
#pragma once

#include <QAudioOutput>
#include <QMediaPlayer>
#include <QObject>
#include <QTimer>
#include <QVariantList>

class MusicPlayer : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool available READ available NOTIFY libraryChanged)       // a stick with music
    Q_PROPERTY(QVariantList tracks READ tracks NOTIFY libraryChanged)      // {title, folder, path}
    Q_PROPERTY(int current READ current NOTIFY trackChanged)
    Q_PROPERTY(QString title READ title NOTIFY trackChanged)
    Q_PROPERTY(QString artist READ artist NOTIFY trackChanged)
    Q_PROPERTY(QString album READ album NOTIFY trackChanged)
    Q_PROPERTY(bool playing READ playing NOTIFY playingChanged)
    Q_PROPERTY(qint64 position READ position NOTIFY positionChanged)      // ms
    Q_PROPERTY(qint64 duration READ duration NOTIFY trackChanged)         // ms

public:
    explicit MusicPlayer(const QString &root, QObject *parent = nullptr);

    bool available() const { return !m_tracks.isEmpty(); }
    QVariantList tracks() const;
    int current() const { return m_current; }
    QString title() const;
    QString artist() const;
    QString album() const;
    bool playing() const;
    qint64 position() const { return m_player.position(); }
    qint64 duration() const { return m_player.duration(); }

    Q_INVOKABLE void play(int index);
    Q_INVOKABLE void toggle();
    Q_INVOKABLE void next();
    Q_INVOKABLE void prev();
    Q_INVOKABLE void pause();
    Q_INVOKABLE void rescan();

    // From glue: SYNC's buttons (play, pause, toggle, next, prev)
    void key(const QString &key);

signals:
    void libraryChanged();
    void trackChanged();
    void playingChanged();
    void positionChanged();
    // For glue: now playing, sent on any change except position alone
    void nowPlaying(const QString &title, const QString &artist, const QString &album,
                    qint64 durationMs, qint64 positionMs, bool playing);

private:
    struct Track { QString path, title, folder; };
    void report();

    QString m_root;
    QList<Track> m_tracks;
    int m_current = -1;
    bool m_switching = false;   // between tracks while playing: still counts as playing
    QMediaPlayer m_player;
    QAudioOutput m_output;
    QTimer m_scan;
};
