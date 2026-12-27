"""Illustrated reference for the three machine-parameter tabs."""

from math import cos, hypot, radians, sin

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QPainter, QPalette, QPen, QPolygonF
from qgis.PyQt.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr

ARC_VERTEX_SPACING_HELP = (
    "Limita la longitud del segmento recto entre dos vértices consecutivos de este arco. "
    "Un máximo menor puede añadir puntos a la curva. Con cero, se usa el máximo compartido."
)

SHARED_LEGEND = (
    ("1", ("Radio mínimo de la máquina (m)",),
     "Es el menor radio de giro que admite la máquina."),
    ("2", ("Ancho de trabajo (m)",),
     "Mide el ancho completo de la franja de trabajo, de borde a borde."),
    ("3", ("Distancia máx. entre vértices (m)",),
     "Limita la longitud de los segmentos rectos entre puntos consecutivos del recorrido."),
    ("4", ("Distancia mín. entre vértices (m)",),
     "Se aplica en BOTA3 y al verificar toda la maniobra, según el espacio disponible. Con cero, se usa solo el máximo."),
    ("5", ("Tolerancia de conexión (m)",),
     "Permite reconocer el extremo de una pasada como conectado a una cabecera cercana."),
)

BOTA3_LEGEND = (
    ("1", ("Radio de giro de la máquina (m)",),
     "Fija el radio del arco principal, tangente a la cabecera."),
    ("2", ("Dist. máx. entre vértices del arco de giro (m)",), ARC_VERTEX_SPACING_HELP),
    ("3", ("Concordancia mínima (m)", "Concordancia máxima (m)"),
     "Delimitan los radios que BOTA3 prueba para unir la recta intermedia con la pasada."),
    ("4", ("Dist. máx. entre vértices de la concordancia (m)",), ARC_VERTEX_SPACING_HELP),
    ("5", ("Seguridad de la línea guía (m)",),
     "Es el margen inicial que se suma a la mitad del ancho de trabajo para desplazar la guía."),
    ("6", ("Seguridad máxima de la línea guía (m)",),
     "Limita los márgenes que se prueban si queda un giro pendiente o un hueco de cobertura. Cero desactiva el rango."),
)

FILLET_LEGEND = (
    ("1", ("Desde (°)", "Hasta (°)"),
     ("El rango se aplica al ángulo interior entre los tramos de cabecera y de pasada que se conservan en el recorrido. "
      "Incluye el ángulo inicial y excluye el final, salvo 180°.")),
    ("2", ("Radio (m)",),
     "Es el radio del arco tangente que se prueba para ese rango de ángulos."),
    ("3", ("Distancia máx. entre vértices (m)",),
     "Limita la separación entre puntos consecutivos del arco. Con cero, se usa el máximo compartido."),
)


class ParameterDiagramDialog(QDialog):
    def __init__(self, index, titles, parent):
        super().__init__(parent)
        self.resize(640, 690)
        layout = QVBoxLayout(self)

        navigation = QHBoxLayout()
        group = QButtonGroup(self)
        pages = QStackedWidget()
        for page_index, (title, rows) in enumerate(
            zip(titles, (SHARED_LEGEND, BOTA3_LEGEND, FILLET_LEGEND), strict=True)
        ):
            button = QPushButton(title)
            button.setCheckable(True)
            button.setAutoDefault(False)
            group.addButton(button, page_index)
            navigation.addWidget(button, 1)
            pages.addWidget(_diagram_page(page_index, rows))
        layout.addLayout(navigation)
        layout.addWidget(pages)

        def show_page(page_index, checked):
            if checked:
                pages.setCurrentIndex(page_index)
                self.setWindowTitle(tr("Esquema de parámetros · {tab}", tab=titles[page_index]))

        group.idToggled.connect(show_page)
        group.button(index).setChecked(True)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Cerrar"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        group.button(index).setFocus()


def _diagram_page(index, rows):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.addWidget(ParameterDiagram(index))
    note = QLabel(tr("Esquema fuera de escala. Las distancias se miden en metros."))
    note.setWordWrap(True)
    layout.addWidget(note)

    legend = QGridLayout()
    legend.setColumnStretch(1, 1)
    legend.setHorizontalSpacing(12)
    legend.setVerticalSpacing(8)
    for row, (number, names, description) in enumerate(rows):
        marker = QLabel(number)
        marker.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        label = QLabel(" / ".join(tr(name) for name in names) + "\n" + tr(description))
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        legend.addWidget(marker, row, 0)
        legend.addWidget(label, row, 1)
    layout.addLayout(legend)
    layout.addStretch()
    scroll.setWidget(page)
    return scroll


class ParameterDiagram(QWidget):
    WIDTH = 560

    def __init__(self, index):
        super().__init__()
        self.index = index
        self.setFixedHeight(314 if index == 1 else 250)
        self.setAccessibleName(tr("Esquema de parámetros"))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(self.width() / self.WIDTH, 1.0)
        height = self.height()
        painter.translate((self.width() - self.WIDTH * scale) / 2, (height - height * scale) / 2)
        painter.scale(scale, scale)
        canvas = DiagramCanvas(painter, self.palette(), QRectF(0, 0, self.WIDTH, height))
        (draw_shared, draw_bota3, draw_fillet)[self.index](canvas)
        painter.end()


def on_circle(center, radius, angle):
    angle = radians(angle)
    return center + QPointF(radius * cos(angle), radius * sin(angle))


class DiagramCanvas:
    def __init__(self, painter, palette, bounds):
        self.painter = painter
        self.ink = palette.color(QPalette.ColorRole.Text)
        self.paper = palette.color(QPalette.ColorRole.Base)
        self.painter.fillRect(bounds, self.paper)

    def line(self, start, end, width=1, dashed=False):
        style = Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine
        self.painter.setPen(QPen(self.ink, width, style))
        self.painter.drawLine(start, end)

    def arc(self, center, radius, start, end, width=3):
        bounds = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        self.painter.setPen(QPen(self.ink, width))
        self.painter.drawArc(bounds, round(-16 * start), round(16 * (start - end)))

    def dot(self, point):
        self.painter.setPen(Qt.PenStyle.NoPen)
        self.painter.setBrush(self.ink)
        self.painter.drawEllipse(point, 3, 3)

    def dimension(self, start, end):
        self.line(start, end)
        direction = end - start
        unit = direction / direction.manhattanLength()
        cross = QPointF(-unit.y(), unit.x())
        for tip, inward in ((start, unit), (end, -unit)):
            self.line(tip, tip + inward * 6 + cross * 3)
            self.line(tip, tip + inward * 6 - cross * 3)

    def vertex_dimension(self, center, radius, start, end, offset):
        first = on_circle(center, radius, start)
        last = on_circle(center, radius, end)
        chord = last - first
        axis = chord / hypot(chord.x(), chord.y())
        normal = QPointF(-axis.y(), axis.x())
        shift = normal * offset
        extension = shift * (4 / abs(offset))
        first_tip = first + shift
        last_tip = last + shift
        self.line(first + extension, first_tip + extension)
        self.line(last + extension, last_tip + extension)
        self.line(first_tip, last_tip)
        self.painter.setPen(Qt.PenStyle.NoPen)
        self.painter.setBrush(self.ink)
        for tip, inward in ((first_tip, axis), (last_tip, -axis)):
            base = tip + inward * 9
            self.painter.drawPolygon(QPolygonF([tip, base + normal * 3.5, base - normal * 3.5]))
        self.dot(first)
        self.dot(last)

    def marker(self, x, y, number):
        box = QRectF(x - 11, y - 11, 22, 22)
        self.painter.setPen(Qt.PenStyle.NoPen)
        self.painter.setBrush(self.ink)
        self.painter.drawEllipse(box)
        self.painter.setPen(self.paper)
        self.painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(number))

    def label(self, x, y, width, text):
        self.painter.setPen(self.ink)
        self.painter.drawText(QRectF(x, y, width, 30), Qt.AlignmentFlag.AlignCenter, tr(text))


def draw_shared(canvas):
    center = QPointF(138, 164)
    radius = 102
    canvas.arc(center, radius, -150, -24)
    canvas.dimension(center, on_circle(center, radius, -137))
    canvas.dot(center)
    canvas.marker(89, 149, 1)
    canvas.vertex_dimension(center, radius, -111, -76, offset=-22)
    canvas.marker(130, 27, 3)
    canvas.vertex_dimension(center, radius, -54, -37, offset=-24)
    canvas.marker(250, 65, 4)

    canvas.label(273, 83, 112, "Pasada")
    canvas.line(QPointF(301, 105), QPointF(301, 225), dashed=True)
    canvas.line(QPointF(357, 105), QPointF(357, 225), dashed=True)
    canvas.line(QPointF(329, 111), QPointF(329, 215), 3)
    canvas.dimension(QPointF(301, 166), QPointF(357, 166))
    canvas.marker(329, 188, 2)

    canvas.label(403, 54, 131, "Cabecera")
    canvas.line(QPointF(405, 84), QPointF(530, 84), 3)
    canvas.line(QPointF(460, 125), QPointF(460, 215), 3)
    canvas.dot(QPointF(460, 125))
    canvas.dimension(QPointF(460, 85), QPointF(460, 122))
    canvas.marker(483, 105, 5)
    canvas.label(407, 215, 106, "Pasada")


def draw_bota3(canvas):
    # Arc centers and angles from a route solved by BOTA with 30 m of work
    # width and parallel passes crossing the headland at 55°, 64 m apart. BOTA3 connects
    # the departure (20 m main, 15 m fillet), and BOTAFILLET connects the arrival.
    scale = 3.55
    joint = QPointF(62, 48)
    main_center = joint + QPointF(26.58835548, 20) * scale
    fillet_center = joint + QPointF(20.86324597, 55.94750507) * scale
    arrival_center = joint + QPointF(56.19149424, 15) * scale
    main_radius = 20 * scale
    fillet_radius = 15 * scale
    bridge_start_angle = -65.00550175
    bridge_end_angle = bridge_start_angle + 180
    departure_join = on_circle(fillet_center, fillet_radius, -35)
    main_join = on_circle(main_center, main_radius, 270)
    headland_join = on_circle(arrival_center, fillet_radius, -90)
    arrival_join = on_circle(arrival_center, fillet_radius, -35)
    pass_axis = on_circle(QPointF(), 1, 55)

    canvas.label(103, 13, 152, "Cabecera")
    canvas.line(QPointF(28, joint.y()), main_join, dashed=True)
    canvas.line(headland_join, QPointF(364, joint.y()), dashed=True)
    canvas.line(joint, departure_join, dashed=True)
    canvas.line(joint + QPointF(64 * scale, 0), arrival_join, dashed=True)
    canvas.arc(joint, 28, 0, 55, 1)
    canvas.label(42, 62, 42, "55°")

    canvas.line(departure_join, departure_join + pass_axis * 61, 3)
    canvas.arc(fillet_center, fillet_radius, -35, bridge_start_angle)
    canvas.line(on_circle(fillet_center, fillet_radius, bridge_start_angle),
                on_circle(main_center, main_radius, bridge_end_angle), 3)
    canvas.arc(main_center, main_radius, bridge_end_angle, 270)
    canvas.line(main_join, headland_join, 3)
    canvas.arc(arrival_center, fillet_radius, -90, -35)
    canvas.line(arrival_join, arrival_join + pass_axis * 81, 3)
    canvas.label(155, 271, 157, "Pasada de salida")
    canvas.label(341, 109, 159, "Pasada de entrada")

    canvas.dimension(main_center, on_circle(main_center, main_radius, 227))
    canvas.dot(main_center)
    canvas.marker(152, 86, 1)
    canvas.vertex_dimension(main_center, main_radius, 139, 169, offset=-24)
    canvas.marker(53, 166, 2)
    canvas.dimension(fillet_center, on_circle(fillet_center, fillet_radius, -46))
    canvas.dot(fillet_center)
    canvas.marker(154, 265, 3)
    canvas.vertex_dimension(fillet_center, fillet_radius, -63, -37, offset=-23)
    canvas.marker(207, 174, 4)

    canvas.label(312, 159, 230, "Desfase de la línea guía")
    canvas.label(307, 184, 193, "Mitad del ancho de trabajo")
    canvas.line(QPointF(331, 214), QPointF(331, 286), 3)
    canvas.line(QPointF(399, 214), QPointF(399, 287), dashed=True)
    canvas.line(QPointF(451, 232), QPointF(451, 254), dashed=True)
    canvas.line(QPointF(520, 261), QPointF(520, 287), dashed=True)
    canvas.dimension(QPointF(331, 220), QPointF(399, 220))
    canvas.dimension(QPointF(399, 249), QPointF(451, 249))
    canvas.marker(425, 233, 5)
    canvas.dimension(QPointF(399, 281), QPointF(520, 281))
    canvas.marker(468, 264, 6)
    canvas.label(291, 282, 80, "Pasada")


def draw_fillet(canvas):
    center = QPointF(254, 156)
    radius = 95
    joint = QPointF(349, 61)
    canvas.label(131, 32, 106, "Cabecera")
    canvas.line(QPointF(139, 61), on_circle(center, radius, -90), 3)
    canvas.line(on_circle(center, radius, -90), joint, dashed=True)
    canvas.line(joint, on_circle(center, radius, 0), dashed=True)
    canvas.line(on_circle(center, radius, 0), QPointF(349, 220), 3)
    canvas.label(349, 211, 72, "Pasada")
    canvas.arc(center, radius, -90, 0)
    canvas.arc(joint, 26, 90, 180, 1)
    canvas.label(289, 27, 68, "Ángulo")
    canvas.marker(367, 42, 1)
    canvas.line(QPointF(323, 53), QPointF(323, 61))
    canvas.dimension(center, on_circle(center, radius, -47))
    canvas.dot(center)
    canvas.marker(297, 140, 2)
    canvas.vertex_dimension(center, radius, -26, -7, offset=-30)
    canvas.marker(397, 117, 3)
