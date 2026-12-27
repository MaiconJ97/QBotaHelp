"""Language preference and flag icons for QBotaHelp."""

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

from . import en, pt_br

LANGUAGE_KEY = "qbotahelp/language"
LANGUAGES = {"es": "Español", "pt_BR": "Português (Brasil)", "en": "English"}
TRANSLATIONS = {"pt_BR": pt_br.TRANSLATIONS, "en": en.TRANSLATIONS}
_language = "es"


def language():
    return _language


def load_language():
    global _language
    saved = QgsSettings().value(LANGUAGE_KEY, "es", type=str)
    _language = saved if saved in LANGUAGES else "es"


def save_language(code):
    global _language
    QgsSettings().setValue(LANGUAGE_KEY, code)
    _language = code


def tr(source, **values):
    text = TRANSLATIONS.get(_language, {}).get(source, source)
    return text.format(**values) if values else text


def flag_icon(code):
    pixmap = QPixmap(48, 32)
    backgrounds = {"es": "#AA151B", "pt_BR": "#009B3A", "en": "#012169"}
    pixmap.fill(QColor(backgrounds.get(code, backgrounds["es"])))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    if code == "pt_BR":
        painter.setBrush(QColor("#FFDF00"))
        painter.drawPolygon(QPolygonF([QPointF(3, 16), QPointF(24, 3), QPointF(45, 16), QPointF(24, 29)]))
        disk = QRectF(15, 7, 18, 18)
        painter.setBrush(QColor("#002776"))
        painter.drawEllipse(disk)
        clip = QPainterPath()
        clip.addEllipse(disk)
        painter.setClipPath(clip)
        band = QPainterPath(QPointF(13, 11))
        band.quadTo(26, 10, 36, 21)
        band.lineTo(35, 24)
        band.quadTo(25, 13, 13, 14)
        band.closeSubpath()
        painter.fillPath(band, QColor("white"))
    elif code == "en":
        for color, width in (("white", 7), ("#C8102E", 3)):
            painter.setPen(QPen(QColor(color), width))
            painter.drawLine(0, 0, 48, 32)
            painter.drawLine(0, 32, 48, 0)
        painter.fillRect(QRectF(19, 0, 10, 32), QColor("white"))
        painter.fillRect(QRectF(0, 11, 48, 10), QColor("white"))
        painter.fillRect(QRectF(21, 0, 6, 32), QColor("#C8102E"))
        painter.fillRect(QRectF(0, 13, 48, 6), QColor("#C8102E"))
    else:
        painter.fillRect(QRectF(0, 8, 48, 16), QColor("#F1BF00"))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)
