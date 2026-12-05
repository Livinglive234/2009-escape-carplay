#include "carparts.h"

#include <QFile>
#include <QtEndian>
#include <cstring>

static float f32(const char *p)
{
    float v;
    std::memcpy(&v, p, 4);           // the file is little-endian, like the Pi and x86
    return v;
}

void CarParts::setSource(const QString &path)
{
    if (path == m_source)
        return;
    m_source = path;
    m_entries.clear();

    QFile f(path);
    if (f.open(QIODevice::ReadOnly)) {
        const QByteArray d = f.readAll();
        const char *p = d.constData(), *end = p + d.size();
        if (d.size() >= 12 && std::memcmp(p, "ESCPART1", 8) == 0) {
            quint32 n = qFromLittleEndian<quint32>(p + 8);
            p += 12;
            for (quint32 i = 0; i < n && p + 80 <= end; ++i) {
                Entry e;
                e.part = QString::fromLatin1(p, qstrnlen(p, 24));
                e.material = QString::fromLatin1(p + 24, qstrnlen(p + 24, 24));
                p += 48;
                e.color = QColor::fromRgbF(f32(p), f32(p + 4), f32(p + 8), f32(p + 12));
                e.pivot = QVector3D(f32(p + 16), f32(p + 20), f32(p + 24));
                e.count = int(qFromLittleEndian<quint32>(p + 28));
                p += 32;
                const qint64 bytes = qint64(e.count) * 24;
                if (bytes > end - p)
                    break;
                e.vertices = QByteArray(p, bytes);
                p += bytes;
                QVector3D mn(1e9f, 1e9f, 1e9f), mx(-1e9f, -1e9f, -1e9f);
                for (int v = 0; v < e.count; ++v) {
                    const char *q = e.vertices.constData() + v * 24;
                    QVector3D pos(f32(q), f32(q + 4), f32(q + 8));
                    mn = QVector3D(qMin(mn.x(), pos.x()), qMin(mn.y(), pos.y()), qMin(mn.z(), pos.z()));
                    mx = QVector3D(qMax(mx.x(), pos.x()), qMax(mx.y(), pos.y()), qMax(mx.z(), pos.z()));
                }
                e.boundsMin = mn;
                e.boundsMax = mx;
                m_entries.append(e);
            }
        }
    }
    emit changed();
}

QVariantList CarParts::entries() const
{
    QVariantList list;
    for (int i = 0; i < m_entries.size(); ++i) {
        const Entry &e = m_entries[i];
        list.append(QVariantMap{{"index", i}, {"part", e.part}, {"material", e.material},
                                {"color", e.color}, {"pivot", e.pivot}});
    }
    return list;
}

QStringList CarParts::parts() const
{
    QStringList list;
    for (const Entry &e : m_entries)
        if (!list.contains(e.part))
            list.append(e.part);
    return list;
}

QVector3D CarParts::pivot(const QString &part) const
{
    for (const Entry &e : m_entries)
        if (e.part == part)
            return e.pivot;
    return {};
}

QVector3D CarParts::boundsMin(const QString &part) const
{
    QVector3D mn(1e9f, 1e9f, 1e9f);
    bool any = false;
    for (const Entry &e : m_entries)
        if (e.part == part) {
            const QVector3D b = e.pivot + e.boundsMin;
            mn = QVector3D(qMin(mn.x(), b.x()), qMin(mn.y(), b.y()), qMin(mn.z(), b.z()));
            any = true;
        }
    return any ? mn : QVector3D();
}

QVector3D CarParts::boundsMax(const QString &part) const
{
    QVector3D mx(-1e9f, -1e9f, -1e9f);
    bool any = false;
    for (const Entry &e : m_entries)
        if (e.part == part) {
            const QVector3D b = e.pivot + e.boundsMax;
            mx = QVector3D(qMax(mx.x(), b.x()), qMax(mx.y(), b.y()), qMax(mx.z(), b.z()));
            any = true;
        }
    return any ? mx : QVector3D();
}

void CarMesh::setParts(CarParts *p)
{
    if (p == m_parts)
        return;
    if (m_parts)
        disconnect(m_parts, nullptr, this, nullptr);
    m_parts = p;
    if (m_parts)
        connect(m_parts, &CarParts::changed, this, &CarMesh::rebuild);
    rebuild();
    emit changed();
}

void CarMesh::setIndex(int i)
{
    if (i == m_index)
        return;
    m_index = i;
    rebuild();
    emit changed();
}

void CarMesh::rebuild()
{
    clear();
    const CarParts::Entry *e = m_parts ? m_parts->entry(m_index) : nullptr;
    if (!e) {
        update();
        return;
    }
    setVertexData(e->vertices);
    setStride(24);
    setPrimitiveType(QQuick3DGeometry::PrimitiveType::Triangles);
    addAttribute(QQuick3DGeometry::Attribute::PositionSemantic, 0,
                 QQuick3DGeometry::Attribute::F32Type);
    addAttribute(QQuick3DGeometry::Attribute::NormalSemantic, 12,
                 QQuick3DGeometry::Attribute::F32Type);
    setBounds(e->boundsMin, e->boundsMax);
    update();
}
