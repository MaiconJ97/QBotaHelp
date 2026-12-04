"""Passage numbers and route start for the map preview."""

from qgis.core import QgsGeometry
from qgis.gui import QgsMapCanvasItem
from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF

from .i18n import tr
from .turns import as_geometry


def passage_labels(passages, paths):
    groups = {}
    for index, (passage, path) in enumerate(zip(passages, paths), start=1):
        geometry = as_geometry(path)
        numbers, longest = groups.setdefault(passage.identifier, ([], geometry))
        numbers.append(str(index))
        if geometry.length() > longest.length():
            groups[passage.identifier] = numbers, geometry
    return [(geometry, " / ".join(numbers)) for numbers, geometry in groups.values()]


class PassageLabel(QgsMapCanvasItem):
    def __init__(self, canvas, geometry, number):
        super().__init__(canvas)
        self.canvas = canvas
        self.geometry = geometry
        self.number = number
        self.font = QFont()
        self.font.setPointSize(9)
        self.font.setBold(True)
        metrics = QFontMetricsF(self.font)
        width = metrics.horizontalAdvance(number) + 12
        height = metrics.height() + 4
        self.rect = QRectF(-width / 2, -height / 2, width, height)
        self.setZValue(30)
        self.updatePosition()

    def updatePosition(self):
        center = QgsGeometry.fromPointXY(self.canvas.extent().center())
        point = self.geometry.nearestPoint(center)
        if not point.isEmpty():
            self.setPos(self.toCanvasCoordinates(point.asPoint()))

    def boundingRect(self):
        return self.rect

    def paint(self, painter, option, widget=None):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#123241"))
        painter.drawRoundedRect(self.rect, 4, 4)
        painter.setPen(QColor("white"))
        painter.setFont(self.font)
        painter.drawText(self.rect, int(Qt.AlignmentFlag.AlignCenter), self.number)


class StartMarker(QgsMapCanvasItem):
    def __init__(self, canvas, point, confirmed):
        super().__init__(canvas)
        self.point = point
        self.text = tr("Inicio" if confirmed else "Inicio propuesto")
        self.font = QFont()
        self.font.setPointSize(9)
        self.font.setBold(True)
        metrics = QFontMetricsF(self.font)
        height = metrics.height() + 4
        self.label_rect = QRectF(10, -height / 2, metrics.horizontalAdvance(self.text) + 12, height)
        self.marker_rect = QRectF(-7, -7, 14, 14)
        self.setZValue(31)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.updatePosition()

    def updatePosition(self):
        self.setPos(self.toCanvasCoordinates(self.point))

    def boundingRect(self):
        return self.marker_rect.united(self.label_rect).adjusted(-1, -1, 1, 1)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(self.marker_rect)
        painter.setBrush(QColor("#166534"))
        painter.drawEllipse(self.marker_rect.adjusted(2, 2, -2, -2))
        painter.drawRoundedRect(self.label_rect, 4, 4)
        painter.setPen(QColor("white"))
        painter.setFont(self.font)
        painter.drawText(self.label_rect, int(Qt.AlignmentFlag.AlignCenter), self.text)
