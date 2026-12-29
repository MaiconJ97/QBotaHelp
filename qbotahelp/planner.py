"""Generate and score a selection of work lines as an ordered route."""

from dataclasses import dataclass, replace
from itertools import pairwise, product
from math import atan2, ceil, degrees, isfinite, pi

from qgis.core import Qgis, QgsGeometry, QgsPointXY

from .geometry import (
    ARC_TOLERANCE,
    DEFAULT_VERTEX_SPACING,
    EPS,
    MERGE_TOLERANCE,
    Line,
    Point,
    VertexArc,
    adjust_vertices,
    collapse_contacts,
    densify,
    join_points,
    merge_vertices,
    smooth_headland,
    vertex_groups,
    vertex_spans,
    within_rounded_headland,
)
from .headlands import Headlands, Match
from .loop import (
    HeadlandProfile,
    Loop,
    circle_first_loops,
    compact_axis_loops,
    compact_headland_loop,
    crown_arcs,
    find_loop,
    find_u_turn,
    opening_error,
    points_with_crown_contact,
)
from .turns import (
    BOTA_MAX_STRAIGHT,
    DEFAULT_FILLET_BANDS,
    GUIDE_CLEARANCE,
    FilletBand,
    as_geometry,
    bota_connections,
    botafillet_band,
    junction_angle,
    simple_connections,
    validate_fillet_bands,
)

AREA_TOLERANCE = 0.01
# Share of a gap that may remain for a BOTA to count as closing it.
CLOSED_GAP_SHARE = 0.01
EVALUATION_LIMIT = 2000
# The limit grows with the route so that long selections search each turn as thoroughly as short ones.
EVALUATIONS_PER_TURN = 100
# Below this angle a headland runs alongside the passes and a turn would cut away most of one.
PARALLEL_ANGLE = 12.0
CUT_PRECISION = 0.0001
DEFAULT_LOOP_CUT = 0.5
# Sideways deviation from which the straight before or after a turn is reported as bent.
BENT_STRAIGHT = 0.1
NO_HEADLAND = {"sin_cabecera", "cabecera_ambigua"}


class Cancelled(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Settings:
    """Machine geometry and options for one generation run.

    Linear settings are in metres. A zero arc spacing inherits
    ``vertex_spacing``. ``minimum_vertex_spacing`` also applies to BOTA3
    generation when whole-maneuver verification is disabled.
    """

    mode: str
    minimum: float
    tolerance: float
    width: float = 0.0
    fixed: float = 0.0
    fillet_min: float = 0.0
    fillet_max: float | None = None
    vertex_spacing: float = DEFAULT_VERTEX_SPACING
    fillet_bands: tuple[FilletBand, ...] = DEFAULT_FILLET_BANDS
    loop_cut: float = DEFAULT_LOOP_CUT
    loop_openings: tuple[float, float] | None = None
    loop_on_headland: bool = False
    loop_openings_from_passes: bool = False
    guide_clearance: float = GUIDE_CLEARANCE
    minimum_vertex_spacing: float = 0.0
    loop_openings_by_headland: bool = False
    loop_shape: str = "loop"
    loop_straight: float = 0.0
    turn_fallback: bool = False
    guide_clearance_max: float = 0.0
    bota_turn_vertex_spacing: float = 0.0
    bota_fillet_vertex_spacing: float = 0.0
    verify_vertices: bool = False

    def validate(self, forced_bota=False):
        """Raise ValueError for invalid settings, including forced BOTA3 in Simple mode."""
        values = (self.minimum, self.tolerance, self.width, self.fixed,
                  self.fillet_min, self.fillet_upper)
        if not all(isfinite(value) for value in values) or self.minimum <= 0 or self.tolerance < 0:
            raise ValueError("Indica un radio mínimo positivo y una tolerancia válida.")
        if self.mode not in ("Simple", "BOTA", "Lazo"):
            raise ValueError("Elige el modo Simple, BOTA o Lazo-Lámpara.")
        if not isfinite(self.vertex_spacing) or self.vertex_spacing <= 0:
            raise ValueError("La distancia máxima entre vértices debe ser positiva.")
        if not 0 <= self.minimum_vertex_spacing <= self.vertex_spacing:
            raise ValueError("La distancia mínima entre vértices debe estar entre cero y la máxima.")
        if not all(isfinite(value) and value >= 0 for value in
                   (self.bota_turn_vertex_spacing, self.bota_fillet_vertex_spacing)):
            raise ValueError("Las distancias máximas de los arcos deben ser positivas o usar el máximo compartido.")
        if not isfinite(self.guide_clearance) or self.guide_clearance < 0:
            raise ValueError("La seguridad de la línea guía debe ser mayor o igual a cero.")
        if (not isfinite(self.guide_clearance_max) or self.guide_clearance_max < 0
                or 0 < self.guide_clearance_max < self.guide_clearance):
            raise ValueError("La seguridad máxima debe ser igual o mayor que la inicial, o cero para desactivar el rango.")
        validate_fillet_bands(self.fillet_bands)
        if self.mode == "Lazo":
            if not isfinite(self.loop_cut) or self.loop_cut < 0:
                raise ValueError("El recorte A debe ser positivo o cero.")
            if self.loop_shape not in ("auto", "u", "loop"):
                raise ValueError("Elige la forma de giro Automática, U o Lazo-Lámpara.")
            if not isfinite(self.loop_straight) or self.loop_straight < 0:
                raise ValueError("La recta antes y después del giro debe ser positiva o cero.")
            if self.loop_openings is not None and (len(self.loop_openings) != 2 or any(
                    not isfinite(value) or value < 0 for value in self.loop_openings)):
                raise ValueError("Las aberturas deben ser mayores o iguales a cero.")
        use_bota = self.mode == "BOTA" or forced_bota
        if use_bota and (self.width <= 0 or self.minimum > min(self.fixed, self.fillet_min)):
            raise ValueError("BOTA requiere un ancho positivo y radios válidos, iguales o mayores al mínimo.")
        if use_bota and self.fillet_upper < self.fillet_min:
            raise ValueError("El máximo de concordancia debe ser igual o mayor al mínimo.")

    @property
    def long_cut(self):
        """Cut that deserves a notice, before adding the openings requested for a loop."""
        return max(self.loop_cut if self.mode == "Lazo" else 0.0, 4 * self.minimum + self.width)

    @property
    def has_conflicting_spacing(self):
        """Tell whether an arc limits its vertex spacing below the shared minimum."""
        limits = (self.bota_turn_vertex_spacing, self.bota_fillet_vertex_spacing,
                  *(band.vertex_spacing for band in self.fillet_bands))
        return any(0 < limit < self.minimum_vertex_spacing for limit in limits)

    @property
    def fillet_upper(self):
        return self.fillet_min if self.fillet_max is None else self.fillet_max

    def fillet_radii(self):
        length = self.fillet_upper - self.fillet_min
        if length <= EPS:
            return (self.fillet_upper,)
        step = max(0.5, length / 20)
        intermediate = tuple(self.fillet_upper - i * step for i in range(1, 20) if i * step < length - EPS)
        return (self.fillet_upper, *intermediate, self.fillet_min)

    def extra_guide_clearances(self):
        span = self.guide_clearance_max - self.guide_clearance
        if span <= EPS:
            return ()
        count = min(10, ceil(span / 0.01 - EPS))
        return (*(self.guide_clearance + span * i / count for i in range(1, count)), self.guide_clearance_max)


@dataclass(frozen=True, slots=True)
class SourceRange:
    """Stations on an original layer/feature/part used to recover an existing turn."""

    key: tuple[str, int, int]
    line: Line
    start: float
    end: float


@dataclass(frozen=True, slots=True)
class Passage:
    """One visit to a work line. A ``None`` direction leaves orientation to the planner."""

    identifier: str
    line: Line
    reverse: bool | None = None
    source: SourceRange | None = None


@dataclass(frozen=True, slots=True)
class JunctionOverride:
    """Method and optional radii for one end of a transition."""

    kind: str = "auto"
    radius: float | None = None
    turn_radius: float | None = None
    automatic_radius: float | None = None

    @property
    def botafillet_radius(self):
        return self.automatic_radius if self.automatic_radius is not None else self.radius

    @property
    def bota_radius(self):
        return self.automatic_radius if self.automatic_radius is not None else self.turn_radius

    def validate(self, minimum):
        if self.kind not in {"auto", "fillet", "bota3"}:
            raise ValueError("Tipo de empalme inválido.")
        for value in (self.radius, self.turn_radius, self.automatic_radius):
            if value is not None and (not isfinite(value) or value < minimum):
                raise ValueError("Los radios de cada empalme deben respetar el mínimo de la máquina.")


@dataclass(frozen=True, slots=True)
class TurnOverride:
    departure: JunctionOverride = JunctionOverride()
    arrival: JunctionOverride = JunctionOverride()

    @property
    def forces_bota(self):
        return self.departure.kind == "bota3" or self.arrival.kind == "bota3"


DEFAULT_TURN_OVERRIDE = TurnOverride()


@dataclass(frozen=True, slots=True)
class Maneuver:
    """Selected turn, with trims measured from the ends of the oriented passes.

    ``vertex_arcs`` are ordered along travel and keep the solved circular geometry
    available after sampling. ``vertex_exceptions`` is ``None`` before verification.
    After verification it counts out-of-range consecutive separations.
    """

    points: tuple
    from_trim: float
    to_trim: float
    length: float
    headlands: tuple
    fixed_radius: float | None
    variable_radius: float | None
    departure_angle: float
    arrival_angle: float
    fillet_radius: float | None = None
    departure_fillet: float | None = None
    arrival_fillet: float | None = None
    source_reused: bool = False
    departure_straight: float | None = None
    arrival_straight: float | None = None
    headland_shift: float = 0.0
    loop: Loop | None = None
    loop_openings: tuple[float, float] | None = None
    loop_on_headland: bool = False
    loop_openings_from_passes: bool = False
    loop_openings_by_headland: bool = False
    departure_clearance: float | None = None
    arrival_clearance: float | None = None
    vertex_arcs: tuple[VertexArc, ...] = ()
    loop_headland: tuple = ()
    vertex_exceptions: int | None = None
    vertex_reasons: tuple[str, ...] = ()

    @property
    def bota_count(self):
        return int(self.fixed_radius is not None) + int(self.variable_radius is not None)

    @property
    def straight_priority(self):
        return tuple(sorted(-length for length in (self.departure_straight, self.arrival_straight)
                            if length is not None))

    @property
    def has_short_straight(self):
        return any(length > -BOTA_MAX_STRAIGHT for length in self.straight_priority)

    @property
    def actual_loop_openings(self):
        return self.loop.openings(self.loop_openings_from_passes, by_headland=self.loop_openings_by_headland)


@dataclass(frozen=True, slots=True)
class TurnCoverage:
    area: QgsGeometry
    gap: QgsGeometry
    passage_gaps: tuple[QgsGeometry, ...]

    @property
    def gap_area(self):
        return 0.0 if self.gap.isEmpty() else self.gap.area()

    @property
    def percent(self):
        return 100 * max(0, 1 - self.gap_area / self.area.area())


@dataclass(frozen=True, slots=True)
class PendingTurn:
    """Why a transition has no turn, with the measurements needed to explain it.

    ``attempts`` holds ``(maneuver, reason)`` pairs in the order they were tried.
    ``separation`` is measured across the outgoing passage and ``offset`` along it.
    """

    attempts: tuple[tuple[str, str], ...]
    separation: float
    offset: float
    angle: float
    required_separation: float


@dataclass(slots=True)
class Result:
    """Route geometry indexed by visit and turn diagnostics indexed by transition.

    A turn at index ``i`` connects visits ``i`` and ``i + 1``. A missing turn has
    a reason code at the same index. ``remaining`` and ``target_area`` describe
    the evaluated coverage regions and are absent when there is nothing to measure.
    ``pending`` explains each missing turn and ``long_cuts`` lists the indexes of
    turns that shorten a passage by more than ``Settings.long_cut``, plus the openings
    requested for a loop. ``bent_straights`` lists the turns whose straight before or
    after follows a bend of the passage.
    """

    passes: tuple
    orientations: tuple
    geometries: tuple
    maneuvers: tuple
    reasons: tuple
    remaining: QgsGeometry | None = None
    target_area: float | None = None
    evaluations: int = 0
    turn_coverage: tuple[TurnCoverage | None, ...] = ()
    pending: tuple[PendingTurn | None, ...] = ()
    long_cuts: tuple[int, ...] = ()
    bent_straights: tuple[int, ...] = ()

    @property
    def remaining_area(self):
        if self.remaining is None:
            return None
        return 0.0 if self.remaining.isEmpty() else self.remaining.area()

    @property
    def percent(self):
        if self.target_area is None:
            return None
        return 100 * max(0, 1 - self.remaining_area / self.target_area)


def orient(passages, headlands, tolerance):
    oriented = []
    directions = []
    for passage in passages:
        line = passage.line
        reverse = passage.reverse
        if reverse is None:
            reverse = False
            if oriented:
                departure = oriented[-1].points[-1]
                first_distance = (departure - line.points[0]).norm()
                last_distance = (departure - line.points[-1]).norm()
                reverse = last_distance < first_distance
                if abs(first_distance - last_distance) <= tolerance:
                    first_match, _ = headlands.resolve(departure, line.points[0], tolerance)
                    last_match, _ = headlands.resolve(departure, line.points[-1], tolerance)
                    if bool(first_match) != bool(last_match):
                        reverse = bool(last_match)
        oriented.append(line.reverse() if reverse else line)
        directions.append(reverse)
    return oriented, tuple(directions)


def _retain_straight_options(options, maximum, straight_key):
    kept = options[:maximum]
    represented = {straight_key(option) for option in kept}
    for option in options[maximum:]:
        key = straight_key(option)
        if key not in represented:
            kept.append(option)
            represented.add(key)
    return kept


def _local_options(generator, reference, maximum):
    options = sorted(generator, key=lambda item: (
        item.preference or (0,), item.length, abs(item.head_station - reference), item.guide_station,
    ))
    unique = {}
    for option in options:
        key = (round(option.head_station, 6), round(option.guide_station, 6), option.straight)
        unique.setdefault(key, option)
    return _retain_straight_options(list(unique.values()), maximum, lambda option: option.straight)


def _fillet_options(headland, station, guide, angle, settings, override):
    band = botafillet_band(angle, settings.fillet_bands) if override is None else None
    radius = override or (max(settings.minimum, band.radius) if band else settings.minimum)
    maximum = band.vertex_spacing if band and band.radius >= settings.minimum else 0.0
    extend_acute = settings.mode == "Simple"
    options = _local_options(
        simple_connections(headland, station, guide, radius, settings.tolerance, settings.vertex_spacing,
                           vertex_limit=maximum, extend_acute=extend_acute), station, 8,
    )
    if override is None and radius > settings.minimum and not options:
        options.extend(_local_options(
            simple_connections(headland, station, guide, settings.minimum, settings.tolerance, settings.vertex_spacing,
                               extend_acute=extend_acute),
            station, 8,
        ))
    return options


def _junction_options(headland, station, guide, angle, settings, override,
                      try_bota, fillet_radius, check, maximum, anchor_shift=0.0, extra_clearance=None):
    options = []
    if override.kind != "bota3":
        options = _fillet_options(headland, station, guide, angle, settings, override.botafillet_radius)
    if override.kind == "bota3" or (try_bota and override.kind == "auto"):
        concordance = override.radius or fillet_radius
        radius = override.bota_radius if override.bota_radius is not None else settings.fixed
        clearances = (settings.guide_clearance,) if extra_clearance is None else (settings.guide_clearance, extra_clearance)
        for clearance in clearances:
            check()
            for shift in (0.0, anchor_shift) if anchor_shift else (0.0,):
                options.extend(_local_options(
                    bota_connections(headland, station, guide, radius, concordance, settings.width,
                                     settings.vertex_spacing, anchor_shift=shift, guide_clearance=clearance,
                                     minimum_spacing=settings.minimum_vertex_spacing,
                                     turn_spacing=settings.bota_turn_vertex_spacing,
                                     fillet_spacing=settings.bota_fillet_vertex_spacing),
                    station, maximum,
                ))
    return options


def _connections(match, origin, destination, settings, check, bota_ends, fillet_radius, override, anchor_shift=0.0,
                 extra_clearance=None):
    header = match.line
    backward = header.reverse()
    start = header.length - match.departure
    end = match.arrival
    departure_angle = junction_angle(backward, start, origin)
    arrival_angle = junction_angle(header, end, destination)
    left = _junction_options(backward, start, origin, departure_angle, settings, override.departure,
                             bota_ends[0], fillet_radius, check, 8, anchor_shift, extra_clearance)
    right = _junction_options(header, end, destination, arrival_angle, settings, override.arrival,
                              bota_ends[1], fillet_radius, check, 5, anchor_shift, extra_clearance)
    return left, right, departure_angle, arrival_angle


def _source_turn(first, last, backwards, minimum):
    if first.source is None or last.source is None or first.source.key != last.source.key:
        return ()
    source = first.source.line
    low, high = (last.source.end, first.source.start) if backwards else (first.source.end, last.source.start)
    if high - low <= EPS:
        return ()
    segments = source.near((high + low) / 2, (high - low) / 2 + EPS)
    for incoming, outgoing in pairwise(segments):
        twist = abs(incoming.direction.cross(outgoing.direction))
        if incoming.direction.dot(outgoing.direction) < -1 + EPS:
            return ()
        if twist > EPS:
            chord = (outgoing.point(outgoing.length) - incoming.start).norm()
            if chord / (2 * twist) < minimum - 0.0001:
                return ()
    points = source.slice(low, high)
    return tuple(reversed(points)) if backwards else points


def _within(geometry, limit):
    outside = geometry.difference(limit)
    if outside.lastError():
        raise ValueError(outside.lastError())
    return outside.length() <= EPS


def _turn_limit(match, boundary):
    """Return the limit that applies to a turn, or None if its own headland already leaves it."""
    if boundary is None:
        return None
    section = match.line.slice(match.departure, match.arrival)
    if len(section) > 1:
        headland = as_geometry(section)
        if _within(headland, boundary):
            return boundary
    else:
        headland = QgsGeometry.fromPointXY(QgsPointXY(section[0].x, section[0].y))
    # A headland drawn on the edge of the limit is still inside it.
    return boundary if headland.distance(boundary) <= ARC_TOLERANCE and _within(
        headland, boundary.buffer(ARC_TOLERANCE, 8)) else None


def _swath(points, width):
    return as_geometry(points).buffer(width / 2, 24, Qgis.EndCapStyle.Flat, Qgis.JoinStyle.Round, 2)


def _manual_arms(headland, head_pick, guide, guide_pick, tolerance):
    crossing = as_geometry(headland.points).intersection(as_geometry(guide.points))
    if crossing.lastError():
        raise ValueError("No se pudo calcular el cruce de la cabecera con la pasada.")
    if not crossing.isEmpty() and crossing.length() > EPS:
        raise ValueError("La cabecera y la pasada se superponen. Elige dos tramos con un cruce definido.")
    contacts = []
    for vertex in crossing.vertices():
        point = Point(vertex.x(), vertex.y())
        contacts.append((headland.locate(point)[0], guide.locate(point)[0]))
    if not contacts:
        for tip in (0.0, guide.length):
            station, distance = headland.locate(guide.point(tip))
            if distance <= tolerance + EPS:
                contacts.append((station, tip))
    if not contacts:
        raise ValueError("La pasada debe tocar la cabecera dentro de la tolerancia configurada.")

    head_click = headland.locate(head_pick)[0]
    guide_click = guide.locate(guide_pick)[0]
    head_joint, guide_joint = min(contacts, key=lambda hit: (abs(hit[0] - head_click), abs(hit[1] - guide_click)))
    if head_click > head_joint or head_joint <= EPS:
        headland = headland.reverse()
        head_joint = headland.length - head_joint
    if guide_joint > EPS and (guide_click < guide_joint - EPS or guide_joint >= guide.length - EPS):
        guide = Line(reversed(guide.slice(0, guide_joint)))
    else:
        guide = Line(guide.slice(guide_joint, guide.length))
    return headland, head_joint, guide


def manual_connection(headland, head_pick, guide, guide_pick, settings, override, toward_headland,
                      target=None, boundary=None):
    """Join the headland and passage arms selected with map clicks.

    Args:
        headland: Selected headland line in the working CRS.
        head_pick: Point selecting the headland arm to retain.
        guide: Selected work line in the working CRS.
        guide_pick: Point selecting the work-line arm to retain.
        settings: Machine parameters and route mode.
        override: Requested method and radii for this junction.
        toward_headland: Whether the output travels from passage to headland.
        target: Optional polygon limiting the coverage area to evaluate.
        boundary: Optional polygon restricting the junction geometry.

    Returns:
        Output points in travel order, the solved connection, the interior angle
        in degrees, and missing coverage in square metres if evaluated.

    Raises:
        ValueError: If settings are invalid or no junction fits the selected arms.
    """
    settings.validate(override.kind == "bota3")
    override.validate(settings.minimum)
    headland, station, guide = _manual_arms(headland, head_pick, guide, guide_pick, settings.tolerance)
    angle = junction_angle(headland, station, guide)
    boundary = _turn_limit(Match(headland, station, station, ()), boundary)
    simple = () if override.kind == "bota3" else _fillet_options(headland, station, guide, angle, settings,
                                                                override.botafillet_radius)

    def allowed(option):
        return (boundary is None or len(option.points) < 2 or _within(as_geometry(option.points), boundary))

    def path(option):
        return join_points(headland.slice(0, option.head_station), option.points,
                           guide.slice(option.guide_station, guide.length))

    def gap(option, trim):
        intent = _swath(guide.slice(0, min(trim + settings.width / 2, guide.length)), settings.width)
        intent = intent.difference(headland_swath)
        if target is not None:
            intent = intent.intersection(target)
        return intent.difference(_swath(path(option), settings.width)).area()

    choice = next((option for option in simple if allowed(option)), None)
    missing = None
    if override.kind == "bota3" or (override.kind == "auto" and settings.mode == "BOTA"):
        headland_swath = _swath(headland.points, settings.width)
        if choice is None or gap(choice, choice.guide_station) > AREA_TOLERANCE:
            radius = override.bota_radius if override.bota_radius is not None else settings.fixed
            fillets = (override.radius,) if override.radius is not None else settings.fillet_radii()

            def options(clearance):
                for fillet in fillets:
                    yield from _local_options(
                        bota_connections(headland, station, guide, radius, fillet, settings.width,
                                         settings.vertex_spacing, guide_clearance=clearance,
                                         minimum_spacing=settings.minimum_vertex_spacing,
                                         turn_spacing=settings.bota_turn_vertex_spacing,
                                         fillet_spacing=settings.bota_fillet_vertex_spacing), station, 8,
                    )

            covered = None
            best_gap = float("inf")
            fallback = None
            for clearance in (settings.guide_clearance, *settings.extra_guide_clearances()):
                for candidate in options(clearance):
                    if covered is not None and candidate.straight <= covered.straight:
                        continue
                    if not allowed(candidate):
                        continue
                    trim = max(candidate.guide_station, choice.guide_station if choice else 0.0)
                    candidate_gap = gap(candidate, trim)
                    if candidate_gap <= AREA_TOLERANCE:
                        covered = candidate
                        if candidate.straight == BOTA_MAX_STRAIGHT:
                            break
                    elif choice is None and clearance == settings.guide_clearance and (
                        candidate_gap < best_gap
                        or (fallback is not None and candidate_gap == best_gap and candidate.straight > fallback.straight)
                    ):
                        best_gap, fallback = candidate_gap, candidate
                choice = covered or choice or fallback
                if covered is not None:
                    break
        if choice is not None:
            missing = gap(choice, choice.guide_station)
            if missing <= AREA_TOLERANCE:
                missing = 0.0
    if choice is None:
        raise ValueError("El empalme no cabe en los tramos elegidos con los parámetros de la máquina.")
    points = path(choice)
    return (tuple(reversed(points)) if toward_headland else points), choice, angle, missing


def _turn_areas(headland, origin, destination, choices, width):
    # The headland already receives its own pass. Only the original swath
    # of each attached guide outside that coverage belongs to this transition.
    headland_swath = _swath(headland.points, width)
    departure_limit = max(choice.from_trim for choice in choices) + width / 2
    arrival_limit = max(choice.to_trim for choice in choices) + width / 2
    zones = []
    for guide, limit in ((origin, departure_limit), (destination, arrival_limit)):
        guide_swath = _swath(guide.slice(0, min(guide.length, limit)), width)
        zones.append(guide_swath.difference(headland_swath))
    return tuple(zones)


def _pass_offset(origin, destination):
    """Measure the next passage start across and along the outgoing passage, and the angle between them."""
    heading = origin.heading(origin.length, True)
    delta = destination.points[0] - origin.points[-1]
    across, along = abs(delta.cross(heading)), abs(delta.dot(heading))
    return across, along, 90.0 if max(across, along) <= EPS else degrees(atan2(across, along))


def _cut_limit(origin, destination, settings):
    _, along, angle = _pass_offset(origin, destination)
    room = settings.long_cut + sum(settings.loop_openings or ())
    return room + (along if angle >= PARALLEL_ANGLE else 0.0)


def _other_headlands(headlands, match, origin, destination, distance):
    """Collect the selected headlands near the turn that it does not follow."""
    contact = as_geometry((origin.points[-1], destination.points[0]))
    if contact.isEmpty() or contact.length() <= EPS:
        point = origin.points[-1]
        contact = QgsGeometry.fromPointXY(QgsPointXY(point.x, point.y))
    lines = [as_geometry(line.points) for identifier, line in headlands.selected if identifier not in match.identifiers]
    return [line for line in lines if line.distance(contact) <= distance]


def _crosses(points, obstacles):
    if not obstacles:
        return False
    path = as_geometry(points)
    return any(path.crosses(obstacle) for obstacle in obstacles)


def _loop_rejection(path, arms, anchors, boundary):
    if not path.isSimple():
        return "lazo_inviable"
    for arm, anchor in zip(arms, anchors):
        crossing = path.intersection(arm)
        if crossing.lastError():
            raise ValueError(crossing.lastError())
        if any((Point(vertex.x(), vertex.y()) - anchor).norm() > 0.001 for vertex in crossing.vertices()):
            return "lazo_inviable"
    if boundary is not None and not _within(path, boundary):
        return "fuera_del_limite"
    return ""


def _u_turn_points(origin, destination, cuts, straight, settings):
    from_trim, to_trim = cuts
    station = origin.length - from_trim
    start, end = origin.point(station), destination.point(to_trim)
    heading, arrival = origin.heading(station, True), destination.heading(to_trim, False)
    first, last = start + heading * straight, end - arrival * straight
    curve = find_u_turn(first, heading, last, arrival, settings.minimum)
    if curve is None:
        return None
    return curve, join_points((start, first), *(arc.points(settings.vertex_spacing) for arc in curve.arcs), (last, end))


def _u_turn_cuts(origin, destination, headland, settings, check, obstacles):
    """Find the smallest total cut that keeps the U inside the headland."""
    minimum = settings.loop_cut
    if find_u_turn(origin.point(origin.length - minimum), origin.heading(origin.length - minimum, True),
                   destination.point(minimum), destination.heading(minimum, False), settings.minimum) is None:
        return None, "u_inviable"
    maximum = _cut_limit(origin, destination, settings)
    limits = tuple(min(maximum, line.length - 2 * EPS) for line in (origin, destination))
    known = {}

    def fits(cuts):
        if cuts not in known:
            check()
            placed = _u_turn_points(origin, destination, cuts, 0.0, settings)
            excess = None
            if placed is not None:
                station = origin.length - cuts[0]
                profile = HeadlandProfile(headland, origin.point(station), origin.heading(station, True))
                excess = profile.overrun(placed[1])
            known[cuts] = excess is not None and excess <= EPS and not _crosses(placed[1], obstacles)
        return known[cuts]

    if fits((minimum, minimum)):
        return (minimum, minimum), ""
    # Lengthen one cut from its minimum while the other shrinks: this follows every smallest pair that fits.
    step = max(settings.minimum / 8, max(limits) / 48)
    grids = [[*(minimum + step * i for i in range(ceil((limit - minimum) / step))), limit] for limit in limits]
    found = []
    for side in (0, 1):
        other = len(grids[1 - side]) - 1
        for value in grids[side]:
            while other >= 0:
                cuts = (value, grids[1 - side][other]) if side == 0 else (grids[1 - side][other], value)
                if not fits(cuts):
                    break
                found.append(cuts)
                other -= 1
    if not found:
        return None, "recorte_excesivo" if min(limits) >= maximum - EPS else "recorte_lazo"

    def shrink(cuts, side):
        low, high = max(minimum, cuts[side] - 2 * step), cuts[side]
        while high - low > CUT_PRECISION:
            middle = (low + high) / 2
            if fits((middle, cuts[1]) if side == 0 else (cuts[0], middle)):
                high = middle
            else:
                low = middle
        return (high, cuts[1]) if side == 0 else (cuts[0], high)

    def shrink_both(cut):
        low, high = minimum, cut
        while high - low > CUT_PRECISION:
            middle = (low + high) / 2
            low, high = (low, middle) if fits((middle, middle)) else (middle, high)
        return high, high

    best = sorted(set(found), key=lambda cuts: (sum(cuts), max(cuts)))[:4]
    refined = [shrink(shrink(cuts, side), 1 - side) for cuts in best for side in (0, 1)]
    equal = min((max(cuts) for cuts in found if fits((max(cuts),) * 2)), default=None)
    if equal is not None:
        refined.append(shrink_both(equal))
    return min(refined, key=lambda cuts: (round(sum(cuts), 1), max(cuts))), ""


def _u_turn_placement(origin, destination, headland, settings, boundary, check, obstacles=()):
    """Place a U from the pass ends, or cut both passes until it rests on the headland."""
    cuts, reason = (settings.loop_cut,) * 2, ""
    if max(cuts) >= min(origin.length, destination.length) - EPS:
        return None, "recorte_lazo"
    straight = settings.loop_straight
    if settings.loop_on_headland:
        straight = 0.0
        cuts, reason = _u_turn_cuts(origin, destination, headland, settings, check, obstacles)
        if cuts is None:
            return None, reason
    placed = _u_turn_points(origin, destination, cuts, straight, settings)
    if placed is None:
        return None, "u_inviable"
    curve, points = placed
    path = as_geometry(points)
    if path.distance(as_geometry(headland)) > settings.tolerance + EPS:
        return None, "lazo_cabecera" if settings.loop_on_headland else "u_inviable"
    from_trim, to_trim = cuts
    arms = (as_geometry(origin.slice(0, origin.length - from_trim)),
            as_geometry(destination.slice(to_trim, destination.length)))
    reason = _loop_rejection(path, arms, (points[0], points[-1]), boundary)
    if reason:
        return None, "u_inviable" if reason == "lazo_inviable" else reason
    return (curve, points, from_trim, to_trim, None), ""


def _with_pass_straights(placed, origin, destination, straight):
    """Start and finish the maneuver earlier on both passes, keeping the solved curve."""
    curve, points, from_trim, to_trim, contact = placed
    if from_trim + straight >= origin.length - EPS or to_trim + straight >= destination.length - EPS:
        return None
    station = origin.length - from_trim
    points = join_points(origin.slice(station - straight, station), points,
                         destination.slice(to_trim, to_trim + straight))
    return curve, points, from_trim + straight, to_trim + straight, contact


def _loop_at_endpoints(origin, destination, headland, settings, boundary, check, _obstacles=()):
    cut = settings.loop_cut
    if cut >= min(origin.length, destination.length) - EPS:
        return None, "recorte_lazo"
    station = origin.length - cut
    start, end = origin.point(station), destination.point(cut)
    heading, arrival = origin.heading(station, True), destination.heading(cut, False)
    first, last = start + heading * settings.loop_straight, end - arrival * settings.loop_straight
    arms = (as_geometry(origin.slice(0, station)), as_geometry(destination.slice(cut, destination.length)))
    approach = as_geometry(headland)
    rejected_boundary = False

    def allowed(_curve, points):
        nonlocal rejected_boundary
        path = as_geometry(join_points((start,), points, (end,)))
        if path.distance(approach) > settings.tolerance + EPS:
            return False
        reason = _loop_rejection(path, arms, (start, end), boundary)
        rejected_boundary |= reason == "fuera_del_limite"
        return not reason

    found = find_loop(first, heading, last, arrival, settings.minimum,
                      settings.vertex_spacing, settings.loop_openings, allowed, check,
                      from_passes=settings.loop_openings_from_passes, by_headland=settings.loop_openings_by_headland,
                      min_straight=settings.minimum_vertex_spacing)
    if found is not None:
        curve, points = found
        return (curve, join_points((start,), points, (end,)), cut, cut, None), ""
    return None, "fuera_del_limite" if rejected_boundary else "lazo_inviable"


def _loop_with_independent_cuts(origin, destination, headland, settings, boundary):
    start, end = origin.points[-1], destination.points[0]
    heading, arrival = origin.heading(origin.length, True), destination.heading(0, False)
    profile = HeadlandProfile(headland, start, heading)
    placed = compact_headland_loop(start, heading, end, arrival, settings.minimum, settings.loop_openings, profile,
                                  by_headland=settings.loop_openings_by_headland)
    if placed is None:
        return None
    _, from_trim, to_trim, _ = placed
    if not (settings.loop_cut <= from_trim < origin.length - EPS
            and settings.loop_cut <= to_trim < destination.length - EPS):
        return None
    station = origin.length - from_trim
    entry, exit_ = origin.point(station), destination.point(to_trim)
    if ((entry - (start - heading * from_trim)).norm() > EPS
            or (exit_ - (end + arrival * to_trim)).norm() > EPS
            or (heading - origin.heading(station, True)).norm() > EPS
            or (arrival - destination.heading(to_trim, False)).norm() > EPS):
        return None
    return _supported_loop_placement(origin, destination, profile, placed, settings, boundary)


def _supported_loop_placement(origin, destination, profile, placed, settings, boundary):
    curve, from_trim, to_trim, contact = placed
    station = origin.length - from_trim
    entry, exit_ = origin.point(station), destination.point(to_trim)
    sampled, crown_points = points_with_crown_contact(curve, settings.vertex_spacing, contact)
    points = entry, *sampled[1:-1], exit_
    overrun = profile.overrun(points)
    crown = profile.overrun(crown_points)
    if overrun is None or crown is None or overrun > EPS or crown < -settings.tolerance - EPS:
        return None
    arms = (as_geometry(origin.slice(0, station)), as_geometry(destination.slice(to_trim, destination.length)))
    if _loop_rejection(as_geometry(points), arms, (entry, exit_), boundary):
        return None
    return curve, points, from_trim, to_trim, contact


def _loop_supported_by_headland(origin, destination, headland, settings, boundary, check, obstacles=()):
    from_passes = settings.loop_openings_from_passes
    by_headland = settings.loop_openings_by_headland
    openings = settings.loop_openings
    circle = None
    rejected_boundary = rejected_crossing = False
    maximum = _cut_limit(origin, destination, settings)
    for profile, candidate in circle_first_loops(origin, destination, headland, settings.minimum, settings.loop_cut,
                                                openings, check, max_cut=maximum,
                                                min_arc=settings.minimum_vertex_spacing * 1.05,
                                                from_passes=from_passes, by_headland=by_headland):
        check()
        placed = _supported_loop_placement(origin, destination, profile, candidate, settings, None)
        if placed is None:
            continue
        if _crosses(placed[1], obstacles):
            rejected_crossing = True
            continue
        if boundary is not None and not _within(as_geometry(placed[1]), boundary):
            rejected_boundary = True
            continue
        circle = placed
        break

    if circle is not None and openings is None and max(circle[2:4]) <= maximum + EPS:
        return circle, ""
    if (circle is not None and from_passes and openings is not None
            and all(abs(actual - desired) <= 0.05
                    for actual, desired in zip(circle[0].openings(True, by_headland=by_headland), openings))):
        return circle, ""
    existing, reason = _loop_from_symmetric_seed(origin, destination, headland, settings, boundary, check)
    if existing is not None and _crosses(existing[1], obstacles):
        existing, rejected_crossing = None, True
    if existing is None:
        if circle is not None:
            return circle, ""
        return None, "fuera_del_limite" if rejected_boundary else "cruza_cabecera" if rejected_crossing else reason
    if circle is not None:
        curve, _, depart, arrive, _ = circle
        older, _, old_depart, old_arrive, _ = existing
        if (curve.length < older.length - EPS and depart <= old_depart + EPS and arrive <= old_arrive + EPS
                and opening_error(curve, openings, from_passes=from_passes, by_headland=by_headland)
                <= opening_error(older, openings, from_passes=from_passes, by_headland=by_headland) + 0.000001):
            return circle, ""
    return existing, ""


def _loop_from_symmetric_seed(origin, destination, headland, settings, boundary, check):
    compact = None
    if settings.loop_openings_from_passes and settings.loop_openings is not None:
        compact = _loop_with_independent_cuts(origin, destination, headland, settings, boundary)
    cut = settings.loop_cut
    available = min(origin.length, destination.length)
    rejected_boundary = False
    exhausted = False
    seen = set()
    for _ in range(12):
        check()
        key = round(cut, 6)
        if key in seen:
            break
        seen.add(key)
        if cut >= available - EPS:
            return (compact, "") if compact is not None else (None, "recorte_lazo")
        station = origin.length - cut
        start, end = origin.point(station), destination.point(cut)
        heading, arrival = origin.heading(station, True), destination.heading(cut, False)
        profile = HeadlandProfile(headland, start, heading)
        placed = None
        next_cut = None

        def allowed(curve, points, start=start, end=end, heading=heading, arrival=arrival, profile=profile, cut=cut):
            nonlocal rejected_boundary, exhausted, placed, next_cut
            overrun = profile.overrun(points)
            if overrun is None:
                return False
            crown = profile.overrun(curve.arcs[1].points(settings.vertex_spacing))
            if crown is None:
                return False
            effective = max(settings.loop_cut, cut + overrun)
            shift = effective - cut
            if shift - crown > settings.tolerance + EPS:
                return False
            if effective >= available - EPS:
                exhausted = True
                return False
            movement = heading * -shift
            retained_origin = origin.length - effective
            new_start, new_end = origin.point(retained_origin), destination.point(effective)
            if ((start + movement - new_start).norm() > EPS or (end + movement - new_end).norm() > EPS
                    or heading.dot(origin.heading(retained_origin, True)) < 1 - EPS
                    or arrival.dot(destination.heading(effective, False)) < 1 - EPS):
                if placed is not None or round(effective, 6) in seen:
                    return False
                placed, next_cut = None, effective
                return True
            moved = join_points((new_start,), (point + movement for point in points[1:-1]), (new_end,))
            arms = (as_geometry(origin.slice(0, retained_origin)),
                    as_geometry(destination.slice(effective, destination.length)))
            reason = _loop_rejection(as_geometry(moved), arms, (new_start, new_end), boundary)
            if reason:
                rejected_boundary |= reason == "fuera_del_limite"
                return False
            arcs = tuple(replace(arc, center=arc.center + movement, start=arc.start + movement, end=arc.end + movement)
                         for arc in curve.arcs)
            placed, next_cut = (replace(curve, arcs=arcs), moved, effective), None
            return True

        find_loop(start, heading, end, arrival, settings.minimum, settings.vertex_spacing,
                  settings.loop_openings, allowed, check, from_passes=settings.loop_openings_from_passes,
                  by_headland=settings.loop_openings_by_headland)
        if placed is not None:
            if compact is not None and compact[2] <= placed[2] + EPS and compact[3] < placed[2] - EPS:
                return compact, ""
            curve, points, effective = placed
            if settings.loop_openings is not None and not settings.loop_openings_from_passes:
                station = origin.length - effective
                profile = HeadlandProfile(headland, origin.point(station), origin.heading(station, True))
                for candidate in compact_axis_loops(origin, destination, profile, curve, settings.loop_openings,
                                                    settings.loop_cut, effective, check,
                                                    by_headland=settings.loop_openings_by_headland):
                    check()
                    connected = _supported_loop_placement(origin, destination, profile, candidate, settings, boundary)
                    if connected is not None:
                        return connected, ""
            return (curve, points, effective, effective, None), ""
        if next_cut is None:
            break
        cut = next_cut
    if compact is not None:
        return compact, ""
    if rejected_boundary:
        return None, "fuera_del_limite"
    return None, "recorte_lazo" if exhausted else "lazo_cabecera"


def _loop_vertex_arc(arc, settings):
    """Let an arc too short for two vertices share them with the straight next to it."""
    short = arc.radius * arc.sweep < 2 * settings.minimum_vertex_spacing
    return VertexArc(arc, slack=MERGE_TOLERANCE if short else 0.0)


def _loop_candidates(headlands, origin, destination, settings, boundary, check, attempts):
    matches, reason = headlands.resolve(origin.points[-1], destination.points[0], settings.tolerance)
    if not matches:
        return (), reason, ()
    options, failures = [], []
    names = {_u_turn_placement: "U", _loop_supported_by_headland: "Lazo-Lámpara", _loop_at_endpoints: "Lazo-Lámpara"}
    maximum = _cut_limit(origin, destination, settings)
    loop = _loop_supported_by_headland if settings.loop_on_headland else _loop_at_endpoints
    places = {"auto": (_u_turn_placement, loop), "u": (_u_turn_placement,)}.get(settings.loop_shape, (loop,))
    for match in matches:
        headland = match.line
        reach = 2 * settings.minimum + sum(settings.loop_openings or ())
        section = headland.slice(max(0.0, match.departure - reach), min(headland.length, match.arrival + reach))
        obstacles = (_other_headlands(headlands, match, origin, destination, maximum + 4 * settings.minimum)
                     if settings.loop_on_headland else ())
        limit = _turn_limit(match, boundary)
        for place in places:
            found, reason = place(origin, destination, section, settings, limit, check, obstacles)
            if found is not None and settings.loop_on_headland and max(found[2:4]) > maximum + EPS:
                found, reason = None, "recorte_excesivo"
            if found is not None and settings.loop_on_headland and settings.loop_straight:
                found = _with_pass_straights(found, origin, destination, settings.loop_straight)
                reason = "" if found else "recorte_lazo"
                if found and limit is not None and not _within(as_geometry(found[1]), limit):
                    found, reason = None, "fuera_del_limite"
            if found is not None:
                break
            attempts.append((names[place], reason))
        if found is None:
            failures.append(reason)
        else:
            curve, points, from_trim, to_trim, contact = found
            reverse = headland.reverse()
            arcs = curve.arcs if curve.u_turn else (*curve.arcs[:1], *crown_arcs(curve, contact), *curve.arcs[2:])
            openings = None if curve.u_turn else settings.loop_openings
            length = curve.length + 2 * settings.loop_straight
            turn = Maneuver(
                points, from_trim, to_trim, length, match.identifiers, None, None,
                junction_angle(reverse, reverse.length - match.departure, origin.reverse()),
                junction_angle(headland, match.arrival, destination), loop=curve, loop_openings=openings,
                loop_on_headland=settings.loop_on_headland,
                loop_openings_from_passes=settings.loop_openings_from_passes,
                loop_openings_by_headland=settings.loop_openings_by_headland,
                vertex_arcs=tuple(_loop_vertex_arc(arc, settings) for arc in arcs),
                loop_headland=section,
            )
            error = sum((a - b) ** 2 for a, b in zip(turn.actual_loop_openings, openings or ()))
            options.append(((error, length), turn))
    if not options:
        order = ("fuera_del_limite", "cruza_cabecera", "recorte_excesivo", "lazo_cabecera", "recorte_lazo", "lazo_inviable", "u_inviable")
        return (), min(failures, key=order.index), ()
    _, turn = min(options, key=lambda option: option[0])
    return (turn,), "", ()


def _largest_cut(option):
    return max(option.from_trim, option.to_trim)


def _has_long_cut(option, settings):
    straight = settings.loop_straight if settings.mode == "Lazo" else 0.0
    return _largest_cut(option) > settings.long_cut + sum(option.loop_openings or ()) + straight + EPS


def _has_bent_straight(option, lines, length):
    """Tell whether the end of either passage used as a straight bends sideways."""
    origin, destination = lines
    station = origin.length - option.from_trim
    for points in (origin.slice(station, station + length),
                   destination.slice(option.to_trim - length, option.to_trim)):
        axis = points[-1] - points[0]
        if any(abs((point - points[0]).cross(axis)) > BENT_STRAIGHT * axis.norm() for point in points[1:-1]):
            return True
    return False


def _simple_with_straights(option, origin, destination, settings):
    arms = (as_geometry(origin.slice(0, origin.length - option.from_trim)),
            as_geometry(destination.slice(option.to_trim, destination.length)))
    if _loop_rejection(as_geometry(option.points), arms, (option.points[0], option.points[-1]), None):
        return None
    straight = settings.loop_straight
    if not straight:
        return option
    placed = _with_pass_straights((None, option.points, option.from_trim, option.to_trim, None), origin, destination,
                                  straight)
    if placed is None:
        return None
    _, points, from_trim, to_trim, _ = placed
    return replace(option, points=points, from_trim=from_trim, to_trim=to_trim, length=option.length + 2 * straight)


def _turn_along_headland(headlands, origin, destination, settings, boundary, check):
    """Enter the headland by tangency, follow it and leave by tangency, with the machine radius."""
    bands = tuple(replace(band, radius=settings.minimum) for band in settings.fillet_bands)
    found, reason, _ = _candidates(headlands, origin, destination, replace(settings, mode="Simple", fillet_bands=bands),
                                   boundary, check)
    if not found:
        return None, reason
    # The cut A is a minimum for every turn resting on the headland.
    found = [turn for turn in found if min(turn.from_trim, turn.to_trim) >= settings.loop_cut - EPS]
    if not found:
        return None, "recorte_menor"
    matches, _ = headlands.resolve(origin.points[-1], destination.points[0], settings.tolerance)
    obstacles = _other_headlands(headlands, matches[0], origin, destination, 4 * settings.minimum)
    turns = [turn for turn in (_simple_with_straights(option, origin, destination, settings) for option in found)
             if turn is not None and not _crosses(turn.points, obstacles)]
    if not turns:
        return None, "cruza_pasada"
    limit = _turn_limit(matches[0], boundary)
    if limit is not None and settings.loop_straight:
        turns = [turn for turn in turns if _within(as_geometry(turn.points), limit)]
        if not turns:
            return None, "fuera_del_limite"
    return min(turns, key=lambda turn: (round(turn.from_trim + turn.to_trim, 1), turn.length)), ""


def _loop_or_simple(headlands, origin, destination, settings, boundary, check, attempts):
    """Follow the headland if both tangencies fit. Otherwise, solve the U or the loop resting on it."""
    separation, offset, angle = _pass_offset(origin, destination)
    near_parallel = angle < PARALLEL_ANGLE
    follow = None
    if settings.loop_on_headland and (settings.loop_shape == "auto" or (settings.loop_shape == "u" and not near_parallel)):
        follow, reason = _turn_along_headland(headlands, origin, destination, settings, boundary, check)
        direct = pi * settings.minimum + separation + offset + 2 * settings.loop_straight
        if follow is not None and follow.length <= 1.5 * direct:
            return (follow,), "", ()
        if reason in NO_HEADLAND:
            return (), reason, ()
        if follow is None:
            attempts.append(("Simple", reason))
    options, reason, areas = _loop_candidates(headlands, origin, destination, settings, boundary, check, attempts)
    # A long way around the headland is only worth it if the direct turn cuts away much of a pass.
    if follow is not None and (not options or _has_long_cut(options[0], settings)):
        return (follow,), "", ()
    if (settings.loop_on_headland and near_parallel and not options
            and reason in {"recorte_excesivo", "recorte_lazo", "lazo_cabecera"}):
        reason = "borde_paralelo"
    return options, reason, areas


def _candidates(headlands, origin, destination, settings, boundary, check, source_turn=(),
                bota_ends=(False, False), fillet_radius=None, override=DEFAULT_TURN_OVERRIDE, anchor_shift=0.0,
                extra_clearance=None):
    origin = origin.reverse()
    matches, reason = headlands.resolve(origin.points[0], destination.points[0], settings.tolerance)
    if not matches:
        return (), reason, ()
    candidates = []
    rejected_boundary = False
    rejected_headland = False
    smoothed = {}
    fillet_radius = settings.fillet_upper if fillet_radius is None else fillet_radius
    for match in matches:
        limit = _turn_limit(match, boundary)
        left, right, departure_angle, arrival_angle = _connections(
            match, origin, destination, settings, check, bota_ends, fillet_radius, override, anchor_shift, extra_clearance,
        )
        if (not anchor_shift and extra_clearance is None and source_turn and override == DEFAULT_TURN_OVERRIDE
                and match.arrival - match.departure > EPS):
            trace = as_geometry(source_turn)
            reference = as_geometry(match.line.slice(match.departure, match.arrival))
            if _within(trace, reference.buffer(settings.tolerance + 0.001, 8)):
                if limit is None or _within(trace, limit):
                    candidates.append(Maneuver(source_turn, 0.0, 0.0, trace.length(),
                                               match.identifiers, None, None, departure_angle, arrival_angle,
                                               source_reused=True))
                else:
                    rejected_boundary = True
        for first, last in product(left, right):
            check()
            if extra_clearance is not None and extra_clearance not in (first.guide_clearance, last.guide_clearance):
                continue
            shift = max(first.anchor_shift, last.anchor_shift)
            if anchor_shift and not shift:
                continue
            start, end = match.line.length - first.head_station, last.head_station
            if start > end + EPS:
                continue
            key = (id(match.line), start, end)
            if key not in smoothed:
                headland_arcs = []
                middle = smooth_headland(
                    match.line.slice(start, end), settings.minimum, settings.tolerance, settings.vertex_spacing,
                    arcs=headland_arcs if settings.verify_vertices else None,
                )
                smoothed[key] = middle, tuple(headland_arcs)
            middle, headland_arcs = smoothed[key]
            if middle is None:
                rejected_headland = True
                continue
            points = join_points(reversed(first.points), middle, last.points)
            if len(points) < 2:
                continue
            if limit is not None and not _within(as_geometry(points), limit):
                rejected_boundary = True
                continue
            length = sum((b - a).norm() for a, b in pairwise(points))
            concordances = {end.fillet_radius for end in (first, last) if end.bota_radius is not None}
            concordance = next(iter(concordances)) if len(concordances) == 1 else None
            candidates.append(Maneuver(points, first.guide_station, last.guide_station, length,
                                       match.identifiers, first.bota_radius, last.bota_radius,
                                       departure_angle, arrival_angle, concordance,
                                       first.fillet_radius, last.fillet_radius,
                                       departure_straight=first.straight if first.bota_radius is not None else None,
                                       arrival_straight=last.straight if last.bota_radius is not None else None,
                                       headland_shift=shift,
                                       departure_clearance=first.guide_clearance,
                                       arrival_clearance=last.guide_clearance,
                                       vertex_arcs=(*(arc.reverse() for arc in reversed(first.vertex_arcs)),
                                                    *headland_arcs, *last.vertex_arcs)))

    # Retain shorter straights that may leave more room on a shared passage.
    groups = {}
    for candidate in sorted(candidates, key=_maneuver_priority):
        key = (candidate.fixed_radius, candidate.variable_radius, candidate.departure_clearance,
               candidate.arrival_clearance)
        groups.setdefault(key, []).append(candidate)
    selected = tuple(candidate for group in groups.values()
                     for candidate in _retain_straight_options(group, 8, lambda option: option.straight_priority))
    if not selected and settings.mode == "Simple" and any(band.radius > settings.minimum for band in settings.fillet_bands):
        # Each junction can fit with its band radius while both together do not.
        smallest = tuple(replace(band, radius=settings.minimum) for band in settings.fillet_bands)
        return _candidates(headlands, origin.reverse(), destination, replace(settings, fillet_bands=smallest), boundary,
                           check, source_turn, bota_ends, fillet_radius, override, anchor_shift, extra_clearance)
    reason = "fuera_del_limite" if rejected_boundary else "giro_inviable"
    if reason == "giro_inviable":
        if rejected_headland:
            reason = "cabecera_sin_espacio"
        elif override != DEFAULT_TURN_OVERRIDE:
            reason = "ajuste_inviable"
    areas = ()
    if selected and (settings.mode == "BOTA" or override.forces_bota):
        areas = _turn_areas(matches[0].line, origin, destination, selected, settings.width)
    return selected, "" if selected else reason, areas


def _maneuver_priority(option):
    concordances = tuple(sorted(
        -(radius or 0) for radius, straight in (
            (option.departure_fillet, option.departure_straight),
            (option.arrival_fillet, option.arrival_straight),
        ) if straight is not None
    ))
    return option.bota_count, option.straight_priority, concordances, option.length


def _fits(previous, following, line):
    start = previous.to_trim if previous else 0.0
    end = following.from_trim if following else 0.0
    return start + end < line.length - EPS


def _initial_route(candidates, lines, check):
    """Pick the maximum number of compatible adjacent transitions."""
    states = [((0, 0, (), 0.0), None, None)]
    for index, options in enumerate(candidates):
        check()
        next_states = []
        states.sort(key=lambda state: state[0])
        for option in (*options, None):
            if not _fits(option, None, lines[index + 1]):
                continue
            for state in states:
                score, previous, _ = state
                if _fits(previous, option, lines[index]):
                    if option:
                        pending, bota_count, straights, length = score
                        priority = (pending - 1, bota_count + option.bota_count,
                                    tuple(sorted(straights + option.straight_priority)), length + option.length)
                    else:
                        priority = score
                    next_states.append((priority, option, state))
                    break
        states = next_states
    state = min(states, key=lambda item: item[0])
    route = []
    while state[2] is not None:
        _, option, state = state
        route.append(option)
    return tuple(reversed(route))


def _pass_geometries(lines, choices):
    geometries = []
    for index, line in enumerate(lines):
        before = choices[index - 1] if index else None
        after = choices[index] if index < len(choices) else None
        start = before.to_trim if before else 0.0
        end = line.length - (after.from_trim if after else 0.0)
        geometries.append(line.slice(start, end))
    return tuple(geometries)


def route_sections(geometries, choices):
    """Yield the first and last passage numbers and geometry of each connected section."""
    parts = []
    first = 1
    for index, geometry in enumerate(geometries, start=1):
        parts.append(geometry)
        if index > len(choices) or choices[index - 1] is None:
            yield first, index, join_points(*parts)
            parts.clear()
            first = index + 1
        else:
            parts.append(choices[index - 1].points)


def _turn_gap(lines, index, maneuver, before, after, area, width):
    if area.isEmpty():
        return QgsGeometry()
    origin, destination = lines[index:index + 2]
    approach = origin.slice(before.to_trim if before else 0.0, origin.length - maneuver.from_trim)
    exit_ = destination.slice(maneuver.to_trim, destination.length - (after.from_trim if after else 0.0))
    points = join_points(approach, maneuver.points, exit_)
    footprint = _swath(points, width)
    remaining = area.difference(footprint)
    if remaining.lastError():
        raise ValueError(remaining.lastError())
    return remaining


def _uncovered_at_ends(remaining, areas):
    if remaining.isEmpty():
        return tuple(0.0 for _ in areas)
    gaps = tuple(remaining.intersection(area) for area in areas)
    for gap in gaps:
        if gap.lastError():
            raise ValueError(gap.lastError())
    return tuple(gap.area() for gap in gaps)


def _coverage_areas(turn_areas, target):
    regions = []
    for areas in turn_areas:
        if target is not None:
            areas = tuple(area.intersection(target) for area in areas)
        for area in areas:
            if area.lastError():
                raise ValueError(area.lastError())
        region = QgsGeometry.unaryUnion([area for area in areas if area.area() > 0])
        if region.lastError():
            raise ValueError(region.lastError())
        regions.append((areas, region))
    return regions


def _recover_headland_turn(options_at, lines, index, before, after, settings, target, check):
    limit = min(settings.tolerance, settings.guide_clearance)
    if limit <= EPS:
        return None, ()
    best, best_areas = None, ()
    for radius in settings.fillet_radii():
        for fraction in (0.1, 0.25, 0.5, 1.0):
            check()
            options, _, areas = options_at(index, (True, True), radius, limit * fraction)
            if not options:
                continue
            _, region = _coverage_areas([areas], target)[0]
            for option in sorted(options, key=_maneuver_priority):
                check()
                if best is not None and _maneuver_priority(option) >= _maneuver_priority(best):
                    break
                if not (_fits(before, option, lines[index]) and _fits(option, after, lines[index + 1])):
                    continue
                if (region.isEmpty()
                        or _turn_gap(lines, index, option, before, after, region, settings.width).area()
                        <= AREA_TOLERANCE):
                    if option.bota_count == 1 and not option.has_short_straight:
                        return option, areas
                    best, best_areas = option, areas
                    break
    return best, best_areas


def _neighbor_loss(index, option, lines, choices, regions, width):
    """Return the area that ``option`` would newly uncover in the turns sharing a passage with it."""
    loss = 0.0
    for adjacent in (index - 1, index + 1):
        if not 0 <= adjacent < len(choices) or choices[adjacent] is None or regions[adjacent][1].isEmpty():
            continue
        before = choices[adjacent - 1] if adjacent else None
        after = choices[adjacent + 1] if adjacent + 1 < len(choices) else None
        region = regions[adjacent][1]
        revised = _turn_gap(lines, adjacent, choices[adjacent],
                            option if adjacent > index else before, option if adjacent < index else after, region, width)
        if revised.area() <= AREA_TOLERANCE:
            continue
        original = _turn_gap(lines, adjacent, choices[adjacent], before, after, region, width)
        new_gap = revised if original.isEmpty() else revised.difference(original)
        if new_gap.lastError():
            raise ValueError(new_gap.lastError())
        if new_gap.area() > AREA_TOLERANCE:
            loss += new_gap.area()
    return loss


def _keeps_neighbor_coverage(index, option, lines, choices, regions, width):
    return _neighbor_loss(index, option, lines, choices, regions, width) <= AREA_TOLERANCE


def _recover_guide_range(options_at, index, ends, lines, choices, turn_areas, regions, settings, target, check):
    before = choices[index - 1] if index else None
    after = choices[index + 1] if index + 1 < len(choices) else None
    evaluations = 0
    radii = settings.fillet_radii()
    for clearance in settings.extra_guide_clearances():
        best = None
        for radius in radii:
            check()
            options, _, proposed = options_at(index, ends, radius, extra_clearance=clearance)
            if not options:
                continue
            areas = turn_areas[index]
            # Include both the nominal area and any additional swath affected by the new trims.
            combined = (tuple(QgsGeometry.unaryUnion([area for area in pair if not area.isEmpty()])
                              for pair in zip(areas, proposed)) if areas else proposed)
            for area in combined:
                if area.lastError():
                    raise ValueError(area.lastError())
            trial_region, = _coverage_areas([combined], target)
            for option in sorted(options, key=_maneuver_priority):
                check()
                if best is not None and _maneuver_priority(option) >= _maneuver_priority(best[0]):
                    break
                if not (_fits(before, option, lines[index]) and _fits(option, after, lines[index + 1])):
                    continue
                evaluations += 1
                if (_turn_gap(lines, index, option, before, after, trial_region[1], settings.width).area() > AREA_TOLERANCE
                        or not _keeps_neighbor_coverage(index, option, lines, choices, regions, settings.width)):
                    continue
                best = option, combined, trial_region
                break
            if best is not None and best[0].bota_count == 1 and not best[0].has_short_straight:
                break
        if best is not None:
            return best, evaluations
    return None, evaluations


def _optimize(initial, candidates, regions, complete_turns, lines, settings, check, budget):
    best = list(initial)
    evaluations = 0
    active = sum(bool(options) for options in candidates)
    per_slot = max(1, budget // max(1, 2 * active))
    for sweep in range(2):
        improved = False
        indices = range(len(best)) if sweep == 0 else reversed(range(len(best)))
        for index in indices:
            check()
            old = best[index]
            if old is None or not candidates[index]:
                continue
            before = best[index - 1] if index else None
            after = best[index + 1] if index + 1 < len(best) else None
            areas, region = regions[index]
            if region.isEmpty() and not old.has_short_straight:
                continue
            remaining = _turn_gap(lines, index, old, before, after, region, settings.width)
            uncovered = _uncovered_at_ends(remaining, areas)
            if max(uncovered) <= AREA_TOLERANCE and not old.has_short_straight:
                continue
            attempts = 0
            # Compare straights first and interleave radii at each length.
            by_radius = {}
            for option in candidates[index]:
                key = (option.bota_count, option.straight_priority, option.fixed_radius, option.variable_radius)
                by_radius.setdefault(key, []).append(option)
            options = sorted((key[0], key[1], rank, group, option)
                             for group, (key, items) in enumerate(by_radius.items())
                             for rank, option in enumerate(items))
            for _, _, _, _, option in options:
                if attempts >= per_slot or evaluations >= budget:
                    break
                current = best[index]
                if (option is current or not _fits(before, option, lines[index])
                        or not _fits(option, after, lines[index + 1])):
                    continue
                better = _maneuver_priority(option) < _maneuver_priority(current)
                fully_covered = max(uncovered) <= AREA_TOLERANCE
                if fully_covered and not better:
                    continue
                gap = _turn_gap(lines, index, option, before, after, region, settings.width)
                evaluations += 1
                attempts += 1
                proposed = _uncovered_at_ends(gap, areas)
                if (fully_covered or index in complete_turns) and max(proposed) > AREA_TOLERANCE:
                    continue
                saved = tuple(a - b for a, b in zip(uncovered, proposed))
                added_bota = (current.fixed_radius is None and option.fixed_radius is not None,
                              current.variable_radius is None and option.variable_radius is not None)
                if any(delta < -AREA_TOLERANCE for delta in saved):
                    continue
                # Keep the angular fillet when a BOTA would only reduce the gap.
                if any(added and (delta <= AREA_TOLERANCE
                                  or left_over > max(AREA_TOLERANCE, CLOSED_GAP_SHARE * (delta + left_over)))
                       for added, delta, left_over in zip(added_bota, saved, proposed)):
                    continue
                if (option.bota_count or current.bota_count) and not gap.isEmpty():
                    new_holes = gap.difference(remaining)
                    if new_holes.lastError():
                        raise ValueError(new_holes.lastError())
                    if new_holes.area() > max(AREA_TOLERANCE, CLOSED_GAP_SHARE * sum(saved)):
                        continue
                if any(delta > AREA_TOLERANCE for delta in saved) or better:
                    # A neighbor may lose less than this turn gains, because later stages can recover it.
                    loss = _neighbor_loss(index, option, lines, best, regions, settings.width)
                    if loss > AREA_TOLERANCE and loss >= sum(saved):
                        continue
                    best[index] = option
                    uncovered = proposed
                    remaining = gap
                    improved = True
        if not improved:
            break
    return tuple(best), evaluations


def _evaluate_turns(choices, regions, lines, settings, check):
    coverage = []
    for index, (maneuver, (areas, region)) in enumerate(zip(choices, regions)):
        check()
        if maneuver is None or region.isEmpty():
            coverage.append(None)
            continue
        before = choices[index - 1] if index else None
        after = choices[index + 1] if index + 1 < len(choices) else None
        gap = _turn_gap(lines, index, maneuver, before, after, region, settings.width)
        if gap.area() <= AREA_TOLERANCE:
            gap = QgsGeometry()
        passage_gaps = tuple(gap.intersection(area) for area in areas) if not gap.isEmpty() else ()
        for passage_gap in passage_gaps:
            if passage_gap.lastError():
                raise ValueError(passage_gap.lastError())
        coverage.append(TurnCoverage(region, gap, passage_gaps))
    evaluated = [item for item in coverage if item is not None]
    if not evaluated:
        return tuple(coverage), None, None
    # Preserve the per-turn diagnostics even where neighboring regions overlap.
    total = QgsGeometry.unaryUnion([item.area for item in evaluated])
    gaps = QgsGeometry.unaryUnion([item.gap for item in evaluated if not item.gap.isEmpty()])
    if total.lastError() or gaps.lastError():
        raise ValueError(total.lastError() or gaps.lastError())
    return tuple(coverage), gaps, total.area()


def _publishable_vertices(choice, settings):
    spacing = settings.vertex_spacing
    minimum = settings.minimum_vertex_spacing if choice.bota_count else 0.0
    if any(arc.maximum for arc in choice.vertex_arcs):
        return join_points(*(points if arc and arc.maximum else densify(points, spacing, minimum_spacing=minimum)
                             for points, arc in vertex_spans(choice.points, choice.vertex_arcs)))
    return densify(choice.points, spacing, minimum_spacing=minimum)


def _vertex_maximum(settings, arc):
    shared = settings.vertex_spacing
    return min(shared, arc.maximum) if arc and arc.maximum else shared


def _vertex_diagnostics(points, arcs, settings, rejected):
    short = long = 0
    for section, arc in vertex_spans(points, arcs):
        maximum = _vertex_maximum(settings, arc)
        for start, end in pairwise(section):
            length = (end - start).norm()
            short += length < settings.minimum_vertex_spacing - EPS
            long += length > maximum + EPS
    explanations = []
    if short:
        explanations.append("Separación menor que la mínima")
    if long:
        explanations.append("Separación mayor que la máxima")
    if rejected:
        explanations.append(rejected)
    return short + long, tuple(explanations)


def _free_arm(arm, path, *, at_start):
    """Leave out the far end of a passage when the original turn already touches it."""
    station = 0.0 if at_start else arm.length
    point = arm.point(station)
    if path.distance(QgsGeometry.fromPointXY(QgsPointXY(point.x, point.y))) > ARC_TOLERANCE:
        return arm.points
    margin = min(10 * MERGE_TOLERANCE, arm.length / 2)
    return arm.slice(margin, arm.length) if at_start else arm.slice(0.0, arm.length - margin)


def _vertex_rejection(choice, revised, lines, settings, boundary):
    path = as_geometry(revised.points)
    if boundary is not None and not _within(path, boundary) and _within(as_geometry(choice.points), boundary):
        return "El ajuste sale del límite de circulación"
    origin, destination = lines
    station = origin.length - choice.from_trim
    arms = origin.slice(0, station), destination.slice(choice.to_trim, destination.length)
    if not choice.loop:
        original = as_geometry(choice.points)
        arms = tuple(_free_arm(Line(arm), original, at_start=first) for arm, first in zip(arms, (True, False)))
    arms = tuple(as_geometry(arm) for arm in arms)
    anchors = choice.points[0], choice.points[-1]
    if (_loop_rejection(path, arms, anchors, None)
            and (choice.loop or not _loop_rejection(as_geometry(choice.points), arms, anchors, None))):
        return "El ajuste introduce un cruce en la maniobra"
    if choice.loop and choice.loop_on_headland:
        profile = HeadlandProfile(choice.loop_headland, anchors[0], origin.heading(station, True))
        if choice.loop.u_turn:
            crown = revised.points
        else:
            direction = choice.loop.arcs[1].direction
            crown = join_points(*(points for points, arc in vertex_spans(revised.points, revised.vertex_arcs)
                                  if arc and arc.arc.direction == direction))
        overrun, support = profile.overrun(revised.points), profile.overrun(crown)
        if overrun is None or support is None or overrun > EPS or support < -settings.tolerance - EPS:
            return "El ajuste pierde el apoyo en la cabecera"
    elif choice.loop and path.distance(as_geometry(choice.loop_headland)) > settings.tolerance + EPS:
        return "El ajuste pierde el apoyo en la cabecera"
    return ""


def _keeps_vertex_coverage(index, revised, lines, choices, regions, settings):
    before = choices[index - 1] if index else None
    after = choices[index + 1] if index + 1 < len(choices) else None
    region = regions[index][1]
    if not region.isEmpty():
        gap = _turn_gap(lines, index, revised, before, after, region, settings.width)
        if gap.area() > AREA_TOLERANCE:
            original = _turn_gap(lines, index, choices[index], before, after, region, settings.width)
            extra = gap.difference(original)
            if extra.lastError():
                raise ValueError(extra.lastError())
            if extra.area() > AREA_TOLERANCE:
                return False
    return _keeps_neighbor_coverage(index, revised, lines, choices, regions, settings.width)


def _finalize_vertices(choices, lines, settings, regions, boundary, check):
    """Prepare the published geometry, with a valid fallback for each selected turn."""
    published = [replace(choice, points=_publishable_vertices(choice, settings)) if choice else None
                 for choice in choices]
    if not settings.verify_vertices:
        return tuple(published)
    minimum = settings.minimum_vertex_spacing
    for index, choice in enumerate(choices):
        check()
        if choice is None:
            continue
        rejected = ""
        adjusted, arcs = [], []
        groups = vertex_groups(choice.points, choice.vertex_arcs)
        if not minimum:
            groups = [[span] for group in groups for span in group]
        elif not choice.source_reused:
            groups = collapse_contacts(groups)
        for group in groups:
            check()
            points, arc = group[0]
            maximum = _vertex_maximum(settings, arc)
            if minimum and (len(group) > 1 or (arc and arc.mergeable)):
                section = merge_vertices(group, minimum, maximum)
                kept = section == join_points(*(span for span, _ in group))
            else:
                section = adjust_vertices(points, arc, minimum, maximum)
                kept = True
                if (arc and arc.reference and section != points
                        and not within_rounded_headland(section, arc, settings.tolerance)):
                    rejected = "El ajuste supera la tolerancia de la cabecera"
                    break
            adjusted.append(section)
            if kept:
                arcs.extend(spec for _, spec in group if spec)
        if not rejected:
            points = join_points(*adjusted)
            length = choice.length if choice.loop else sum((end - start).norm() for start, end in pairwise(points))
            revised = replace(choice, points=points, length=length, vertex_arcs=tuple(arcs))
        else:
            revised = published[index]
        if revised.points != published[index].points:
            rejected = _vertex_rejection(choice, revised, lines[index:index + 2], settings, boundary)
            if not rejected and regions and not _keeps_vertex_coverage(index, revised, lines, published, regions, settings):
                rejected = "El ajuste aumenta el hueco de cobertura"
        final = published[index] if rejected else revised
        count, reasons = _vertex_diagnostics(final.points, final.vertex_arcs, settings, rejected)
        published[index] = replace(final, vertex_exceptions=count, vertex_reasons=reasons)
    return tuple(published)


def generate(passages, headers, settings, target=None, boundary=None,
             cancelled=lambda: False, progress=lambda _: None, overrides=None):
    """Plan a route from ordered visits and selected headlands in a metre-based CRS.

    Args:
        passages: Sequence of visits in work order. A line may occur more than once.
        headers: Iterable of ``(identifier, Line)`` pairs for selected headlands.
        settings: Machine and route options for this run.
        target: Optional polygon restricting coverage evaluation.
        boundary: Optional polygon restricting maneuver geometry.
        cancelled: Callback that returns true when the task should stop.
        progress: Callback receiving a percentage from 0 to 100.
        overrides: Optional mapping from zero-based transition index to TurnOverride.

    Returns:
        A Result containing trimmed passages, turns, and any coverage gaps.
        Infeasible turns are recorded as pending and the route continues.

    Raises:
        Cancelled: If the cancellation callback requests a stop.
        ValueError: If the selection, settings, overrides, or polygons are invalid.
    """
    overrides = overrides or {}
    if settings.mode == "Lazo" and overrides:
        raise ValueError("Los ajustes por empalme se aplican en Simple y BOTA.")
    if settings.mode == "Lazo":
        target = None
        if settings.loop_shape == "u":
            settings = replace(settings, loop_openings=None)
    forced_bota = any(turn.forces_bota for turn in overrides.values())
    settings.validate(forced_bota)
    if not passages:
        raise ValueError("Selecciona al menos una pasada.")
    for index, override in overrides.items():
        if not 0 <= index < len(passages) - 1:
            raise ValueError("El salto ajustado ya no pertenece al recorrido.")
        override.departure.validate(settings.minimum)
        override.arrival.validate(settings.minimum)
    for polygon in (target, boundary):
        if polygon is not None and (polygon.isEmpty() or not polygon.isGeosValid()):
            raise ValueError("El polígono seleccionado tiene una geometría inválida.")

    def check():
        if cancelled():
            raise Cancelled()

    headlands = Headlands(headers)
    lines, directions = orient(passages, headlands, settings.tolerance)
    candidates, reasons, turn_areas = [], [], []
    source_turns = []
    attempts = [[] for _ in lines[1:]]
    fallback = replace(settings, mode="Lazo", loop_shape="auto", loop_on_headland=True, loop_openings=None,
                       loop_openings_from_passes=False, loop_straight=0.0, loop_cut=DEFAULT_LOOP_CUT)

    def options_at(index, bota_ends=(False, False), fillet_radius=None, anchor_shift=0.0, *, extra_clearance=None):
        origin, destination = lines[index:index + 2]
        if settings.mode == "Lazo":
            return _loop_or_simple(headlands, origin, destination, settings, boundary, check, attempts[index])
        if settings.mode == "Simple":
            bota_ends = False, False
        return _candidates(
            headlands, origin, destination, settings, boundary, check, source_turns[index], bota_ends, fillet_radius,
            overrides.get(index, DEFAULT_TURN_OVERRIDE), anchor_shift, extra_clearance,
        )

    for index in range(len(lines) - 1):
        check()
        source_turn = ()
        if settings.mode != "Lazo" and directions[index] == directions[index + 1]:
            source_turn = _source_turn(passages[index], passages[index + 1], directions[index], settings.minimum)
        source_turns.append(source_turn)
        options, reason, areas = options_at(index)
        candidates.append(options)
        reasons.append(reason)
        turn_areas.append(areas)
        progress(50 * (index + 1) / (len(lines) - 1))

    choices = _initial_route(candidates, lines, check)
    if settings.mode == "Simple" and settings.turn_fallback:
        recovered = False
        for index, choice in enumerate(choices):
            if choice is not None or index in overrides or reasons[index] in NO_HEADLAND:
                continue
            check()
            attempts[index].append(("Simple", reasons[index] or "recortes_incompatibles"))
            options, reason, _ = _loop_candidates(headlands, *lines[index:index + 2], fallback, boundary, check,
                                                  attempts[index])
            candidates[index] = (*candidates[index], *options)
            recovered |= bool(options)
            if options:
                reasons[index] = ""
            elif _pass_offset(*lines[index:index + 2])[2] < PARALLEL_ANGLE and reason != "fuera_del_limite":
                reasons[index] = "borde_paralelo"
        if recovered:
            choices = _initial_route(candidates, lines, check)
    remaining, area, evaluations, coverage, regions = None, None, 0, (), ()
    if settings.mode == "BOTA" or forced_bota:
        radii = settings.fillet_radii()
        # A dislocated turn can supply a geometrically valid connection when
        # no normal turn fits. Keep the normal turns already found.
        choices = list(choices)
        for index, choice in enumerate(choices):
            if choice is not None or reasons[index] in {"sin_cabecera", "cabecera_ambigua"}:
                continue
            if settings.mode == "Simple" and not overrides.get(index, DEFAULT_TURN_OVERRIDE).forces_bota:
                continue
            before = choices[index - 1] if index else None
            after = choices[index + 1] if index + 1 < len(choices) else None
            retry_headland = reasons[index] == "cabecera_sin_espacio"
            for radius in radii:
                check()
                options, reason, areas = options_at(index, (True, True), radius)
                if reason:
                    reasons[index] = reason
                retry_headland |= reason == "cabecera_sin_espacio"
                viable = [option for option in options
                          if _fits(before, option, lines[index]) and _fits(option, after, lines[index + 1])]
                if viable:
                    best = min(viable, key=_maneuver_priority)
                    if choice is None or _maneuver_priority(best) < _maneuver_priority(choice):
                        choice = best
                        choices[index], turn_areas[index] = choice, areas
                        if best.bota_count <= 1 and not best.has_short_straight:
                            break
            if choice is None and retry_headland:
                choice, areas = _recover_headland_turn(options_at, lines, index, before, after, settings, target, check)
                if choice is not None:
                    choices[index], turn_areas[index] = choice, areas
                elif reasons[index] not in {"fuera_del_limite", "sin_cabecera", "cabecera_ambigua"}:
                    reasons[index] = "cabecera_sin_espacio"

        # A smaller radius can still yield a longer straight without losing coverage.
        regions = _coverage_areas(turn_areas, target)
        evaluation_limit = max(EVALUATION_LIMIT, EVALUATIONS_PER_TURN * len(choices))
        for stage, radius in enumerate(radii):
            check()
            if evaluations >= evaluation_limit:
                break
            stage_options = [()] * len(choices)
            stage_areas = turn_areas.copy()
            complete_turns = set()
            search_needed = False
            for index, (choice, (areas, region)) in enumerate(zip(choices, regions)):
                check()
                if choice is None or (region.isEmpty() and not choice.has_short_straight):
                    continue
                before = choices[index - 1] if index else None
                after = choices[index + 1] if index + 1 < len(choices) else None
                gap = _turn_gap(lines, index, choice, before, after, region, settings.width)
                departure_gap, arrival_gap = _uncovered_at_ends(gap, areas)
                complete = max(departure_gap, arrival_gap) <= AREA_TOLERANCE
                if complete and not choice.has_short_straight:
                    continue
                override = overrides.get(index, DEFAULT_TURN_OVERRIDE)
                ends = (departure_gap > AREA_TOLERANCE or choice.fixed_radius is not None,
                        arrival_gap > AREA_TOLERANCE or choice.variable_radius is not None)
                ends = tuple(needed and (end.kind == "bota3" or (end.kind == "auto" and settings.mode == "BOTA"))
                             for needed, end in zip(ends, (override.departure, override.arrival)))
                if not any(ends):
                    continue
                if stage and all(not needed or end.radius is not None
                                 for needed, end in zip(ends, (override.departure, override.arrival))):
                    continue
                search_needed = True
                options, _, proposed_areas = options_at(index, ends, radius)
                if complete:
                    options = tuple(option for option in options if _maneuver_priority(option) < _maneuver_priority(choice))
                if any(option.bota_count for option in options):
                    stage_options[index], stage_areas[index] = options, proposed_areas
                    if complete:
                        complete_turns.add(index)
                        stage_areas[index] = tuple(previous.combine(proposed) for previous, proposed in
                                                   zip(turn_areas[index], proposed_areas))
            if not search_needed:
                break
            if any(stage_options):
                stage_regions = _coverage_areas(stage_areas, target)
                available = evaluation_limit - evaluations
                budget = max(1, available // (len(radii) - stage))
                improved, used = _optimize(choices, stage_options, stage_regions, complete_turns, lines, settings,
                                           check, budget)
                for index, (old, new) in enumerate(zip(choices, improved)):
                    if old is not new:
                        turn_areas[index] = stage_areas[index]
                        regions[index] = stage_regions[index]
                choices = improved
                evaluations += used
            progress(50 + 48 * (stage + 1) / len(radii))

        if settings.extra_guide_clearances():
            choices = list(choices)
            for index, choice in enumerate(choices):
                check()
                override = overrides.get(index, DEFAULT_TURN_OVERRIDE)
                allowed = tuple(end.kind == "bota3" or (end.kind == "auto" and settings.mode == "BOTA")
                                for end in (override.departure, override.arrival))
                if not any(allowed):
                    continue
                if choice is None:
                    if reasons[index] in {"sin_cabecera", "cabecera_ambigua"}:
                        continue
                    ends = allowed
                else:
                    areas, region = regions[index]
                    if region.isEmpty():
                        continue
                    before = choices[index - 1] if index else None
                    after = choices[index + 1] if index + 1 < len(choices) else None
                    gap = _turn_gap(lines, index, choice, before, after, region, settings.width)
                    gaps = _uncovered_at_ends(gap, areas)
                    if max(gaps) <= AREA_TOLERANCE:
                        continue
                    ends = tuple(permitted and (uncovered > AREA_TOLERANCE or radius is not None)
                                 for permitted, uncovered, radius in zip(allowed, gaps,
                                                                         (choice.fixed_radius, choice.variable_radius)))
                if any(ends):
                    recovered, used = _recover_guide_range(options_at, index, ends, lines, choices, turn_areas, regions,
                                                           settings, target, check)
                    evaluations += used
                    if recovered is not None:
                        choices[index], turn_areas[index], regions[index] = recovered
    choices = _finalize_vertices(choices, lines, settings, regions, boundary, check)
    if settings.mode == "BOTA" or forced_bota:
        coverage, remaining, area = _evaluate_turns(choices, regions, lines, settings, check)
    geometries = _pass_geometries(lines, choices)
    pending = tuple("" if choice else reason or "recortes_incompatibles" for choice, reason in zip(choices, reasons))
    explanations = []
    for index, choice in enumerate(choices):
        if choice is not None:
            explanations.append(None)
            continue
        tried = attempts[index]
        if not tried or pending[index] == "recortes_incompatibles":
            tried = [*tried, ("Lazo-Lámpara" if settings.mode == "Lazo" else settings.mode, pending[index])]
        explanations.append(PendingTurn(tuple(dict.fromkeys(tried)), *_pass_offset(*lines[index:index + 2]),
                                        2 * settings.minimum))
    long_cuts = tuple(index for index, choice in enumerate(choices)
                      if choice is not None and _has_long_cut(choice, settings))
    # At the ends of the passes the straight is a true extension. On the headland it is part of the pass.
    on_pass = settings.mode == "Lazo" and settings.loop_on_headland and settings.loop_straight > EPS
    bent_straights = tuple(index for index, choice in enumerate(choices) if on_pass and choice is not None
                           and _has_bent_straight(choice, lines[index:index + 2], settings.loop_straight))
    progress(100)
    return Result(tuple(passages), directions, geometries, choices, pending, remaining, area, evaluations, coverage,
                  tuple(explanations), long_cuts, bent_straights)
