"""Copy QGIS inputs into a task and publish completed results on the GUI thread."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from traceback import format_exc

from qgis.core import (
    Qgis,
    QgsAbstractGeometry,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureRequest,
    QgsField,
    QgsFillSymbol,
    QgsGeometry,
    QgsLabelLineSettings,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsMessageLog,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProject,
    QgsTask,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor, QFont

from . import en, pt_br
from .geometry import EPS, Line, Point
from .i18n import language, tr
from .labels import passage_labels
from .loop import opening_order
from .planner import Cancelled, as_geometry, generate, route_sections

REASONS = {
    "sin_cabecera": "Sin cabecera común",
    "cabecera_ambigua": "Conexión de cabecera ambigua",
    "giro_inviable": "El giro no cabe con estos parámetros",
    "lazo_cabecera": "El lazo no se puede apoyar en la cabecera con estos parámetros",
    "lazo_inviable": "El lazo no cabe junto a la cabecera con el radio de la máquina",
    "recorte_excesivo": "El giro no cabe aunque se recorten mucho las pasadas",
    "borde_paralelo": "El borde es casi paralelo a las pasadas",
    "cruza_pasada": "El giro cruza una de las dos pasadas",
    "cruza_cabecera": "El giro cruza otra cabecera seleccionada",
    "u_inviable": "La U no cabe entre estas pasadas. Salta pasadas o usa Lazo-Lámpara",
    "recorte_menor": "El giro recortaría menos que el recorte mínimo A",
    "recorte_lazo": "El recorte del lazo agota una de las pasadas",
    "cabecera_sin_espacio": "El redondeo de la cabecera no cabe con el radio mínimo y la tolerancia configurados",
    "ajuste_inviable": "El tipo o radio elegido para el empalme no cabe",
    "fuera_del_limite": "El giro sale del límite de circulación",
    "recortes_incompatibles": "Los giros se superponen en la pasada",
}
ADVICE = {
    "sin_cabecera": "Marca una cabecera que una los extremos de las dos pasadas, o une las cabeceras en la esquina.",
    "cabecera_ambigua": "Deja seleccionada una sola cabecera entre las dos pasadas.",
    "borde_paralelo": "Cambia el orden de las pasadas o resuelve este giro con QBotaHelp manual.",
    "cruza_cabecera": "Une las cabeceras en la esquina o resuelve este giro con QBotaHelp manual.",
    "u_inviable": "Salta pasadas o elige la forma de giro Automática.",
    "cabecera_sin_espacio": "Suaviza la cabecera en este punto o aumenta la tolerancia.",
    "ajuste_inviable": "Cambia el ajuste de este empalme o vuelve a Automático.",
    "fuera_del_limite": "Amplía el límite de circulación o reduce el radio de giro.",
    "recortes_incompatibles": "La pasada es demasiado corta para los dos giros. Cambia el orden o quítala.",
}
DEFAULT_ADVICE = "Salta pasadas para separarlas, reduce el radio de giro o usa QBotaHelp manual."


@dataclass(frozen=True, slots=True)
class Reference:
    """Selection of a QGIS feature part, optionally narrowed to one passage.

    The original click and its CRS allow the span to be recalculated after a
    headland or working CRS change. The stored span uses metre-based stations.
    """

    layer_id: str
    fid: int
    part: int
    label: str
    span: tuple[float, float] | None = None
    span_crs: QgsCoordinateReferenceSystem | None = None
    picked_point: Point | None = field(default=None, compare=False)
    picked_crs: QgsCoordinateReferenceSystem | None = field(default=None, compare=False)

    @classmethod
    def for_part(cls, layer, fid, part=0, part_count=1):
        label = f"{layer.name()} · {fid}"
        if part_count > 1:
            label += f" · tramo {part + 1}"
        return cls(layer.id(), fid, part, label)

    def at_passage(self, guide, point, locator, crs):
        reference = replace(self, picked_point=point, picked_crs=crs)
        return reference.resolve_passage(guide, locator, crs)

    def resolve_passage(self, guide, locator, crs):
        point = self.picked_point
        if point is None:
            if self.span and self.span_crs != crs:
                original = self.line(crs)
                point = original.point(original.length / 2)
            else:
                point = guide.point(sum(self.span) / 2 if self.span else guide.length / 2)
        elif self.picked_crs != crs:
            transform = QgsCoordinateTransform(self.picked_crs, crs, QgsProject.instance())
            converted = transform.transform(QgsPointXY(point.x, point.y))
            point = Point(converted.x(), converted.y())
        span = locator.span(guide, point)
        label = self.label.rsplit(" · ", 1)[0] if self.span else self.label
        if span is not None:
            label = f"{label} · {span[0]:.0f}–{span[1]:.0f} m"
        return replace(self, span=span, span_crs=crs if span else None, label=label,
                       picked_point=self.picked_point or point, picked_crs=self.picked_crs or crs)

    @property
    def identifier(self):
        identifier = f"{self.layer_id}/{self.fid}/{self.part + 1}"
        if self.span:
            identifier += f"@{self.span[0]:.3f}-{self.span[1]:.3f}"
        return identifier

    @property
    def display_label(self):
        tag = f" · tramo {self.part + 1}"
        prefix, separator, suffix = self.label.rpartition(tag)
        if separator and (not suffix or suffix.startswith(" · ")):
            return f"{prefix} · {tr('tramo {number}', number=self.part + 1)}{suffix}"
        return self.label

    def geometry(self, crs):
        project = QgsProject.instance()
        layer = project.mapLayer(self.layer_id)
        if layer is None:
            raise ValueError(tr("La capa de {label} ya no está en el proyecto.", label=self.display_label))
        feature = layer.getFeature(self.fid)
        if not feature.isValid() or not feature.hasGeometry():
            raise ValueError(tr("La geometría de {label} ya no está disponible.", label=self.display_label))
        return geometry_in_crs(feature.geometry(), layer.crs(), crs, project, self.display_label)

    def full_line(self, crs):
        parts = line_parts(self.geometry(crs))
        if self.part >= len(parts):
            raise ValueError(tr("El tramo de {label} ya no existe.", label=self.display_label))
        return Line(Point(vertex.x(), vertex.y()) for vertex in parts[self.part])

    def line(self, crs):
        source_crs = self.span_crs if self.span else crs
        line = self.full_line(source_crs)
        if not self.span:
            return line
        start, end = self.span
        if end > line.length + EPS:
            raise ValueError(tr("El tramo de {label} cambió. Vuelve a seleccionarlo.", label=self.display_label))
        points = line.slice(start, end)
        if source_crs != crs:
            transform = QgsCoordinateTransform(source_crs, crs, QgsProject.instance())
            vertices = (transform.transform(QgsPointXY(point.x, point.y)) for point in points)
            points = (Point(vertex.x(), vertex.y()) for vertex in vertices)
        return Line(points)


def line_parts(geometry):
    if geometry.requiresConversionToStraightSegments():
        geometry.convertToStraightSegment(0.01, QgsAbstractGeometry.SegmentationToleranceType.MaximumDifference)
    if QgsWkbTypes.isMultiType(geometry.wkbType()):
        return geometry.asMultiPolyline()
    return [geometry.asPolyline()]


def geometry_in_crs(geometry, source, destination, project, label):
    if source != destination:
        transform = QgsCoordinateTransform(source, destination, project)
        if geometry.transform(transform) != Qgis.GeometryOperationResult.Success:
            raise ValueError(tr("No se pudo reproyectar {label}.", label=label))
    return geometry


def swipe_passages(stroke, layers, crs, headers, tolerance):
    """Find crossed passages in order along a stroke in the working CRS."""
    project = QgsProject.instance()
    bounds = stroke.boundingBox()
    head_parts = {(header.layer_id, header.fid, header.part) for header, _ in headers}
    locator = PassageLocator(((header.identifier, line) for header, line in headers), tolerance)
    engine = QgsGeometry.createGeometryEngine(stroke.constGet())
    engine.prepareGeometry()
    encounters = []
    for layer in layers:
        transform = QgsCoordinateTransform(crs, layer.crs(), project)
        request = QgsFeatureRequest().setFilterRect(transform.transformBoundingBox(bounds)).setNoAttributes()
        for feature in layer.getFeatures(request):
            if not feature.hasGeometry():
                continue
            geometry = geometry_in_crs(feature.geometry(), layer.crs(), crs, project, layer.name())
            parts = line_parts(geometry)
            for part, vertices in enumerate(parts):
                if len(vertices) < 2 or (layer.id(), feature.id(), part) in head_parts:
                    continue
                path = QgsGeometry.fromPolylineXY(vertices)
                if not engine.intersects(path.constGet()):
                    continue
                overlap = stroke.intersection(path)
                if overlap.lastError():
                    raise ValueError(tr("No se pudo seleccionar sobre {layer}.", layer=layer.name()))
                guide = Line(Point(vertex.x(), vertex.y()) for vertex in vertices)
                reference = Reference.for_part(layer, feature.id(), part, len(parts))
                for vertex in overlap.vertices():
                    point = QgsPointXY(vertex.x(), vertex.y())
                    station = stroke.lineLocatePoint(QgsGeometry.fromPointXY(point))
                    passage = reference.at_passage(guide, Point(point.x(), point.y()), locator, crs)
                    encounters.append((station, passage))
    ordered = {}
    for _, reference in sorted(encounters, key=lambda encounter: encounter[0]):
        ordered.setdefault(reference.identifier, reference)
    return tuple(ordered.values())


class PassageLocator:
    """Find passage sections on the source lines using the current headlands."""

    def __init__(self, headers, tolerance):
        sections = [as_geometry(header.points) for _, header in headers]
        self.axes = QgsGeometry.unaryUnion(sections) if sections else None
        self.corridor = QgsGeometry.unaryUnion([section.buffer(tolerance, 8) for section in sections]) if (
            sections and tolerance
        ) else self.axes
        self.axes_engine = self._prepare(self.axes)
        self.corridor_engine = self.axes_engine if self.corridor is self.axes else self._prepare(self.corridor)

    @staticmethod
    def _prepare(geometry):
        if geometry is None:
            return None
        if geometry.isEmpty() or geometry.lastError():
            raise ValueError("No se pudo localizar el contacto con las cabeceras seleccionadas.")
        engine = QgsGeometry.createGeometryEngine(geometry.constGet())
        engine.prepareGeometry()
        return engine

    @staticmethod
    def _contacts(line, geometry, engine):
        for segment in line.segments:
            piece = as_geometry((segment.start, segment.point(segment.length)))
            if not engine.intersects(piece.constGet()):
                continue
            overlap = piece.intersection(geometry)
            if overlap.lastError():
                raise ValueError("No se pudo delimitar la pasada en la cabecera.")
            for component in overlap.asGeometryCollection() or [overlap]:
                distances = [segment.projection(Point(vertex.x(), vertex.y())) for vertex in component.vertices()]
                if distances:
                    yield (segment.station + max(0.0, min(distances)),
                           segment.station + min(segment.length, max(distances)))

    def span(self, line, click):
        if self.corridor_engine is None:
            return None
        intervals = []
        for start, end in sorted(self._contacts(line, self.corridor, self.corridor_engine)):
            if intervals and start <= intervals[-1][1] + EPS:
                intervals[-1] = (intervals[-1][0], max(end, intervals[-1][1]))
            else:
                intervals.append((start, end))
        if not any(start > EPS and end < line.length - EPS for start, end in intervals):
            return None

        crossings, overlaps = [], []
        if self.axes is not self.corridor:
            for start, end in self._contacts(line, self.axes, self.axes_engine):
                if end - start <= EPS:
                    crossings.append(start)
                else:
                    overlaps.append((start, end))
            crossings.sort()
        station, _ = line.locate(click)
        before = 0.0
        for start, end in intervals:
            first = bisect_left(crossings, start - EPS)
            last = bisect_right(crossings, end + EPS)
            follows_axis = any(lo < end - EPS and hi > start + EPS for lo, hi in overlaps)
            contact_start, contact_end = start, end
            if first < last and not follows_axis:
                contact_start, contact_end = crossings[first], crossings[last - 1]
            elif (self.axes is not self.corridor and not follows_axis
                  and (start <= EPS or end >= line.length - EPS
                       or line.heading(start, True).dot(line.heading(end, False)) >= -EPS)):
                # Mere proximity is not a break. A guide can still turn back inside the corridor.
                continue
            if station < start:
                return before, contact_start
            if station <= end and end - start > EPS:
                return (contact_start, contact_end) if contact_end - contact_start > EPS else (start, end)
            before = contact_end
        return (before, line.length) if before > EPS and before < line.length - EPS else None


def passage_span(line, click, headers, tolerance):
    """Locate the station interval of the passage under the click, if bounded."""
    return PassageLocator(headers, tolerance).span(line, click)


class GenerationTask(QgsTask):
    """Run route planning in a worker and notify the panel on the main thread.

    The task copies optional polygons as WKB and reconstructs them in the worker.
    The completion callback receives ``(result, error)``. Both are None on
    cancellation without an error.
    """

    def __init__(self, passages, headers, settings, target, boundary, callback, overrides=None):
        super().__init__(tr("QBotaHelp · Generar recorrido"), QgsTask.Flag.CanCancel)
        self.inputs = (passages, headers, settings)
        self.target_wkb = bytes(target.asWkb()) if target is not None else None
        self.boundary_wkb = bytes(boundary.asWkb()) if boundary is not None else None
        self.callback = callback
        self.overrides = dict(overrides or {})
        self.result = None
        self.error = None

    def run(self):
        try:
            target = self._geometry(self.target_wkb)
            boundary = self._geometry(self.boundary_wkb)
            self.result = generate(*self.inputs, target, boundary, self.isCanceled, self.setProgress, self.overrides)
            return not self.isCanceled()
        except Cancelled:
            return False
        except Exception as error:  # noqa: BLE001 - Python exceptions cannot escape a QgsTask.
            # Only ValueError carries a message written for the user.
            self.error = (str(error) if isinstance(error, ValueError) else "") or tr(
                "Error interno ({name}). Consulta el registro de QGIS, pestaña QBotaHelp.", name=type(error).__name__)
            QgsMessageLog.logMessage(format_exc(), "QBotaHelp", Qgis.MessageLevel.Critical)
            return False

    def finished(self, successful):
        if self.callback is not None:
            self.callback(self.result if successful else None, self.error)

    @staticmethod
    def _geometry(wkb):
        if wkb is None:
            return None
        geometry = QgsGeometry()
        geometry.fromWkb(wkb)
        if geometry.isNull():
            raise ValueError("No se pudo leer el polígono seleccionado.")
        return geometry


TEXT = QMetaType.Type.QString
INTEGER = QMetaType.Type.Int
NUMBER = QMetaType.Type.Double
SPANISH_FIELD_ALIASES = {
    "radio_fijo": "Radio BOTA3 hacia la cabecera (m)",
    "radio_variable": "Radio BOTA3 desde la cabecera (m)",
    "vertices_fuera_rango": "Separaciones fuera de rango",
    "motivo_vertices": "Observaciones de vértices",
    "recorte_salida_m": "Recorte de salida (m)",
    "detalle": "Detalle",
}


def _layer(name, geometry_type, crs, fields, rows, symbol, *, editable=False):
    name = tr(name)
    layer = QgsVectorLayer(geometry_type, name, "memory")
    if not layer.isValid():
        raise ValueError(tr("No se pudo crear la capa {name}.", name=name))
    layer.setCrs(crs)
    provider = layer.dataProvider()
    if not provider.addAttributes([QgsField(field, kind) for field, kind in fields]):
        raise ValueError(tr("No se pudieron crear los campos de {name}.", name=name))
    layer.updateFields()
    aliases = {"pt_BR": pt_br.FIELD_ALIASES, "en": en.FIELD_ALIASES}.get(language(), SPANISH_FIELD_ALIASES)
    for index, (field_name, _) in enumerate(fields):
        if field_name in aliases:
            layer.setFieldAlias(index, aliases[field_name])
    features = []
    for geometry, attributes in rows:
        feature = QgsFeature(layer.fields())
        feature.setGeometry(geometry)
        feature.setAttributes(attributes)
        features.append(feature)
    if features and not provider.addFeatures(features)[0]:
        raise ValueError(tr("No se pudieron escribir los resultados de {name}.", name=name))
    layer.updateExtents()
    layer.renderer().setSymbol(symbol)
    layer.setCustomProperty("iturn/result", True)
    layer.setReadOnly(not editable)
    return layer


def _passage_number_layer(result, crs):
    rows = [(geometry, [label]) for geometry, label in passage_labels(result.passes, result.geometries)]
    layer = _layer("Números de pasada", "LineString", crs, [("numero", TEXT)], rows,
                   QgsLineSymbol.createSimple({"line_color": "0,0,0,0"}))
    settings = QgsPalLayerSettings()
    settings.fieldName = "numero"
    settings.placement = Qgis.LabelPlacement.Line
    line_settings = QgsLabelLineSettings()
    line_settings.setPlacementFlags(Qgis.LabelLinePlacementFlag.OnLine)
    settings.setLineSettings(line_settings)
    font = QFont()
    font.setBold(True)
    format_ = QgsTextFormat()
    format_.setFont(font)
    format_.setSize(10)
    format_.setColor(QColor("#123241"))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(0.65)
    buffer.setColor(QColor("white"))
    format_.setBuffer(buffer)
    settings.setFormat(format_)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    return layer


def publish_manual(points, connection, angle, missing, machine, toward_headland, crs):
    """Append a manual junction to a compatible output layer or create that layer."""
    fields = [("maquina", TEXT), ("sentido", TEXT), ("tipo", TEXT), ("angulo", NUMBER),
              ("radio_concord_m", NUMBER), ("radio_bota_m", NUMBER), ("hueco_m2", NUMBER)]
    values = [machine, tr("Pasada → cabecera" if toward_headland else "Cabecera → pasada"),
              "BOTA3" if connection.bota_radius is not None else "BOTAFILLET", round(angle, 3),
              connection.fillet_radius, connection.bota_radius, missing]
    project = QgsProject.instance()
    geometry = as_geometry(points)
    names = [name for name, _ in fields]
    for layer in project.mapLayers().values():
        if (not isinstance(layer, QgsVectorLayer) or not layer.customProperty("iturn/manual", False)
                or layer.customProperty("qbotahelp/language", "es") != language()
                or layer.crs() != crs or layer.fields().names() != names):
            continue
        feature = QgsFeature(layer.fields())
        feature.setGeometry(geometry)
        feature.setAttributes(values)
        if layer.isEditable():
            layer.beginEditCommand(tr("Añadir empalme QBotaHelp"))
            if not layer.addFeature(feature):
                layer.destroyEditCommand()
                raise ValueError("No se pudo agregar el empalme a la capa manual.")
            layer.endEditCommand()
        elif not layer.dataProvider().addFeatures([feature])[0]:
            raise ValueError("No se pudo agregar el empalme a la capa manual.")
        layer.updateExtents()
        layer.triggerRepaint()
        return layer
    layer = _layer("QBotaHelp · Empalmes manuales", "LineString", crs, fields, [(geometry, values)],
                   QgsLineSymbol.createSimple({"line_color": "#b42318", "line_width": "0.8"}), editable=True)
    layer.setCustomProperty("iturn/manual", True)
    layer.setCustomProperty("qbotahelp/language", language())
    project.addMapLayer(layer)
    return layer


def _pending_detail(reason, turn):
    """Explain a missing turn with the maneuvers tried, its measurements and what to change."""
    parts = []
    if any(tried != reason for _, tried in turn.attempts):
        parts.append(tr("Intentos: {attempts}.", attempts="; ".join(
            f"{tr(name)}: {tr(REASONS[tried])}" for name, tried in turn.attempts)))
    parts.append(tr("Separación entre pasadas: {separation:.1f} m. Desfase entre sus extremos: {offset:.1f} m. "
                    "Ángulo con el borde: {angle:.0f}°.",
                    separation=turn.separation, offset=turn.offset, angle=turn.angle))
    if reason not in {"sin_cabecera", "cabecera_ambigua"} and turn.separation < turn.required_separation - EPS:
        parts.append(tr("Simple y la U necesitan al menos {required:.1f} m entre pasadas.",
                        required=turn.required_separation))
    parts.append(tr(ADVICE.get(reason, DEFAULT_ADVICE)))
    return " ".join(parts)


def log_result(result, machine, mode, crs):
    """Write one QGIS log entry per missing turn and per turn with a long cut."""
    context = f"{machine} · {tr('Lazo-Lámpara' if mode == 'Lazo' else mode)}"
    for index, (reason, turn) in enumerate(zip(result.reasons, result.pending), start=1):
        if turn is None:
            continue
        point = result.geometries[index - 1][-1]
        QgsMessageLog.logMessage(tr(
            "{context} · Salto {first} → {last} pendiente en X {x:.2f}, Y {y:.2f} ({crs}). Motivo: {reason}. {detail}",
            context=context, first=index, last=index + 1, x=point.x, y=point.y, crs=crs.authid() or crs.description(),
            reason=tr(REASONS[reason]), detail=_pending_detail(reason, turn),
        ), "QBotaHelp", Qgis.MessageLevel.Warning)
    for index in result.long_cuts:
        turn = result.maneuvers[index]
        QgsMessageLog.logMessage(tr(
            "{context} · Salto {first} → {last}: el giro cabe con un recorte largo, de {departure:.1f} m en la pasada "
            "{first} y {arrival:.1f} m en la pasada {last}.",
            context=context, first=index + 1, last=index + 2, departure=turn.from_trim, arrival=turn.to_trim,
        ), "QBotaHelp", Qgis.MessageLevel.Info)
    for index in result.bent_straights:
        QgsMessageLog.logMessage(tr(
            "{context} · Salto {first} → {last}: la recta antes o después del giro sigue una curva de la pasada.",
            context=context, first=index + 1, last=index + 2,
        ), "QBotaHelp", Qgis.MessageLevel.Warning)


def publish(result, machine, mode, crs):
    """Create and return the temporary output layers for a completed route.

    Call on the main QGIS thread. Each run gets its own layer group. Route and
    maneuver layers use the same finalized turn points from the Result.
    """
    pass_rows = [
        (as_geometry(points), [index, passage.identifier, int(reverse)])
        for index, (passage, reverse, points) in enumerate(
            zip(result.passes, result.orientations, result.geometries), start=1,
        )
    ]
    turn_rows, pending_rows = [], []
    for index, (maneuver, reason) in enumerate(zip(result.maneuvers, result.reasons), start=1):
        if maneuver is None:
            point = result.geometries[index - 1][-1]
            geometry = QgsGeometry.fromPointXY(QgsPointXY(point.x, point.y))
            detail = _pending_detail(reason, result.pending[index - 1]) if result.pending else None
            pending_rows.append((geometry, [index, index + 1, tr(REASONS[reason]), detail]))
        else:
            coverage = result.turn_coverage[index - 1] if result.turn_coverage else None
            loop = maneuver.loop
            empty = (None, None)
            left_right = actual_sides = entry_exit = actual_ends = empty
            loop_name = tr("U" if loop and loop.u_turn else "Lazo-Lámpara")
            if loop and not loop.u_turn:
                side = loop.arcs[0].direction
                requested = maneuver.loop_openings or empty
                left_right = opening_order(requested, side, by_headland=maneuver.loop_openings_by_headland)
                entry_exit = opening_order(left_right, side, by_headland=True)
                actual_sides = loop.openings(maneuver.loop_openings_from_passes)
                actual_ends = opening_order(actual_sides, side, by_headland=True)
            seeding = mode == "Lazo"
            kinds = tuple(loop_name if loop else tr("Trazado existente") if maneuver.source_reused else
                          tr("Sigue la cabecera") if seeding else "BOTA3" if radius is not None else "BOTAFILLET"
                          for radius in (maneuver.fixed_radius, maneuver.variable_radius))
            reference = tr("Desde las pasadas" if maneuver.loop_openings_from_passes else "Desde el eje de salida")
            turn_rows.append((as_geometry(maneuver.points), [
                index, index + 1, "; ".join(maneuver.headlands), maneuver.fixed_radius,
                maneuver.variable_radius, round(maneuver.length, 3),
                round(maneuver.departure_angle, 3), round(maneuver.arrival_angle, 3),
                maneuver.fillet_radius,
                *kinds,
                maneuver.departure_fillet, maneuver.arrival_fillet,
                coverage.percent if coverage else None, coverage.gap_area if coverage else None,
                maneuver.departure_straight, maneuver.arrival_straight, maneuver.headland_shift,
                maneuver.departure_clearance, maneuver.arrival_clearance,
                *left_right, *actual_sides,
                maneuver.from_trim if loop or seeding else None, loop.radius if loop else None,
                tr("Sobre la cabecera" if maneuver.loop_on_headland or not loop else "Final de las pasadas")
                if loop or seeding else None,
                reference if loop and not loop.u_turn else None, maneuver.to_trim if loop or seeding else None,
                *entry_exit, *actual_ends,
                maneuver.vertex_exceptions, ", ".join(tr(reason) for reason in maneuver.vertex_reasons) or None,
            ]))

    layers = [
        _passage_number_layer(result, crs),
        _layer("Saltos pendientes", "Point", crs, [("desde", INTEGER), ("hasta", INTEGER), ("motivo", TEXT),
                                                     ("detalle", TEXT)],
               pending_rows, QgsMarkerSymbol.createSimple({"name": "cross2", "color": "#b42318", "size": "4"})),
        _layer("Recorrido", "LineString", crs, [("desde", INTEGER), ("hasta", INTEGER)],
               ((as_geometry(points), [first, last])
                for first, last, points in route_sections(result.geometries, result.maneuvers)),
               QgsLineSymbol.createSimple({"line_color": "#b42318", "line_width": "0.8"}), editable=True),
        _layer("Maniobras", "LineString", crs,
               [("desde", INTEGER), ("hasta", INTEGER), ("cabeceras", TEXT), ("radio_fijo", NUMBER),
                ("radio_variable", NUMBER), ("longitud_m", NUMBER),
                ("angulo_salida", NUMBER), ("angulo_entrada", NUMBER),
                ("concordancia_m", NUMBER),
                ("tipo_salida", TEXT), ("tipo_entrada", TEXT),
                ("concord_salida_m", NUMBER), ("concord_entrada_m", NUMBER),
                ("cobertura_pct", NUMBER), ("hueco_m2", NUMBER),
                ("recta_salida_m", NUMBER), ("recta_entrada_m", NUMBER), ("ajuste_cabecera_m", NUMBER),
                ("seguridad_salida_m", NUMBER), ("seguridad_entrada_m", NUMBER),
                ("izq_pedida_m", NUMBER), ("der_pedida_m", NUMBER), ("izq_lograda_m", NUMBER),
                ("der_lograda_m", NUMBER), ("recorte_a_m", NUMBER), ("radio_central_m", NUMBER),
                ("ubicacion_lazo", TEXT), ("referencia_abertura", TEXT), ("recorte_entrada_m", NUMBER),
                ("entrada_pedida_m", NUMBER), ("salida_pedida_m", NUMBER),
                ("entrada_lograda_m", NUMBER), ("salida_lograda_m", NUMBER),
                ("vertices_fuera_rango", INTEGER), ("motivo_vertices", TEXT)],
               turn_rows, QgsLineSymbol.createSimple({"line_color": "#d97706", "line_width": "0.8"})),
        _layer("Pasadas", "LineString", crs,
               [("orden", INTEGER), ("origen", TEXT), ("invertida", INTEGER)],
               pass_rows, QgsLineSymbol.createSimple({"line_color": "#0369a1", "line_width": "0.65"})),
    ]
    if result.long_cuts:
        turns = [(index, result.maneuvers[index]) for index in result.long_cuts]
        layers.insert(2, _layer(
            "Recortes largos", "LineString", crs,
            [("desde", INTEGER), ("hasta", INTEGER), ("recorte_salida_m", NUMBER), ("recorte_entrada_m", NUMBER)],
            [(as_geometry(turn.points), [index + 1, index + 2, turn.from_trim, turn.to_trim]) for index, turn in turns],
            QgsLineSymbol.createSimple({"line_color": "#f59e0b", "line_width": "1.6"}),
        ))
    if mode == "BOTA" or result.turn_coverage:
        gap_rows = []
        for index, coverage in enumerate(result.turn_coverage, start=1):
            if coverage is None:
                continue
            for passage, gap in enumerate(coverage.passage_gaps, start=index):
                if gap.isEmpty():
                    continue
                for piece in gap.asGeometryCollection():
                    if piece.area() > EPS and QgsWkbTypes.geometryType(piece.wkbType()) == Qgis.GeometryType.Polygon:
                        piece.convertToMultiType()
                        gap_rows.append((piece, [index, index + 1, passage, piece.area(), coverage.percent]))
        layers.append(_layer(
            "Huecos de cobertura", "MultiPolygon", crs,
            [("desde", INTEGER), ("hasta", INTEGER), ("pasada", INTEGER),
             ("area_m2", NUMBER), ("cobertura_pct", NUMBER)], gap_rows,
            QgsFillSymbol.createSimple({"color": "244,63,94,70", "outline_color": "#be123c", "outline_width": "0.35"}),
        ))

    project = QgsProject.instance()
    root = project.layerTreeRoot()
    mode_label = tr("Lazo-Lámpara" if mode == "Lazo" else mode)
    base_name = f"QBotaHelp · {machine} · {mode_label}"
    existing_names = {group.name() for group in root.findGroups()}
    name = base_name
    number = 2
    while name in existing_names:
        name = f"{base_name} ({number})"
        number += 1
    group = root.insertGroup(0, name)
    group.setCustomProperty("iturn/machine", machine)
    project.addMapLayers(layers, False)
    for layer in layers:
        node = group.addLayer(layer)
        if layer.name() in {tr("Maniobras"), tr("Pasadas")}:
            node.setItemVisibilityChecked(False)
    return layers
