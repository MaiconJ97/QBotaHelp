"""Planar geometry in metres. Generated arcs are solved before sampling."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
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
        radial = self.start - self.center
        initial = atan2(radial.y, radial.x)
        sweep = self.sweep
        chord_angle = 2 * acos(max(-1.0, 1 - 0.01 / self.radius))
        steps = max(1, ceil(sweep / min(chord_angle, spacing / self.radius)))
        if minimum_spacing > EPS:
            minimum_angle = 2 * asin(min(1.0, minimum_spacing / (2 * self.radius)))
            limit = floor((sweep + EPS) / minimum_angle)
            # Keep the original contacts and represent large sweeps even if the spacing is infeasible.
            steps = max(1, ceil(sweep / (pi / 2)), min(steps, limit))
        angles = (initial + self.direction * sweep * i / steps for i in range(1, steps))
        return (self.start, *(self.center + Point(cos(a), sin(a)) * self.radius for a in angles), self.end)


def join_points(*parts):
    points = []
    for part in parts:
        for point in part:
            if not points or (point - points[-1]).norm() > EPS:
                points.append(point)
    return tuple(points)


def densify(points, spacing, *, minimum_spacing=0.0):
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


def _grouped_corners(line, corners, radius, tolerance, spacing):
    if tolerance <= EPS:
        return None
    # An earlier tangency leaves at least as much room for the next arc.
    solutions = [(0.0, None, ())] + [None] * len(corners)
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
                original = Line(line.slice(start, end))
                if not (_within_distance(rounded, original, limit) and _within_distance(original, rounded, limit)):
                    continue
            solutions[last + 1] = (end, first, sample)
    if solutions[-1] is None:
        return None
    sections = [(line.points[-1],)]
    index = len(corners)
    while index:
        _, index, sample = solutions[index]
        sections.append(sample)
    sections.append((line.points[0],))
    return join_points(*reversed(sections))


def smooth_headland(points, radius, tolerance, spacing=DEFAULT_VERTEX_SPACING):
    """Round corners, grouping close vertices where separate arcs cannot fit."""
    if len(points) < 3:
        return points
    line = Line(points)
    corners = []
    for index, (incoming, outgoing) in enumerate(pairwise(line.segments), start=1):
        angle = atan2(incoming.direction.cross(outgoing.direction), incoming.direction.dot(outgoing.direction))
        if abs(angle) > EPS:
            corners.append((index, angle))
    sections = [(line.points[0],)]
    previous_end = 0.0
    for vertex, angle in corners:
        option = _corner_arc(line.segments[vertex - 1], line.segments[vertex], angle, radius)
        if option is None or radius * (1 - cos(angle / 2)) > tolerance + EPS:
            return _grouped_corners(line, corners, radius, tolerance, spacing)
        start, end, arc = option
        if start < previous_end - EPS:
            return _grouped_corners(line, corners, radius, tolerance, spacing)
        sections.append(arc.points(spacing))
        previous_end = end
    sections.append((line.points[-1],))
    return join_points(*sections)
