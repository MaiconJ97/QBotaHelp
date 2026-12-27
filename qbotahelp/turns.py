"""Tangent connections from a directed headland into the body of a work line."""

from dataclasses import dataclass
from itertools import pairwise
from math import asin, atan2, degrees, isfinite, pi, sqrt, tan

from qgis.core import Qgis, QgsGeometry, QgsPointXY

from .geometry import (
    DEFAULT_VERTEX_SPACING,
    EPS,
    Arc,
    Point,
    VertexArc,
    densify,
    intersection,
    join_points,
    sign,
)

GUIDE_CLEARANCE = 0.2
BOTA_MAX_STRAIGHT = 10.0


@dataclass(frozen=True, slots=True)
class FilletBand:
    """Angle interval in degrees with a radius and optional chord limit in metres."""

    lower: float
    upper: float
    radius: float
    vertex_spacing: float = 0.0


DEFAULT_FILLET_BANDS = (
    FilletBand(87, 90, 10),
    FilletBand(90, 120, 12.5),
    FilletBand(120, 135, 15),
    FilletBand(135, 180, 18),
)


def validate_fillet_bands(bands):
    ordered = sorted(bands, key=lambda band: band.lower)
    previous_limit = 0.0
    for band in ordered:
        if not 0 <= band.lower < band.upper <= 180 or not isfinite(band.radius) or band.radius <= 0:
            raise ValueError("Cada rango debe tener ángulos entre 0° y 180°, un inicio menor que el fin y un radio positivo.")
        if band.lower < previous_limit:
            raise ValueError("Los rangos de ángulo no pueden superponerse.")
        if not isfinite(band.vertex_spacing) or band.vertex_spacing < 0:
            raise ValueError("La distancia máxima por rango debe ser positiva o usar el máximo compartido.")
        previous_limit = band.upper
    return tuple(ordered)


@dataclass(frozen=True, slots=True)
class Connection:
    """Single directed junction from headland to work line, with both stations.

    ``length`` measures the solved curve. ``points`` are its sampled geometry.
    ``vertex_arcs`` preserve the original circles for later resampling.
    """

    head_station: float
    guide_station: float
    points: tuple
    length: float
    bota_radius: float | None = None
    preference: tuple = ()
    fillet_radius: float | None = None
    straight: float = 0.0
    anchor_shift: float = 0.0
    guide_clearance: float | None = None
    vertex_arcs: tuple[VertexArc, ...] = ()


def _offset_hit(a, b, offset_a, offset_b):
    return intersection(a.start + offset_a, a.direction, b.start + offset_b, b.direction)


def _follows(line, segment, station, arriving):
    return line.heading(station, arriving).dot(segment.direction) >= 1 - EPS


def as_geometry(points):
    return QgsGeometry.fromPolylineXY([QgsPointXY(point.x, point.y) for point in points])


def junction_angle(headland, station, guide):
    cab_arm = headland.heading(station, True) * -1
    guide_arm = guide.segments[0].direction
    return degrees(atan2(abs(cab_arm.cross(guide_arm)), cab_arm.dot(guide_arm)))


def botafillet_band(angle, bands):
    """Find the inclusive-lower angle band, including 180° at the final upper bound."""
    angle = round(angle, 8)
    for band in bands:
        if band.lower <= angle < band.upper or angle == band.upper == 180:
            return band
    return None


def botafillet_radius(angle, minimum, bands=DEFAULT_FILLET_BANDS):
    band = botafillet_band(angle, bands)
    return max(minimum, band.radius) if band else minimum


def _crosses_arm(arc, arm, start, end):
    overlap = arc.intersection(arm)
    if overlap.lastError():
        return True
    for vertex in overlap.vertices():
        point = Point(vertex.x(), vertex.y())
        if min((point - start).norm(), (point - end).norm()) > 0.001:
            return True
    return False


def simple_connections(headland, station, guide, radius, tolerance, spacing=DEFAULT_VERTEX_SPACING,
                       *, vertex_limit=0.0, extend_acute=False):
    """Yield BOTAFILLET candidates near a headland station in travel order.

    The headland approaches the junction and the guide leaves it.
    ``vertex_limit`` supplies a band-specific chord limit when positive.
    ``extend_acute`` retries an empty search farther along the retained arms.
    """
    window = 4 * radius + tolerance
    found = False
    for candidate in _simple_arc_connections(headland, station, guide, radius, tolerance, spacing, vertex_limit, window):
        found = True
        yield candidate

    # A guide already tangent to the headland can enter with zero curvature.
    tip = guide.points[0]
    guide_direction = guide.segments[0].direction
    for a in headland.near(station, tolerance):
        projected = a.projection(tip)
        along = a.station + projected
        if (a.contains(projected) and (a.point(projected) - tip).norm() <= EPS
                and headland.heading(along, True).dot(guide_direction) >= 1 - EPS):
            found = True
            yield Connection(along, 0.0, (tip,), 0.0)

    if found or not extend_acute:
        return
    cab_arm = headland.heading(station, True) * -1
    angle = atan2(abs(cab_arm.cross(guide_direction)), cab_arm.dot(guide_direction))
    if angle > EPS:
        # The tangent setback on straight arms grows as the retained angle closes.
        extended = radius / tan(angle / 2) + radius + tolerance
        if extended > window:
            yield from _simple_arc_connections(
                headland, station, guide, radius, tolerance, spacing, vertex_limit, extended,
            )


def _simple_arc_connections(headland, station, guide, radius, tolerance, spacing, vertex_limit, window):
    joint = headland.point(station)
    cab_arm = headland.heading(station, True) * -1
    guide_arm = guide.segments[0].direction
    local_headland = as_geometry(headland.slice(max(0.0, station - window), min(headland.length, station + window)))
    local_guide = as_geometry(guide.slice(0.0, min(guide.length, window)))
    for a in headland.near(station, window):
        for b in guide.near(0, window):
            for side in (-1, 1):
                normal_a = a.direction.left() * (side * radius)
                normal_b = b.direction.left() * (side * radius)
                center = _offset_hit(a, b, normal_a, normal_b)
                if center is None:
                    continue
                if (center - joint).dot(cab_arm) <= EPS or (center - joint).dot(guide_arm) <= EPS:
                    continue
                start, end = center - normal_a, center - normal_b
                along_a, along_b = a.projection(start), b.projection(end)
                if not a.contains(along_a) or not b.contains(along_b):
                    continue
                turn = Arc(center, radius, start, end, side)
                angle = turn.sweep
                head_station = a.station + along_a
                guide_station = b.station + along_b
                if (EPS < angle <= pi + EPS and station - window <= head_station <= station + tolerance
                        and guide_station <= window
                        and _follows(headland, a, head_station, True) and _follows(guide, b, guide_station, False)):
                    points = turn.sample(turn.steps_for_chord(vertex_limit)) if vertex_limit else turn.points(spacing)
                    arc = as_geometry(points)
                    if (_crosses_arm(arc, local_headland, start, end)
                            or _crosses_arm(arc, local_guide, start, end)):
                        continue
                    distance = abs(head_station - station)
                    yield Connection(head_station, guide_station, points, radius * angle,
                                     preference=(max(distance, guide_station), distance + guide_station),
                                     fillet_radius=radius, vertex_arcs=(VertexArc(turn, vertex_limit),))


def _circle_roots(segment, origin, center, radius):
    delta = origin - center
    projection = delta.dot(segment.direction)
    square = radius * radius - delta.cross(segment.direction) ** 2
    if square < -EPS:
        return ()
    reach = sqrt(max(0.0, square))
    return -projection - reach, -projection + reach


def _turn_centers(headland, station, guide, radius, width, anchor_shift=0.0, *, guide_clearance=GUIDE_CLEARANCE):
    # As in BOTA3, the intersection of the two implement offsets must be
    # reached by the external radius of the principal circle.
    joint = headland.point(station)
    head_direction = headland.heading(station, True)
    guide_direction = guide.segments[0].direction
    cross = head_direction.cross(guide_direction)
    if abs(cross) <= EPS:
        return
    window = 2 * width
    cab = as_geometry(headland.slice(max(0, station - window), min(headland.length, station + window)))
    guide_window = max(50.0, 2 * (radius + width / 2))
    line = as_geometry(guide.slice(0, min(guide.length, guide_window)))
    cab_offset = cab.offsetCurve(sign(cross) * width / 2, 16, Qgis.JoinStyle.Miter, 2)
    guide_offset = line.offsetCurve(-sign(cross) * (width / 2 + guide_clearance), 16, Qgis.JoinStyle.Miter, 2)
    crossing = cab_offset.intersection(guide_offset)
    if crossing.isEmpty() or crossing.lastError() or crossing.type() != Qgis.GeometryType.Point:
        return
    target = min((Point(vertex.x(), vertex.y()) for vertex in crossing.vertices()),
                 key=lambda point: (point - joint).norm())
    segments = headland.near(station, window)
    reach = radius + width / 2
    for a in segments:
        normal = a.direction.left()
        side = sign((target - a.start).dot(normal))
        offset = normal * (side * radius)
        for distance in _circle_roots(a, a.start + offset, target, reach):
            if not a.contains(distance) or not _follows(headland, a, a.station + distance, True):
                continue
            # Shift an exact solution along its own tangent. The change in
            # reach at the offset crossing is bounded by the shift.
            distance += anchor_shift
            along = a.station + distance
            if a.contains(distance) and abs(along - station) <= window and _follows(headland, a, along, True):
                anchor = a.point(distance)
                # BOTA3 cuts toward the reflection of the offset intersection
                # across the anchor. The arc must leave in the opposite direction.
                if (target - anchor).dot(a.direction) <= EPS:
                    continue
                center = anchor + offset
                yield (center - joint).norm(), along, anchor, center, side

    if anchor_shift:
        return

    # A digitized curved headland can jump across the offset circle at a
    # vertex. Keep tangency to the incoming arm and let the swath check
    # verify the small difference within the BOTA3 guide clearance.
    for incoming, outgoing in pairwise(segments):
        anchor = outgoing.start
        along = outgoing.station
        if abs(along - station) > window:
            continue
        direction = target - anchor
        normal = incoming.direction.left()
        next_normal = outgoing.direction.left()
        side = sign(direction.dot(normal))
        if direction.dot(incoming.direction) <= EPS or sign(direction.dot(next_normal)) != side:
            continue
        center = anchor + normal * (side * radius)
        next_center = anchor + next_normal * (side * radius)
        incoming_error = (target - center).norm() - reach
        outgoing_error = (target - next_center).norm() - reach
        if incoming_error * outgoing_error < 0 and abs(incoming_error) <= guide_clearance:
            yield (center - joint).norm(), along, anchor, center, side


def bota_straight_lengths(radius):
    intermediate = (fraction * 0.75 * radius for fraction in (1, 0.75, 0.5, 0.25))
    return (BOTA_MAX_STRAIGHT, *(length for length in intermediate if 1.0 < length < BOTA_MAX_STRAIGHT), 1.0)


def bota_connections(headland, station, guide, radius, fillet_radius, width, spacing=DEFAULT_VERTEX_SPACING,
                     *, anchor_shift=0.0, guide_clearance=GUIDE_CLEARANCE, minimum_spacing=0.0,
                     turn_spacing=0.0, fillet_spacing=0.0):
    """Yield BOTA3 connections made of a main arc, tangent straight and fillet.

    ``radius`` and ``fillet_radius`` set the two circles. ``width`` and
    ``guide_clearance`` determine the offset from the guide. Each arc inherits
    ``spacing`` when its own limit is zero. Dimensions are in metres.
    """
    centers = sorted(
        _turn_centers(headland, station, guide, radius, width, anchor_shift, guide_clearance=guide_clearance),
        key=lambda option: option[:2],
    )
    # Keep the closest local circle first, with alternate circles available for
    # range and coverage evaluation when assembling the two sides of a jump.
    window = max(50.0, 2 * (radius + width / 2), 2 * fillet_radius + 2 * width)
    max_travel = 2 * pi - 4 * asin(min(1.0, 0.9 / (2 * radius)))
    combined_radii = radius + fillet_radius
    for straight in bota_straight_lengths(radius):
        center_distance = sqrt(combined_radii ** 2 + straight ** 2)
        for center_distance_to_joint, along, anchor, center, side in centers[:4]:
            for b in guide.near(0, window):
                normal = b.direction.left() * (-side * fillet_radius)
                for distance in _circle_roots(b, b.start + normal, center, center_distance):
                    guide_station = b.station + distance
                    if (not b.contains(distance) or guide_station > window
                            or not _follows(guide, b, guide_station, False)):
                        continue
                    end = b.point(distance)
                    fillet_center = end + normal
                    axis = (fillet_center - center) * (1 / center_distance)
                    radial = (axis * combined_radii - axis.left() * (side * straight)) * (1 / center_distance)
                    leave = center + radial * radius
                    enter = fillet_center - radial * fillet_radius
                    turn = Arc(center, radius, anchor, leave, side)
                    fillet = Arc(fillet_center, fillet_radius, enter, end, -side)
                    turn_angle, fillet_angle = turn.sweep, fillet.sweep
                    if not (0.05 < turn_angle < max_travel and EPS < fillet_angle <= pi + EPS):
                        continue
                    fillet_points = (fillet.sample(fillet.steps_for_chord(fillet_spacing)) if fillet_spacing
                                     else fillet.points(spacing, minimum_spacing=minimum_spacing))
                    clearances = [(point - center).norm() - radius for point in fillet_points[1:-1]]
                    if clearances and min(clearances) < -0.001:
                        continue
                    externality = sum(clearances) / max(1, len(clearances))
                    length = radius * turn_angle + straight + fillet_radius * fillet_angle
                    bridge = densify((leave, enter), spacing, minimum_spacing=minimum_spacing) if minimum_spacing else ()
                    turn_points = (turn.sample(turn.steps_for_chord(turn_spacing)) if turn_spacing
                                   else turn.points(spacing, minimum_spacing=minimum_spacing))
                    path = join_points(turn_points, bridge, fillet_points)
                    yield Connection(along, guide_station, path, length, radius,
                                     (-straight, center_distance_to_joint, -externality), fillet_radius,
                                     straight=straight, anchor_shift=anchor_shift, guide_clearance=guide_clearance,
                                     vertex_arcs=(VertexArc(turn, turn_spacing), VertexArc(fillet, fillet_spacing)))
