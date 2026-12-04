"""Language preference and flag icons for QBotaHelp."""

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap, QPolygonF

from .pt_br import TRANSLATIONS

LANGUAGE_KEY = "qbotahelp/language"
LANGUAGES = {"es": "Español", "pt_BR": "Português (Brasil)"}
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
    text = TRANSLATIONS.get(source, source) if _language == "pt_BR" else source
    return text.format(**values) if values else text


def flag_icon(code):
    pixmap = QPixmap(48, 32)
    pixmap.fill(QColor("#009B3A" if code == "pt_BR" else "#AA151B"))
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
    else:
        painter.fillRect(QRectF(0, 8, 48, 16), QColor("#F1BF00"))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)
