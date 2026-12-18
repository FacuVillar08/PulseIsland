"""Vector artwork. All coordinates are logical pixels."""
from math import sin
from pathlib import Path

from PySide6.QtCore import Qt, QRectF as R, QPointF as P
from PySide6.QtGui import (QColor as C, QFont, QFontMetricsF, QImage, QPainter,
                           QPainterPath, QPen, QPolygonF, QRadialGradient, QLinearGradient)
from PySide6.QtSvg import QSvgRenderer


def logos():
    result = {}
    for brand in ("cursor", "claude", "codex"):
        path = Path(__file__).parent / "assets" / (brand + ("" if brand == "cursor" else "-color") + ".svg")
        result[brand] = QSvgRenderer(path.read_bytes().replace(b"currentColor", b"#ffffff"))
    return result


def notch(width, height):
    x, r = width / 2, min(21, height / 2)
    path = QPainterPath(P(-x - 12, 0))
    path.lineTo(x + 12, 0)
    path.cubicTo(x + 2, 0, x, 4, x, 12)
    path.lineTo(x, height - r)
    path.quadTo(x, height, x - r, height)
    path.lineTo(-x + r, height)
    path.quadTo(-x, height, -x, height - r)
    path.lineTo(-x, 12)
    path.cubicTo(-x, 4, -x - 2, 0, -x - 12, 0)
    path.closeSubpath()
    return path


def rounded(p, rect, radius, color):
    p.setPen(Qt.NoPen)
    p.setBrush(C(color))
    p.drawRoundedRect(rect, radius, radius)


def glow(p, x, y, radius, color, alpha):
    color = C(color)
    color.setAlpha(int(alpha))
    grad = QRadialGradient(P(x, y), radius)
    grad.setColorAt(0, color)
    color.setAlpha(0)
    grad.setColorAt(1, color)
    p.fillRect(R(x-radius, y-radius, radius*2, radius*2), grad)


def cover_colors(image):
    """Pick distinct, visible colors from a small cover sample."""
    if image.isNull():
        return [C("#41414b"), C("#292932"), C("#17171d")]
    sample = image.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    buckets = {}
    for y in range(24):
        for x in range(24):
            c = sample.pixelColor(x, y)
            key = (c.red()//48, c.green()//48, c.blue()//48)
            buckets[key] = buckets.get(key, 0) + 1
    ranked = sorted(buckets, key=lambda k: buckets[k] *
                    (.35 + C(*(min(255, v*48+24) for v in k)).hsvSaturationF()), reverse=True)
    colors = []
    for key in ranked:
        rgb = tuple(min(255, v*48+24) for v in key)
        if all(sum((a-b)**2 for a,b in zip(rgb, c.getRgb()[:3])) > 75**2 for c in colors):
            colors.append(C(*rgb))
        if len(colors) == 3:
            break
    return (colors + [colors[0]]*3)[:3]


def label(p, rect, message, size=13, color="white", align=Qt.AlignCenter, bold=True):
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(size)
    font.setWeight(QFont.DemiBold if bold else QFont.Normal)
    p.setFont(font)
    p.setPen(C(color))
    p.drawText(rect, align | Qt.AlignVCenter,
               QFontMetricsF(font).elidedText(message, Qt.ElideRight, rect.width()))


def polygon(p, color, *points):
    p.setBrush(C(color))
    p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([P(x, y) for x, y in points]))


def landscape():
    image = QImage(384, 384, QImage.Format_RGB32)
    p = QPainter(image)
    p.scale(4, 4)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, 96)
    sky.setColorAt(0, C("#ff6177"))
    sky.setColorAt(1, C("#b094e4"))
    p.fillRect(R(0, 0, 96, 96), sky)
    rounded(p, R(30, 22, 36, 36), 18, "#ffda79")
    polygon(p, "#382056", (0, 75), (29, 54), (80, 96), (0, 96))
    polygon(p, "#ac67cf", (0, 96), (58, 77), (90, 96))
    polygon(p, "#291646", (35, 96), (68, 61), (96, 80), (96, 96))
    p.end()
    return image


def cover(p, rect, image):
    if image.isNull():
        cover_placeholder(p, rect)
        return
    p.save()
    path = QPainterPath()
    path.addRoundedRect(rect, rect.width()/7, rect.width()/7)
    p.setClipPath(path, Qt.IntersectClip)
    p.drawImage(rect, image)
    p.restore()


def cover_placeholder(p, rect):
    """Neutral record artwork shown when the media session has no cover."""
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(rect.width()/96, rect.height()/96)
    clip = QPainterPath()
    clip.addRoundedRect(R(0, 0, 96, 96), 14, 14)
    p.setClipPath(clip, Qt.IntersectClip)
    bg = QLinearGradient(0, 0, 96, 96)
    bg.setColorAt(0, C("#41414a"))
    bg.setColorAt(1, C("#24242b"))
    p.fillRect(R(0, 0, 96, 96), bg)
    p.setBrush(C("#292930"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(R(16, 16, 64, 64))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C("#484851"), 1))
    for radius in (17, 23, 28):
        p.drawEllipse(R(48-radius, 48-radius, radius*2, radius*2))
    p.setPen(Qt.NoPen)
    p.setBrush(C("#777780"))
    p.drawEllipse(R(43, 43, 10, 10))
    p.restore()


def spotify(p, rect):
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(rect.width()/24, rect.height()/24)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#1ed760"))
    p.drawEllipse(R(1, 1, 22, 22))
    for y, width in ((8, 13), (11.5, 11), (15, 8)):
        path = QPainterPath(P(12-width/2, y+1))
        path.quadTo(12, y-2, 12+width/2, y+2)
        p.setPen(QPen(C("#102418"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
    p.restore()


def dots(p, x, y, phase, playing, level=None, strength=None):
    for i in range(5):
        if playing and level is not None:
            h = 3 + 9 * min(1., level) * (.72 + .28*sin(phase*5+i*1.4))
        else:
            h = 3 + (8 * (.5 + .5 * sin(phase*6 + i*1.4))**2 if playing else 0)
        if strength is not None:
            wave = 3 + 8 * (.5 + .5*sin(phase*6 + i*1.4))**2
            if level is not None:
                wave = 3 + 9 * level * (.72 + .28*sin(phase*5+i*1.4))
            h = 3 + (wave-3) * strength
        rounded(p, R(x + i*5 - 1.4, y-h/2, 2.8, h), 1.4, "white")


def mascot(p, x, y, phase, color):
    p.save()
    p.translate(x, y - 2*abs(sin(phase*4)))
    rounded(p, R(-9, -6, 18, 13), 5, color)
    for i in (-1, 1):
        rounded(p, R(4*i-1, -2, 2.3, 4), 1, "#121212")
        rounded(p, R(5*i-2, 5, 4, 4), 1.5, color)
    p.setPen(QPen(C(color), 3, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(P(9, 2), P(13+2*sin(phase*8), -5))
    p.drawLine(P(-9, 2), P(-12, 4))
    p.restore()


def transport(p, x, y, mode):
    p.save()
    p.translate(x, y)
    if mode == "pause":
        for i in (-1, 1):
            rounded(p, R(i*5-2.6, -10, 5.2, 20), 2, "white")
    elif mode == "play":
        polygon(p, "white", (-6, -10), (-6, 10), (10, 0))
    else:
        p.scale(-1 if mode == "prev" else 1, 1)
        for i in (-9, 0):
            polygon(p, "white", (i, -7), (i, 7), (i+10, 0))
    p.restore()


def speaker(p, x, loud):
    polygon(p, "#ccc5c3", (x, 101), (x+3, 101), (x+6, 98), (x+6, 108),
            (x+3, 105), (x, 105))
    p.setPen(QPen(C("#ccc5c3"), 1.1))
    for r in ([4, 7] if loud else [4]):
        p.drawArc(R(x+4-r, 103-r, 2*r, 2*r), -640, 1280)
