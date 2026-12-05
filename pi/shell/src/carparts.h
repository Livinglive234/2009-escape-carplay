// The Car page's model, from a part file made by pi/tools/car-model/convert3ds.py (plan §14).
// The model isn't ours to share, so it lives on the Pi (/data/escapi/car/escape.carparts) and
// the page falls back to its box stand-in without it.
#pragma once

#include <QByteArray>
#include <QColor>
#include <QObject>
#include <QVariantList>
#include <QVector3D>
#include <QtQuick3D/QQuick3DGeometry>

class CarParts : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString source READ source WRITE setSource NOTIFY changed)
    Q_PROPERTY(bool loaded READ loaded NOTIFY changed)
    // One entry per (part, material): {index, part, material, color, pivot}
    Q_PROPERTY(QVariantList entries READ entries NOTIFY changed)
    Q_PROPERTY(QStringList parts READ parts NOTIFY changed)

public:
    explicit CarParts(QObject *parent = nullptr) : QObject(parent) {}

    QString source() const { return m_source; }
    void setSource(const QString &path);
    bool loaded() const { return !m_entries.isEmpty(); }
    QVariantList entries() const;
    QStringList parts() const;
    Q_INVOKABLE QVector3D pivot(const QString &part) const;
    // A part's bounding box in the scene (cm), e.g. a headlight beam's ring
    Q_INVOKABLE QVector3D boundsMin(const QString &part) const;
    Q_INVOKABLE QVector3D boundsMax(const QString &part) const;

    struct Entry {
        QString part, material;
        QColor color;
        QVector3D pivot, boundsMin, boundsMax;
        QByteArray vertices;     // f32 position[3], normal[3]
        int count = 0;
    };
    const Entry *entry(int i) const { return i >= 0 && i < m_entries.size() ? &m_entries[i] : nullptr; }

signals:
    void changed();

private:
    QString m_source;
    QList<Entry> m_entries;
};

class CarMesh : public QQuick3DGeometry
{
    Q_OBJECT
    Q_PROPERTY(CarParts *parts READ parts WRITE setParts NOTIFY changed)
    Q_PROPERTY(int index READ index WRITE setIndex NOTIFY changed)

public:
    CarParts *parts() const { return m_parts; }
    void setParts(CarParts *p);
    int index() const { return m_index; }
    void setIndex(int i);

signals:
    void changed();

private:
    void rebuild();
    CarParts *m_parts = nullptr;
    int m_index = -1;
};
