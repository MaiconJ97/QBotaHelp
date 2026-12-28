"""Forward-only tangential loops between two oriented passage endpoints."""

from dataclasses import dataclass, replace
from itertools import pairwise, product
from math import atan2, pi, sqrt, tau

from .geometry import EPS, Arc, join_points


@dataclass(frozen=True, slots=True)
class Loop:
    """Solved loop with analytic arcs and opening measurements in metres."""

    arcs: tuple[Arc, ...]
    radius: float
    left: float
    right: float
    length: float
    passage_openings: tuple[float, float]
    extra_openings: tuple[float, float] | None = None
    u_turn: bool = False

    def openings(self, from_passes, *, by_headland=False):
        if from_passes:
            if self.extra_openings is not None:
                sides = self.extra_openings
            else:
                sides = (max(0.0, self.left - self.passage_openings[0]),
                         max(0.0, self.right - self.passage_openings[1]))
        else:
            sides = self.left, self.right
        return opening_order(sides, self.arcs[0].direction, by_headland=by_headland)


def opening_order(values, side, *, by_headland):
    """Swap between lateral and headland entry/exit order for a left-hand turn."""
    return values[::-1] if by_headland and side < 0 else values


class HeadlandProfile:
    """Local headland coordinates across and along the outgoing passage."""

    def __init__(self, headland, origin, heading):
        self.origin = origin
        self.heading = heading
        self.edges = self._edges(headland)
        self.left = min(edge[0][0] for edge in self.edges)
        self.right = max(edge[1][0] for edge in self.edges)

    def _edges(self, points):
        axes = ((point - self.origin) for point in points)
        positions = ((point.dot(self.heading.left()), point.dot(self.heading)) for point in axes)
        return tuple(tuple(sorted(pair)) for pair in pairwise(positions))

    @staticmethod
    def _height(edge, across, *, cap):
        (left, first), (right, last) = edge
        if abs(right - left) <= EPS:
            return max(first, last) if cap else min(first, last)
        return first + (last - first) * ((across - left) / (right - left))

    def overrun(self, path):
        """Forward distance protruding past the headland, negative on the field side."""
        largest = -float("inf")
        for edge in self._edges(path):
            left, right = edge[0][0], edge[1][0]
            if left < self.left - EPS or right > self.right + EPS:
                return None
            for header in self.edges:
                start = max(left, header[0][0])
                end = min(right, header[1][0])
                if end < start - EPS:
                    continue
                for across in (start, end):
                    distance = self._height(edge, across, cap=True) - self._height(header, across, cap=False)
                    largest = max(largest, distance)
        return largest if largest != -float("inf") else None

    def crown_support(self, center, radius):
        """Return the highest feasible center and the point of contact on the headland."""
        if center - radius < self.left - EPS or center + radius > self.right + EPS:
            return None
        heights = []
        for edge in self.edges:
            (left, first), (right, last) = edge
            start, end = max(left, center - radius), min(right, center + radius)
            if start > end:
                continue
            contact = start
            if right - left > EPS:
                rise, run = last - first, right - left
                tangent = center - radius * rise / sqrt(run * run + rise * rise)
                contact = max(start, min(end, tangent))
            circle = sqrt(max(0.0, radius * radius - (contact - center) ** 2))
            along = self._height(edge, contact, cap=False)
            heights.append((along - circle, contact, along))
        if not heights:
            return None
        height, across, along = min(heights)
        return height, self.origin + self.heading.left() * across + self.heading * along


def _internal_tangent(first, first_radius, second, second_radius, side):
    axis = second - first
    distance = axis.norm()
    total = first_radius + second_radius
    if distance < total - EPS:
        return None
    separation = sqrt(max(0.0, (distance - total) * (distance + total)))
    normal = (axis * total - axis.left() * (side * separation)) * (1 / (distance * distance))
    return first + normal * first_radius, second - normal * second_radius


def _three_arcs(start, end, first, last, middle, radius, middle_radius, side):
    entry = _internal_tangent(first, radius, middle, middle_radius, side)
    exit_ = _internal_tangent(middle, middle_radius, last, radius, -side)
    if entry is None or exit_ is None:
        return None
    return _turn_arcs(start, end, first, last, middle, radius, middle_radius, side, entry, exit_)


def _turn_arcs(start, end, first, last, middle, radius, middle_radius, side, entry, exit_):
    central = Arc(middle, middle_radius, entry[1], exit_[0], -side)
    if central.sweep < pi - EPS:
        return None
    departure = Arc(first, radius, start, entry[0], side)
    arrival = Arc(last, radius, exit_[1], end, side)
    if (departure.start - departure.end).norm() <= EPS or departure.sweep > pi + EPS:
        return None
    if (arrival.start - arrival.end).norm() <= EPS:
        return departure, central
    if arrival.sweep > pi + EPS:
        return None
    return departure, central, arrival


def _angle_on_arc(arc, unit):
    radial = arc.start - arc.center
    return (arc.direction * atan2(radial.cross(unit), radial.dot(unit))) % tau <= arc.sweep + EPS


def _extent(arcs, start, end, axis):
    extremes = [0.0, (end - start).dot(axis)]
    for arc in arcs:
        extremes.extend(((arc.start - start).dot(axis), (arc.end - start).dot(axis)))
        projection = (arc.center - start).dot(axis)
        for side in (-1, 1):
            if _angle_on_arc(arc, axis * side):
                extremes.append(projection + side * arc.radius)
    return min(extremes), max(extremes)


def _measure(arcs, radius, start, end, right, passage_openings, *, arrival=None):
    length = 0.0
    previous = start
    for arc in arcs:
        length += (arc.start - previous).norm() + arc.radius * arc.sweep
        previous = arc.end
    left, right = _extent(arcs, start, end, right)
    extra = None
    if arrival is not None:
        first = arcs[0]
        departure = (first.start - first.center).left() * (first.direction / first.radius)
        side = first.direction
        _, outside_departure = _extent(arcs, start, end, departure.left() * side)
        _, outside_arrival = _extent(arcs, end, start, arrival.left() * side)
        extra = (outside_departure, outside_arrival) if side == 1 else (outside_arrival, outside_departure)
    return Loop(arcs, radius, max(0.0, -left), right, length + (end - previous).norm(), passage_openings, extra)


def find_u_turn(start, heading, end, arrival, radius):
    """Join two passages turning to one side only, or return None if they are too close.

    Parallel passages need a separation of at least twice the radius.
    """
    side = 1 if heading.cross(end - start) > 0 else -1
    first = start + heading.left() * (radius * side)
    last = end + arrival.left() * (radius * side)
    axis = last - first
    distance = axis.norm()
    if distance <= EPS:
        arcs = Arc(first, radius, start, end, side),
    else:
        normal = axis.left() * (-side * radius / distance)
        arcs = Arc(first, radius, start, first + normal, side), Arc(last, radius, last + normal, end, side)
        arcs = tuple(arc for arc in arcs if (arc.end - arc.start).norm() > EPS)
    turn = (side * atan2(heading.cross(arrival), heading.dot(arrival))) % tau
    # Centres in the wrong order add a full circle to the change of heading.
    if not arcs or abs(sum(arc.sweep for arc in arcs) - turn) > 0.000001:
        return None
    lateral = heading.left() * -1
    across = (end - start).dot(lateral)
    return replace(_measure(arcs, radius, start, end, lateral, (max(0.0, -across), max(0.0, across))), u_turn=True)


def compact_headland_loop(start, heading, end, arrival, radius, openings, profile, *, by_headland=False):
    """Fit a crown and join both straight, parallel passes directly with tangent arcs."""
    if (heading + arrival).norm() > EPS:
        return None
    lateral = heading.left() * -1
    span = (end - start).dot(lateral)
    if abs(span) <= EPS:
        return None
    side = 1 if span > 0 else -1
    passage_openings = max(0.0, -span), max(0.0, span)
    left, right = _opening_targets(opening_order(openings, side, by_headland=by_headland), passage_openings, True)
    crown_radius = (left + right) / 2
    if crown_radius < radius:
        return None
    across = (right - left) / 2
    support = profile.crown_support(-across, crown_radius)
    if support is None:
        return None
    depth, contact = support
    middle = start + lateral * across + heading * depth
    reach = radius + crown_radius

    def shoulder(anchor, direction):
        base = anchor + direction.left() * (side * radius)
        offset = middle - base
        normal = offset.cross(direction)
        if abs(normal) >= reach:
            return None
        along = sqrt((reach - abs(normal)) * (reach + abs(normal)))
        return offset.dot(direction), along

    first = shoulder(start, heading)
    last = shoulder(end, arrival)
    if first is None or last is None:
        return None
    from_trim = first[1] - first[0]
    to_trim = last[0] + last[1]
    entry, exit_ = start - heading * from_trim, end + arrival * to_trim
    first_center = entry + heading.left() * (side * radius)
    last_center = exit_ + arrival.left() * (side * radius)
    first_tangent = first_center + (middle - first_center) * (radius / reach)
    last_tangent = last_center + (middle - last_center) * (radius / reach)
    arcs = _turn_arcs(entry, exit_, first_center, last_center, middle, radius, crown_radius, side,
                      (first_tangent, first_tangent), (last_tangent, last_tangent))
    if arcs is None or not _angle_on_arc(arcs[1], contact - middle):
        return None
    curve = _measure(arcs, crown_radius, entry, exit_, lateral, passage_openings, arrival=arrival)
    if any(abs(actual - requested) > EPS
           for actual, requested in zip(curve.openings(True, by_headland=by_headland), openings)):
        return None
    return curve, from_trim, to_trim, contact


def _tangent_shoulders(guide, center, reach, radius, side, min_cut, max_cut, *, departure):
    for segment in guide.near((min_cut + max_cut) / 2, (max_cut - min_cut) / 2):
        heading = segment.direction * (-1 if departure else 1)
        offset = heading.left() * (side * radius)
        delta = center - segment.start - offset
        across = abs(delta.cross(segment.direction))
        if across > reach:
            continue
        along = delta.dot(segment.direction)
        spread = sqrt((reach - across) * (reach + across))
        for station in (along - spread, along + spread):
            cut = segment.station + station
            if not (segment.contains(station) and min_cut <= cut <= max_cut
                    and (guide.heading(cut, False) - segment.direction).norm() <= EPS):
                continue
            anchor = guide.point(cut)
            shoulder = anchor + offset
            contact = shoulder + (center - shoulder) * (radius / reach)
            arc = (Arc(shoulder, radius, anchor, contact, side) if departure else
                   Arc(shoulder, radius, contact, anchor, side))
            if (anchor - contact).norm() > EPS and arc.sweep <= pi + EPS:
                yield cut, arc, heading


def _opening_targets(openings, passage_openings, from_passes):
    if from_passes:
        return tuple(target + required for target, required in zip(openings, passage_openings))
    return tuple(max(target, required) for target, required in zip(openings, passage_openings))


def opening_error(curve, openings, *, from_passes=False, by_headland=False):
    if openings is None:
        return 0.0
    required = opening_order(curve.passage_openings, curve.arcs[0].direction, by_headland=by_headland)
    targets = openings if from_passes else _opening_targets(openings, required, False)
    actual = curve.openings(from_passes, by_headland=by_headland)
    return sum((value - target) ** 2 for value, target in zip(actual, targets))


def _supported_crowns(outgoing, destination, profile, circles, radius, side, min_cut, max_cuts, check, *, from_passes=False):
    lateral = profile.heading.left()
    for across, crown_radius in circles:
        check()
        if crown_radius < radius:
            continue
        support = profile.crown_support(across, crown_radius)
        if support is None:
            continue
        depth, point = support
        center = profile.origin + lateral * across + profile.heading * depth
        reach = radius + crown_radius
        starts = _tangent_shoulders(outgoing, center, reach, radius, side, min_cut, max_cuts[0], departure=True)
        ends = _tangent_shoulders(destination, center, reach, radius, side, min_cut, max_cuts[1], departure=False)
        for (from_trim, first, heading), (to_trim, last, arrival) in product(starts, ends):
            middle = Arc(center, crown_radius, first.end, last.start, -side)
            if middle.sweep < pi - EPS or not _angle_on_arc(middle, point - center):
                continue
            right = heading.left() * -1
            span = (last.end - first.start).dot(right)
            if (first.end - first.start).dot(right) * side >= -EPS or span * side < -EPS:
                continue
            curve = _measure((first, middle, last), crown_radius, first.start, last.end, right,
                             (max(0.0, -span), max(0.0, span)), arrival=arrival if from_passes else None)
            yield curve, from_trim, to_trim, point


def circle_first_loops(origin, destination, headland, radius, min_cut, openings, check,
                       *, max_cut=float("inf"), min_arc=0.0, from_passes=False, by_headland=False):
    """Place the central circle against the headland before fitting the guide junctions."""
    outgoing = origin.reverse()
    span = (destination.points[0] - outgoing.points[0]).norm()
    reach = 2 * (span + 2 * radius)
    limits = tuple(min(line.length - 2 * EPS, min_cut + reach) for line in (outgoing, destination))
    if min(limits) < min_cut:
        return
    requested = openings or (radius * 0.2,) * 2
    destination_tip = destination.point(min_cut)
    visited = set()

    def score(candidate):
        curve, from_trim, to_trim, contact = candidate
        if openings is None:
            # Leave the least unworked length, counting both passes.
            excess = max(0.0, max(from_trim, to_trim) - max_cut)
            # An arc below the vertex spacing cannot be drawn without breaking that spacing.
            arcs = curve.arcs[0], *crown_arcs(curve, contact), *curve.arcs[2:]
            short = sum(max(0.0, min_arc - arc.radius * arc.sweep) for arc in arcs)
            return round(excess, 1), round(short, 2), round(from_trim + to_trim, 1), curve.length, to_trim, from_trim
        error = opening_error(curve, openings, from_passes=from_passes, by_headland=by_headland)
        return round(error, 8), curve.length, to_trim, from_trim

    def refine(profile, candidate):
        step = radius / 20
        for _ in range(8):
            curve = candidate[0]
            crown = curve.arcs[1]
            across = (crown.center - profile.origin).dot(profile.heading.left())
            offsets = (-step, 0, step)
            circles = ((across + x, crown.radius + y) for x, y in product(offsets, repeat=2) if x or y)
            nearby = _supported_crowns(outgoing, destination, profile, circles, radius, curve.arcs[0].direction,
                                       min_cut, limits, check, from_passes=True)
            candidate = min((candidate, *nearby), key=score)
            step /= 2
        return candidate
    # For an acute approach, the guide direction farther back can give a better frame for the circle.
    for approaches, offset_steps in (((0, 1, 3), 5), ((5, 10), 12)):
        offsets = tuple(radius * index / 10 for index in range(-offset_steps, offset_steps + 1))
        stations = {min(limits[0], min_cut + radius * step) for step in approaches} - visited
        visited.update(stations)
        candidates = []
        for station in sorted(stations):
            anchor = outgoing.point(station)
            heading = outgoing.heading(station, False) * -1
            profile = HeadlandProfile(headland, anchor, heading)
            across = (destination_tip - anchor).dot(heading.left())
            required = max(0.0, across), max(0.0, -across)
            sides = (-1, 1) if abs(across) <= EPS else (-1,) if across > 0 else (1,)
            for side in sides:
                left, right = _opening_targets(opening_order(requested, side, by_headland=by_headland),
                                               required, from_passes)
                center = (left - right) / 2
                crown_radius = max(radius, (left + right) / 2)
                centers = tuple(center + offset for offset in offsets)
                radii = sorted({radius, *(crown_radius + offset for offset in offsets)})
                for candidate in _supported_crowns(outgoing, destination, profile, product(centers, radii),
                                                    radius, side, min_cut, limits, check, from_passes=from_passes):
                    candidates.append((profile, candidate))
        candidates.sort(key=lambda item: score(item[1]))
        if from_passes or openings is None:
            refined = [(profile, refine(profile, candidate)) for profile, candidate in candidates[:6]]
            candidates = sorted(refined + candidates, key=lambda item: score(item[1]))
        for profile, candidate in candidates:
            yield profile, candidate


def compact_axis_loops(origin, destination, profile, original, openings, min_cut, max_cut, check, *, by_headland=False):
    """Try shorter supported loops with independent tangencies on the real guides."""
    departure, crown = original.arcs[:2]
    radius, side = departure.radius, departure.direction
    across = (crown.center - profile.origin).dot(profile.heading.left())
    max_error = opening_error(original, openings, by_headland=by_headland) + 0.000001
    offsets = tuple(radius * index / 40 for index in range(-8, 9))
    circles = product((across + offset for offset in offsets), (crown.radius + offset for offset in offsets))
    candidates = _supported_crowns(origin.reverse(), destination, profile, circles, radius, side, min_cut,
                                    (max_cut, max_cut), check)
    shorter = (item for item in candidates if item[0].length < original.length - EPS
               and opening_error(item[0], openings, by_headland=by_headland) <= max_error)
    yield from sorted(shorter, key=lambda item: (item[0].length, item[2], item[1]))


def crown_arcs(curve, contact):
    crown = curve.arcs[1]
    if contact is not None and min((contact - crown.start).norm(), (contact - crown.end).norm()) > EPS:
        return replace(crown, end=contact), replace(crown, start=contact)
    return (crown,)


def points_with_crown_contact(curve, spacing, contact):
    """Sample the loop and its crown with the headland contact as an exact vertex."""
    crown = join_points(*(arc.points(spacing) for arc in crown_arcs(curve, contact)))
    return join_points(curve.arcs[0].points(spacing), crown, *(arc.points(spacing) for arc in curve.arcs[2:])), crown


def find_loop(start, heading, end, arrival, radius, spacing, openings, allowed, check,
              *, from_passes=False, by_headland=False, min_straight=0.0):
    """Find an outward departure followed by a rounded return to the next passage."""
    lateral = heading.left() * -1
    span = (end - start).norm()
    if span <= EPS:
        return None
    across = (end - start).dot(lateral)
    depth = (end - start).dot(heading)
    sides = (1,) if across > EPS else (-1,) if across < -EPS else (-1, 1)
    # The target opening on the departure side still matters when the next
    # passage lies beyond the requested opening on the opposite side.
    minimum_openings = max(0.0, -across), max(0.0, across)
    requested = openings or (radius * 0.2,) * 2
    search_openings = _opening_targets(opening_order(requested, sides[0], by_headland=by_headland),
                                       minimum_openings, from_passes)
    targets = search_openings if openings is not None else None
    size = max(radius, span, sum(search_openings))
    advance = max(3 * radius, 2 * radius + sum(search_openings))
    rear = min(0.0, depth) - radius
    front = max(0.0, depth) + advance
    best = None
    best_score = (float("inf"),) * 3
    best_center = None
    seen = set()

    def consider(entries):
        nonlocal best, best_score, best_center
        ranked = []
        for arcs, central_radius, center in entries:
            check()
            if not arcs:
                continue
            departure = arcs[0]
            if ((departure.start - start).norm() > EPS
                    or (departure.end - start).dot(lateral) * departure.direction >= -EPS):
                continue
            nearest, furthest = _extent(arcs, start, end, heading)
            if nearest < rear - EPS or furthest > front + EPS:
                continue
            curve = _measure(arcs, central_radius, start, end, lateral, minimum_openings,
                             arrival=arrival if from_passes else None)
            error = (opening_error(curve, openings, from_passes=from_passes, by_headland=by_headland)
                     if openings is not None else
                     sum((a - b) ** 2 for a, b in zip((curve.left, curve.right), targets or ())))
            # A straight between arcs shorter than the vertex spacing leaves two vertices too close.
            gaps = ((second.start - first.end).norm() for first, second in pairwise(arcs))
            short = sum(min_straight - gap for gap in gaps if EPS < gap < min_straight)
            score = round(error, 6), round(short, 3), curve.length
            if score < best_score:
                ranked.append((score, curve, center))
        for score, curve, center in sorted(ranked, key=lambda item: item[0]):
            check()
            points = join_points((start,), *(arc.points(spacing) for arc in curve.arcs), (end,))
            if allowed(curve, points):
                best, best_score, best_center = (curve, points), score, center
                break

    def joined_arcs(radii):
        for side, first, last in outer:
            axis = last - first
            distance = axis.norm()
            if distance <= EPS:
                continue
            for central_radius in radii:
                reach = radius + central_radius
                if distance > 2 * reach + EPS:
                    continue
                height = sqrt(max(0.0, reach * reach - distance * distance / 4))
                for direction in (-1, 1):
                    middle = (first + last) * 0.5 + axis.left() * (direction * height / distance)
                    offset = middle - start
                    center = offset.dot(lateral), offset.dot(heading), central_radius
                    yield _three_arcs(start, end, first, last, middle, radius, central_radius, side), central_radius, center

    def custom(centers):
        for x, y, central_radius in centers:
            key = round(x, 7), round(y, 7), round(central_radius, 7)
            if key in seen or not (-2 * size <= x <= 2 * size and 0 <= y <= 3 * size
                                   and radius <= central_radius <= 2 * size):
                continue
            seen.add(key)
            middle = start + lateral * x + heading * y
            for side, first, last in outer:
                arcs = _three_arcs(start, end, first, last, middle, radius, central_radius, side)
                yield arcs, central_radius, key

    outer = tuple((side, start + heading.left() * (radius * side),
                   end + arrival.left() * (radius * side)) for side in sides)
    consider(joined_arcs((radius,)))
    if best is not None and openings is None:
        return best
    targets = search_openings
    left, right = search_openings
    ideal_x = (right - left) / 2
    ideal_radius = max(radius, (left + right) / 2)
    centers = {ideal_x, across / 2, *(size * i / 2 for i in range(-4, 5))}
    if by_headland and len(sides) == 2:
        centers.add(-ideal_x)
    radii = sorted({ideal_radius, radius, *(radius + (2 * size - radius) * i / 6 for i in range(1, 7))})
    consider(joined_arcs(radii))
    consider(custom(product(
        sorted(centers),
        (size * i / 4 for i in range(13)), radii,
    )))
    step = size / 4
    for _ in range(7):
        x, y, middle_radius = best_center or (ideal_x, radius, ideal_radius)
        offsets = (-step, 0.0, step)
        consider(custom((x + dx, y + dy, max(radius, middle_radius + dr))
                        for dx, dy, dr in product(offsets, repeat=3)))
        step /= 2
    return best
