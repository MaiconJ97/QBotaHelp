"""Find the selected headland shared by the two ends of a transition."""

from collections import deque
from dataclasses import dataclass

from .geometry import EPS, Line, join_points


@dataclass(frozen=True, slots=True)
class Match:
    line: Line
    departure: float
    arrival: float
    identifiers: tuple[str, ...]


class Headlands:
    """Index selected headlands and the endpoints where their line parts join."""

    def __init__(self, selected):
        self.selected = tuple(selected)
        nodes = []
        self.edges = []
        self.connections = {}
        self.hits = {}
        for edge, (_, line) in enumerate(self.selected):
            endpoints = []
            for point in (line.points[0], line.points[-1]):
                node = next((i for i, other in enumerate(nodes) if (point - other).norm() <= EPS), None)
                if node is None:
                    node = len(nodes)
                    nodes.append(point)
                endpoints.append(node)
            first, last = endpoints
            self.edges.append((first, last))
            self.connections.setdefault(first, []).append((last, edge, False))
            self.connections.setdefault(last, []).append((first, edge, True))

    def _path(self, start, end, excluded):
        previous = {start: None}
        queue = deque([start])
        while queue and end not in previous:
            current = queue.popleft()
            for target, edge, reverse in self.connections[current]:
                if edge not in excluded and target not in previous:
                    previous[target] = current, edge, reverse
                    queue.append(target)
        if end not in previous:
            return None
        path = []
        while end != start:
            end, edge, reverse = previous[end]
            path.append((edge, reverse))
        return list(reversed(path))

    def _between(self, first, start, last, end):
        if first == last:
            identifier, line = self.selected[first]
            if start <= end:
                return [Match(line, start, end, (identifier,))], False
            return [Match(line.reverse(), line.length - start, line.length - end, (identifier,))], False

        options = []
        excluded = {first, last}
        for start_reverse, node in enumerate(reversed(self.edges[first])):
            for end_reverse, other_node in enumerate(self.edges[last]):
                path = self._path(node, other_node, excluded)
                if path is None:
                    continue
                if any(self._path(node, other_node, excluded | {edge}) is not None for edge, _ in path):
                    return [], True
                sections = [(first, start_reverse), *path, (last, end_reverse)]
                ids = tuple(self.selected[edge][0] for edge, _ in sections)
                lines = [self.selected[edge][1] for edge, _ in sections]
                oriented = [line.reverse() if reverse else line for line, (_, reverse) in zip(lines, sections)]
                departure = oriented[0].length - start if start_reverse else start
                arrival = sum(line.length for line in oriented[:-1])
                arrival += oriented[-1].length - end if end_reverse else end
                options.append(Match(Line(join_points(*(line.points for line in oriented))), departure, arrival, ids))
        return options, len(options) > 1

    def _hits(self, point, tolerance):
        key = (point, tolerance)
        if key in self.hits:
            return self.hits[key]
        hits = []
        for index, (_, line) in enumerate(self.selected):
            station, distance = line.locate(point)
            if distance <= tolerance + EPS:
                hits.append((index, station, distance))
        self.hits[key] = hits
        return hits

    def resolve(self, start, end, tolerance):
        """Return the nearest unambiguous travel-oriented matches and a reason code."""
        options = []
        for first, start_station, start_error in self._hits(start, tolerance):
            for last, end_station, end_error in self._hits(end, tolerance):
                matches, ambiguous = self._between(first, start_station, last, end_station)
                if ambiguous:
                    options.append((start_error + end_error, None))
                else:
                    options.extend((start_error + end_error, match) for match in matches)
        if not options:
            return (), "sin_cabecera"
        minimum = min(error for error, _ in options)
        nearest = [match for error, match in options if error <= minimum + EPS]
        if None in nearest:
            return (), "cabecera_ambigua"
        # Two hits on a shared vertex can describe the same interior chain.
        routes = {}
        for match in nearest:
            interior = match.line.slice(match.departure, match.arrival)
            key = tuple((round(p.x, 6), round(p.y, 6)) for p in interior)
            routes.setdefault(key, []).append(match)
        if len(routes) > 1:
            return (), "cabecera_ambigua"
        matches = next(iter(routes.values()))
        # For coincident contacts, try the two travel directions on the same headland.
        result = []
        for match in matches:
            result.append(match)
            if abs(match.departure - match.arrival) <= EPS:
                length = match.line.length
                result.append(Match(match.line.reverse(), length - match.departure,
                                    length - match.arrival, match.identifiers[::-1]))
        return result, ""
