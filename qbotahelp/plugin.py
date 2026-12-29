"""Interactive QBotaHelp panel and ordered map picking."""

from dataclasses import replace
from functools import partial
from itertools import pairwise
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateTransform,
    QgsCsException,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsVectorLayer,
)
from qgis.gui import QgsMapToolIdentify, QgsProjectionSelectionDialog, QgsRubberBand
from qgis.PyQt.QtCore import QLocale, QSignalBlocker, Qt
from qgis.PyQt.QtGui import QAction, QColor, QIcon
from qgis.PyQt.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .geometry import EPS, Line, Point
from .headlands import Headlands
from .i18n import LANGUAGES, flag_icon, language, load_language, save_language, tr
from .labels import PassageLabel, StartMarker, passage_labels
from .patterns import passage_order
from .planner import (
    JunctionOverride,
    Passage,
    SourceRange,
    TurnOverride,
    as_geometry,
    manual_connection,
    orient,
)
from .preferences import PreferencesDialog, number_field
from .profiles import read_profiles, save_profiles
from .qgis_io import (
    GenerationTask,
    PassageLocator,
    Reference,
    geometry_in_crs,
    line_parts,
    log_result,
    publish,
    publish_manual,
    swipe_passages,
)

LOOP_CUT = 0.5


class Picker(QgsMapToolIdentify):
    def __init__(self, panel):
        super().__init__(panel.canvas)
        self.panel = panel
        self.press_pos = None
        self.stroke = []
        self.stroke_band = panel._band("#d97706", 3)
        self.stroke_band.setZValue(40)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def canvasPressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.panel.picking == "passes":
            self.press_pos = event.pos()
            self.stroke = [event.mapPoint()]

    def canvasMoveEvent(self, event):
        if self.press_pos is not None:
            self._trace(event)

    def _trace(self, event):
        if len(self.stroke) == 1:
            if (event.pos() - self.press_pos).manhattanLength() < QApplication.startDragDistance():
                return
            self.stroke_band.addPoint(self.stroke[0], False)
        point = event.mapPoint()
        if point != self.stroke[-1]:
            self.stroke.append(point)
            self.stroke_band.addPoint(point)
            self.stroke_band.show()

    def cancel_drag(self):
        self.press_pos = None
        self.stroke = []
        self.stroke_band.reset(Qgis.GeometryType.Line)

    def deactivate(self):
        self.cancel_drag()
        super().deactivate()

    def canvasReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.panel.stop_picking()
        elif event.button() == Qt.MouseButton.LeftButton:
            if self.press_pos is not None:
                self._trace(event)
            stroke = self.stroke
            self.cancel_drag()
            if len(stroke) > 1:
                self.panel.pick_swipe(stroke)
            else:
                self.panel.pick(event)


class Panel(QDockWidget):
    """Manage visit selection and dispatch snapshots of the route to QGIS tasks."""

    def __init__(self, iface, on_language_changed=None):
        super().__init__("QBotaHelp", iface.mainWindow())
        self.setObjectName("QBotaHelp")
        self.canvas = iface.mapCanvas()
        self.project = QgsProject.instance()
        self.headers = []
        self.references = []
        self.directions = []
        self.visits = []
        self.next_visit = 0
        self.adjustments = {}
        self.profiles = read_profiles()
        self.target = None
        self.boundary = None
        self.working_crs = None
        self.task = None
        self.picking = None
        self.previous_tool = None
        self.picker = Picker(self)
        self.head_band = self._band("#15803d", 3)
        self.manual_head_band = self._band("#15803d", 4)
        self.manual_header = None
        self.pass_band = self._band("#0284c7", 2)
        self.preview_labels = []
        self.start_marker = None
        self._translated_texts = []
        self._on_language_changed = on_language_changed
        self._set_number_locale()
        self._build()
        self.visibilityChanged.connect(self._visibility)
        self.project.cleared.connect(self.project_cleared)

    def _band(self, color, width):
        band = QgsRubberBand(self.canvas, Qgis.GeometryType.Line)
        band.setColor(QColor(color))
        band.setWidth(width)
        return band

    def _build(self):
        self.body = QWidget()
        dock = QVBoxLayout(self.body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        dock.addWidget(scroll, 1)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)

        preferences = self._group("Preferencias")
        form = QFormLayout(preferences)
        self.language_button = QToolButton()
        self.language_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._text(self.language_button.setAccessibleName, "Idioma")
        self._text(self.language_button.setToolTip, "Cambiar idioma")
        menu = QMenu(self.language_button)
        for code, name in LANGUAGES.items():
            action = menu.addAction(flag_icon(code), name)
            action.setCheckable(True)
            action.setData(code)
            action.triggered.connect(partial(self._change_language, code))
        self.language_button.setMenu(menu)
        self._show_language()
        self._row(form, "Idioma", self.language_button)
        self.machine = QComboBox()
        self.machine.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.machine.setMinimumContentsLength(10)
        self._update_machines()
        self.machine.currentTextChanged.connect(self.select_machine)
        self._row(form, "Máquina", self.machine)
        self.settings_button = self._button("Configurar parámetros", self.configure)
        self._text(self.settings_button.setToolTip, "Crear perfiles y ajustar sus radios, ancho de trabajo y vértices.")
        form.addRow(self.settings_button)
        layout.addWidget(preferences)

        maneuvers = self._group("Maniobras")
        self.maneuver_form = form = QFormLayout(maneuvers)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.mode = QComboBox()
        self._option(self.mode, "Simple", "Simple", "Empalmes con BOTAFILLET.")
        self._option(
            self.mode, "BOTA · Buscar cobertura total", "BOTA",
            "Busca el 100 % de cobertura en la zona de cada giro. Prueba BOTAFILLET y recurre a BOTA3 si hace falta.",
        )
        self._option(self.mode, "Lazo-Lámpara", "Lazo")
        self.mode.setCurrentIndex(self.mode.findData("BOTA"))
        self._row(form, "Tipo de maniobra", self.mode)
        self.turn_fallback = QCheckBox()
        self._text(self.turn_fallback.setText, "Usar U o lazo si no cabe")
        self._text(self.turn_fallback.setToolTip,
                   "Si un giro Simple no cabe, prueba la U y después el lazo sobre la cabecera, con el menor recorte posible.")
        self.turn_fallback.setChecked(True)
        form.addRow(self.turn_fallback)
        self.loop_position = QComboBox()
        self._option(self.loop_position, "Final de las pasadas", False)
        self._option(self.loop_position, "Sobre la cabecera", True,
                     "Aumenta el recorte si hace falta apoyar la cabeza del lazo en la cabecera.")
        self._row(form, "Ubicación del lazo", self.loop_position)
        self.loop_straight = number_field(0)
        self._text(self.loop_straight.setToolTip,
                   "Tramo recto para levantar la sembradora, alinearla y volver a bajarla.")
        self._row(form, "Recta antes y después (m)", self.loop_straight)
        self.advanced = QToolButton()
        self.advanced.setCheckable(True)
        self.advanced.setAutoRaise(True)
        self.advanced.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._text(self.advanced.setToolTip, "Forma del giro, recorte y aberturas. Los valores se aplican aunque la sección esté cerrada.")
        form.addRow(self.advanced)
        self.loop_shape = QComboBox()
        self._option(self.loop_shape, "Automática", "auto", "Usa la U si cabe entre las pasadas. Si no cabe, usa el lazo. "
                     "Sobre la cabecera, la U sigue su trazado.")
        self._option(self.loop_shape, "U", "u", "Requiere una separación entre pasadas de al menos dos radios de giro.")
        self._option(self.loop_shape, "Lazo-Lámpara", "loop")
        self._row(form, "Forma del giro", self.loop_shape)
        self.loop_cut = number_field(LOOP_CUT)
        form.addRow(QLabel(), self.loop_cut)
        self.opening = QComboBox()
        self._option(self.opening, "Automática", "auto")
        self._option(self.opening, "Desde las pasadas", "passes")
        self._option(self.opening, "Desde el eje de salida", "axis")
        self._row(form, "Abertura", self.opening)
        self.loop_entry = number_field(10)
        self.loop_exit = number_field(10)
        self._row(form, "Al entrar en la cabecera (m)", self.loop_entry)
        self._row(form, "Al salir de la cabecera (m)", self.loop_exit)
        self.opening_help = QLabel()
        self.opening_help.setWordWrap(True)
        form.addRow(self.opening_help)
        form.addRow(self._button("QBotaHelp manual", self.start_manual))
        layout.addWidget(maneuvers)

        selection = self._group("Cabeceras y pasadas")
        picks_layout = QVBoxLayout(selection)
        self.header_button = self._button("Marcar cabeceras", lambda: self.start_picking("headers"))
        pick_headers = QHBoxLayout()
        pick_headers.addWidget(self.header_button, 1)
        pick_headers.addWidget(self._button("Quitar última", self.remove_header))
        picks_layout.addLayout(pick_headers)
        self.header_count = QLabel(tr("{count} cabeceras", count=0))
        picks_layout.addWidget(self.header_count)
        picks = QHBoxLayout()
        passages_button = self._button("Marcar pasadas", lambda: self.start_picking("passes"))
        self._text(passages_button.setToolTip, "Haz clic en una pasada o arrastra el mouse cruzando varias.")
        picks.addWidget(passages_button, 1)
        picks.addWidget(self._button("Marcar inicio", lambda: self.start_picking("start")))
        picks_layout.addLayout(picks)
        self.order_form = QFormLayout()
        self.order_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.pattern = QComboBox()
        for label, code in (("Selección", "selection"), ("1-3-5-2-4", "blocks"), ("Cada N", "stride")):
            self._option(self.pattern, label, code)
        self._row(self.order_form, "Orden de pasadas", self.pattern)
        self.stride = QSpinBox()
        self.stride.setRange(1, 100000)
        self._row(self.order_form, "Cada N pasadas", self.stride)
        picks_layout.addLayout(self.order_form)
        self.list = QListWidget()
        self.list.setMinimumHeight(110)
        self.list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.list.setAlternatingRowColors(True)
        self._text(self.list.setAccessibleName, "Orden de las pasadas")
        picks_layout.addWidget(self.list, 1)
        reorder = QHBoxLayout()
        for label, callback in (
            ("Subir", lambda: self.move(-1)),
            ("Bajar", lambda: self.move(1)),
            ("Invertir", self.invert),
            ("Quitar", self.remove_passage),
        ):
            button = QToolButton()
            self._text(button.setText, label)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.clicked.connect(callback)
            reorder.addWidget(button, 1)
        picks_layout.addLayout(reorder)
        self.adjust_button = self._button("Ajustar empalmes", self.adjust_turn)
        self.adjust_button.setEnabled(False)
        self.clear_button = self._button("Nueva selección", self.clear)
        actions = QHBoxLayout()
        actions.addWidget(self.adjust_button)
        actions.addWidget(self.clear_button)
        picks_layout.addLayout(actions)
        layout.addWidget(selection, 1)

        area = self._group("Área de trabajo")
        self.area_form = QFormLayout(area)
        self.area_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.crs_button = self._button("CRS del proyecto", self.choose_crs, dynamic=True)
        self._row(self.area_form, "CRS de trabajo", self.crs_button)
        boundary = QHBoxLayout()
        self.boundary_button = self._button("Elegir límite", lambda: self.start_picking("boundary"), dynamic=True)
        boundary.addWidget(self.boundary_button, 1)
        boundary.addWidget(self._button("Quitar", self.clear_boundary))
        self._row(self.area_form, "Límite de circulación", boundary)
        self.coverage_row = QHBoxLayout()
        self.target_button = self._button("Elegir polígono", lambda: self.start_picking("target"), dynamic=True)
        self.coverage_row.addWidget(self.target_button, 1)
        self.coverage_row.addWidget(self._button("Quitar", self.clear_target))
        self._row(self.area_form, "Recorte de cobertura", self.coverage_row)
        layout.addWidget(area)

        self.verify_vertices = QCheckBox()
        self._text(self.verify_vertices.setText, "Verificar y ajustar vértices")
        self._text(self.verify_vertices.setToolTip, "Revisa la distancia entre vértices de cada maniobra generada.")
        self.generate_button = self._button("Generar recorrido", self.run)
        self.cancel_button = self._button("Cancelar", self.cancel)
        self.cancel_button.hide()
        self.progress = QProgressBar()
        self.progress.hide()
        dock.addWidget(self.verify_vertices)
        dock.addWidget(self.generate_button)
        dock.addWidget(self.progress)
        dock.addWidget(self.cancel_button)
        self.status = QLabel(tr("Marca las cabeceras y las pasadas en el mapa."))
        self.status.setWordWrap(True)
        dock.addWidget(self.status)
        scroll.setWidget(content)
        self.setWidget(self.body)
        self.mode.currentIndexChanged.connect(self._sync_controls)
        self.loop_position.currentIndexChanged.connect(self._sync_controls)
        self.opening.currentIndexChanged.connect(self._sync_controls)
        self.loop_shape.currentIndexChanged.connect(self._sync_controls)
        self.loop_cut.valueChanged.connect(self._sync_controls)
        self.advanced.toggled.connect(self._sync_controls)
        self.pattern.currentIndexChanged.connect(self.refresh)
        self.stride.valueChanged.connect(self.refresh)
        self._sync_controls()

    def _text(self, setter, label):
        setter(tr(label))
        self._translated_texts.append((setter, label))

    def _group(self, label):
        group = QGroupBox()
        self._text(group.setTitle, label)
        return group

    def _row(self, form, label, field):
        caption = QLabel()
        if isinstance(field, QWidget):
            caption.setBuddy(field)
        form.addRow(caption, field)
        self._text(caption.setText, label)

    def _option(self, combo, label, value, tooltip=None):
        index = combo.count()
        combo.addItem("", value)
        self._text(partial(combo.setItemText, index), label)
        if tooltip:
            self._text(lambda text: combo.setItemData(index, text, Qt.ItemDataRole.ToolTipRole), tooltip)

    def _button(self, label, callback, *, dynamic=False):
        button = QPushButton()
        if dynamic:
            button.setText(tr(label))
        else:
            self._text(button.setText, label)
        button.clicked.connect(callback)
        return button

    def _set_number_locale(self):
        locale = {"pt_BR": "pt_BR", "en": "en_GB"}.get(language())
        if locale:
            self.setLocale(QLocale(locale))
        else:
            self.unsetLocale()

    def _show_language(self):
        self.language_button.setIcon(flag_icon(language()))
        for action in self.language_button.menu().actions():
            action.setChecked(action.data() == language())

    def _change_language(self, code, _checked=False):
        if self.task is not None or code not in LANGUAGES:
            return
        if code != language():
            save_language(code)
            self._set_number_locale()
            for setter, text in self._translated_texts:
                setter(tr(text))
            if self.working_crs is None:
                self.crs_button.setText(tr("CRS del proyecto"))
            self.boundary_button.setText(tr("Límite elegido" if self.boundary else "Elegir límite"))
            self.target_button.setText(tr("Polígono elegido" if self.target else "Elegir polígono"))
            if self.refresh():
                if self.picking:
                    self._show_picking_help()
                elif self.headers or self.references:
                    self._selection_status()
                else:
                    self.status.setText(tr("Marca las cabeceras y las pasadas en el mapa."))
            if self._on_language_changed is not None:
                self._on_language_changed()
        self._show_language()

    @property
    def settings(self):
        return self.profiles.settings

    def _update_machines(self):
        with QSignalBlocker(self.machine):
            self.machine.clear()
            self.machine.addItems(list(self.profiles.machines))
            self.machine.setCurrentText(self.profiles.active)
        self.machine.setToolTip(self.profiles.active)

    def select_machine(self, name):
        self.profiles = replace(self.profiles, active=name)
        save_profiles(self.profiles)
        self.machine.setToolTip(name)
        self.status.setText(tr("Perfil activo: {name}.", name=name))
        self.refresh()

    def configure(self):
        dialog = PreferencesDialog(self.profiles, self)
        if dialog.exec():
            save_profiles(dialog.profiles)
            self.profiles = dialog.profiles
            self._update_machines()
            message = tr("Perfil guardado: {name}.", name=self.profiles.active)
            if self.settings.has_conflicting_spacing:
                message += " " + tr("Aviso: hay arcos con una distancia máxima menor que la mínima entre vértices. "
                                    "En ellos se aplica la máxima.")
            self.status.setText(message)
            self.refresh()

    def _crs(self):
        crs = self.working_crs or self.project.crs()
        if not crs.isValid() or crs.isGeographic() or crs.mapUnits() != Qgis.DistanceUnit.Meters:
            raise ValueError("Elige un CRS de trabajo proyectado en metros.")
        return crs

    def choose_crs(self):
        dialog = QgsProjectionSelectionDialog(self)
        dialog.setCrs(self.working_crs or self.project.crs())
        if dialog.exec():
            crs = dialog.crs()
            if not crs.isValid() or crs.isGeographic() or crs.mapUnits() != Qgis.DistanceUnit.Meters:
                self.status.setText(tr("Elige un CRS proyectado en metros."))
                return
            self.working_crs = crs
            self.crs_button.setText(crs.authid() or crs.description())
            self.refresh()

    def _visibility(self, visible):
        if visible:
            self.refresh()
        else:
            self.stop_picking()
            self.head_band.hide()
            self.pass_band.hide()
            self._clear_labels()

    def start_picking(self, kind):
        if self.task is not None:
            return
        if kind == "start" and not self.references:
            self.status.setText(tr("Marca primero la primera pasada."))
            return
        if self.canvas.mapTool() is not self.picker:
            self.previous_tool = self.canvas.mapTool()
        if kind != "manual_guide":
            self._clear_manual()
        self.picker.cancel_drag()
        self.picking = kind
        self.canvas.setMapTool(self.picker)
        if kind in ("passes", "start") and self.references and self.start_marker is None:
            self.refresh()
        self._show_picking_help()

    def _show_picking_help(self):
        texts = {
            "headers": "Haz clic en las cabeceras. Otro clic sobre la misma cabecera la quita.",
            "passes": "Haz clic en una pasada o mantén el botón izquierdo y arrastra cruzando varias.",
            "start": "Haz clic cerca del extremo inicial de la primera pasada.",
            "target": "Haz clic en el polígono que limita la cobertura de los giros.",
            "boundary": "Haz clic en el polígono de circulación dentro del mapa.",
            "manual_header": "QBotaHelp manual. Haz clic en el tramo de cabecera que quieres conservar.",
            "manual_guide": "Haz clic en el lado de la pasada que quieres conectar con la cabecera.",
        }
        self.status.setText(f"{tr(texts[self.picking])} {tr('Clic derecho para terminar.')}")

    def stop_picking(self):
        self.picking = None
        self.picker.cancel_drag()
        self._clear_manual()
        if self.canvas.mapTool() is self.picker:
            if self.previous_tool is not None:
                self.canvas.setMapTool(self.previous_tool)
            else:
                self.canvas.unsetMapTool(self.picker)
        self.previous_tool = None

    def _map_point(self, event, crs):
        source = self.canvas.mapSettings().destinationCrs()
        point = event.mapPoint()
        if source != crs:
            point = QgsCoordinateTransform(source, crs, self.project).transform(point)
        return point

    def _source_layers(self, kind, include_results=False):
        return [layer for layer in self.canvas.layers() if isinstance(layer, QgsVectorLayer)
                and layer.geometryType() == kind and (include_results or not layer.customProperty("iturn/result", False))
                and layer.isInScaleRange(self.canvas.scale())]

    def pick_swipe(self, points):
        try:
            crs = self._crs()
            canvas_crs = self.canvas.mapSettings().destinationCrs()
            stroke = geometry_in_crs(QgsGeometry.fromPolylineXY(points), canvas_crs, crs, self.project, tr("el arrastre"))
            headers = tuple((reference, reference.line(crs)) for reference in self.headers)
            passages = swipe_passages(
                stroke, self._source_layers(Qgis.GeometryType.Line), crs, headers, self.settings.tolerance,
            )
            if not passages:
                self.status.setText(tr("El arrastre no cruzó ninguna pasada."))
                return
            self._append_passages(passages)
            self._finish_selection()
        except (ValueError, RuntimeError, QgsCsException) as error:
            self.status.setText(tr(str(error)))

    def pick(self, event):
        if self.picking is None:
            return
        try:
            if self.picking == "start":
                crs = self._crs()
                line = self._passes(crs)[0].line
                map_point = self._map_point(event, crs)
                point = Point(map_point.x(), map_point.y())
                self.directions[0] = (point - line.points[-1]).norm() < (point - line.points[0]).norm()
                self.stop_picking()
                if self.refresh():
                    self.status.setText(tr("Extremo inicial actualizado."))
                return
            polygon = self.picking in ("target", "boundary")
            kind = Qgis.GeometryType.Polygon if polygon else Qgis.GeometryType.Line
            manual = self.picking in ("manual_header", "manual_guide")
            layers = self._source_layers(kind, include_results=manual)
            if not layers:
                self.status.setText(tr("No hay capas visibles del tipo solicitado."))
                return
            hits = self.picker.identify(event.pos().x(), event.pos().y(), layers, QgsMapToolIdentify.IdentifyMode.TopDownAll)
            references = [self._reference(hit, event, polygon) for hit in hits if hit.mFeature.hasGeometry()]
            references = [reference for reference in references if reference is not None]
            if not references:
                self.status.setText(tr("No se encontró una geometría en ese punto."))
                return
            reference = self._choose(references, event)
            if reference is not None:
                if manual:
                    self._pick_manual(reference, event)
                else:
                    self._accept(reference)
        except (ValueError, RuntimeError, QgsCsException) as error:
            self.status.setText(tr(str(error)))

    def _reference(self, hit, event, polygon):
        layer, feature = hit.mLayer, hit.mFeature
        reference = Reference.for_part(layer, feature.id())
        if polygon:
            return reference
        crs = self._crs()
        parts = line_parts(reference.geometry(crs))
        click = self._map_point(event, crs)
        point = QgsGeometry.fromPointXY(QgsPointXY(click))
        options = [(QgsGeometry.fromPolylineXY(vertices).distance(point), index)
                   for index, vertices in enumerate(parts) if len(vertices) > 1]
        if not options:
            return None
        _, part = min(options)
        reference = Reference.for_part(layer, feature.id(), part, len(parts))
        if self.picking == "passes":
            locator = PassageLocator(self._headers(crs), self.settings.tolerance)
            reference = reference.at_passage(
                reference.line(crs), Point(click.x(), click.y()), locator, crs,
            )
        return reference

    def _choose(self, references, event):
        if len(references) == 1:
            return references[0]
        menu = QMenu(self)
        choices = {menu.addAction(reference.display_label): reference for reference in references}
        selected = menu.exec(self.canvas.mapToGlobal(event.pos()))
        return choices.get(selected)

    def _accept(self, reference):
        if self.picking == "headers":
            if reference in self.headers:
                self.headers.remove(reference)
            else:
                points = reference.line(self._crs()).points
                if (points[0] - points[-1]).norm() <= EPS:
                    raise ValueError("La cabecera está cerrada. Usa una línea abierta.")
                self.headers.append(reference)
        elif self.picking == "passes":
            self._append_passages((reference,))
        elif self.picking == "target":
            self.target = reference
            self.target_button.setText(tr("Polígono elegido"))
            self.target_button.setToolTip(reference.display_label)
            self.stop_picking()
        elif self.picking == "boundary":
            self.boundary = reference
            self.boundary_button.setText(tr("Límite elegido"))
            self.boundary_button.setToolTip(reference.display_label)
            self.stop_picking()
        self._finish_selection()

    def _append_passages(self, passages):
        for reference in passages:
            self.references.append(reference)
            self.directions.append(None)
            self.visits.append(self.next_visit)
            self.next_visit += 1

    def _finish_selection(self):
        refreshed = self.refresh()
        if self.picking == "passes":
            self.list.setCurrentRow(self._order().index(len(self.references) - 1))
        if refreshed:
            self._selection_status()

    def _selection_status(self):
        self.status.setText(tr("{headers} cabeceras · {passes} pasadas",
                               headers=len(self.headers), passes=len(self.references)))

    def _order(self):
        return passage_order(len(self.references), self.pattern.currentData(), self.stride.value())

    def _passes(self, crs, headers=None):
        locator = PassageLocator(self._headers(crs) if headers is None else headers, self.settings.tolerance)
        passages = []
        sources = {}
        references = self.references.copy()
        for index in self._order():
            reference, reverse = self.references[index], self.directions[index]
            key = reference.layer_id, reference.fid, reference.part
            if key not in sources:
                sources[key] = reference.full_line(crs)
            guide = sources[key]
            reference = reference.resolve_passage(guide, locator, crs)
            references[index] = reference
            source = None
            if reference.span:
                source = SourceRange(key, guide, *reference.span)
                guide = Line(guide.slice(*reference.span))
            passages.append(Passage(reference.identifier, guide, reverse, source))
        self.references[:] = references
        return tuple(passages)

    def _headers(self, crs):
        return tuple((reference.identifier, reference.line(crs)) for reference in self.headers)

    def refresh(self):
        """Redraw the selection. Return False after reporting an error in the status."""
        succeeded = True
        self.head_band.reset(Qgis.GeometryType.Line)
        self.pass_band.reset(Qgis.GeometryType.Line)
        self._clear_labels()
        self.header_count.setText(tr("{count} cabeceras", count=len(self.headers)))
        self._sync_controls()
        row = self.list.currentRow()
        current = self.list.currentItem()
        visit = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        self.list.clear()
        self.orientations = (False,) * len(self.references)
        try:
            if self.headers or self.references:
                crs = self._crs()
                headers = self._headers(crs)
                passages = self._passes(crs, headers)
                lines, self.orientations = orient(passages, Headlands(headers), self.settings.tolerance)
                if self.isVisible():
                    for _, line in headers:
                        self.head_band.addGeometry(as_geometry(line.points), crs, False)
                    for line in lines:
                        self.pass_band.addGeometry(as_geometry(line.points), crs, False)
                        self._arrow(line, crs)
                    self.head_band.updatePosition()
                    self.pass_band.updatePosition()
                    if headers:
                        self.head_band.show()
                    if lines:
                        self.pass_band.show()
                        self._show_labels(passages, lines, crs)
        except (ValueError, RuntimeError, QgsCsException) as error:
            self.status.setText(tr(str(error)))
            succeeded = False
        for index, (base, backwards) in enumerate(zip(self._order(), self.orientations), start=1):
            item = QListWidgetItem(f"{index}. {'◀' if backwards else '▶'}  {self.references[base].display_label}")
            item.setData(Qt.ItemDataRole.UserRole, self.visits[base])
            self.list.addItem(item)
            if self.visits[base] == visit:
                row = index - 1
        if self.references:
            self.list.setCurrentRow(max(0, min(row, len(self.references) - 1)))
        return succeeded

    def _arrow(self, line, crs):
        size = min(7.0, line.length / 6)
        tip = line.point(line.length * 0.5)
        delta = tip - line.point(line.length * 0.5 - size)
        if delta.norm() > 0:
            direction = delta * (size / delta.norm())
            base = tip - direction
            wings = direction.left() * 0.45
            self.pass_band.addGeometry(as_geometry((base + wings, tip, base - wings)), crs, False)

    def _show_labels(self, passages, lines, crs):
        canvas_crs = self.canvas.mapSettings().destinationCrs()
        transform = QgsCoordinateTransform(crs, canvas_crs, self.project) if crs != canvas_crs else None
        for geometry, number in passage_labels(passages, [line.points for line in lines]):
            if transform is not None and geometry.transform(transform) != Qgis.GeometryOperationResult.Success:
                continue
            label = PassageLabel(self.canvas, geometry, number)
            label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.preview_labels.append(label)
        first = lines[0].points[0]
        point = QgsPointXY(first.x, first.y)
        if transform is not None:
            point = transform.transform(point)
        self.start_marker = StartMarker(self.canvas, point, self.directions[0] is not None)

    def _clear_labels(self):
        for label in self.preview_labels:
            self.canvas.scene().removeItem(label)
        self.preview_labels.clear()
        if self.start_marker is not None:
            self.canvas.scene().removeItem(self.start_marker)
            self.start_marker = None

    def remove_header(self):
        if self.headers:
            self.headers.pop()
            self.refresh()

    def clear_boundary(self):
        self.boundary = None
        self.boundary_button.setText(tr("Elegir límite"))
        self.boundary_button.setToolTip("")

    def clear_target(self):
        self.target = None
        self.target_button.setText(tr("Elegir polígono"))
        self.target_button.setToolTip("")

    def remove_passage(self):
        row = self.list.currentRow()
        if row >= 0:
            index = self._order()[row]
            self.references.pop(index)
            self.directions.pop(index)
            visit = self.visits.pop(index)
            self.adjustments = {pair: value for pair, value in self.adjustments.items() if visit not in pair}
            self.refresh()

    def move(self, offset):
        source = self.list.currentRow()
        target = source + offset
        if source < 0 or not 0 <= target < len(self.references):
            return
        order = self._order()
        for collection in (self.references, self.directions, self.visits):
            collection[:] = [collection[index] for index in order]
            collection[source], collection[target] = collection[target], collection[source]
        with QSignalBlocker(self.pattern):
            self.pattern.setCurrentIndex(0)
        self.refresh()
        self.list.setCurrentRow(target)

    def invert(self):
        index = self.list.currentRow()
        if index >= 0:
            self.directions[self._order()[index]] = not self.orientations[index]
            self.refresh()

    def _overrides(self):
        visits = [self.visits[index] for index in self._order()]
        return {index: self.adjustments[pair] for index, pair in enumerate(pairwise(visits))
                if pair in self.adjustments}

    def _clear_manual(self):
        self.manual_header = None
        self.manual_head_band.reset(Qgis.GeometryType.Line)

    def start_manual(self):
        if self.task is None:
            self.start_picking("manual_header")

    def _pick_manual(self, reference, event):
        crs = self._crs()
        click = self._map_point(event, crs)
        point = Point(click.x(), click.y())
        line = reference.line(crs)
        if self.picking == "manual_header":
            self.manual_header = (reference, line, point)
            self.manual_head_band.setToGeometry(as_geometry(line.points), crs)
            self.start_picking("manual_guide")
            return
        header, headland, head_pick = self.manual_header
        if reference == header:
            raise ValueError("Elige una pasada diferente de la cabecera.")
        self.stop_picking()
        self._generate_manual(headland, head_pick, line, point, crs)

    def _generate_manual(self, headland, head_pick, guide, guide_pick, crs):
        dialog = QDialog(self)
        dialog.setLocale(self.locale())
        dialog.setWindowTitle(tr("QBotaHelp manual"))
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        direction = QComboBox()
        direction.addItems([tr("Cabecera → pasada"), tr("Pasada → cabecera")])
        form.addRow(tr("Sentido"), direction)
        layout.addLayout(form)
        choice = self._junction_fields(layout, tr("Empalme"), JunctionOverride())
        error = QLabel()
        error.setWordWrap(True)
        error.hide()
        layout.addWidget(error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Generar empalme"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancelar"))
        layout.addWidget(buttons)

        def generate():
            override = choice()
            mode = "BOTA" if self.mode.currentData() == "BOTA" and override.kind != "fillet" else "Simple"
            settings = replace(self.settings, mode=mode)
            toward_headland = direction.currentIndex() == 1
            try:
                target = self.target.geometry(crs) if self.target and (mode == "BOTA" or override.kind == "bota3") else None
                boundary = self.boundary.geometry(crs) if self.boundary else None
                points, connection, angle, missing = manual_connection(
                    headland, head_pick, guide, guide_pick, settings, override, toward_headland, target, boundary,
                )
                layer = publish_manual(points, connection, angle, missing, self.profiles.active, toward_headland, crs)
            except (ValueError, RuntimeError, QgsCsException) as failure:
                error.setText(tr(str(failure)))
                error.show()
                return
            message = tr("Empalme añadido a {layer}.", layer=layer.name())
            if connection.guide_clearance is not None and connection.guide_clearance > settings.guide_clearance:
                message += " " + tr("Seguridad de la línea guía aplicada: {margin:.3f} m.", margin=connection.guide_clearance)
            if missing:
                message += " " + tr("Cobertura pendiente: {area:.2f} m².", area=missing)
            self.status.setText(message)
            dialog.accept()

        buttons.accepted.connect(generate)
        buttons.rejected.connect(dialog.reject)
        if not dialog.exec():
            self.status.setText(tr("QBotaHelp manual cancelado."))

    def _sync_controls(self):
        mode = self.mode.currentData()
        loop = mode == "Lazo"
        opening = self.opening.currentData()
        shape = self.loop_shape.currentData()
        expanded = self.advanced.isChecked()
        openings = loop and expanded and shape != "u"
        custom = openings and opening != "auto"
        for widget in (self.loop_position, self.loop_straight, self.advanced):
            self.maneuver_form.setRowVisible(widget, loop)
        for widget in (self.loop_shape, self.loop_cut):
            self.maneuver_form.setRowVisible(widget, loop and expanded)
        # A closed section still applies its values, so its title tells when they are not the defaults.
        changed = shape != "auto" or self.loop_cut.value() != LOOP_CUT or opening != "auto"
        self.advanced.setText(tr("Avanzado (modificado)" if changed else "Avanzado"))
        self.advanced.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.maneuver_form.setRowVisible(self.opening, openings)
        supported = self.loop_position.currentData()
        self.maneuver_form.setRowVisible(self.turn_fallback, mode == "Simple")
        self.maneuver_form.labelForField(self.loop_cut).setText(tr("Recorte mín. A (m)" if supported else "Recorte A (m)"))
        for widget in (self.loop_entry, self.loop_exit, self.opening_help):
            self.maneuver_form.setRowVisible(widget, custom)
        from_passes = opening == "passes"
        self.opening_help.setText(
            tr("Distancia extra por fuera de cada pasada."
               if from_passes else "Ambas distancias se miden desde el eje de la pasada que llega a la cabecera.")
        )
        self.order_form.setRowVisible(self.stride, self.pattern.currentData() == "stride")
        coverage = not loop and (
            mode == "BOTA" or any(turn.forces_bota for turn in self._overrides().values())
        )
        self.area_form.setRowVisible(self.coverage_row, coverage)
        self.adjust_button.setEnabled(not loop and len(self.references) > 1 and self.task is None)

    def adjust_turn(self):
        if len(self.visits) < 2 or self.mode.currentData() == "Lazo":
            return
        index = max(0, min(self.list.currentRow(), len(self.visits) - 2))
        pair = tuple(self.visits[base] for base in self._order()[index:index + 2])
        current = self.adjustments.get(pair, TurnOverride())
        dialog = QDialog(self)
        dialog.setLocale(self.locale())
        dialog.setWindowTitle(tr("Empalmes del salto {first} → {last}", first=index + 1, last=index + 2))
        layout = QVBoxLayout(dialog)
        departure = self._junction_fields(
            layout, tr("Pasada {number} → cabecera", number=index + 1), current.departure,
            radius_label="Radio de entrada en la cabecera (m)",
        )
        arrival = self._junction_fields(
            layout, tr("Cabecera → pasada {number}", number=index + 2), current.arrival,
            radius_label="Radio de salida de la cabecera (m)",
        )
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Aplicar y recalcular"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not dialog.exec():
            return
        update = TurnOverride(departure(), arrival())
        try:
            update.departure.validate(self.settings.minimum)
            update.arrival.validate(self.settings.minimum)
        except ValueError as error:
            self.status.setText(tr(str(error)))
            return
        if update == TurnOverride():
            self.adjustments.pop(pair, None)
        else:
            self.adjustments[pair] = update
        self._sync_controls()
        self.run()

    def _junction_fields(self, layout, label, current, *, radius_label="Radio de giro en el empalme (m)"):
        layout.addWidget(QLabel(label))
        form = QFormLayout()
        kind = QComboBox()
        for display, key in (("Automático", "auto"), ("Giro simple", "fillet"), ("BOTA", "bota3")):
            kind.addItem(tr(display), key)
        kind.setCurrentIndex(kind.findData(current.kind))
        initial = current.bota_radius if current.kind == "bota3" else current.botafillet_radius
        radius = number_field(initial or 0)
        radius.setSpecialValueText(tr("Automático"))
        radius.setToolTip(tr("En Giro simple ajusta el empalme. En BOTA ajusta el arco principal."))
        fillet = number_field((current.radius or 0) if current.kind == "bota3" else 0)
        fillet.setSpecialValueText(tr("Automático"))

        def sync_fillet():
            form.setRowVisible(fillet, kind.currentData() == "bota3")

        form.addRow(tr("Tipo"), kind)
        form.addRow(tr(radius_label), radius)
        form.addRow(tr("Radio de concordancia de BOTA (m)"), fillet)
        kind.currentIndexChanged.connect(sync_fillet)
        sync_fillet()
        layout.addLayout(form)

        def choice():
            key = kind.currentData()
            value = radius.value() or None
            if key == "bota3":
                return JunctionOverride(key, radius=fillet.value() or None, turn_radius=value)
            if key == "fillet":
                return JunctionOverride(key, radius=value)
            return JunctionOverride(automatic_radius=value)

        return choice

    def clear(self):
        self.stop_picking()
        self._detach_task()
        self.headers.clear()
        self.references.clear()
        self.directions.clear()
        self.visits.clear()
        self.adjustments.clear()
        self.next_visit = 0
        with QSignalBlocker(self.pattern), QSignalBlocker(self.stride):
            self.pattern.setCurrentIndex(0)
            self.stride.setValue(1)
        self.clear_target()
        self.clear_boundary()
        self.refresh()
        self.status.setText(tr("Marca las cabeceras y las pasadas en el mapa."))

    def project_cleared(self):
        self.working_crs = None
        self.crs_button.setText(tr("CRS del proyecto"))
        self.clear()

    def _busy(self, active):
        for widget in self.body.findChildren(QWidget):
            if isinstance(widget, (QAbstractButton, QAbstractSpinBox, QComboBox, QListWidget)):
                widget.setEnabled(not active or widget is self.cancel_button)
        self.progress.setVisible(active)
        self.cancel_button.setVisible(active)
        self._sync_controls()

    def run(self):
        if self.task is not None:
            return
        self.stop_picking()
        try:
            crs = self._crs()
            if not self.references:
                raise ValueError("Marca al menos una pasada.")
            if self.directions[0] is None:
                raise ValueError("Marca el extremo inicial de la primera pasada.")
            machine = self.profiles.active
            mode = self.mode.currentData()
            opening = self.opening.currentData()
            openings = (self.loop_entry.value(), self.loop_exit.value()) if opening != "auto" else None
            settings = replace(self.settings, mode=mode, loop_cut=self.loop_cut.value(), loop_openings=openings,
                               loop_on_headland=self.loop_position.currentData(),
                               loop_openings_from_passes=opening == "passes", loop_openings_by_headland=True,
                               loop_shape=self.loop_shape.currentData(), loop_straight=self.loop_straight.value(),
                               turn_fallback=self.turn_fallback.isChecked(),
                               verify_vertices=self.verify_vertices.isChecked())
            overrides = {} if mode == "Lazo" else self._overrides()
            forced_bota = any(turn.forces_bota for turn in overrides.values())
            try:
                settings.validate(forced_bota)
            except ValueError as error:
                raise ValueError(tr("{error} Abre Configurar parámetros para ajustarlos.", error=tr(str(error)))) from error
            measure = mode == "BOTA" or forced_bota
            target = self.target.geometry(crs) if measure and self.target else None
            boundary = self.boundary.geometry(crs) if self.boundary else None
            headers = self._headers(crs)
            self.task = GenerationTask(self._passes(crs, headers), headers, settings, target, boundary,
                                       lambda result, error: self.finished(result, error, machine, settings.mode, crs),
                                       overrides)
            self.task.progressChanged.connect(lambda progress: self.progress.setValue(int(progress)))
            self._busy(True)
            self.progress.setValue(0)
            self.status.setText(tr("Calculando el recorrido…"))
            QgsApplication.taskManager().addTask(self.task)
        except (ValueError, RuntimeError, QgsCsException) as error:
            self._detach_task()
            self.status.setText(tr(str(error)))

    def cancel(self):
        if self.task is not None:
            self.task.cancel()
            self.status.setText(tr("Cancelando el cálculo…"))

    def finished(self, result, error, machine, mode, crs):
        self.task = None
        self._busy(False)
        if result is None:
            self.status.setText(tr(error or "Cálculo cancelado."))
            return
        try:
            publish(result, machine, mode, crs)
            log_result(result, machine, mode, crs)
        except (ValueError, RuntimeError) as publication_error:
            self.status.setText(tr(str(publication_error)))
            return
        solved = sum(maneuver is not None for maneuver in result.maneuvers)
        pending = len(result.maneuvers) - solved
        passages_text = tr("pasada" if len(result.passes) == 1 else "pasadas")
        turns_text = tr("maniobra" if solved == 1 else "maniobras")
        pending_text = tr("salto pendiente" if pending == 1 else "saltos pendientes")
        message = f"{len(result.passes)} {passages_text} · {solved} {turns_text} · {pending} {pending_text}."
        if pending:
            message += " " + tr("Consulta los motivos en el registro de QGIS, pestaña QBotaHelp.")
        if result.long_cuts:
            message += " " + tr("Giros con recorte largo: {count}. Consulta la capa Recortes largos.",
                                count=len(result.long_cuts))
        if result.bent_straights:
            message += " " + tr("Rectas sobre un tramo curvo de la pasada: {count}. Consulta el registro de QGIS.",
                                count=len(result.bent_straights))
        vertex_warnings = sum(bool(turn and turn.vertex_reasons) for turn in result.maneuvers)
        if vertex_warnings:
            message += " " + tr("Maniobras con excepciones de vértices ({count}). Consulta la capa Maniobras.",
                                count=vertex_warnings)
        if result.percent is not None:
            if result.remaining_area > 0:
                percent = f"{result.percent:.4f} %"
                if percent == "100.0000 %":
                    percent = "< 100 %"
                area = f"{result.remaining_area:,.2f}" if result.remaining_area >= 0.01 else "< 0.01"
                message += " " + tr("Cobertura de las pasadas en los giros {percent} · {area} m² pendientes.",
                                    percent=percent, area=area)
            else:
                message += " " + tr("Cobertura completa en los giros evaluados.")
        elif mode == "BOTA":
            message += " " + tr("Sin región de giro para evaluar.")
        if mode == "Lazo":
            different = sum(
                any(abs(requested - actual) > 0.05 for requested, actual in zip(
                    turn.loop_openings, turn.actual_loop_openings,
                ))
                for turn in result.maneuvers if turn and turn.loop_openings
            )
            if different:
                message += " " + tr("Abertura distinta de la pedida en {count} de los giros. Consulta Maniobras.",
                                    count=different)
        self.status.setText(message)
        self.head_band.hide()
        self.pass_band.hide()
        self._clear_labels()

    def _detach_task(self):
        if self.task is not None:
            self.task.callback = None
            self.task.cancel()
            self.task = None
        self._busy(False)

    def dispose(self):
        self._detach_task()
        self.stop_picking()
        self.project.cleared.disconnect(self.project_cleared)
        self._clear_labels()
        for band in (self.head_band, self.pass_band, self.manual_head_band, self.picker.stroke_band):
            self.canvas.scene().removeItem(band)


class QBotaHelpPlugin:
    """Register QGIS actions and create the dock when the user opens it."""

    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.manual_action = None
        self.panel = None

    def initGui(self):
        load_language()
        icon = QIcon(str(Path(__file__).with_name("icon.png")))
        self.action = QAction(icon, "QBotaHelp", self.iface.mainWindow())
        self.action.triggered.connect(self.open)
        self.iface.addPluginToVectorMenu("QBotaHelp", self.action)
        self.iface.addToolBarIcon(self.action)
        self.manual_action = QAction(tr("QBotaHelp manual"), self.iface.mainWindow())
        self.manual_action.triggered.connect(self.open_manual)
        self.iface.addPluginToVectorMenu("QBotaHelp", self.manual_action)

    def open(self):
        if self.panel is None:
            self.panel = Panel(self.iface, self._retranslate_actions)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panel)
        self.panel.show()
        self.panel.raise_()

    def _retranslate_actions(self):
        self.manual_action.setText(tr("QBotaHelp manual"))

    def open_manual(self):
        self.open()
        self.panel.start_manual()

    def unload(self):
        if self.action is not None:
            self.iface.removePluginVectorMenu("QBotaHelp", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
        if self.manual_action is not None:
            self.iface.removePluginVectorMenu("QBotaHelp", self.manual_action)
            self.manual_action.deleteLater()
        if self.panel is not None:
            self.panel.dispose()
            self.iface.removeDockWidget(self.panel)
            self.panel.deleteLater()
