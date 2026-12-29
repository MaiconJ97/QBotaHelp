import math
import unittest
from dataclasses import replace
from itertools import pairwise
from unittest.mock import patch

from qgis.core import Qgis, QgsGeometry

from qbotahelp.geometry import (
    ARC_TOLERANCE,
    MERGE_TOLERANCE,
    Arc,
    Line,
    Point,
    VertexArc,
    collapse_contacts,
    join_points,
    merge_vertices,
    smooth_headland,
    vertex_groups,
    vertex_spans,
)
from qbotahelp.headlands import Headlands
from qbotahelp.patterns import passage_order
from qbotahelp.planner import (
    Cancelled,
    JunctionOverride,
    Passage,
    Settings,
    SourceRange,
    TurnOverride,
    _candidates,
    _free_arm,
    _neighbor_loss,
    as_geometry,
    generate,
    manual_connection,
    route_sections,
)
from qbotahelp.qgis_io import GenerationTask, passage_span
from qbotahelp.turns import (
    FilletBand,
    _turn_centers,
    bota_connections,
    bota_straight_lengths,
    simple_connections,
)


def line(*coordinates):
    return Line(Point(*coordinate) for coordinate in coordinates)


def rectangle(xmin, ymin, xmax, ymax):
    return QgsGeometry.fromRect(
        as_geometry((Point(xmin, ymin), Point(xmax, ymax))).boundingBox(),
    )


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c = [line((x, 0), (x, -150)) for x in (0, 40, 80)]
        self.top = ("top", line((-100, 0), (200, 0)))
        self.bottom = ("bottom", line((-100, -150), (200, -150)))
        self.simple = Settings("Simple", 10, 1)
        self.bota = Settings("BOTA", 10, 1, width=36.578, fixed=10, fillet_min=30)

    def test_passage_patterns_keep_every_position(self):
        self.assertEqual(passage_order(10, "blocks"), (0, 2, 4, 1, 3, 5, 7, 9, 6, 8))
        self.assertEqual(passage_order(8, "blocks"), (0, 2, 4, 1, 3, 5, 7, 6))
        self.assertEqual(passage_order(8, "stride", 3), (0, 3, 6, 1, 4, 7, 2, 5))
        self.assertEqual(passage_order(8, "stride", 1), tuple(range(8)))

    def test_compact_loop_uses_the_profile_radius_and_cuts_both_ends(self):
        other = line((8, 0), (8, -150))
        settings = Settings("Lazo", 10, 0.15, vertex_spacing=0.7)
        result = generate((Passage("1", self.a, True), Passage("2", other)), (self.top,), settings)
        turn, = result.maneuvers
        self.assertEqual(result.reasons, ("",))
        self.assertEqual((turn.from_trim, turn.to_trim), (0.5, 0.5))
        self.assertEqual((turn.points[0], turn.points[-1]), (Point(0, -0.5), Point(8, -0.5)))
        self.assertEqual((result.geometries[0][-1], result.geometries[1][0]), (turn.points[0], turn.points[-1]))
        self.assertEqual([arc.radius for arc in turn.loop.arcs], [10, 10, 10])
        self.assertLessEqual(max((b - a).norm() for a, b in pairwise(turn.points)), 0.7 + 1e-7)
        section, = route_sections(result.geometries, result.maneuvers)
        self.assertEqual(section[:2], (1, 2))

    def test_custom_loop_measures_asymmetric_opening_in_the_work_direction(self):
        settings = Settings("Lazo", 10, 0.15, loop_openings=(12, 22))
        for sign in (1, -1):
            with self.subTest(sign=sign):
                first = line((0, -150 * sign), (0, 0))
                last = line((8 * sign, 0), (8 * sign, -150 * sign))
                result = generate((Passage("1", first, False), Passage("2", last, False)), (self.top,), settings)
                turn, = result.maneuvers
                self.assertEqual(turn.loop_openings, (12, 22))
                self.assertAlmostEqual(turn.loop.left, 12)
                self.assertAlmostEqual(turn.loop.right, 22)
                self.assertAlmostEqual(turn.loop.radius, 17)
                coordinates = [point.x * sign for point in turn.points]
                self.assertAlmostEqual(min(coordinates), -12, delta=0.011)
                self.assertAlmostEqual(max(coordinates), 22, delta=0.011)
                for a, b in pairwise(turn.loop.arcs):
                    first_tangent = (a.end - a.center).left() * (a.direction / a.radius)
                    second_tangent = (b.start - b.center).left() * (b.direction / b.radius)
                    straight = b.start - a.end
                    self.assertAlmostEqual(first_tangent.dot(second_tangent), 1)
                    if straight.norm() > 1e-7:
                        self.assertAlmostEqual(first_tangent.dot(straight) / straight.norm(), 1)

    def test_extra_openings_are_measured_outside_both_passages(self):
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(5, 10),
                            loop_on_headland=True, loop_openings_from_passes=True)
        for across in (-30, 30):
            with self.subTest(across=across):
                first = line((0, -150), (0, 0))
                last = line((across, 0), (across, -150))
                result = generate((Passage("1", first), Passage("2", last)), (self.top,), settings)
                turn, = result.maneuvers
                self.assertEqual(result.reasons, ("",))
                self.assertAlmostEqual(turn.actual_loop_openings[0], 5)
                self.assertAlmostEqual(turn.actual_loop_openings[1], 10)
                self.assertAlmostEqual(turn.loop.left + turn.loop.right, 45)
                self.assertAlmostEqual(min(p.x for p in turn.points), min(0, across) - 5, delta=0.011)
                self.assertAlmostEqual(max(p.x for p in turn.points), max(0, across) + 10, delta=0.011)
                self.assertAlmostEqual(max(p.y for p in turn.points), 0)

    def test_headland_entry_and_exit_openings_follow_the_turn_direction(self):
        first = line((0, -150), (0, 0))
        for from_passes, requested in ((True, (5, 10)), (False, (12, 40))):
            settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=requested, loop_on_headland=True,
                                loop_openings_from_passes=from_passes, loop_openings_by_headland=True)
            for across in (30, -30):
                with self.subTest(from_passes=from_passes, across=across):
                    last = line((across, 0), (across, -150))
                    result = generate((Passage("1", first), Passage("2", last)), (self.top,), settings)

                    self.assertEqual(result.reasons, ("",))
                    turn, = result.maneuvers
                    enter, leave = turn.actual_loop_openings
                    self.assertAlmostEqual(enter, requested[0], delta=0.01)
                    self.assertAlmostEqual(leave, requested[1], delta=0.01)
                    left, right = turn.loop.openings(from_passes)
                    self.assertEqual((left, right), (enter, leave) if across > 0 else (leave, enter))

    def test_two_metre_openings_form_two_tangent_shoulders_on_skew_passes(self):
        first = line((0, -180), (0, 0))
        last = line((35, 14), (32, -166))
        headland = ("cabecera", line((-50, -20), (90, 36)))
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(2, 2),
                            loop_on_headland=True, loop_openings_from_passes=True)

        result = generate((Passage("1", first), Passage("2", last)), (headland,), settings)

        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        departure, crown, arrival = turn.loop.arcs
        self.assertEqual((departure.end, crown.end), (crown.start, arrival.start))
        self.assertAlmostEqual(departure.sweep, arrival.sweep, delta=0.02)
        self.assertGreater(arrival.sweep, 0.3)
        first_normal = first.heading(first.length - turn.from_trim, True).left()
        last_normal = last.heading(turn.to_trim, False).left()
        self.assertAlmostEqual(max((p - turn.points[0]).dot(first_normal) for p in turn.points), 2, delta=0.02)
        self.assertAlmostEqual(max((p - turn.points[-1]).dot(last_normal) for p in turn.points), 2, delta=0.02)
        self.assertTrue(all(abs(extra - 2) < 0.01 for extra in turn.actual_loop_openings))
        self.assertAlmostEqual(max(point.y - 0.4 * point.x for point in turn.points), 0)

    def test_loop_respects_the_headland_boundary_and_cut_length(self):
        other = line((8, 0), (8, -150))
        passages = Passage("1", self.a, True), Passage("2", other)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0)
        self.assertEqual(generate(passages, (), settings).reasons, ("sin_cabecera",))
        result = generate(passages, (self.top,), settings, boundary=rectangle(-100, -151, 100, 1))
        self.assertEqual(result.reasons, ("fuera_del_limite",))
        result = generate(passages, (self.top,), replace(settings, loop_cut=150))
        self.assertEqual(result.reasons, ("recorte_lazo",))
        result = generate(passages, (self.top,), settings)
        self.assertEqual((result.maneuvers[0].points[0], result.maneuvers[0].points[-1]), (Point(0, 0), Point(8, 0)))
        self.assertIsNone(result.percent)

    def test_headland_placement_supports_the_crown_and_keeps_the_lateral_departure(self):
        first = line((0, -150), (0, 0))
        last = line((30, 14), (30, -136))
        header = ("cabecera oblicua", line((-30, -14), (60, 28)))
        passages = Passage("1", first), Passage("2", last)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(5, 5))
        at_endpoints = generate(passages, (header,), settings).maneuvers[0]
        on_headland = generate(passages, (header,), replace(settings, loop_on_headland=True))
        supported, = on_headland.maneuvers

        self.assertFalse(at_endpoints.loop_on_headland)
        self.assertTrue(supported.loop_on_headland)
        self.assertEqual(at_endpoints.from_trim, 0)
        self.assertGreater(supported.from_trim, 10)
        self.assertEqual(supported.from_trim, supported.to_trim)
        self.assertAlmostEqual(supported.loop.left, at_endpoints.loop.left)
        self.assertAlmostEqual(supported.loop.right, at_endpoints.loop.right)
        self.assertAlmostEqual(supported.loop.radius, at_endpoints.loop.radius)
        self.assertLess(supported.loop.arcs[0].end.x, supported.points[0].x)
        self.assertEqual((on_headland.geometries[0][-1], on_headland.geometries[1][0]),
                         (supported.points[0], supported.points[-1]))
        self.assertAlmostEqual(max(point.y - point.x * 14 / 30 for point in supported.points), 0, places=7)
        self.assertAlmostEqual(max(point.y - point.x * 14 / 30 for point in supported.loop.arcs[1].points()), 0, places=7)

    def test_headland_placement_can_leave_the_crown_inside_the_circulation_limit(self):
        other = line((8, 0), (8, -150))
        passages = Passage("1", self.a, True), Passage("2", other)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_on_headland=True)
        boundary = rectangle(-100, -151, 100, 0.0001)
        result = generate(passages, (self.top,), settings, boundary=boundary)
        self.assertEqual(result.reasons, ("",))
        self.assertAlmostEqual(max(point.y for point in result.maneuvers[0].points), 0)
        too_narrow = generate(passages, (self.top,), settings, boundary=rectangle(0, -151, 8, 0.0001))
        self.assertEqual(too_narrow.reasons, ("fuera_del_limite",))

    def test_loop_rejoins_the_incoming_pass_earlier_on_a_skew_headland(self):
        slope = -17.3 / 30
        first = line((0, -150), (0, 0))
        last = line((30, -17.3), (30, -150))
        headland = ("cabecera", line((-50, -50 * slope), (80, 80 * slope)))
        passages = Passage("8", first), Passage("9", last)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(5, 10),
                            loop_on_headland=True, loop_openings_from_passes=True)

        result = generate(passages, (headland,), settings)

        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        self.assertLess(turn.to_trim, 44)
        self.assertGreater(turn.from_trim - turn.to_trim, 10)
        self.assertAlmostEqual(turn.actual_loop_openings[0], 5)
        self.assertAlmostEqual(turn.actual_loop_openings[1], 10)
        self.assertEqual(turn.points[-1], result.geometries[1][0])
        self.assertAlmostEqual(turn.points[-1].y, -17.3 - turn.to_trim)
        self.assertAlmostEqual(max(p.y - p.x * slope for p in turn.points), 0, delta=0.01)
        for before, after in pairwise(turn.loop.arcs):
            self.assertEqual(before.end, after.start)
            exit_tangent = (before.end - before.center).left() * (before.direction / before.radius)
            entry_tangent = (after.start - after.center).left() * (after.direction / after.radius)
            self.assertAlmostEqual(exit_tangent.dot(entry_tangent), 1)
        arrival = turn.loop.arcs[-1]
        tangent = (arrival.end - arrival.center).left() * (arrival.direction / arrival.radius)
        self.assertAlmostEqual(tangent.dot(last.heading(turn.to_trim, False)), 1)

        required_cut = generate(passages, (headland,), replace(settings, loop_cut=50))
        self.assertGreaterEqual(required_cut.maneuvers[0].to_trim, 50)

    def test_axis_opening_loop_shortens_both_connections_on_a_slanted_headland(self):
        slope = 18 / 25
        first = line((0, -200), (0, 0))
        last = line((25, 18), (21, -182))
        headland = ("cabecera", line((-125, -125 * slope), (180, 180 * slope)))
        passages = Passage("1", first), Passage("2", last)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(5, 5), loop_on_headland=True)

        result = generate(passages, (headland,), settings)

        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        self.assertLess(turn.from_trim, 28)
        self.assertLess(turn.to_trim, 33)
        self.assertLess(turn.length, 70)
        self.assertAlmostEqual(turn.actual_loop_openings[0], 5, delta=0.03)
        self.assertGreaterEqual(turn.actual_loop_openings[1], turn.points[-1].x)
        self.assertLess(turn.actual_loop_openings[1] - turn.points[-1].x, 0.2)
        self.assertAlmostEqual(max(point.y - point.x * slope for point in turn.points), 0)
        self.assertEqual(turn.points[-1], result.geometries[1][0])
        for before, after in pairwise(turn.loop.arcs):
            self.assertEqual(before.end, after.start)
            exit_tangent = (before.end - before.center).left() * (before.direction / before.radius)
            entry_tangent = (after.start - after.center).left() * (after.direction / after.radius)
            self.assertAlmostEqual(exit_tangent.dot(entry_tangent), 1)

    def test_circle_first_loop_fits_when_an_equal_cut_would_exhaust_the_next_pass(self):
        slope = -15 / 25
        first = line((0, -200), (0, 0))
        last = line((25, -15), (25, -35))
        headland = ("cabecera", line((-80, -80 * slope), (90, 90 * slope)))
        passages = Passage("1", first), Passage("2", last)
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(5, 5), loop_on_headland=True)

        with patch("qbotahelp.planner.circle_first_loops", return_value=()):
            self.assertEqual(generate(passages, (headland,), settings).reasons, ("recorte_lazo",))
        result = generate(passages, (headland,), settings)

        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        first_arc, circle, last_arc = turn.loop.arcs
        self.assertEqual((first_arc.radius, last_arc.radius), (10, 10))
        self.assertGreater(circle.sweep, math.pi)
        self.assertGreater(turn.from_trim, last.length)
        self.assertLess(turn.to_trim, last.length)
        self.assertAlmostEqual(max(point.y - point.x * slope for point in turn.points), 0)
        self.assertEqual(turn.points[-1], result.geometries[1][0])
        for before, after in pairwise(turn.loop.arcs):
            self.assertEqual(before.end, after.start)
            exit_tangent = (before.end - before.center).left() * (before.direction / before.radius)
            entry_tangent = (after.start - after.center).left() * (after.direction / after.radius)
            self.assertAlmostEqual(exit_tangent.dot(entry_tangent), 1)

    def test_unreachable_openings_do_not_send_the_turn_far_past_the_headland(self):
        origin = line((0, -150), (0, 0))
        destination = line((30, 14), (30, -136))
        header = ("cabecera oblicua", line((-30, -14), (60, 28)))
        settings = Settings("Lazo", 10, 0.15, loop_cut=0, loop_openings=(2, 2))

        result = generate((Passage("1", origin), Passage("2", destination)), (header,), settings)

        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        self.assertEqual(turn.loop_openings, (2, 2))
        self.assertAlmostEqual(turn.loop.left, 2, delta=0.01)
        self.assertAlmostEqual(turn.loop.right, 30, delta=0.01)
        departure, crown, *_ = turn.loop.arcs
        self.assertEqual(departure.radius, 10)
        self.assertLess(departure.end.x, origin.points[-1].x)
        self.assertEqual(crown.direction, -departure.direction)
        self.assertGreater(crown.sweep, math.pi)
        self.assertLess(turn.length, 85)

    def test_wide_loop_joins_skew_passages_with_a_continuously_rounded_cap(self):
        first = line((0, -150), (0, 0))
        last = line((30, 0), (65, -140))
        settings = Settings("Lazo", 10, 0.15, width=4, loop_cut=0, loop_openings=(2, 2))

        result = generate((Passage("1", first), Passage("2", last)), (self.top,), settings)

        self.assertEqual(result.reasons, ("",))
        self.assertIsNone(result.percent)
        turn, = result.maneuvers
        a, b, *_ = turn.loop.arcs
        self.assertLess(a.end.x, 0)
        self.assertEqual(a.direction, -b.direction)
        for first, second in pairwise(turn.loop.arcs):
            self.assertGreaterEqual(min(first.radius, second.radius), 10)
            first_tangent = (first.end - first.center).left() * (first.direction / first.radius)
            second_tangent = (second.start - second.center).left() * (second.direction / second.radius)
            self.assertAlmostEqual(first_tangent.dot(second_tangent), 1)
        end_arc = turn.loop.arcs[-1]
        exit_tangent = (end_arc.end - end_arc.center).left() * (end_arc.direction / end_arc.radius)
        self.assertAlmostEqual(exit_tangent.dot(last.heading(0, False)), 1)

    def seeding_turn(self, width, *, slope=0.0, **options):
        """Turn to the right between two parallel passes with an 8 m radius."""
        header = Line((Point(-200, -200 * slope), Point(200, 200 * slope)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(width, width * slope), Point(width, -150))), False))
        settings = Settings("Lazo", 8, 1, loop_openings_by_headland=True, **options)
        result = generate(passages, [("cabecera", header)], settings)
        return result.maneuvers[0], result.reasons[0], header

    def test_seeding_turn_uses_a_u_only_if_two_radii_fit(self):
        for on_headland in (False, True):
            for width in (4, 9, 15.9, 16, 20):
                with self.subTest(width=width, on_headland=on_headland):
                    turn, _, _ = self.seeding_turn(width, loop_shape="auto", loop_on_headland=on_headland)
                    follows = on_headland and width >= 16
                    self.assertEqual(turn.loop is None, follows)
                    self.assertEqual(follows or turn.loop.u_turn, width >= 16)
                    if width >= 16:
                        # A turn along the headland is measured on its vertices, slightly inside the arcs.
                        self.assertAlmostEqual(turn.length, math.pi * 8 + width - 16, delta=0.01 if follows else 1e-6)
                    forced, reason, _ = self.seeding_turn(width, loop_shape="u", loop_on_headland=on_headland)
                    self.assertEqual((forced is None, reason), (width < 16, "u_inviable" if width < 16 else ""))
                    loop, _, _ = self.seeding_turn(width, loop_shape="loop", loop_on_headland=on_headland)
                    self.assertFalse(loop.loop.u_turn)

    def test_u_turn_on_the_headland_touches_it_without_crossing(self):
        for slope in (0.0, 0.6, -0.6):
            for verify in (False, True):
                with self.subTest(slope=slope, verify=verify):
                    turn, _, header = self.seeding_turn(20, slope=slope, loop_shape="u", loop_on_headland=True,
                                                        minimum_vertex_spacing=0.3, verify_vertices=verify)
                    self.assertAlmostEqual(max(point.y - slope * point.x for point in turn.points), 0, places=6)
                    self.assertLess(as_geometry(turn.points).distance(as_geometry(header.points)), 0.001)

    def test_turns_on_a_slanted_headland_cut_each_pass_separately(self):
        for slope in (0.8, -0.8):
            with self.subTest(slope=slope):
                turn, _, _ = self.seeding_turn(20, slope=slope, loop_shape="loop", loop_on_headland=True)
                self.assertGreater(abs(turn.from_trim - turn.to_trim), 5)
                # The crown joins both passes without a long straight in between.
                self.assertAlmostEqual(turn.length, sum(arc.radius * arc.sweep for arc in turn.loop.arcs), places=6)

        header = Line((Point(-200, 0), Point(0, 0), Point(12, 4), Point(24, 40), Point(200, 40)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(24, 40), Point(24, -150))), False))
        settings = Settings("Lazo", 8, 1, width=24, loop_shape="u", loop_on_headland=True)
        turn = generate(passages, [("cabecera", header)], settings).maneuvers[0]
        self.assertLess(turn.from_trim, 10)
        self.assertGreater(turn.to_trim, 40)
        self.assertLess(as_geometry(turn.points).distance(as_geometry(header.points)), 0.001)

    def test_turns_on_the_headland_use_the_smallest_total_cut(self):
        turn, _, _ = self.seeding_turn(20, loop_shape="u", loop_on_headland=True)
        self.assertAlmostEqual(turn.from_trim, 8, places=2)
        self.assertAlmostEqual(turn.to_trim, 8, places=2)
        for width, equal_cuts in ((6, 39.2), (12, 31.5)):
            for verify in (False, True):
                with self.subTest(width=width, verify=verify):
                    turn, _, _ = self.seeding_turn(width, loop_shape="loop", loop_on_headland=True,
                                                   vertex_spacing=1.5, minimum_vertex_spacing=0.5, verify_vertices=verify)
                    self.assertLess(turn.from_trim + turn.to_trim, equal_cuts)
                    self.assertGreaterEqual(min(arc.radius * arc.sweep for arc in turn.loop.arcs), 0.5)
                    self.assertFalse(turn.vertex_reasons)

    def test_wide_seeding_turn_follows_a_curved_headland(self):
        curve = Line(Point(x, 25 - x * x / 100) for x in range(-100, 101, 4))
        for shape in ("auto", "u"):
            for straight in (0, 5):
                with self.subTest(shape=shape, straight=straight):
                    passages = (Passage("a", Line((Point(-20, -150), Point(-20, 21))), False),
                                Passage("b", Line((Point(20, 21), Point(20, -150))), False))
                    settings = Settings("Lazo", 8, 1, width=40, loop_shape=shape, loop_on_headland=True,
                                        loop_straight=straight, vertex_spacing=1.5, minimum_vertex_spacing=0.5,
                                        verify_vertices=True)
                    turn = generate(passages, [("cabecera", curve)], settings).maneuvers[0]
                    first, *_, last = turn.vertex_arcs
                    self.assertEqual((first.arc.radius, last.arc.radius), (8, 8))
                    start = turn.points.index(min(turn.points, key=lambda p: (p - first.arc.end).norm()))
                    end = turn.points.index(min(turn.points, key=lambda p: (p - last.arc.start).norm()))
                    self.assertGreater(end - start, 5)
                    self.assertLess(max(curve.locate(point)[1] for point in turn.points[start:end + 1]), 0.1)

    def test_direct_turn_is_preferred_to_a_long_way_around(self):
        header = Line((Point(-200, 0), Point(4, 0), Point(4, 60), Point(26, 60), Point(26, 0), Point(200, 0)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(30, 0), Point(30, -150))), False))
        turn = generate(passages, [("cabecera", header)],
                        Settings("Lazo", 2, 1, width=30, loop_shape="auto", loop_on_headland=True)).maneuvers[0]
        self.assertLess(turn.length, 60)

    def test_edge_nearly_parallel_to_the_passes(self):
        for shape in ("u", "loop"):
            with self.subTest(shape=shape):
                turn, reason, _ = self.seeding_turn(20, slope=6, loop_shape=shape, loop_on_headland=True)
                self.assertEqual((turn, reason), (None, "borde_paralelo"))
        # The automatic shape follows the headland instead of cutting away one pass.
        turn, _, _ = self.seeding_turn(20, slope=6, loop_shape="auto", loop_on_headland=True, loop_straight=5)
        self.assertIsNone(turn.loop)
        self.assertGreater(min(turn.from_trim, turn.to_trim), 5)

    def test_long_cut_is_solved_and_reported(self):
        header = Line((Point(-200, -800), Point(200, 800)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(12, 48), Point(12, -150))), False))
        settings = Settings("Lazo", 8, 1, width=12, loop_shape="auto", loop_on_headland=True)
        result = generate(passages, [("cabecera", header)], settings)
        self.assertGreater(result.maneuvers[0].to_trim, settings.long_cut)
        self.assertEqual(result.long_cuts, (0,))
        self.assertEqual(result.pending, (None,))

    def test_simple_falls_back_to_a_loop_if_the_passes_are_too_close(self):
        header = Line((Point(-200, 0), Point(200, 0)))
        lines = [Line((Point(x, -150), Point(x, 0))) for x in (0, 12, 30)]
        passages = tuple(Passage(str(i), line, bool(i % 2)) for i, line in enumerate(lines))
        settings = Settings("Simple", 8, 1, width=12)
        strict = generate(passages[:2], [("cabecera", header)], settings)
        self.assertEqual(strict.reasons, ("giro_inviable",))
        self.assertAlmostEqual(strict.pending[0].separation, 12)
        self.assertEqual(strict.pending[0].required_separation, 16)
        result = generate(passages[:2], [("cabecera", header)], replace(settings, turn_fallback=True))
        self.assertIsNotNone(result.maneuvers[0].loop)
        self.assertTrue(result.maneuvers[0].loop_on_headland)
        wide = (passages[0], Passage("c", lines[2], True))
        self.assertEqual(generate(wide, [("cabecera", header)], replace(settings, turn_fallback=True)).maneuvers,
                         generate(wide, [("cabecera", header)], settings).maneuvers)

    def test_simple_uses_the_minimum_radius_if_the_band_radii_do_not_fit_together(self):
        for slope in (0, 0.2, 0.6, 1.5):
            for spacing in (16.5, 18, 22):
                with self.subTest(slope=slope, spacing=spacing):
                    header = Line((Point(-200, -200 * slope), Point(200, 200 * slope)))
                    passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                                Passage("b", Line((Point(spacing, spacing * slope), Point(spacing, -150))), False))
                    turn = generate(passages, [("cabecera", header)], Settings("Simple", 8, 1)).maneuvers[0]
                    self.assertIsNotNone(turn)
                    self.assertGreaterEqual(min(turn.departure_fillet, turn.arrival_fillet), 8)

    def test_loop_does_not_cross_another_headland_at_a_corner(self):
        top = "norte", Line((Point(-200, 0), Point(200, 0)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(6, 0), Point(6, -150))), False))
        settings = Settings("Lazo", 8, 1, loop_shape="loop", loop_on_headland=True)
        for x in (12, 16):
            with self.subTest(x=x):
                side = "este", Line((Point(x, -4), Point(x, -200)))
                free = generate(passages, [top], settings).maneuvers[0]
                turn = generate(passages, [top, side], settings).maneuvers[0]
                self.assertIsNotNone(free)
                if turn is not None:
                    self.assertFalse(as_geometry(turn.points).crosses(as_geometry(side[1].points)))
        # With a headland on each side there is no room for the loop.
        sides = [(name, Line((Point(x, -1), Point(x, -200)))) for name, x in (("oeste", -1), ("este", 7))]
        result = generate(passages, [top, *sides], settings)
        self.assertEqual(result.reasons, ("cruza_cabecera",))

    def test_short_loop_arcs_keep_the_minimum_vertex_spacing(self):
        header = Line((Point(-200, -300), Point(200, 300)))
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(12, 18), Point(12, -150))), False))
        for lag in (0, 4, 6, 7, 8, 9, 12, 18):
            with self.subTest(lag=lag):
                last = Passage("b", Line((Point(12, lag), Point(12, -150))), False)
                header = Line((Point(-200, -200 * lag / 12), Point(200, 200 * lag / 12)))
                turn = generate((passages[0], last), [("cabecera", header)],
                                Settings("Lazo", 8, 1, vertex_spacing=1.5, minimum_vertex_spacing=0.5, loop_straight=5,
                                         verify_vertices=True)).maneuvers[0]
                self.assertNotIn("Separación menor que la mínima", turn.vertex_reasons)

    def test_seeding_straights_surround_the_u_and_the_loop(self):
        for shape in ("u", "loop"):
            for on_headland in (False, True):
                with self.subTest(shape=shape, on_headland=on_headland):
                    plain, _, _ = self.seeding_turn(20, loop_shape=shape, loop_on_headland=on_headland)
                    turn, _, _ = self.seeding_turn(20, loop_shape=shape, loop_on_headland=on_headland, loop_straight=6)
                    self.assertAlmostEqual(turn.length, plain.length + 12, places=5)
                    self.assertAlmostEqual(turn.from_trim - plain.from_trim, 6 if on_headland else 0, places=5)
                    path = Line(turn.points)
                    for station, arriving in ((5.9, True), (path.length - 5.9, False)):
                        self.assertAlmostEqual(abs(path.heading(station, arriving).y), 1, places=6)
                    rise = max(p.y for p in turn.points) - max(p.y for p in plain.points)
                    self.assertAlmostEqual(rise, 0 if on_headland else 6, places=2)

    def test_missing_first_jump_keeps_the_second_pass_and_direction(self):
        passages = [Passage("1", self.a, True), Passage("6", self.c), Passage("2", self.b)]
        result = generate(passages, [self.bottom], self.simple)

        self.assertEqual(result.orientations, (True, False, True))
        self.assertEqual(result.reasons, ("sin_cabecera", ""))
        self.assertIsNone(result.maneuvers[0])
        turn = result.maneuvers[1]
        self.assertEqual(turn.headlands, ("bottom",))
        self.assertEqual(turn.points[0], result.geometries[1][-1])
        self.assertEqual(turn.points[-1], result.geometries[2][0])

    def test_repeated_nonconsecutive_passes_keep_separate_occurrences(self):
        passages = [Passage("1", self.a, True), Passage("6", self.c),
                    Passage("1", self.a), Passage("2", self.b)]
        result = generate(passages, [self.top, self.bottom], self.simple)
        self.assertEqual([p.identifier for p in result.passes], ["1", "6", "1", "2"])
        self.assertEqual(result.orientations, (True, False, True, False))
        self.assertTrue(all(result.maneuvers))
        self.assertNotEqual(result.geometries[0][0], result.geometries[2][0])

    def test_repeated_consecutive_pass_omits_only_the_infeasible_turn(self):
        passages = [Passage("1", self.a, True), Passage("1", self.a), Passage("6", self.c)]
        result = generate(passages, [self.top, self.bottom], self.simple)
        self.assertEqual(result.orientations, (True, False, True))
        self.assertEqual(result.reasons, ("giro_inviable", ""))
        self.assertIsNone(result.maneuvers[0])
        self.assertIsNotNone(result.maneuvers[1])

    def test_direction_override_changes_only_the_selected_occurrence(self):
        passages = [Passage("1", self.a, True), Passage("6", self.c, True), Passage("1", self.a)]
        result = generate(passages, [self.top, self.bottom], self.simple)
        self.assertEqual(result.orientations, (True, True, False))
        self.assertIsNone(result.maneuvers[0])
        self.assertIsNotNone(result.maneuvers[1])

    def test_two_touching_headlands_form_a_chain_without_duplicate_vertices(self):
        headers = [("left", line((-100, 0), (20, 0))), ("right", line((100, 0), (20, 0)))]
        result = generate([Passage("1", self.a, True), Passage("2", self.b)], headers, self.simple)
        self.assertEqual(result.maneuvers[0].headlands, ("left", "right"))
        self.assertEqual(result.reasons, ("",))

    def test_two_distinct_selected_chains_are_ambiguous(self):
        headers = [
            ("left", line((-100, 0), (10, 0))),
            ("right", line((30, 0), (100, 0))),
            ("upper", line((10, 0), (20, 8), (30, 0))),
            ("lower", line((10, 0), (20, -8), (30, 0))),
        ]
        matches, reason = Headlands(headers).resolve(self.a.points[0], self.b.points[0], 1)
        self.assertFalse(matches)
        self.assertEqual(reason, "cabecera_ambigua")

    def test_headland_snap_rejects_a_real_gap(self):
        inside = line((0, -0.8), (0, -150))
        outside = line((0, -1.2), (0, -150))
        for guide, reason in ((inside, ""), (outside, "sin_cabecera")):
            with self.subTest(reason=reason):
                result = generate([Passage("1", guide, True), Passage("2", self.b)], [self.top], self.simple)
                self.assertEqual(result.reasons, (reason,))

    def test_headland_corner_rounds_only_if_deviation_fits(self):
        corner = line((-30, 0), (0, 0), (0, 30))
        self.assertIsNone(smooth_headland(corner.points, 10, 1))
        smooth = smooth_headland(corner.points, 10, 3)
        self.assertEqual((smooth[0], smooth[-1]), (corner.points[0], corner.points[-1]))
        self.assertTrue(any(p.x < 0 and p.y > 0 for p in smooth))

    def test_headland_rounds_nearly_straight_vertices_in_project_coordinates(self):
        # Headland vertices from the 13 → 14 and 17 → 18 transitions in Area 12v2.
        for coordinates in (
            ((664330.7837117783, 7139176.475867263), (664329.1115339776, 7139179.899217213),
             (664327.3554056463, 7139183.494435349)),
            ((664243.9881055804, 7139431.225181357), (664242.7064241961, 7139435.015547035),
             (664241.4247361101, 7139438.805910635)),
        ):
            with self.subTest(vertex=coordinates[1]):
                source = line(*coordinates)
                rounded = smooth_headland(source.points, 10, 1, 1.5)

                first, approach, departure, last = rounded
                self.assertEqual((first, last), (source.points[0], source.points[-1]))
                for contact, segment in zip((approach, departure), source.segments):
                    self.assertLess((contact - segment.point(segment.projection(contact))).norm(), 1e-8)
                    self.assertLess((contact - source.points[1]).norm(), 1e-4)

    def test_headland_groups_close_vertices_at_the_machine_radius(self):
        corner = line(
            (-1.5045652, -1.6316975), (-0.7940922, -0.7797068), (0, 0), (0.8710715, 0.6914926),
            (1.8108386, 1.2778905), (2.8108894, 1.7429579), (3.859135, 2.0889575), (4.9393509, 2.3389563),
            (6.0350925, 2.5171287),
        )
        for source in (corner, corner.reverse()):
            with self.subTest(first=source.points[0]):
                self.assertIsNone(smooth_headland(source.points, 10, 0.005, 0.7))
                smooth = smooth_headland(source.points, 10, 0.15, 0.7)
                self.assertIsNotNone(smooth)
                self.assertEqual((smooth[0], smooth[-1]), (source.points[0], source.points[-1]))
                distance = as_geometry(smooth).hausdorffDistanceDensify(as_geometry(source.points), 0.1)
                self.assertLessEqual(distance, 0.15)
                radii = []
                for a, b, c in zip(smooth, smooth[1:], smooth[2:]):
                    first, second = b - a, c - b
                    area = abs(first.cross(second))
                    if area > 1e-9:
                        radii.append(first.norm() * second.norm() * (c - a).norm() / (2 * area))
                self.assertAlmostEqual(min(radii), 10, places=5)

    def test_limit_rejects_turn_without_losing_passes(self):
        result = generate([Passage("1", self.a, True), Passage("2", self.b)], [self.top],
                          self.simple, boundary=rectangle(15, -200, 200, 0))
        self.assertEqual(result.reasons, ("",))
        # The headland is inside, but the arc joining the first pass leaves through the notch.
        notched = rectangle(-100, -200, 200, 0).difference(rectangle(1, -5, 4, -1))
        result = generate([Passage("1", self.a, True), Passage("2", self.b)], [self.top], self.simple, boundary=notched)
        self.assertEqual(result.reasons, ("fuera_del_limite",))
        self.assertEqual(result.geometries[0][-1], self.a.points[0])
        self.assertEqual(result.geometries[1][0], self.b.points[0])

    def test_turn_may_leave_the_limit_with_its_headland(self):
        limit = rectangle(-100, -200, 200, -5)
        passages = [Passage("1", self.a, True), Passage("2", self.b)]
        seeding = Settings("Lazo", 8, 1, width=6, loop_on_headland=True, loop_straight=5)
        cases = (self.simple, replace(self.bota, width=20), *(replace(seeding, loop_shape=shape) for shape in ("auto", "u", "loop")),
                 replace(seeding, loop_on_headland=False, loop_shape="auto"))
        for settings in cases:
            with self.subTest(mode=settings.mode, shape=settings.loop_shape, on_headland=settings.loop_on_headland):
                self.assertEqual(generate(passages, [self.top], settings, boundary=limit).reasons, ("",))
        manual_connection(self.top[1], Point(-80, 0), self.a, Point(0, -80), self.simple, JunctionOverride(), False,
                          boundary=limit)

    def test_straights_respect_the_limit_when_the_headland_is_inside(self):
        passages = [Passage("1", self.a, True), Passage("2", self.b)]
        limit = rectangle(-100, -12, 200, 0)
        for shape in ("auto", "u"):
            settings = Settings("Lazo", 8, 1, width=6, loop_on_headland=True, loop_shape=shape)
            with self.subTest(shape=shape):
                self.assertEqual(generate(passages, [self.top], settings, boundary=limit).reasons, ("",))
                result = generate(passages, [self.top], replace(settings, loop_straight=15), boundary=limit)
                self.assertEqual(result.reasons, ("fuera_del_limite",))

    def test_minimum_cut_applies_to_every_turn_on_the_headland(self):
        passages = [Passage("1", self.a, True), Passage("2", self.b)]
        for shape in ("auto", "u", "loop"):
            settings = Settings("Lazo", 8, 1, width=6, loop_on_headland=True, loop_shape=shape, loop_cut=30)
            with self.subTest(shape=shape):
                turn, = generate(passages, [self.top], settings).maneuvers
                if turn is not None:
                    self.assertGreaterEqual(min(turn.from_trim, turn.to_trim), 30 - 1e-6)

    def test_loop_options_do_not_change_simple_turns(self):
        near = line((6, 0), (6, -150))
        passages = [Passage("1", self.a, True), Passage("2", near)]
        plain = Settings("Simple", 8, 1, width=6, turn_fallback=True)
        hidden = replace(plain, loop_cut=25, loop_openings=(10, 10), loop_openings_from_passes=True, loop_straight=9)
        expected, actual = (generate(passages, [self.top], settings) for settings in (plain, hidden))
        self.assertIsNotNone(expected.maneuvers[0].loop)
        self.assertEqual(actual.maneuvers[0].points, expected.maneuvers[0].points)
        self.assertEqual(hidden.long_cut, plain.long_cut)

    def test_straight_over_a_bend_is_reported(self):
        settings = Settings("Lazo", 8, 1, width=6, loop_on_headland=True, loop_shape="auto", loop_straight=15)
        bent = line((0, 0), (0, -16), (-20, -22), (-40, -300))
        for first, expected in ((bent, (0,)), (self.a, ())):
            result = generate([Passage("1", first, True), Passage("2", self.b)], [self.top], settings)
            self.assertEqual((result.reasons, result.bent_straights), (("",), expected))

    def test_simple_arc_is_tangent_and_uses_the_machine_radius(self):
        guide = line((0, 0), (0, -20), (5, -100))
        headland = self.top[1]
        turn, = simple_connections(headland, headland.locate(guide.points[0])[0], guide, 10, 1)
        self.assertAlmostEqual(turn.length, 5 * math.pi)
        self.assertAlmostEqual(turn.points[0].x, -10)
        self.assertAlmostEqual(turn.points[-1].y, -10)
        for point in turn.points:
            self.assertAlmostEqual((point - Point(-10, -10)).norm(), 10)
        self.assertGreater((turn.points[1] - turn.points[0]).x, 0)
        self.assertLess((turn.points[-1] - turn.points[-2]).y, 0)

    def test_simple_finds_acute_fillet_beyond_the_initial_search_window(self):
        angle = math.radians(20)
        direction = Point(math.cos(angle), -math.sin(angle))
        arrival = line((150, 0), (150, -45))
        setback = self.simple.minimum / math.tan(angle / 2)
        for length, reason in ((100, ""), (45, "giro_inviable")):
            with self.subTest(passage_length=length):
                departure = Line((Point(0, 0), direction * length))
                result = generate((Passage("1", departure, True), Passage("2", arrival, False)),
                                  (self.top,), self.simple)
                self.assertEqual(result.reasons, (reason,))
                if not reason:
                    turn, = result.maneuvers
                    self.assertAlmostEqual(turn.from_trim, setback)
                    self.assertAlmostEqual(turn.departure_fillet, self.simple.minimum)
                    self.assertEqual(turn.bota_count, 0)
                    self.assertAlmostEqual((turn.points[0] - result.geometries[0][-1]).norm(), 0)

    def test_manual_connection_keeps_the_clicked_arms_and_travel_direction(self):
        guide = line((0, 150), (0, -150))
        override = JunctionOverride("fillet", 16)
        points, turn, angle, _ = manual_connection(
            self.top[1], Point(75, 0), guide, Point(0, -30), self.simple, override, True,
        )
        self.assertEqual((points[0], points[-1]), (Point(0, -150), Point(200, 0)))
        self.assertEqual(turn.fillet_radius, 16)
        self.assertEqual(angle, 90)
        self.assertAlmostEqual(turn.points[0].x, 16)
        self.assertAlmostEqual(turn.points[-1].y, -16)

    def test_manual_connection_rejects_a_passage_with_no_contact(self):
        guide = line((0, -5), (0, -150))
        with self.assertRaisesRegex(ValueError, "debe tocar"):
            manual_connection(self.top[1], Point(-80, 0), guide, Point(0, -45), self.simple,
                              JunctionOverride(), False)

    def test_manual_connection_can_force_bota3_with_its_two_radii(self):
        points, turn, _, missing = manual_connection(
            self.top[1], Point(-80, 0), self.a, Point(0, -45), self.bota, JunctionOverride("bota3", 30, 14), False,
        )
        self.assertEqual((turn.bota_radius, turn.fillet_radius), (14, 30))
        self.assertEqual((points[0], points[-1]), (Point(-100, 0), Point(0, -150)))
        self.assertGreaterEqual(missing, 0)

    def test_manual_bota3_uses_both_machine_radii_in_each_direction(self):
        settings = replace(self.bota, fixed=14, fillet_min=30)
        guide = (self.top[1], Point(-80, 0), self.a, Point(0, -45))
        toward, first, _, _ = manual_connection(*guide, settings, JunctionOverride("bota3"), True)
        away, second, _, _ = manual_connection(*guide, settings, JunctionOverride("bota3"), False)

        self.assertEqual(toward, tuple(reversed(away)))
        for turn in (first, second):
            self.assertEqual((turn.bota_radius, turn.fillet_radius), (14, 30))

    def test_manual_bota3_uses_the_machine_vertex_spacing(self):
        settings = replace(self.bota, width=30, guide_clearance=0.150, vertex_spacing=1.5, minimum_vertex_spacing=1)

        _, turn, _, _ = manual_connection(
            self.top[1], Point(-80, 0), self.a, Point(0, -45), settings, JunctionOverride("bota3", 30, 14), False,
        )

        lengths = [(b - a).norm() for a, b in pairwise(turn.points)]
        self.assertGreaterEqual(min(lengths), 1 - 1e-7)
        self.assertLessEqual(max(lengths), 1.5 + 1e-7)

    def test_manual_bota3_applies_the_two_arc_limits_independently(self):
        settings = replace(self.bota, width=30, vertex_spacing=0.6, bota_turn_vertex_spacing=0.3,
                           bota_fillet_vertex_spacing=1.1)
        _, turn, _, _ = manual_connection(
            self.top[1], Point(-80, 0), self.a, Point(0, -45), settings, JunctionOverride("bota3", 30, 14), False,
        )
        arcs = [(points, spec) for points, spec in vertex_spans(turn.points, turn.vertex_arcs) if spec]
        for (points, spec), (minimum, maximum) in zip(arcs, ((0.25, 0.3), (0.6, 1.1)), strict=True):
            self.assertLessEqual(max((b - a).norm() for a, b in pairwise(points)), maximum + 1e-7)
            self.assertGreater(min((b - a).norm() for a, b in pairwise(points)), minimum)
            for point in points:
                self.assertAlmostEqual((point - spec.arc.center).norm(), spec.arc.radius)

    def test_manual_bota3_keeps_a_one_metre_straight_when_longer_ones_cannot_be_used(self):
        override = JunctionOverride("bota3", 30, 14)
        args = self.top[1], Point(-80, 0), self.a, Point(0, -45), self.bota, override, False

        def shortest_only(*args, **kwargs):
            yield from (option for option in bota_connections(*args, **kwargs) if option.straight == 1)

        with patch("qbotahelp.planner.bota_connections", side_effect=shortest_only):
            _, turn, _, _ = manual_connection(*args)

        self.assertEqual(turn.straight, 1)

    def test_bota_straight_lengths_keep_the_old_intermediate_steps_within_the_new_limits(self):
        self.assertEqual(bota_straight_lengths(10), (10, 7.5, 5.625, 3.75, 1.875, 1))
        self.assertEqual(bota_straight_lengths(18), (10, 6.75, 3.375, 1))

    def test_bota_circle_and_fillet_connect_tangentially(self):
        headland = self.top[1]
        connections = list(bota_connections(headland, 100, self.a, 14, 30, 36.578))
        self.assertTrue(connections)
        for turn in connections:
            points = turn.points
            self.assertEqual(turn.bota_radius, 14)
            self.assertAlmostEqual(points[0].y, 0)
            self.assertAlmostEqual(points[-1].x, 0)
            self.assertGreater((points[1] - points[0]).x, 0)
            self.assertLess((points[-1] - points[-2]).y, 0)
            unit_head = (points[1] - points[0]) * (1 / (points[1] - points[0]).norm())
            unit_guide = (points[-1] - points[-2]) * (1 / (points[-1] - points[-2]).norm())
            self.assertGreater(unit_head.dot(Point(1, 0)), 0.999)
            self.assertGreater(unit_guide.dot(Point(0, -1)), 0.999)
            segments = [end - start for start, end in pairwise(points)]
            bridge, = (index for index, segment in enumerate(segments)
                       if abs(segment.norm() - turn.straight) < 1e-7)
            for adjacent in (segments[bridge - 1], segments[bridge + 1]):
                tangent = segments[bridge].dot(adjacent) / (turn.straight * adjacent.norm())
                self.assertGreater(tangent, 0.999)

    def test_bota_circle_reaches_the_offset_crossing_on_a_curved_headland(self):
        headland = line((-100, 0), (0, 0), (60, 30))
        guide = line((0, 0), (0, -100))
        for clearance in (0.2, 0.15):
            with self.subTest(clearance=clearance):
                _, _, anchor, center, _ = next(_turn_centers(headland, 100, guide, 10, 30, guide_clearance=clearance))
                # The guide offset crosses the outgoing slope even though the circle is tangent to the horizontal arm.
                x = 15 + clearance
                crossing = Point(x, x / 2 - 15 * math.sqrt(1.25))
                self.assertAlmostEqual(anchor.y, 0)
                self.assertAlmostEqual((center - anchor).norm(), 10)
                self.assertAlmostEqual((crossing - center).norm(), 25)

    def test_bota_circle_can_be_tangent_at_a_headland_vertex(self):
        headland = line((-80, 0), (-9.9, 0), (0, 0.5), (60, 30.5))
        guide = line((0, 0.5), (0, -100))
        _, _, anchor, center, _ = next(_turn_centers(headland, headland.stations[2], guide, 10, 30))

        self.assertEqual(anchor, Point(-9.9, 0))
        self.assertEqual(center, Point(-9.9, -10))

    def test_bota_prefers_simple_if_the_target_is_already_covered(self):
        target = rectangle(-5, -29, 5, -24)
        passages = [Passage("1", self.a, True), Passage("2", self.b)]
        simple = generate(passages, [self.top], self.simple).maneuvers[0]
        with patch("qbotahelp.planner.bota_connections", wraps=bota_connections) as dislocated:
            result = generate(passages, [self.top], replace(self.bota, guide_clearance_max=0.25), target)
        dislocated.assert_not_called()
        self.assertEqual(result.percent, 100)
        self.assertEqual(result.maneuvers[0].bota_count, 0)
        self.assertEqual(result.maneuvers[0].points, simple.points)

    def test_bota_without_a_turn_does_not_report_field_coverage(self):
        target = rectangle(-25, -100, 25, -20)
        one = generate([Passage("1", self.a)], [], self.bota, target)
        repeated = generate([Passage("1", self.a), Passage("1", self.a)], [], self.bota, target)
        self.assertEqual(repeated.reasons, ("sin_cabecera",))
        self.assertIsNone(one.percent)
        self.assertIsNone(repeated.percent)

    def test_bota_from_headland_closes_a_gap_at_its_own_corner(self):
        header = ("head", line((-200, 0), (340, 0)))
        first = line((-75, -150), (0, 0))
        last = line((120, 0), (45, -150))
        passages = [Passage("1", first, False), Passage("2", last, False)]
        target = rectangle(128.13, -15.18, 128.49, -14.82)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=30)
        with patch("qbotahelp.planner.bota_connections", wraps=bota_connections) as dislocated:
            result = generate(passages, [header], settings, target)

        self.assertEqual(result.maneuvers[0].variable_radius, 10)
        self.assertIsNone(result.maneuvers[0].fixed_radius)
        self.assertAlmostEqual(result.remaining_area, 0)
        self.assertEqual(result.turn_coverage[0].gap_area, 0)
        self.assertEqual(result.turn_coverage[0].percent, 100)
        self.assertTrue(dislocated.called)
        self.assertEqual({call.args[2].points[0] for call in dislocated.call_args_list}, {Point(120, 0)})
        self.assertEqual({call.args[3] for call in dislocated.call_args_list}, {settings.fixed})

    def test_bota_to_headland_uses_the_fixed_radius_when_needed(self):
        header = ("head", line((-200, 0), (340, 0)))
        first = line((75, -150), (0, 0))
        last = line((120, 0), (195, -150))
        passages = [Passage("1", first, False), Passage("2", last, False)]
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        result = generate(passages, [header], Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=30), target)

        self.assertEqual(result.maneuvers[0].fixed_radius, 10)

    def test_bota_range_closes_a_gap_at_the_first_working_margin(self):
        header = ("head", line((-200, 0), (340, 0)))
        passages = (
            Passage("1", line((75, -150), (0, 0)), False),
            Passage("2", line((120, 0), (195, -150)), False),
        )
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=30, guide_clearance=0.15)

        def available_at_margin(*args, **kwargs):
            if kwargs["guide_clearance"] >= 0.18:
                yield from bota_connections(*args, **kwargs)

        with patch("qbotahelp.planner.bota_connections", side_effect=available_at_margin) as connections:
            nominal = generate(passages, (header,), settings, target)
            self.assertGreater(nominal.remaining_area, 0)
            connections.reset_mock()
            recovered = generate(passages, (header,), replace(settings, guide_clearance_max=0.20), target)

        turn, = recovered.maneuvers
        self.assertEqual((turn.fixed_radius, turn.departure_fillet), (10, 30))
        self.assertAlmostEqual(turn.departure_clearance, 0.18)
        self.assertIsNone(turn.arrival_clearance)
        self.assertEqual(recovered.remaining_area, 0)
        self.assertAlmostEqual(max(call.kwargs["guide_clearance"] for call in connections.call_args_list), 0.18)

    def test_bota_range_recovers_a_pending_forced_turn_within_the_limit(self):
        header = ("head", line((-200, 0), (340, 0)))
        passages = (
            Passage("1", line((75, -150), (0, 0)), False),
            Passage("2", line((120, 0), (195, -150)), False),
        )
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=30, guide_clearance=0.15)
        overrides = {0: TurnOverride(departure=JunctionOverride("bota3", 30, 10))}

        def available_at_margin(*args, **kwargs):
            if kwargs["guide_clearance"] >= 0.20:
                yield from bota_connections(*args, **kwargs)

        with patch("qbotahelp.planner.bota_connections", side_effect=available_at_margin):
            limited = generate(passages, (header,), replace(settings, guide_clearance_max=0.19),
                               target, overrides=overrides)
            recovered = generate(passages, (header,), replace(settings, guide_clearance_max=0.20),
                                 target, overrides=overrides)

        self.assertIsNone(limited.maneuvers[0])
        self.assertEqual(recovered.maneuvers[0].departure_clearance, 0.20)
        self.assertEqual(recovered.remaining_area, 0)

    def test_bota_can_shift_an_anchor_to_leave_room_for_the_headland_arc(self):
        # Local geometry from the 1 → 2 transition at PulverizacaoFinal.
        header = line(
            (24.5869, -0.821421), (4.656591, -0.419927), (-0.82832, 0.074697), (-14.419391, 1.317939),
            (-20.444486, 2.399525), (-36.976547, 5.879768), (-136.89532, 33.578851), (-140.89022, 34.570493),
        )
        before = line((0, 0), (-3.610808, -0.843878), (-59.803301, -1.88232), (-79.438555, 0.545934)).reverse()
        after = line((-117.723043, 28.344236), (-178.641497, -19.789359))
        settings = Settings("BOTA", 10, 0.15, width=30, fixed=10, fillet_min=60, vertex_spacing=0.7)
        passages = (Passage("1", before, False), Passage("2", after, False))

        heads = Headlands([("cabecera", header)])
        ordinary, reason, _ = _candidates(heads, before, after, settings, None, lambda: None, bota_ends=(True, True))
        self.assertFalse(ordinary)
        self.assertEqual(reason, "cabecera_sin_espacio")

        result = generate(passages, [("cabecera", header)], settings)
        self.assertEqual(result.reasons, ("",))
        turn, = result.maneuvers
        self.assertAlmostEqual(turn.headland_shift, 0.015)
        self.assertEqual((turn.fixed_radius, turn.departure_fillet, turn.departure_straight), (10, 60, 10))
        self.assertEqual(result.percent, 100)
        self.assertIsNone(result.maneuvers[0].variable_radius)
        self.assertAlmostEqual(result.remaining_area, 0)

        verified = generate(passages, [("cabecera", header)], replace(settings, verify_vertices=True,
                                                                     minimum_vertex_spacing=0.68))
        adjusted, = verified.maneuvers
        self.assertIsNotNone(adjusted.vertex_exceptions)
        self.assertEqual((adjusted.fixed_radius, adjusted.departure_fillet), (10, 60))
        self.assertEqual((adjusted.points[0], adjusted.points[-1]), (turn.points[0], turn.points[-1]))
        (_, _, published), = route_sections(verified.geometries, verified.maneuvers)
        swath = as_geometry(published).buffer(15, 24, Qgis.EndCapStyle.Flat, Qgis.JoinStyle.Round, 2)
        raw_gap = verified.turn_coverage[0].area.difference(swath).area()
        self.assertAlmostEqual(verified.remaining_area, 0 if raw_gap <= 0.01 else raw_gap)

    def test_bota_keeps_the_largest_concordance_radius_when_the_longest_straight_covers_the_passage(self):
        header = ("head", line((-200, 0), (340, 0)))
        first = line((75, -150), (0, 0))
        last = line((120, 0), (195, -150))
        passages = [Passage("1", first, False), Passage("2", last, False)]
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=20, fillet_max=60)
        with patch("qbotahelp.planner.bota_connections", wraps=bota_connections) as dislocated:
            result = generate(passages, [header], settings, target)

        self.assertEqual(result.maneuvers[0].fillet_radius, 60)
        self.assertEqual(result.maneuvers[0].departure_straight, 10)
        self.assertEqual(result.remaining_area, 0)
        self.assertEqual({call.args[4] for call in dislocated.call_args_list}, {60})

    def test_bota_tries_a_smaller_concordance_radius_for_a_longer_straight(self):
        header = ("head", line((-200, 0), (340, 0)))
        passages = (
            Passage("1", line((75, -150), (0, 0)), False),
            Passage("2", line((120, 0), (195, -150)), False),
        )
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=59.5, fillet_max=60)

        def bounded_straight(headland, station, guide, radius, fillet, width, spacing, **kwargs):
            maximum = 7.5 if fillet == 60 else 10
            yield from (option for option in bota_connections(headland, station, guide, radius, fillet, width,
                                                             spacing, **kwargs) if option.straight <= maximum)

        cases = (
            (target, {}, 0),
            (rectangle(500, 500, 501, 501), {0: TurnOverride(departure=JunctionOverride("bota3"))}, None),
        )
        for coverage_target, overrides, remaining in cases:
            with self.subTest(overrides=overrides):
                with patch("qbotahelp.planner.bota_connections", side_effect=bounded_straight):
                    result = generate(passages, (header,), settings, coverage_target, overrides=overrides)

                turn, = result.maneuvers
                self.assertEqual((turn.departure_straight, turn.departure_fillet), (10, 59.5))
                self.assertEqual(result.remaining_area, remaining)

    def test_bota_descends_to_the_minimum_when_higher_radii_do_not_fit(self):
        header = ("head", line((-200, 0), (340, 0)))
        first = line((75, -150), (0, 0))
        last = line((120, 0), (195, -150))
        passages = [Passage("1", first, False), Passage("2", last, False)]
        target = rectangle(-7.92, -17.92, -7.56, -17.56)
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=30, fillet_max=31)

        def bounded_concordance(headland, station, guide, radius, fillet, width, spacing, **kwargs):
            if fillet == 30:
                yield from bota_connections(headland, station, guide, radius, fillet, width, spacing, **kwargs)

        with patch("qbotahelp.planner.bota_connections", side_effect=bounded_concordance) as dislocated:
            result = generate(passages, [header], settings, target)

        self.assertEqual(result.maneuvers[0].fillet_radius, 30)
        self.assertEqual(result.remaining_area, 0)
        self.assertEqual([call.args[4] for call in dislocated.call_args_list], [31, 30.5, 30])

    def test_bota_validates_the_concordance_limits(self):
        with self.assertRaisesRegex(ValueError, "máximo de concordancia"):
            Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=35, fillet_max=30).validate()

    def test_botafillet_uses_the_angle_of_each_retained_arm(self):
        slanted = line((80, 0), (110, -30 * math.sqrt(3)))
        result = generate([Passage("1", self.a, True), Passage("2", slanted)],
                          [self.top], self.simple)
        turn = result.maneuvers[0]

        self.assertIsNotNone(turn)
        self.assertAlmostEqual(turn.departure_angle, 90)
        self.assertAlmostEqual(turn.arrival_angle, 120)
        self.assertAlmostEqual(turn.from_trim, 12.5)
        self.assertAlmostEqual(turn.to_trim, 15 / math.sqrt(3))

    def test_vertex_spacing_controls_curves_and_the_straight_headland_segment(self):
        passages = [Passage("1", self.a, True), Passage("2", self.c)]
        fine = generate(passages, [self.top], Settings("Simple", 10, 1, vertex_spacing=0.3)).maneuvers[0]
        coarse = generate(passages, [self.top], Settings("Simple", 10, 1, vertex_spacing=1.5)).maneuvers[0]

        self.assertLess(len(coarse.points), len(fine.points))
        self.assertEqual((fine.points[0], fine.points[-1]), (coarse.points[0], coarse.points[-1]))
        for maneuver, spacing in ((fine, 0.3), (coarse, 1.5)):
            self.assertLessEqual(max((b - a).norm() for a, b in pairwise(maneuver.points)),
                                 spacing + 1e-7)

    def test_verified_fillet_uses_the_stricter_limit_and_reports_an_incompatible_minimum(self):
        slanted = line((80, 0), (110, -30 * math.sqrt(3)))
        passages = Passage("1", self.a, True), Passage("2", slanted)
        settings = replace(self.simple, vertex_spacing=0.6, minimum_vertex_spacing=0.35,
                           fillet_bands=(FilletBand(90, 120, 12.5, 0.85), FilletBand(120, 135, 15, 0.3)))
        original, = generate(passages, (self.top,), settings).maneuvers
        result = generate(passages, (self.top,), replace(settings, verify_vertices=True))
        verified, = result.maneuvers

        self.assertEqual(verified.vertex_reasons, ("Separación menor que la mínima",))
        self.assertGreater(verified.vertex_exceptions, 0)
        self.assertEqual(verified.vertex_arcs, original.vertex_arcs)
        self.assertEqual((verified.points[0], verified.points[-1]), (original.points[0], original.points[-1]))
        self.assertIsNone(original.vertex_exceptions)
        revised = {spec: points for points, spec in vertex_spans(verified.points, verified.vertex_arcs) if spec}
        for points, spec in vertex_spans(original.points, original.vertex_arcs):
            if not spec:
                continue
            limit = min(settings.vertex_spacing, spec.maximum)
            self.assertLessEqual(max((b - a).norm() for a, b in pairwise(revised[spec])), limit + 1e-7)
            if spec.maximum > limit:
                self.assertGreater(max((b - a).norm() for a, b in pairwise(points)), limit)
            for point in revised[spec]:
                self.assertAlmostEqual((point - spec.arc.center).norm(), spec.arc.radius)

    def test_verification_keeps_the_original_turn_if_it_would_leave_the_boundary(self):
        passages = Passage("1", self.a, True), Passage("2", self.c)
        settings = replace(self.simple, vertex_spacing=0.5, fillet_bands=(FilletBand(90, 120, 12.5, 0.9),))
        original, = generate(passages, (self.top,), settings).maneuvers
        boundary = as_geometry(original.points).buffer(0.001, 8)
        result = generate(passages, (self.top,), replace(settings, verify_vertices=True), boundary=boundary)
        verified, = result.maneuvers

        self.assertEqual(result.reasons, ("",))
        self.assertEqual(verified.points, original.points)
        self.assertGreater(verified.vertex_exceptions, 0)
        self.assertIn("El ajuste sale del límite de circulación", verified.vertex_reasons)

    def test_verification_redistributes_a_reused_turn_without_removing_corners(self):
        header = ("head", line((-100, 0), (200, 0)))
        passages = Passage("1", self.a, True), Passage("2", self.b)
        drawn = generate(passages, (header,), self.simple)
        turn, = drawn.maneuvers
        center = len(turn.points) // 2
        extra = (turn.points[center - 1] + turn.points[center]) * 0.5
        guide = Line((*drawn.geometries[0][:-1], *turn.points[:center], extra, *turn.points[center:],
                      *drawn.geometries[1][1:]))
        selected = []
        for click in (Point(0, -80), Point(40, -80)):
            start, end = passage_span(guide, click, [header], 1)
            selected.append(Passage(str(len(selected)), Line(guide.slice(start, end)), False,
                                    SourceRange(("route", 1, 0), guide, start, end)))
        original, = generate(selected, (header,), self.simple).maneuvers
        verified, = generate(selected, (header,), replace(self.simple, verify_vertices=True,
                                                           minimum_vertex_spacing=0.35)).maneuvers

        self.assertTrue(verified.source_reused)
        self.assertLess(len(verified.points), len(original.points))
        self.assertLess(as_geometry(verified.points).hausdorffDistance(as_geometry(original.points)), 1e-7)

    def test_verification_merges_the_short_corners_of_a_curved_headland(self):
        # Vertices every 4.4 m with small bends produce rounding arcs under the minimum.
        for bend in (0.02, -0.03, 0.045):
            with self.subTest(bend=bend):
                vertices, heading = [Point(0, 0)], 0.0
                for index in range(40):
                    vertices.append(vertices[-1] + Point(math.cos(heading), math.sin(heading)) * 4.4)
                    heading += bend if index % 5 else -bend
                arcs = []
                path = smooth_headland(tuple(vertices), 10, 1, 1.5, arcs=arcs)
                group, = vertex_groups(path, arcs)
                merged = merge_vertices(group, 0.5, 1.5)
                lengths = [(b - a).norm() for a, b in pairwise(merged)]
                self.assertLess(min((b - a).norm() for a, b in pairwise(path)), 0.5)
                self.assertGreaterEqual(min(lengths), 0.5 - 1e-6)
                self.assertLessEqual(max(lengths), 1.5 + 1e-6)
                self.assertEqual((merged[0], merged[-1]), (path[0], path[-1]))
                fine = Line(join_points(*(arc.arc.sample(50) if arc else points
                                          for points, arc in vertex_spans(path, arcs))))
                self.assertTrue(all(fine.locate(point)[1] <= 1e-4 for point in merged))
                revised = Line(merged)
                self.assertTrue(all(revised.locate(point)[1] <= MERGE_TOLERANCE + 1e-6 for point in fine.points))

    def test_corners_without_spare_tolerance_keep_their_tangencies(self):
        points = (Point(0, 0), Point(5, 0), Point(10, 0.2))
        for tolerance, slack in ((1, MERGE_TOLERANCE), (0.05, 0.05), (0.01, 0)):
            arcs = []
            smooth_headland(points, 10, tolerance, 1.5, arcs=arcs)
            self.assertEqual([arc.mergeable for arc in arcs], [slack > 0])
            self.assertAlmostEqual(arcs[0].slack, slack, delta=0.005)

    def test_merged_chords_respect_a_corner_slack_below_the_general_limit(self):
        points = (Point(0, 0), Point(6, 0), Point(6 + 6 * math.cos(0.3), 6 * math.sin(0.3)))
        for tolerance in (0.15, 1):
            arcs = []
            path = smooth_headland(points, 10, tolerance, 1.5, arcs=arcs)
            group, = vertex_groups(path, arcs)
            merged = Line(merge_vertices(group, 2, 4))
            fine = join_points(*(arc.arc.sample(50) if arc else section for section, arc in vertex_spans(path, arcs)))
            deviation = max(merged.locate(point)[1] for point in fine)
            self.assertGreater(deviation, ARC_TOLERANCE)
            self.assertLessEqual(deviation, arcs[0].slack + 1e-6)

    def test_almost_coincident_contacts_are_fused_without_moving_the_path_ends(self):
        first = Arc(Point(0, 10), 10, Point(0, 0), Point(10, 10), 1)
        tiny = replace(first, start=first.end, end=Point(10 * math.cos(0.0001), 10 + 10 * math.sin(0.0001)))
        arcs = VertexArc(first), VertexArc(tiny)
        points = join_points(first.points(0.7), tiny.points(0.7), (tiny.end + Point(0, 5),))
        groups = collapse_contacts(vertex_groups(points, arcs))
        path = join_points(*(section for group in groups for section, _ in group))
        self.assertEqual((path[0], path[-1]), (points[0], points[-1]))
        self.assertGreater(min((b - a).norm() for a, b in pairwise(path)), ARC_TOLERANCE)
        self.assertEqual(groups[0][0][1].arc.end, first.end)

    def test_verification_accepts_a_passage_end_already_on_the_turn(self):
        path = as_geometry((Point(-5, 0), Point(5, 0)))
        arm = Line((Point(0, 0.001), Point(0, 40)))
        self.assertEqual(_free_arm(arm, path, at_start=True)[0].y, 0.001 + 10 * MERGE_TOLERANCE)
        self.assertEqual(_free_arm(arm, path, at_start=False), arm.points)

    def test_verification_keeps_the_lazo_contact_and_arc_endpoints(self):
        passages = Passage("1", self.a, True), Passage("2", line((8, 0), (8, -150)))
        settings = Settings("Lazo", 10, 0.15, vertex_spacing=0.7, loop_on_headland=True,
                            minimum_vertex_spacing=0.68)
        original, = generate(passages, (self.top,), settings).maneuvers
        verified, = generate(passages, (self.top,), replace(settings, verify_vertices=True)).maneuvers

        self.assertIsNotNone(verified.vertex_exceptions)
        self.assertEqual(verified.loop, original.loop)
        for spec in verified.vertex_arcs:
            for point in (spec.arc.start, spec.arc.end):
                self.assertTrue(any((point - actual).norm() <= 1e-7 for actual in verified.points))
        self.assertAlmostEqual(max(point.y for point in verified.points), 0)

    def test_user_can_mix_bota3_and_botafillet_with_independent_radii(self):
        header = ("head", line((-200, 0), (340, 0)))
        first = line((75, -150), (0, 0))
        last = line((120, 0), (195, -150))
        passages = [Passage("1", first, False), Passage("2", last, False)]
        settings = Settings("Simple", 10, 1, width=30, fixed=10, fillet_min=30, vertex_spacing=0.75)
        adjustment = TurnOverride(JunctionOverride("bota3", 25, 14), JunctionOverride("fillet", 12))
        result = generate(passages, [header], settings, overrides={0: adjustment})
        turn = result.maneuvers[0]
        self.assertEqual((turn.fixed_radius, turn.variable_radius), (14, None))
        self.assertEqual((turn.departure_fillet, turn.arrival_fillet), (25, 12))
        self.assertLessEqual(max((b - a).norm() for a, b in pairwise(turn.points)), 0.75 + 1e-7)
        self.assertGreater(result.turn_coverage[0].gap_area, 0)

    def test_automatic_junction_radius_applies_to_the_selected_kind_of_arc(self):
        header = ("head", line((-200, 0), (340, 0)))
        passages = (Passage("1", line((75, -150), (0, 0)), False),
                    Passage("2", line((120, 0), (195, -150)), False))
        settings = Settings("BOTA", 10, 1, width=30, fixed=10, fillet_min=10, fillet_max=60)
        overrides = {0: TurnOverride(JunctionOverride(automatic_radius=14))}
        target = rectangle(-7.92, -17.92, -7.56, -17.56)

        simple = generate(passages, [header], replace(settings, mode="Simple"), overrides=overrides).maneuvers[0]
        bota = generate(passages, [header], settings, target, overrides=overrides).maneuvers[0]

        self.assertIsNone(simple.fixed_radius)
        self.assertEqual(simple.departure_fillet, 14)
        self.assertEqual((bota.fixed_radius, bota.departure_fillet), (14, 60))

    def test_infeasible_manual_fillet_does_not_change_its_radius_or_type(self):
        passages = [Passage("1", self.a, True), Passage("2", self.b)]
        adjustment = TurnOverride(JunctionOverride("fillet", 100), JunctionOverride("fillet", 100))
        result = generate(passages, [self.top], self.bota, overrides={0: adjustment})
        self.assertIsNone(result.maneuvers[0])
        self.assertEqual(result.reasons, ("ajuste_inviable",))

    def test_bota_keeps_simple_when_extra_coverage_is_outside_the_corner(self):
        target = rectangle(98, -21, 99, -19)
        far = line((120, 0), (120, -150))
        result = generate([Passage("1", self.a, True), Passage("2", far)], [self.top], self.bota, target)

        self.assertEqual(result.maneuvers[0].bota_count, 0)
        self.assertEqual(result.turn_coverage, (None,))
        self.assertIsNone(result.remaining_area)

    def test_coverage_only_evaluates_the_passages_outside_the_precovered_headland(self):
        far = line((120, 0), (120, -150))
        passages = [Passage("1", self.a, True), Passage("2", far)]
        default = generate(passages, [self.top], self.bota)
        large_field = generate(passages, [self.top], self.bota, rectangle(-500, -500, 500, 500))

        self.assertAlmostEqual(default.target_area, large_field.target_area)
        self.assertAlmostEqual(default.remaining_area, large_field.remaining_area)
        region = default.turn_coverage[0].area
        self.assertTrue(region.contains(rectangle(-1, -26, 1, -24)))
        self.assertTrue(region.contains(rectangle(119, -26, 121, -24)))
        self.assertFalse(region.intersects(rectangle(-15, -17, 135, 17)))
        self.assertFalse(region.intersects(rectangle(0, -140, 120, -120)))

    def test_bota_search_grows_with_the_route(self):
        # Oblique headlands leave a gap at every turn unless a BOTA closes it.
        slope = 1.2
        headers = [("top", line((-300, -300 * slope), (600, 600 * slope))),
                   ("bottom", line((-300, -300 * slope - 400), (600, 600 * slope - 400)))]
        passages = [Passage(str(i), line((30 * i, 30 * i * slope), (30 * i, 30 * i * slope - 400)), i % 2 == 0)
                    for i in range(7)]
        settings = replace(self.bota, width=30, fillet_min=10, fillet_max=30, vertex_spacing=1.5)
        with patch("qbotahelp.planner.EVALUATION_LIMIT", 1):
            result = generate(passages, headers, settings)
            with patch("qbotahelp.planner.EVALUATIONS_PER_TURN", 0):
                starved = generate(passages, headers, settings)
        self.assertGreater(starved.remaining_area, 10)
        self.assertLess(result.remaining_area, 0.5)

    def test_neighbor_loss_measures_what_a_shorter_shared_pass_uncovers(self):
        passages = (Passage("1", self.a, True), Passage("2", self.b), Passage("3", self.c))
        result = generate(passages, (self.top, self.bottom), self.bota)
        first, second = result.maneuvers
        lines = [Line(p.line.points[::-1]) if backwards else p.line for p, backwards in zip(passages, result.orientations)]
        area = as_geometry(lines[1].slice(100, 130)).buffer(5, 8)
        regions = [((), QgsGeometry()), ((area,), area)]
        self.assertEqual(_neighbor_loss(0, first, lines, [first, second], regions, 36.578), 0)
        shorter = replace(first, to_trim=125)
        self.assertGreater(_neighbor_loss(0, shorter, lines, [first, second], regions, 36.578), 50)

    def test_bota_keeps_the_angular_fillet_if_the_gap_cannot_be_closed(self):
        header = ("head", line((-200, 0), (340, 0)))
        far = line((120, 0), (120, -150))
        passages = [Passage("1", self.a, True), Passage("2", far)]
        simple = generate(passages, [header], self.simple).maneuvers[0]
        result = generate(passages, [header], Settings("BOTA", 10, 1, width=20, fixed=10, fillet_min=30))

        self.assertEqual(result.maneuvers[0].points, simple.points)
        self.assertEqual(result.maneuvers[0].bota_count, 0)
        self.assertGreater(result.remaining_area, 0)
        self.assertLess(result.remaining_area, result.target_area)
        self.assertAlmostEqual(sum(gap.area() for gap in result.turn_coverage[0].passage_gaps), result.remaining_area)

    def test_existing_orientation_turn_is_used_only_if_its_radius_fits(self):
        header = ("head", line((-100, 0), (200, 0)))
        drawn = generate([Passage("1", self.a, True), Passage("2", self.b)],
                         [header], Settings("Simple", 8, 1))
        (_, _, points), = route_sections(drawn.geometries, drawn.maneuvers)
        guide = Line(points)
        passes = []
        for index, click in enumerate((Point(0, -80), Point(40, -80)), start=1):
            span = passage_span(guide, click, [header], 1)
            selected = Line(guide.slice(*span))
            passes.append(Passage(str(index), selected, False, SourceRange(("orientation", 1, 0), guide, *span)))

        reuse = generate(passes, [header], Settings("Simple", 8, 1)).maneuvers[0]
        wider = generate(passes, [header], Settings("Simple", 14, 1)).maneuvers[0]
        self.assertEqual(reuse.points, guide.slice(passes[0].source.end, passes[1].source.start))
        if wider is not None:
            self.assertNotEqual(wider.points, reuse.points)

    def test_passage_keeps_its_full_length_past_a_nearby_headland(self):
        guide = line((8, 12), (7, -9), (0.8, -45), (0.8, -85), (7, -120), (10, -149.7))
        near = ("near", line((0, -110), (0, -35)))
        intersect = ("top", line((-30, 0), (50, 0)))
        headers = (near, intersect, self.bottom)

        first = passage_span(guide, Point(7, -9), headers, 1)
        last = passage_span(guide, Point(7, -120), headers, 1)

        self.assertEqual(first, last)
        self.assertAlmostEqual(guide.point(first[0]).y, 0)
        self.assertEqual(guide.point(first[1]), guide.points[-1])

    def test_passage_can_still_split_at_a_drawn_return_near_the_headland(self):
        guide = line((0, -150), (0, -0.4), (60, -0.4), (60, -150))

        first = passage_span(guide, Point(0, -80), (self.top,), 1)
        last = passage_span(guide, Point(60, -80), (self.top,), 1)

        self.assertEqual((first[0], last[1]), (0, guide.length))
        self.assertAlmostEqual(guide.point(first[1]).y, -1)
        self.assertAlmostEqual(guide.point(last[0]).y, -1)

    def test_cancelled_generation_stops_and_wkb_can_be_loaded_in_the_task(self):
        with self.assertRaises(Cancelled):
            generate([Passage("1", self.a), Passage("2", self.b)], [self.top], self.simple, cancelled=lambda: True)
        polygon = rectangle(0, 0, 12, 10)
        self.assertEqual(GenerationTask._geometry(bytes(polygon.asWkb())).area(), 120)


if __name__ == "__main__":
    unittest.main()
