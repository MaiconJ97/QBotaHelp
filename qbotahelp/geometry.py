"""Planar geometry in metres. Generated arcs are solved before sampling."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace
from itertools import pairwise
from math import (
    acos,
    asin,
    atan2,
    ceil,
    cos,
    floor,
    hypot,
    isfinite,
    pi,
    sin,
    sqrt,
    tan,
    tau,
)

EPS = 1e-7
DEFAULT_VERTEX_SPACING = 0.5
ARC_TOLERANCE = 0.01
# Lateral deviation allowed when vertex verification resamples a headland run.
MERGE_TOLERANCE = 0.05


@dataclass(frozen=True, slots=True)
class Point:
    x: float
    y: float

    def __add__(self, other):
        return Point(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Point(self.x - other.x, self.y - other.y)

    def __mul__(self, scale):
        return Point(self.x * scale, self.y * scale)

    def dot(self, other):
        return self.x * other.x + self.y * other.y

    def cross(self, other):
        return self.x * other.y - self.y * other.x

    def left(self):
        return Point(-self.y, self.x)

    def norm(self):
        return hypot(self.x, self.y)


@dataclass(frozen=True, slots=True)
class Segment:
    start: Point
    direction: Point
    station: float
    length: float

    def point(self, distance):
        return self.start + self.direction * distance

    def projection(self, point):
        return (point - self.start).dot(self.direction)

    def contains(self, distance):
        return -EPS <= distance <= self.length + EPS


class Line:
    """Directed polyline with cumulative stations in metres.

    Consecutive points within EPS are collapsed. A line requires at least two
    distinct points. Reversing it measures stations from the former endpoint.
    """

    def __init__(self, points):
        vertices = []
        stations = []
        pieces = []
        for point in points:
            if not isfinite(point.x) or not isfinite(point.y):
                raise ValueError("La línea contiene una coordenada inválida.")
            if not vertices:
                vertices.append(point)
                stations.append(0.0)
                continue
            delta = point - vertices[-1]
            length = delta.norm()
            if length > EPS:
                pieces.append(Segment(vertices[-1], delta * (1 / length), stations[-1], length))
                vertices.append(point)
                stations.append(stations[-1] + length)
        if not pieces:
            raise ValueError("La línea debe tener al menos dos vértices distintos.")
        self.points = tuple(vertices)
        self.stations = tuple(stations)
        self.segments = tuple(pieces)
        self.length = stations[-1]

    def reverse(self):
        return Line(reversed(self.points))

    def point(self, station):
        station = max(0.0, min(self.length, station))
        index = min(bisect_right(self.stations, station) - 1, len(self.segments) - 1)
        segment = self.segments[index]
        return segment.point(station - segment.station)

    def slice(self, start, end):
        """Return an ordered station interval, interpolating the two endpoints."""
        return join_points(
            (self.point(start),),
            (point for station, point in zip(self.stations, self.points) if start < station < end),
            (self.point(end),),
        )

    def near(self, station, window):
        low, high = station - window, station + window
        first = max(0, bisect_right(self.stations, low) - 1)
        last = bisect_right(self.stations, high)
        return self.segments[first:last]

    def heading(self, station, arriving):
        if arriving:
            index = bisect_left(self.stations, station - EPS) - 1
        else:
            index = bisect_right(self.stations, station + EPS) - 1
        index = max(0, min(index, len(self.segments) - 1))
        return self.segments[index].direction

    def locate(self, point):
        """Return the nearest station and its perpendicular or endpoint distance."""
        best_distance = float("inf")
        best_station = 0.0
        for segment in self.segments:
            local = max(0.0, min(segment.length, segment.projection(point)))
            distance = (point - segment.point(local)).norm()
            if distance < best_distance:
                best_distance = distance
                best_station = segment.station + local
        return best_station, best_distance


@dataclass(frozen=True, slots=True)
class Arc:
    """Oriented circle interval. Direction is +1 counterclockwise or -1 clockwise."""

    center: Point
    radius: float
    start: Point
    end: Point
    direction: int

    @property
    def sweep(self):
        a = self.start - self.center
        b = self.end - self.center
        return (self.direction * atan2(a.cross(b), a.dot(b))) % tau

    def points(self, spacing=DEFAULT_VERTEX_SPACING, *, minimum_spacing=0.0):
        """Sample the arc with its exact endpoints for the initial geometry search."""
        sweep = self.sweep
        chord_angle = 2 * acos(max(-1.0, 1 - ARC_TOLERANCE / self.radius))
        steps = max(1, ceil(sweep / min(chord_angle, spacing / self.radius)))
        if minimum_spacing > EPS:
            minimum_angle = 2 * asin(min(1.0, minimum_spacing / (2 * self.radius)))
            limit = floor((sweep + EPS) / minimum_angle)
            # Keep the original contacts and represent large sweeps even if the spacing is infeasible.
            steps = max(1, ceil(sweep / (pi / 2)), min(steps, limit))
        return self.sample(steps)

    def sample(self, steps):
        radial = self.start - self.center
        initial = atan2(radial.y, radial.x)
        sweep = self.sweep
        angles = (initial + self.direction * sweep * i / steps for i in range(1, steps))
        return (self.start, *(self.center + Point(cos(a), sin(a)) * self.radius for a in angles), self.end)

    def steps_for_chord(self, maximum):
        """Return the segment count needed for the chord limit and ARC_TOLERANCE."""
        by_spacing = 2 * asin(min(1.0, (maximum + EPS) / (2 * self.radius)))
        by_precision = 4 * asin(sqrt(min(0.5, ARC_TOLERANCE / (2 * self.radius))))
        return max(1, ceil(self.sweep / min(by_spacing, by_precision)))


@dataclass(frozen=True, slots=True)
class VertexArc:
    """An analytic arc with an optional spacing limit and source headland section.

    ``slack`` is the lateral deviation still available at a headland corner, up to
    MERGE_TOLERANCE. A corner with slack does not need vertices at its tangencies.
    """

    arc: Arc
    maximum: float = 0.0
    reference: tuple = ()
    slack: float = 0.0

    @property
    def mergeable(self):
        return self.slack > 0

    def reverse(self):
        arc = self.arc
        return replace(self, arc=replace(arc, start=arc.end, end=arc.start, direction=-arc.direction))


def vertex_spans(points, arcs):
    """Pair the sampled path with the solved arcs, leaving intervening polylines intact."""
    cursor = 0
    for spec in arcs:
        arc = spec.arc
        if (arc.end - arc.start).norm() <= EPS and arc.sweep <= pi:
            continue
        start = next(i for i in range(cursor, len(points)) if (points[i] - arc.start).norm() <= EPS)
        end = next(i for i in range(start + 1, len(points)) if (points[i] - arc.end).norm() <= EPS)
        if cursor < start:
            yield points[cursor:start + 1], None
        yield points[start:end + 1], spec
        cursor = end
    if cursor < len(points) - 1:
        yield points[cursor:], None


def straight_runs(points):
    """Split at direction changes, keeping even short noncollinear segments."""
    start = 0
    axis = points[1] - points[0]
    direction = axis * (1 / axis.norm())
    for index, (first, second) in enumerate(pairwise(points), start=1):
        offset = second - points[start]
        if abs(offset.cross(direction)) > EPS or (second - first).dot(direction) <= 0:
            yield points[start:index]
            start = index - 1
            axis = second - first
            direction = axis * (1 / axis.norm())
    yield points[start:]


def adjust_vertices(points, spec, minimum, maximum):
    """Resample one straight run or arc between fixed endpoints.

    Args:
        points: Ordered sample, including both endpoints.
        spec: VertexArc for circular interpolation, or None for a straight run.
        minimum: Desired minimum chord length in metres. Zero retains interior vertices.
        maximum: Maximum chord length in metres.

    Returns:
        The adjusted points. The maximum and arc precision take priority when the
        minimum is incompatible with the span.
    """
    lengths = tuple((end - start).norm() for start, end in pairwise(points))
    parts = ()
    if spec is not None:
        arc = spec.arc
        parts = tuple(replace(arc, start=start, end=end) for start, end in pairwise(points))
    if (min(lengths) >= minimum - EPS and max(lengths) <= maximum + EPS
            and all(part.steps_for_chord(maximum) == 1 for part in parts)):
        return points
    if spec is None:
        return densify(points if minimum == 0 else (points[0], points[-1]), maximum + EPS)
    if minimum == 0:
        return join_points(*(part.sample(part.steps_for_chord(maximum)) for part in parts))
    return arc.sample(arc.steps_for_chord(maximum))


def vertex_groups(points, arcs):
    """Split a path at the contacts that must remain vertices.

    Each group is a list of ``(points, spec)`` spans. Mergeable headland corners
    share a group with the straight runs that touch them.
    """
    groups = []
    joins = False
    for section, spec in vertex_spans(points, arcs):
        if spec is not None:
            if spec.mergeable and joins:
                groups[-1].append((section, spec))
            else:
                groups.append([(section, spec)])
            joins = spec.mergeable
            continue
        for run in straight_runs(section):
            if joins:
                groups[-1].append((run, None))
            else:
                groups.append([(run, None)])
            joins = False
        joins = True
    return groups


def _move_contact(group, point, *, first):
    index = 0 if first else -1
    points, spec = group[index]
    points = (point, *points[1:]) if first else (*points[:-1], point)
    if spec is not None:
        spec = replace(spec, arc=replace(spec.arc, **{"start" if first else "end": point}))
    group[index] = points, spec


def collapse_contacts(groups):
    """Fuse the ends of groups shorter than ARC_TOLERANCE, keeping both path endpoints."""
    result = []
    pending = None
    for group in groups:
        group = list(group)
        if pending is not None:
            _move_contact(group, pending, first=True)
            pending = None
        start, end = group[0][0][0], group[-1][0][-1]
        length = sum((b - a).norm() for points, _ in group for a, b in pairwise(points))
        if length >= ARC_TOLERANCE:
            result.append(group)
        elif result:
            before, spec = result[-1][-1][1], group[0][1]
            if before and spec and before.arc.center == spec.arc.center:
                # Two pieces of one circle meet at a headland contact.
                pending = start
            else:
                _move_contact(result[-1], end, first=False)
        else:
            pending = start
    return result if pending is None else groups


def merge_vertices(group, minimum, maximum):
    """Resample straight runs and mergeable corners as one path between fixed ends.

    New vertices lie on the solved path. Each chord stays within MERGE_TOLERANCE of
    it, or within the smallest slack of the corners it spans. That limit and the
    maximum take priority over the minimum.
    """
    points = join_points(*(section for section, _ in group))
    if all(minimum - EPS <= (end - start).norm() <= maximum + EPS for start, end in pairwise(points)):
        return points
    stations = [0.0]
    for section, spec in group:
        length = spec.arc.radius * spec.arc.sweep if spec else (section[-1] - section[0]).norm()
        stations.append(stations[-1] + length)
    total = stations[-1]

    def locate(station):
        index = max(0, min(bisect_right(stations, station) - 1, len(group) - 1))
        section, spec = group[index]
        offset = station - stations[index]
        if spec is None:
            return section[0] + (section[-1] - section[0]) * (offset / (stations[index + 1] - stations[index]))
        arc = spec.arc
        radial = arc.start - arc.center
        angle = arc.direction * offset / arc.radius
        return arc.center + radial * cos(angle) + radial.left() * sin(angle)

    def fits(start, end):
        first = max(0, bisect_right(stations, start) - 1)
        last = min(len(group), bisect_left(stations, end))
        origin = locate(start)
        chord = locate(end) - origin
        length = chord.norm()
        if length > maximum + EPS:
            return False
        if last - first == 1 and group[first][1] is None:
            return True
        normal = chord.left() * (1 / length)
        checks = [locate(station) for station in stations[first + 1:last]]
        for index in range(first, last):
            spec = group[index][1]
            if spec is None:
                continue
            # The farthest interior point of an arc has a tangent parallel to the chord.
            for side in (-1, 1):
                point = spec.arc.center + normal * (side * spec.arc.radius)
                station = stations[index] + spec.arc.radius * replace(spec.arc, end=point).sweep
                if max(start, stations[index]) < station < min(end, stations[index + 1]):
                    checks.append(point)
        limit = min((spec.slack for _, spec in group[first:last] if spec), default=MERGE_TOLERANCE)
        return all(abs((point - origin).dot(normal)) <= limit for point in checks)

    selected = [0.0]
    while selected[-1] < total - EPS:
        start = selected[-1]
        end = min(total, start + maximum)
        if not fits(start, end):
            # Corners have at least ARC_TOLERANCE of slack, so a chord this short always fits.
            low, high = start + min(ARC_TOLERANCE, maximum), end
            for _ in range(12):
                middle = (low + high) / 2
                if fits(start, middle):
                    low = middle
                else:
                    high = middle
            end = low
        selected.append(end)
    selected[-1] = total

    def valid(values):
        return all(fits(start, end) and (locate(end) - locate(start)).norm() >= minimum - EPS
                   for start, end in pairwise(values))

    if len(selected) > 2 and not valid(selected[-2:]):
        # Spread the short remainder over as few preceding chords as possible.
        for count in range(2, min(len(selected), 25)):
            start = selected[-1 - count]
            tails = ([start + (total - start) * i / steps for i in range(steps + 1)] for steps in (count - 1, count))
            tail = next((values for values in tails if valid(values)), None)
            if tail is not None:
                selected[-1 - count:] = tail
                break
    return join_points((points[0],), (locate(station) for station in selected[1:-1]), (points[-1],))


def join_points(*parts):
    points = []
    for part in parts:
        for point in part:
            if not points or (point - points[-1]).norm() > EPS:
                points.append(point)
    return tuple(points)


def densify(points, spacing, *, minimum_spacing=0.0):
    """Subdivide existing chords in place, keeping their original endpoints."""
    if not points:
        return ()
    result = [points[0]]
    for start, end in pairwise(points):
        delta = end - start
        length = delta.norm()
        steps = max(1, ceil(length / spacing))
        if minimum_spacing > 0:
            steps = min(steps, max(1, floor((length + EPS) / minimum_spacing)))
        result.extend(start + delta * (index / steps) for index in range(1, steps))
        result.append(end)
    return tuple(result)


def intersection(first, first_direction, second, second_direction):
    cross = first_direction.cross(second_direction)
    if abs(cross) <= EPS:
        return None
    return first + first_direction * ((second - first).cross(second_direction) / cross)


def sign(value):
    return 1 if value >= 0 else -1


def _corner_arc(incoming, outgoing, angle, radius):
    direction = sign(angle)
    incoming_normal = incoming.direction.left() * (direction * radius)
    if abs(incoming.station + incoming.length - outgoing.station) <= EPS:
        # Compute setbacks at the shared vertex without intersecting near-parallel offsets.
        setback = radius * tan(abs(angle) / 2)
        before = incoming.length - setback
        if not incoming.contains(before) or not outgoing.contains(setback):
            return None
        start = incoming.point(before)
        end = outgoing.point(setback)
        center = start + incoming_normal
        return outgoing.station - setback, outgoing.station + setback, Arc(center, radius, start, end, direction)

    outgoing_normal = outgoing.direction.left() * (direction * radius)
    center = intersection(incoming.start + incoming_normal, incoming.direction,
                          outgoing.start + outgoing_normal, outgoing.direction)
    if center is None:
        return None
    start = center - incoming_normal
    end = center - outgoing_normal
    before = incoming.projection(start)
    after = outgoing.projection(end)
    if not incoming.contains(before) or not outgoing.contains(after):
        return None
    return incoming.station + before, outgoing.station + after, Arc(center, radius, start, end, direction)


def _headland_corner(arc, angle, tolerance):
    deviation = arc.radius * (1 - cos(angle / 2))
    slack = min(MERGE_TOLERANCE, tolerance - deviation)
    return VertexArc(arc, slack=slack if slack >= ARC_TOLERANCE else 0.0)


def _within_distance(path, reference, tolerance):
    distances = [reference.locate(point)[1] for point in path.points]
    for segment, before, after in zip(path.segments, distances, distances[1:]):
        checks = [(0.0, segment.length, before, after)]
        while checks:
            start, end, first, last = checks.pop()
            if max(first, last) > tolerance:
                return False
            # Distance to the other line can grow by at most the distance travelled.
            if (first + last + end - start) / 2 <= tolerance:
                continue
            if end - start <= EPS:
                return False
            station = (start + end) / 2
            middle = reference.locate(segment.point(station))[1]
            checks.extend(((start, station, first, middle), (station, end, middle, last)))
    return True


def _grouped_corners(line, corners, radius, tolerance, spacing, arcs):
    if tolerance <= EPS:
        return None
    # An earlier tangency leaves at least as much room for the next arc.
    solutions = [(0.0, None, (), None)] + [None] * len(corners)
    for first, (vertex, angle) in enumerate(corners):
        previous = solutions[first]
        if previous is None:
            continue
        incoming = line.segments[vertex - 1]
        sweep = 0.0
        for last in range(first, len(corners)):
            next_vertex, turn = corners[last]
            outgoing = line.segments[next_vertex]
            sweep += turn
            if (sign(turn) != sign(angle) or abs(sweep) >= pi
                    or outgoing.station - incoming.station - incoming.length > pi * radius + 2 * tolerance):
                break
            option = _corner_arc(incoming, outgoing, sweep, radius)
            if option is None:
                continue
            start, end, arc = option
            if end - start <= EPS or (arc.end - arc.start).norm() <= EPS:
                continue
            existing = solutions[last + 1]
            if start < previous[0] - EPS or (existing is not None and end >= existing[0] - EPS):
                continue
            reference = ()
            if first == last:
                if radius * (1 - cos(turn / 2)) > tolerance + EPS:
                    continue
                sample = arc.points(spacing)
            else:
                sample = arc.points(min(spacing, sqrt(2 * radius * tolerance)))
                # Reserve space for the maximum deviation of the circular arc from its chords.
                sagitta = radius * (1 - cos(arc.sweep / (2 * (len(sample) - 1))))
                limit = tolerance - sagitta
                rounded = Line(sample)
                reference = line.slice(start, end)
                original = Line(reference)
                if not (_within_distance(rounded, original, limit) and _within_distance(original, rounded, limit)):
                    continue
            spec = VertexArc(arc, reference=reference) if reference else _headland_corner(arc, turn, tolerance)
            solutions[last + 1] = (end, first, sample, spec)
    if solutions[-1] is None:
        return None
    sections = [(line.points[-1],)]
    selected = []
    index = len(corners)
    while index:
        _, index, sample, spec = solutions[index]
        sections.append(sample)
        selected.append(spec)
    sections.append((line.points[0],))
    if arcs is not None:
        arcs.extend(reversed(selected))
    return join_points(*reversed(sections))


def smooth_headland(points, radius, tolerance, spacing=DEFAULT_VERTEX_SPACING, *, arcs=None):
    """Round corners, grouping close vertices where separate arcs cannot fit.

    Args:
        points: Ordered headland section, including the two maneuver tangencies.
        radius: Minimum radius used to round corners, in metres.
        tolerance: Allowed deviation from the headland, in metres.
        spacing: Maximum spacing used for the initial arc samples.
        arcs: Optional list populated with the solved arcs on success.

    Returns:
        The rounded section, or None when it cannot fit within the tolerance.
    """
    if len(points) < 3:
        return points
    line = Line(points)
    corners = []
    for index, (incoming, outgoing) in enumerate(pairwise(line.segments), start=1):
        angle = atan2(incoming.direction.cross(outgoing.direction), incoming.direction.dot(outgoing.direction))
        if abs(angle) > EPS:
            corners.append((index, angle))
    sections = [(line.points[0],)]
    selected = []
    previous_end = 0.0
    for vertex, angle in corners:
        option = _corner_arc(line.segments[vertex - 1], line.segments[vertex], angle, radius)
        if option is None or radius * (1 - cos(angle / 2)) > tolerance + EPS:
            return _grouped_corners(line, corners, radius, tolerance, spacing, arcs)
        start, end, arc = option
        if start < previous_end - EPS:
            return _grouped_corners(line, corners, radius, tolerance, spacing, arcs)
        sections.append(arc.points(spacing))
        selected.append(_headland_corner(arc, angle, tolerance))
        previous_end = end
    sections.append((line.points[-1],))
    if arcs is not None:
        arcs.extend(selected)
    return join_points(*sections)


def within_rounded_headland(points, spec, tolerance):
    """Recheck the clearance reserved for the chords of a grouped headland arc."""
    arc = spec.arc
    longest = max((end - start).norm() for start, end in pairwise(points))
    half_angle = asin(min(1.0, longest / (2 * arc.radius)))
    sagitta = 2 * arc.radius * sin(half_angle / 2) ** 2
    rounded, original = Line(points), Line(spec.reference)
    limit = tolerance - sagitta
    return _within_distance(rounded, original, limit) and _within_distance(original, rounded, limit)
