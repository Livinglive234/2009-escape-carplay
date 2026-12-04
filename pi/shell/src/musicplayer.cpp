#include "musicplayer.h"

#include <QDir>
#include <algorithm>
#include <QDirIterator>
#include <QFileInfo>
#include <QMediaMetaData>
#include <QUrl>

static const QStringList kExtensions = {"*.mp3", "*.m4a", "*.aac", "*.flac", "*.ogg",
                                        "*.opus", "*.wav", "*.wma"};

MusicPlayer::MusicPlayer(const QString &root, QObject *parent)
    : QObject(parent), m_root(root)
{
    m_player.setAudioOutput(&m_output);

    connect(&m_player, &QMediaPlayer::playbackStateChanged, this, [this](QMediaPlayer::PlaybackState s) {
        if (s == QMediaPlayer::PlayingState) {
            m_switching = false;
            emit playingChanged();
            report();
            return;
        }
        // A stop is reported one turn later: at the end of a track Qt stops before it sets
        // EndOfMedia, and the EndOfMedia handler marks the switch to the next track.
        QTimer::singleShot(0, this, [this] {
            if (m_switching || m_player.playbackState() == QMediaPlayer::PlayingState
                || m_player.mediaStatus() == QMediaPlayer::LoadingMedia)
                return;                                     // the stop inside a track switch
            emit playingChanged();
            report();
        });
    });
    connect(&m_player, &QMediaPlayer::metaDataChanged, this, [this] {
        emit trackChanged();
        report();
    });
    connect(&m_player, &QMediaPlayer::durationChanged, this, [this] {
        emit trackChanged();
        report();
    });
    connect(&m_player, &QMediaPlayer::positionChanged, this, &MusicPlayer::positionChanged);
    connect(&m_player, &QMediaPlayer::mediaStatusChanged, this, [this](QMediaPlayer::MediaStatus s) {
        if (s == QMediaPlayer::EndOfMedia) {
            m_switching = !m_tracks.isEmpty();      // auto-advance is a switch while playing
            next();
        }
        else if (s == QMediaPlayer::InvalidMedia)
            QTimer::singleShot(500, this, &MusicPlayer::next);      // skip files it can't play
    });

    // The stick comes and goes (Pi mode / Send to SYNC); look for it every few seconds.
    m_scan.setInterval(3000);
    connect(&m_scan, &QTimer::timeout, this, &MusicPlayer::rescan);
    m_scan.start();
    rescan();
}

void MusicPlayer::rescan()
{
    QList<Track> found;
    if (QDir(m_root).exists()) {
        QDirIterator it(m_root, kExtensions, QDir::Files, QDirIterator::Subdirectories);
        while (it.hasNext()) {
            const QFileInfo fi(it.next());
            if (fi.fileName().startsWith('.'))
                continue;                                   // macOS ._ files and the like
            found.append({fi.absoluteFilePath(), fi.completeBaseName(),
                          QDir(m_root).relativeFilePath(fi.absolutePath())});
        }
    }
    std::sort(found.begin(), found.end(), [](const Track &a, const Track &b) {
        return QString::compare(a.path, b.path, Qt::CaseInsensitive) < 0;
    });

    bool same = found.size() == m_tracks.size();
    for (int i = 0; same && i < found.size(); ++i)
        same = found[i].path == m_tracks[i].path;
    if (same)
        return;

    const QString playingPath = m_current >= 0 ? m_tracks[m_current].path : QString();
    m_tracks = found;
    m_current = -1;
    for (int i = 0; i < m_tracks.size(); ++i)
        if (m_tracks[i].path == playingPath)
            m_current = i;
    if (m_current < 0 && !playingPath.isEmpty()) {
        m_switching = false;
        m_player.stop();                                    // the stick went away
        m_player.setSource(QUrl());
        emit trackChanged();
        report();
    }
    emit libraryChanged();
}

QVariantList MusicPlayer::tracks() const
{
    QVariantList list;
    for (const Track &t : m_tracks)
        list.append(QVariantMap{{"title", t.title}, {"folder", t.folder}, {"path", t.path}});
    return list;
}

QString MusicPlayer::title() const
{
    const QString t = m_player.metaData().stringValue(QMediaMetaData::Title);
    return !t.isEmpty() ? t : (m_current >= 0 ? m_tracks[m_current].title : QString());
}

QString MusicPlayer::artist() const
{
    QString a = m_player.metaData().stringValue(QMediaMetaData::ContributingArtist);
    if (a.isEmpty())
        a = m_player.metaData().stringValue(QMediaMetaData::AlbumArtist);
    return a;
}

QString MusicPlayer::album() const
{
    const QString a = m_player.metaData().stringValue(QMediaMetaData::AlbumTitle);
    return !a.isEmpty() ? a : (m_current >= 0 ? m_tracks[m_current].folder : QString());
}

bool MusicPlayer::playing() const
{
    return m_switching || m_player.playbackState() == QMediaPlayer::PlayingState;
}

void MusicPlayer::play(int index)
{
    if (index < 0 || index >= m_tracks.size())
        return;
    if (index != m_current) {
        m_switching = playing();
        m_current = index;
        m_player.setSource(QUrl::fromLocalFile(m_tracks[index].path));
        emit trackChanged();
    }
    m_player.play();
}

void MusicPlayer::toggle()
{
    if (playing())
        m_player.pause();
    else if (m_current >= 0)
        m_player.play();
    else
        play(0);
}

void MusicPlayer::next()
{
    if (!m_tracks.isEmpty())
        play((m_current + 1) % m_tracks.size());
}

void MusicPlayer::prev()
{
    if (m_tracks.isEmpty())
        return;
    if (m_player.position() > 3000)                         // like an iPod: restart the track
        m_player.setPosition(0);
    else
        play((m_current - 1 + m_tracks.size()) % m_tracks.size());
}

void MusicPlayer::pause()
{
    m_switching = false;
    m_player.pause();
}

void MusicPlayer::key(const QString &key)
{
    if (key == "play")
        m_current >= 0 ? m_player.play() : play(0);
    else if (key == "pause")
        pause();
    else if (key == "toggle")
        toggle();
    else if (key == "next")
        next();
    else if (key == "prev")
        prev();
}

void MusicPlayer::report()
{
    emit nowPlaying(title(), artist(), album(), duration(), position(), playing());
}
