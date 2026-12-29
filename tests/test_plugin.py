import json
import os
import time
import unittest
from dataclasses import replace
from itertools import pairwise
from unittest.mock import patch

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCsException,
    QgsFeature,
    QgsGeometry,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
    QgsRectangle,
    QgsSettings,
    QgsVariantUtils,
    QgsVectorLayer,
)
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import QSettings, QSize, Qt, QTemporaryDir, QTimer
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QLabel,
    QMainWindow,
)

from qbotahelp import classFactory
from qbotahelp.geometry import Line, Point
from qbotahelp.i18n import LANGUAGE_KEY, load_language, tr
from qbotahelp.planner import Passage, Settings, generate
from qbotahelp.preferences import PreferencesDialog
from qbotahelp.profiles import (
    CASE_IH,
    DEFAULT_SETTINGS,
    JOHN_DEERE,
    JOHN_DEERE_30,
    PROFILE_KEY,
    MachineProfiles,
    read_profiles,
    save_profiles,
)
from qbotahelp.qgis_io import GenerationTask, log_result, publish
from qbotahelp.turns import FilletBand

TEST_MACHINE = "Máquina de prueba"


class TestInterface:
    def __init__(self):
        self.window = QMainWindow()
        self.canvas = QgsMapCanvas(self.window)
        self.window.setCentralWidget(self.canvas)

    def mainWindow(self):
        return self.window

    def mapCanvas(self):
        return self.canvas

    def addDockWidget(self, area, panel):
        self.window.addDockWidget(area, panel)

    def removeDockWidget(self, panel):
        self.window.removeDockWidget(panel)

    def addPluginToVectorMenu(self, menu, action):
        self.window.menuBar().addMenu(menu).addAction(action)

    def removePluginVectorMenu(self, menu, action):
        self.window.menuBar().removeAction(action)

    def addToolBarIcon(self, action):
        self.window.addToolBar("Plugin").addAction(action)

    def removeToolBarIcon(self, action):
        self.window.removeAction(action)


class PluginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QgsApplication([], True)
        cls.app.initQgis()

    def setUp(self):
        self.config_dir = QTemporaryDir()
        self.assertTrue(self.config_dir.isValid())
        self.addCleanup(self.config_dir.remove)
        self.profile_ini = self.config_dir.filePath("QGIS.ini")
        self.enterContext(patch("qbotahelp.profiles.QgsSettings",
                                side_effect=lambda: QgsSettings(self.profile_ini, QSettings.Format.IniFormat)))
        self.enterContext(patch("qbotahelp.i18n.QgsSettings",
                                side_effect=lambda: QgsSettings(self.profile_ini, QSettings.Format.IniFormat)))
        save_profiles(MachineProfiles(TEST_MACHINE, {TEST_MACHINE: DEFAULT_SETTINGS, **read_profiles().machines}))
        self.project = QgsProject.instance()
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:32721"))
        self.iface = TestInterface()
        self.plugin = classFactory(self.iface)
        self.plugin.initGui()
        self.iface.window.resize(1300, 750)
        self.iface.window.show()
        self.plugin.action.trigger()
        self.panel = self.plugin.panel
        self.initial_mode = self.panel.mode.currentData()
        # Most tests exercise Simple, which needs no working width.
        self.panel.mode.setCurrentIndex(self.panel.mode.findData("Simple"))
        self.canvas = self.iface.canvas
        self.canvas.setDestinationCrs(self.project.crs())

    def tearDown(self):
        self.plugin.unload()
        self.iface.window.close()
        self.project.clear()
        self.app.processEvents()

    def layer(self, name, geometry_type, *wkts):
        layer = QgsVectorLayer(f"{geometry_type}?crs=EPSG:32721", name, "memory")
        features = []
        for wkt in wkts:
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromWkt(wkt))
            features.append(feature)
        self.assertTrue(layer.dataProvider().addFeatures(features)[0])
        layer.updateExtents()
        self.project.addMapLayer(layer)
        return layer

    def click(self, x, y):
        self.app.processEvents()
        point = self.canvas.getCoordinateTransform().transform(x, y).toQPointF().toPoint()
        QTest.mouseClick(self.canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.app.processEvents()

    def drag(self, *coordinates):
        self.app.processEvents()
        transform = self.canvas.getCoordinateTransform()
        points = [transform.transform(x, y).toQPointF().toPoint() for x, y in coordinates]
        viewport = self.canvas.viewport()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=points[0])
        for point in points[1:]:
            QTest.mouseMove(viewport, point)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=points[-1])
        self.app.processEvents()

    def wait_for_result(self):
        limit = time.monotonic() + 10
        while self.panel.task is not None and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertIsNone(self.panel.task, self.panel.status.text())

    def configure(self, **values):
        def edit_dialog():
            dialog = QApplication.activeModalWidget()
            for key, value in values.items():
                dialog.fields[key].setValue(value)
            dialog.accept()

        QTimer.singleShot(0, edit_dialog)
        self.panel.settings_button.click()

    def results(self):
        return {layer.name(): layer for layer in self.project.mapLayers().values()
                if layer.customProperty("iturn/result", False)}

    def test_machine_preferences_preserve_an_opt_in_guide_clearance_range(self):
        self.assertEqual(read_profiles().settings.guide_clearance_max, 0)
        self.configure(guide_clearance=0.15, guide_clearance_max=0.20)
        settings = read_profiles().settings
        self.assertEqual((settings.guide_clearance, settings.guide_clearance_max), (0.15, 0.20))
        self.assertEqual(tuple(round(margin, 2) for margin in settings.extra_guide_clearances()),
                         (0.16, 0.17, 0.18, 0.19, 0.20))

    def test_closed_headland_is_rejected_with_a_message(self):
        closed = self.layer("Contorno", "LineString", "LINESTRING (0 0,100 0,100 -100,0 -100,0 0)")
        self.canvas.setLayers([closed])
        self.canvas.setExtent(QgsRectangle(-50, -150, 150, 50))
        self.panel.start_picking("headers")
        self.click(50, 0)
        self.assertEqual(self.panel.headers, [])
        self.assertEqual(self.panel.status.text(), "La cabecera está cerrada. Usa una línea abierta.")

    def test_selection_keeps_the_error_of_a_removed_headland_visible(self):
        first = self.layer("Norte", "LineString", "LINESTRING (0 0,100 0)")
        second = self.layer("Sur", "LineString", "LINESTRING (0 -100,100 -100)")
        self.canvas.setLayers([first, second])
        self.canvas.setExtent(QgsRectangle(-50, -150, 150, 50))
        self.panel.start_picking("headers")
        self.click(50, 0)
        self.assertEqual(self.panel.status.text(), "1 cabeceras · 0 pasadas")
        self.project.removeMapLayer(first.id())
        self.canvas.setLayers([second])
        self.click(50, -100)
        self.assertEqual(len(self.panel.headers), 2)
        self.assertIn("ya no está en el proyecto", self.panel.status.text())

    def test_run_reports_a_reprojection_error(self):
        self.panel.references, self.panel.directions, self.panel.visits = [None], [False], [0]
        self.panel.profiles = replace(self.panel.profiles, active=CASE_IH)
        with patch.object(self.panel, "_headers", side_effect=QgsCsException("fallo de reproyección")):
            self.panel.run()
        self.assertEqual(self.panel.status.text(), "fallo de reproyección")
        self.assertIsNone(self.panel.task)

    def test_calculation_failure_is_logged_with_its_traceback(self):
        task = GenerationTask((), (), DEFAULT_SETTINGS, None, None, None)
        with (patch("qbotahelp.qgis_io.generate", side_effect=KeyError("dato")),
              patch("qbotahelp.qgis_io.QgsMessageLog") as log):
            self.assertFalse(task.run())
        self.assertEqual(task.error, "Error interno (KeyError). Consulta el registro de QGIS, pestaña QBotaHelp.")
        self.assertIn("Traceback", log.logMessage.call_args.args[0])

    def test_failure_without_a_message_is_not_reported_as_cancelled(self):
        for failure, expected in ((AssertionError(), "Error interno (AssertionError)"), (ValueError("Dato"), "Dato")):
            with self.subTest(failure=failure):
                task = GenerationTask((), (), DEFAULT_SETTINGS, None, None, None)
                with patch("qbotahelp.qgis_io.generate", side_effect=failure), patch("qbotahelp.qgis_io.QgsMessageLog"):
                    task.run()
                self.assertTrue(task.error.startswith(expected))

    def test_saving_a_profile_warns_about_arcs_below_the_minimum_spacing(self):
        self.configure(minimum=10, minimum_vertex_spacing=0.4, bota_turn_vertex_spacing=0.3)
        self.assertEqual(read_profiles().settings.bota_turn_vertex_spacing, 0.3)
        self.assertIn("Aviso: hay arcos", self.panel.status.text())
        self.configure(bota_turn_vertex_spacing=0.4)
        self.assertNotIn("Aviso", self.panel.status.text())

    def test_generic_layer_picks_separate_passes_even_after_rename(self):
        headers = self.layer("CABECERA", "LineString", "LINESTRING (-20 0,100 0)")
        orientation = self.layer("Trazado norte", "LineString",
                                 "LINESTRING (0 -150,0 0,60 0,60 -150)")
        self.canvas.setLayers([headers, orientation])
        self.canvas.setExtent(QgsRectangle(-45, -175, 100, 25))
        self.canvas.refresh()

        self.panel.start_picking("headers")
        self.click(-12, 0)
        self.panel.start_picking("passes")
        self.click(0, -80)
        orientation.setName("Trazado sur")
        self.click(60, -80)
        first, second = self.panel.references
        self.assertEqual(first.layer_id, orientation.id())
        self.assertEqual(second.layer_id, orientation.id())
        self.assertEqual(first.fid, second.fid)
        self.assertNotEqual(first.span, second.span)
        self.assertAlmostEqual(first.line(self.project.crs()).length, 149)
        self.assertAlmostEqual(second.line(self.project.crs()).length, 149)

        self.panel.start_picking("start")
        self.click(0, -147)
        self.configure(minimum=10, vertex_spacing=1.1)
        self.panel.run()
        self.wait_for_result()
        layers = self.results()
        self.assertEqual(layers["Recorrido"].featureCount(), 1, self.panel.status.text())
        self.assertEqual(layers["Maniobras"].featureCount(), 1)
        self.assertEqual(layers["Saltos pendientes"].featureCount(), 0)
        points = next(layers["Maniobras"].getFeatures()).geometry().asPolyline()
        longest = max(a.distance(b) for a, b in pairwise(points))
        self.assertGreater(longest, 0.5)
        self.assertLessEqual(longest, 1.1 + 1e-7)

    def test_drag_selects_crossed_passages_in_order_and_shows_the_start(self):
        headers = self.layer("Cabecera", "LineString", "LINESTRING (-30 0,110 0)",
                             "LINESTRING (60 -120,60 -20)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)",
                            "LINESTRING (80 0,80 -150)", "LINESTRING (40 0,40 -150)",
                            "LINESTRING (120 0,120 -150)")
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-45, -175, 140, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-16, 0)
        self.click(60, -60)
        self.panel.start_picking("passes")
        self.drag((100, -70), (70, -70), (24, -70), (50, -65), (-20, -65))

        starts = [reference.line(self.project.crs()).points[0].x for reference in self.panel.references]
        self.assertEqual(starts, [80, 40, 0], self.panel.status.text())
        self.assertEqual(self.panel.start_marker.text, "Inicio propuesto")
        self.assertEqual((self.panel.start_marker.point.x(), self.panel.start_marker.point.y()), (80, 0))
        self.assertIsNone(self.panel.directions[0])

        self.panel.start_picking("start")
        self.click(80, -145)
        self.assertEqual(self.panel.start_marker.text, "Inicio")
        self.assertEqual((self.panel.start_marker.point.x(), self.panel.start_marker.point.y()), (80, -150))
        self.panel.start_picking("passes")
        self.click(40, -80)
        self.assertEqual(self.panel.references[1], self.panel.references[-1])
        self.assertEqual(self.panel.list.count(), 4)
        self.panel.list.setCurrentRow(1)
        self.panel.move(-1)
        self.assertEqual(self.panel.start_marker.text, "Inicio propuesto")
        self.assertEqual(self.panel.start_marker.point.x(), 40)
        self.panel.clear()
        self.assertIsNone(self.panel.start_marker)

    def test_drag_selects_distinct_passages_on_one_polyline(self):
        headers = self.layer("Cabecera", "LineString", "LINESTRING (-20 0,100 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 -150,0 0,60 0,60 -150)")
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-45, -175, 110, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-12, 0)
        self.panel.start_picking("passes")
        self.drag((-20, -80), (80, -80))
        first, second = self.panel.references
        self.assertEqual(first.fid, second.fid)
        self.assertNotEqual(first.span, second.span)
        starts = [reference.line(self.project.crs()).points[0].x for reference in (first, second)]
        self.assertEqual(starts, [0, 60])

    def test_passes_already_selected_are_cut_at_new_headland_crossings(self):
        headers = self.layer("Cabeceras", "LineString",
                             "LINESTRING (-60 0,100 0)", "LINESTRING (-60 -150,100 -150)")
        guides = self.layer("Pasadas", "LineString",
                            "LINESTRING (0 25,0 -175)", "LINESTRING (40 35,40 -165)")
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-65, -185, 110, 45))
        self.canvas.refresh()
        self.panel.start_picking("passes")
        self.drag((-15, -70), (55, -70))
        self.assertTrue(all(reference.span is None for reference in self.panel.references))

        self.panel.start_picking("headers")
        self.click(-25, 0)
        self.click(-25, -150)
        passages = self.panel._passes(self.project.crs())
        self.assertEqual([(p.line.points[0].y, p.line.points[-1].y) for p in passages], [(0, -150)] * 2)
        self.panel.start_picking("start")
        self.click(0, -149)
        self.configure(minimum=10)
        self.panel.run()
        self.wait_for_result()

        layers = self.results()
        self.assertEqual(layers["Maniobras"].featureCount(), 1, self.panel.status.text())
        self.assertEqual(layers["Saltos pendientes"].featureCount(), 0)

    def test_patterns_update_map_numbers_and_published_passages_with_repeats(self):
        headers = self.layer("Cabeceras", "LineString", "LINESTRING (-25 0,110 0)",
                             "LINESTRING (-25 -150,110 -150)")
        guides = self.layer("Pasadas", "LineString", *(f"LINESTRING ({x} 0,{x} -150)" for x in range(0, 80, 10)))
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-30, -170, 110, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-18, 0)
        self.click(-18, -150)
        self.panel.start_picking("passes")
        self.drag((-10, -80), (84, -80))
        self.click(20, -90)
        self.panel.start_picking("start")
        self.click(0, -148)
        self.assertEqual(len(self.panel.references), 9)
        self.panel.pattern.setCurrentIndex(self.panel.pattern.findData("stride"))
        self.panel.stride.setValue(3)
        self.assertEqual(self.panel._order(), (0, 3, 6, 1, 4, 7, 2, 5, 8))
        self.panel.pattern.setCurrentIndex(self.panel.pattern.findData("blocks"))
        self.assertEqual([label.number for label in self.panel.preview_labels],
                         ["1", "2 / 9", "3", "4", "5", "6", "7", "8"])
        source_ids = [self.panel.references[index].identifier for index in (0, 2, 4, 1, 3, 5, 7, 6, 8)]
        self.configure(minimum=10)
        self.panel.run()
        self.wait_for_result()
        passes = sorted(self.results()["Pasadas"].getFeatures(), key=lambda feature: feature["orden"])
        self.assertEqual([feature["origen"] for feature in passes], source_ids)
        self.panel.list.setCurrentRow(1)
        self.panel.move(1)
        self.assertEqual(self.panel.pattern.currentData(), "selection")
        source_ids[1], source_ids[2] = source_ids[2], source_ids[1]
        self.assertEqual([ref.identifier for ref in self.panel.references], source_ids)

    def test_panel_starts_in_bota_with_automatic_loop_options(self):
        self.assertEqual(self.initial_mode, "BOTA")
        self.assertEqual(self.panel.loop_shape.currentData(), "auto")
        self.assertEqual(self.panel.opening.currentData(), "auto")
        self.assertFalse(self.panel.advanced.isChecked())

    def test_turn_shape_controls_follow_the_selected_shape(self):
        form = self.panel.maneuver_form
        self.assertFalse(form.isRowVisible(self.panel.loop_shape))
        self.assertTrue(form.isRowVisible(self.panel.turn_fallback))
        self.assertTrue(self.panel.turn_fallback.isChecked())
        self.panel.mode.setCurrentIndex(self.panel.mode.findData("Lazo"))
        self.assertEqual(self.panel.loop_shape.currentData(), "auto")
        self.assertTrue(form.isRowVisible(self.panel.loop_straight))
        for widget in (self.panel.loop_shape, self.panel.loop_cut, self.panel.opening):
            self.assertFalse(form.isRowVisible(widget))
        self.assertEqual(self.panel.advanced.text(), "Avanzado")
        self.panel.opening.setCurrentIndex(self.panel.opening.findData("passes"))
        self.assertEqual(self.panel.advanced.text(), "Avanzado (modificado)")
        self.assertFalse(form.isRowVisible(self.panel.loop_entry))
        self.panel.advanced.click()
        self.assertTrue(form.isRowVisible(self.panel.loop_shape))
        self.assertTrue(form.isRowVisible(self.panel.loop_cut))
        self.assertTrue(form.isRowVisible(self.panel.loop_entry))
        self.assertFalse(form.isRowVisible(self.panel.turn_fallback))
        self.panel.loop_position.setCurrentIndex(self.panel.loop_position.findData(True))
        self.panel.loop_shape.setCurrentIndex(self.panel.loop_shape.findData("u"))
        self.assertFalse(form.isRowVisible(self.panel.opening))
        self.assertFalse(form.isRowVisible(self.panel.loop_entry))
        self.panel.mode.setCurrentIndex(self.panel.mode.findData("Simple"))
        for widget in (self.panel.advanced, self.panel.loop_shape, self.panel.loop_cut):
            self.assertFalse(form.isRowVisible(widget))

    def test_missing_and_long_turns_are_logged_with_their_reason(self):
        passages = (Passage("a", Line((Point(0, -150), Point(0, 0))), False),
                    Passage("b", Line((Point(12, 0), Point(12, -150))), False))
        header = Line((Point(-200, 0), Point(200, 0)))
        crs = QgsCoordinateReferenceSystem("EPSG:32721")
        result = generate(passages, [("cabecera", header)], Settings("Simple", 8, 1, width=12))
        solved = generate(passages, [("cabecera", header)], Settings("Simple", 8, 1, width=12, turn_fallback=True))
        with patch("qbotahelp.qgis_io.QgsMessageLog.logMessage") as log:
            log_result(result, "Sembradora", "Simple", crs)
            log_result(solved, "Sembradora", "Simple", crs)
        (message, tag, level), = [call.args for call in log.call_args_list]
        self.assertEqual(tag, "QBotaHelp")
        self.assertEqual(level, Qgis.MessageLevel.Warning)
        for text in ("Salto 1 → 2", "X 0.00, Y 0.00 (EPSG:32721)", "El giro no cabe con estos parámetros", "12.0 m", "16.0 m"):
            self.assertIn(text, message)
        layers = publish(result, "Sembradora", "Simple", crs)
        pending, = next(layer for layer in layers if layer.name() == "Saltos pendientes").getFeatures()
        self.assertIn("16.0 m", pending["detalle"])

    def test_u_turn_is_published_without_loop_openings(self):
        passages = (Passage("a", Line((Point(0, -100), Point(0, 0))), False),
                    Passage("b", Line((Point(30, 0), Point(30, -100))), False))
        settings = Settings("Lazo", 10, 1, loop_shape="auto", loop_openings=(5, 5), loop_openings_by_headland=True)
        result = generate(passages, [("c", Line((Point(-50, 0), Point(80, 0))))], settings)
        layers = publish(result, "Sembradora", "Lazo", QgsCoordinateReferenceSystem("EPSG:32721"))
        row = next(next(layer.getFeatures()) for layer in layers if layer.name() == "Maniobras")
        self.assertEqual((row["tipo_salida"], row["tipo_entrada"]), ("U", "U"))
        self.assertTrue(QgsVariantUtils.isNull(row["izq_pedida_m"]))

    def test_loop_publishes_the_cut_without_evaluating_coverage(self):
        header = self.layer("Cabecera", "LineString", "LINESTRING (-40 0,65 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)", "LINESTRING (8 0,8 -150)")
        self.canvas.setLayers([header, guides])
        self.canvas.setExtent(QgsRectangle(-45, -170, 65, 40))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-20, 0)
        self.panel.start_picking("passes")
        self.drag((-6, -70), (15, -70))
        self.panel.start_picking("start")
        self.click(0, -148)
        self.configure(minimum=10, width=4)
        self.panel.mode.setCurrentText("Lazo-Lámpara")
        self.assertFalse(self.panel.adjust_button.isEnabled())
        self.assertFalse(self.panel.area_form.isRowVisible(self.panel.coverage_row))
        self.panel.loop_cut.setValue(8)
        self.panel.run()
        self.wait_for_result()
        layers = self.results()
        maneuver, = layers["Maniobras"].getFeatures()
        self.assertEqual((maneuver["tipo_salida"], maneuver["recorte_a_m"], maneuver["radio_central_m"]),
                         ("Lazo-Lámpara", 8, 10))
        self.assertTrue(any(group.name().endswith(" · Lazo-Lámpara")
                            for group in self.project.layerTreeRoot().findGroups()))
        self.assertEqual(maneuver["recorte_entrada_m"], 8)
        self.assertEqual(maneuver["ubicacion_lazo"], "Final de las pasadas")
        self.assertIsNone(maneuver["hueco_m2"])
        self.assertNotIn("Huecos de cobertura", layers)
        self.assertEqual(layers["Recorrido"].featureCount(), 1)
        self.assertEqual(layers["Saltos pendientes"].featureCount(), 0)
        self.assertEqual([feature.geometry().length() for feature in guides.getFeatures()], [150, 150])

        self.panel.opening.setCurrentIndex(self.panel.opening.findData("axis"))
        self.panel.loop_cut.setValue(0.5)
        self.panel.loop_entry.setValue(12)
        self.panel.loop_exit.setValue(22)
        self.panel.loop_position.setCurrentIndex(1)
        self.panel.run()
        self.wait_for_result()
        group = self.project.layerTreeRoot().children()[0]
        layer = next(node.layer() for node in group.findLayers() if node.name() == "Maniobras")
        customized, = layer.getFeatures()
        self.assertEqual((customized["izq_pedida_m"], customized["der_pedida_m"]), (12, 22))
        self.assertAlmostEqual(customized["izq_lograda_m"], 12)
        self.assertAlmostEqual(customized["der_lograda_m"], 22)
        self.assertEqual((customized["entrada_pedida_m"], customized["salida_pedida_m"]), (12, 22))
        self.assertAlmostEqual(customized["radio_central_m"], 17)
        self.assertEqual(customized["ubicacion_lazo"], "Sobre la cabecera")
        self.assertGreater(customized["recorte_a_m"], 0.5)
        self.assertAlmostEqual(customized.geometry().boundingBox().yMaximum(), 0)
        self.assertIsNotNone(self.project.mapLayer(layers["Recorrido"].id()))

        self.panel.opening.setCurrentIndex(self.panel.opening.findData("passes"))
        self.panel.loop_entry.setValue(5)
        self.panel.loop_exit.setValue(10)
        self.panel.run()
        self.wait_for_result()
        group = self.project.layerTreeRoot().children()[0]
        layer = next(node.layer() for node in group.findLayers() if node.name() == "Maniobras")
        feature, = layer.getFeatures()
        self.assertEqual(feature["referencia_abertura"], "Desde las pasadas")
        self.assertEqual((feature["izq_pedida_m"], feature["der_pedida_m"]), (5, 10))
        self.assertAlmostEqual(feature["izq_lograda_m"], 5)
        self.assertAlmostEqual(feature["der_lograda_m"], 10)
        self.assertAlmostEqual(feature["entrada_lograda_m"], 5)
        self.assertAlmostEqual(feature["salida_lograda_m"], 10)

    def test_flag_switch_updates_translated_ui_and_generated_results(self):
        headland = self.layer("Cabeceira", "LineString", "LINESTRING (-50 0,200 0)")
        guides = self.layer("Linhas", "LineString", *(f"LINESTRING ({x} 0,{x} -150)" for x in (0, 60, 120)))
        self.canvas.setLayers([headland, guides])
        self.canvas.setExtent(QgsRectangle(-60, -175, 205, 40))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-30, 0)
        self.panel.start_picking("passes")
        self.drag((-10, -70), (140, -70))
        self.panel.start_picking("start")
        self.click(0, -149)
        self.configure(minimum=10)
        self.panel.mode.setCurrentIndex(self.panel.mode.findData("Lazo"))
        self.panel.opening.setCurrentIndex(self.panel.opening.findData("passes"))
        self.panel.loop_entry.setValue(5)
        visits = self.panel.visits.copy()
        directions = self.panel.directions.copy()

        flags = {action.data(): action for action in self.panel.language_button.menu().actions()}
        self.assertFalse(flags["pt_BR"].icon().isNull())
        flags["pt_BR"].trigger()

        self.assertEqual(self.panel.mode.currentText(), "Laço-Lâmpada")
        self.assertEqual(self.panel.mode.currentData(), "Lazo")
        bota = self.panel.mode.findData("BOTA")
        self.assertEqual(self.panel.mode.itemText(bota), "BOTA · Buscar cobertura total")
        self.assertIn("na área de cada manobra", self.panel.mode.itemData(bota, Qt.ItemDataRole.ToolTipRole))
        self.assertEqual(self.panel.opening.currentText(), "A partir das passadas")
        self.assertEqual(self.panel.loop_entry.value(), 5)
        form = self.panel.maneuver_form
        self.assertEqual(form.labelForField(self.panel.loop_entry).text(), "Ao entrar na cabeceira (m)")
        self.assertEqual(form.labelForField(self.panel.loop_exit).text(), "Ao sair da cabeceira (m)")
        self.assertEqual(self.panel.header_button.text(), "Selecionar cabeceiras")
        self.assertEqual(self.panel.generate_button.text(), "Gerar percurso")
        self.assertEqual(self.plugin.manual_action.text(), "Conexão manual")
        self.assertEqual(self.panel.start_marker.text, "Início")
        self.assertEqual(self.panel.visits, visits)
        self.assertEqual(self.panel.directions, directions)
        dialog = PreferencesDialog(self.panel.profiles, self.panel)
        self.assertEqual(dialog.tabs.tabText(0), "Parâmetros gerais")
        self.assertEqual(dialog.fillet_bands.table.horizontalHeaderItem(2).text(), "Raio (m)")
        self.assertEqual(QgsSettings(self.profile_ini, QSettings.Format.IniFormat).value(LANGUAGE_KEY), "pt_BR")

        self.panel.mode.setCurrentIndex(self.panel.mode.findData("Simple"))
        self.panel.run()
        self.wait_for_result()
        layers = self.results()
        self.assertEqual(layers["Manobras"].featureCount(), 1)
        pending_layer = layers["Transições pendentes"]
        pending, = pending_layer.getFeatures()
        self.assertEqual(pending["motivo"], "Sem cabeceira em comum")
        self.assertEqual(pending_layer.attributeAlias(pending_layer.fields().indexFromName("desde")), "Da passada")
        self.assertIn("1 transição pendente", self.panel.status.text())

        load_language()
        self.assertEqual(tr("Generar recorrido"), "Gerar percurso")

        self.assertFalse(flags["en"].icon().isNull())
        flags["en"].trigger()
        self.assertEqual(self.panel.generate_button.text(), "Generate route")
        self.assertEqual(self.panel.visits, visits)
        dialog = PreferencesDialog(self.panel.profiles, self.panel)
        self.assertEqual(dialog.diagram_button.text(), "Parameter Help")
        self.assertEqual(dialog.tabs.tabText(0), "Shared parameters")
        self.assertEqual(dialog.fields["width"].locale().decimalPoint(), ".")
        self.panel.run()
        self.wait_for_result()
        layers = self.results()
        self.assertEqual(layers["Turns"].featureCount(), 1)
        pending_layer = layers["Pending transitions"]
        pending, = pending_layer.getFeatures()
        self.assertEqual(pending["motivo"], "No shared headland")
        self.assertEqual(pending_layer.attributeAlias(pending_layer.fields().indexFromName("desde")), "From pass")
        load_language()
        self.assertEqual(tr("Generar recorrido"), "Generate route")

        flags["es"].trigger()
        self.assertEqual(self.panel.mode.currentText(), "Simple")
        self.assertEqual(self.panel.generate_button.text(), "Generar recorrido")

    def test_manual_action_connects_one_passage_without_changing_the_route_selection(self):
        header = self.layer("Cabecera", "LineString", "LINESTRING (-100 0,200 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)", "LINESTRING (80 0,80 -150)")
        self.canvas.setLayers([header, guides])
        self.canvas.setExtent(QgsRectangle(-110, -165, 205, 25))
        self.canvas.refresh()
        self.configure(minimum=10)
        self.panel.start_picking("passes")
        self.click(80, -60)
        selection = self.panel.references.copy()

        self.plugin.manual_action.trigger()
        self.assertEqual(self.panel.picking, "manual_header")
        self.click(-60, 0)
        self.assertEqual(self.panel.picking, "manual_guide")

        def choose_fillet():
            dialog = QApplication.activeModalWidget()
            _, kind = dialog.findChildren(QComboBox)
            kind.setCurrentIndex(kind.findData("fillet"))
            dialog.findChild(QDoubleSpinBox).setValue(16)
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
            if dialog.isVisible():
                dialog.reject()

        point = self.canvas.getCoordinateTransform().transform(0, -55).toQPointF().toPoint()
        QTimer.singleShot(0, choose_fillet)
        QTest.mouseClick(self.canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        layer = self.results()["QBotaHelp · Empalmes manuales"]
        feature, = layer.getFeatures()
        self.assertEqual(feature["radio_concord_m"], 16)
        self.assertEqual((feature["tipo"], layer.readOnly()), ("BOTAFILLET", False))
        vertices = feature.geometry().asPolyline()
        self.assertEqual((vertices[0].x(), vertices[-1].y()), (-100, -150))
        self.assertEqual(self.panel.references, selection)

        for editing in (False, True):
            if editing:
                self.assertTrue(layer.startEditing())
            self.plugin.manual_action.trigger()
            self.click(-60, 0)
            QTimer.singleShot(0, choose_fillet)
            QTest.mouseClick(self.canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(self.results()["QBotaHelp · Empalmes manuales"].id(), layer.id())
        self.assertEqual(layer.featureCount(), 3)
        layer.rollBack()
        self.assertEqual(guides.featureCount(), 2)

    def test_dialog_applies_two_radii_and_preserves_the_previous_result(self):
        headers = self.layer("Cabecera", "LineString", "LINESTRING (-100 0,200 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)", "LINESTRING (80 0,80 -150)")
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-110, -165, 205, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-60, 0)
        self.panel.start_picking("passes")
        self.click(0, -45)
        self.click(80, -42)
        self.panel.start_picking("start")
        self.click(0, -146)
        self.configure(minimum=10)
        self.panel.run()
        self.wait_for_result()
        original = self.results()["Maniobras"]

        def edit_dialog():
            dialog = QApplication.activeModalWidget()
            for choice in dialog.findChildren(QComboBox):
                choice.setCurrentIndex(choice.findData("fillet"))
            departure, _, arrival, _ = dialog.findChildren(QDoubleSpinBox)
            departure.setValue(12)
            arrival.setValue(16)
            dialog.accept()

        QTimer.singleShot(0, edit_dialog)
        self.panel.adjust_button.click()
        self.wait_for_result()
        self.assertIsNotNone(self.project.mapLayer(original.id()))
        updated, = [layer for layer in self.project.mapLayersByName("Maniobras") if layer.id() != original.id()]
        feature = next(updated.getFeatures())
        self.assertEqual((feature["tipo_salida"], feature["tipo_entrada"]), ("BOTAFILLET", "BOTAFILLET"))
        self.assertEqual((feature["concord_salida_m"], feature["concord_entrada_m"]), (12, 16))

    def test_connection_dialog_adjusts_the_bota3_entry_radius_in_portuguese(self):
        header = self.layer("Cabeceira", "LineString", "LINESTRING (-200 0,340 0)")
        guides = self.layer("Passadas", "LineString",
                            "LINESTRING (75 -150,0 0)", "LINESTRING (120 0,195 -150)")
        self.canvas.setLayers([header, guides])
        self.canvas.setExtent(QgsRectangle(-205, -165, 345, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-60, 0)
        self.panel.start_picking("passes")
        self.click(50, -100)
        self.click(170, -100)
        self.panel.start_picking("start")
        self.click(74, -148)
        self.configure(minimum=10, width=30)
        flag = next(action for action in self.panel.language_button.menu().actions() if action.data() == "pt_BR")
        flag.trigger()
        visible_labels = []
        kinds = []

        def edit_dialog():
            dialog = QApplication.activeModalWidget()
            departure, arrival = dialog.findChildren(QComboBox)
            kinds.extend(departure.itemText(index) for index in range(departure.count()))
            departure.setCurrentIndex(departure.findData("bota3"))
            arrival.setCurrentIndex(arrival.findData("fillet"))
            visible_labels.extend(label.text() for label in dialog.findChildren(QLabel) if label.isVisible())
            entry_radius, entry_fillet, exit_radius, _ = dialog.findChildren(QDoubleSpinBox)
            entry_radius.setValue(14)
            entry_fillet.setValue(25)
            exit_radius.setValue(12)
            dialog.accept()

        QTimer.singleShot(0, edit_dialog)
        self.panel.adjust_button.click()
        self.wait_for_result()

        self.assertEqual(kinds, ["Automático", "Manobra simples", "BOTA"])
        self.assertIn("Raio de entrada na cabeceira (m)", visible_labels)
        self.assertIn("Raio de saída da cabeceira (m)", visible_labels)
        self.assertEqual(visible_labels.count("Raio de concordância do BOTA (m)"), 1)
        feature, = self.results()["Manobras"].getFeatures()
        self.assertEqual((feature["tipo_salida"], feature["radio_fijo"], feature["concord_salida_m"]),
                         ("BOTA3", 14, 25))
        self.assertEqual((feature["tipo_entrada"], feature["concord_entrada_m"]), ("BOTAFILLET", 12))
        self.assertEqual(feature["seguridad_salida_m"], self.panel.settings.guide_clearance)
        self.assertIsNone(feature["seguridad_entrada_m"])
        self.assertEqual(self.panel.settings.minimum, 10)

    def test_machine_profiles_keep_distinct_settings_and_generate_with_the_active_profile(self):
        def edit_dialog():
            dialog = QApplication.activeModalWidget()
            dialog.fields["minimum"].setValue(10)
            dialog.fields["width"].setValue(36.578)
            dialog.fields["bota_turn_vertex_spacing"].setValue(0.6)
            dialog.fillet_bands.table.cellWidget(1, 2).setValue(16)
            with patch("qbotahelp.preferences.QInputDialog.getText", return_value=("Pulverizadora", True)):
                dialog.new_button.click()
            dialog.fields["minimum"].setValue(12)
            dialog.fields["width"].setValue(28)
            dialog.fields["fixed"].setValue(22)
            dialog.fields["bota_fillet_vertex_spacing"].setValue(1.25)
            dialog.fields["minimum_vertex_spacing"].setValue(0.4)
            dialog.fillet_bands.table.cellWidget(1, 2).setValue(18)
            dialog.fillet_bands.table.cellWidget(1, 3).setValue(0.3)
            dialog.machine_combo.setCurrentText(TEST_MACHINE)
            dialog.accept()

        QTimer.singleShot(0, edit_dialog)
        self.panel.settings_button.click()
        saved = read_profiles()
        self.assertEqual(saved.active, TEST_MACHINE)
        self.assertEqual(saved.settings.fillet_bands[1], FilletBand(90, 120, 16))
        self.assertEqual(saved.settings.width, 36.578)
        self.assertEqual(saved.settings.bota_turn_vertex_spacing, 0.6)
        second = saved.machines["Pulverizadora"]
        self.assertEqual((second.minimum, second.width, second.fixed), (12, 28, 22))
        self.assertEqual((second.bota_fillet_vertex_spacing, second.minimum_vertex_spacing), (1.25, 0.4))
        self.assertEqual(second.fillet_bands[1], FilletBand(90, 120, 18, 0.3))

        headers = self.layer("Cabecera", "LineString", "LINESTRING (-100 0,200 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)", "LINESTRING (80 0,80 -150)")
        self.canvas.setLayers([headers, guides])
        self.canvas.setExtent(QgsRectangle(-110, -165, 205, 25))
        self.canvas.refresh()
        self.panel.start_picking("headers")
        self.click(-60, 0)
        self.panel.start_picking("passes")
        self.click(0, -45)
        self.click(80, -42)
        self.panel.start_picking("start")
        self.click(0, -146)
        self.assertFalse(self.panel.verify_vertices.isChecked())
        self.panel.run()
        self.wait_for_result()

        feature, = self.results()["Maniobras"].getFeatures()
        self.assertEqual((feature["concord_salida_m"], feature["concord_entrada_m"]), (16, 16))
        self.assertIsNone(feature["vertices_fuera_rango"])

        previous_layer = self.results()["Maniobras"]
        self.panel.machine.setCurrentText("Pulverizadora")
        self.assertEqual(read_profiles().active, "Pulverizadora")
        previous_route = self.results()["Recorrido"]
        self.panel.verify_vertices.setChecked(True)
        self.panel.run()
        self.wait_for_result()
        self.assertIsNotNone(self.project.mapLayer(previous_layer.id()))
        layer, = [layer for layer in self.project.mapLayersByName("Maniobras") if layer.id() != previous_layer.id()]
        feature, = layer.getFeatures()
        self.assertEqual((feature["concord_salida_m"], feature["concord_entrada_m"]), (18, 18))
        self.assertGreater(feature["vertices_fuera_rango"], 0)
        self.assertIn("Separación menor que la mínima", feature["motivo_vertices"])
        self.assertIn("Maniobras con excepciones de vértices", self.panel.status.text())
        route, = [layer for layer in self.project.mapLayersByName("Recorrido") if layer.id() != previous_route.id()]
        route_feature, = route.getFeatures()
        turn_points = feature.geometry().asPolyline()
        route_points = route_feature.geometry().asPolyline()
        start = next(i for i, point in enumerate(route_points) if point.distance(turn_points[0]) < 1e-7)
        for actual, expected in zip(route_points[start:start + len(turn_points)], turn_points, strict=True):
            self.assertLess(actual.distance(expected), 1e-7)
        groups = self.project.layerTreeRoot().findGroups()
        self.assertEqual({group.customProperty("iturn/machine") for group in groups},
                         {TEST_MACHINE, "Pulverizadora"})

    def test_new_installation_only_has_the_included_machines(self):
        settings = QgsSettings(self.profile_ini, QSettings.Format.IniFormat)
        settings.remove(PROFILE_KEY)
        settings.sync()
        profiles = read_profiles()
        self.assertEqual(profiles.active, CASE_IH)
        self.assertEqual(set(profiles.machines), {CASE_IH, JOHN_DEERE, JOHN_DEERE_30})

    def test_machine_presets_are_available_in_the_panel(self):
        cases = ((JOHN_DEERE, 36.576, 0.5, 0.7, (0.7, 1, 1.2, 1.5)),
                 (JOHN_DEERE_30, 30, 0.5, 0.7, (0.7, 1, 1.2, 1.5)),
                 (CASE_IH, 30, 0.8, 1.1, (1.1, 1.1, 1.5, 1.5)))
        for name, width, minimum_spacing, turn_spacing, fillet_spacings in cases:
            with self.subTest(machine=name):
                self.panel.machine.setCurrentText(name)
                self.assertEqual(self.panel.profiles.active, name)
                preset = read_profiles().settings
                preset.validate(forced_bota=True)
                self.assertEqual((preset.minimum, preset.width, preset.guide_clearance), (10, width, 0.150))
                self.assertEqual((preset.minimum_vertex_spacing, preset.vertex_spacing), (minimum_spacing, 1.5))
                self.assertEqual((preset.bota_turn_vertex_spacing, preset.bota_fillet_vertex_spacing), (turn_spacing, 0))
                self.assertEqual(tuple(band.vertex_spacing for band in preset.fillet_bands), fillet_spacings)
                self.assertEqual(preset.fixed, 10)
                self.assertEqual((preset.fillet_min, preset.fillet_max), (10, 30))

    def test_fresh_profiles_use_case_ih_and_copy_only_the_john_deere_width(self):
        settings = QgsSettings(self.profile_ini, QSettings.Format.IniFormat)
        settings.remove(PROFILE_KEY)
        settings.sync()

        profiles = read_profiles()
        self.assertEqual(profiles.active, CASE_IH)
        self.assertEqual(set(profiles.machines), {CASE_IH, JOHN_DEERE, JOHN_DEERE_30})
        self.assertEqual(profiles.machines[JOHN_DEERE_30], replace(profiles.machines[JOHN_DEERE], width=30))

    def test_upgrade_adds_only_the_new_john_deere_preset_to_existing_presets(self):
        settings = QgsSettings(self.profile_ini, QSettings.Format.IniFormat)
        settings.setValue(PROFILE_KEY, json.dumps({
            "active": CASE_IH, "machines": {CASE_IH: {"width": 32}}, "machine_presets_added": True,
        }))
        settings.sync()

        profiles = read_profiles()
        self.assertEqual(set(profiles.machines), {CASE_IH, JOHN_DEERE_30})
        self.assertEqual(profiles.settings.width, 32)
        save_profiles(MachineProfiles(CASE_IH, {CASE_IH: profiles.settings}))
        self.assertNotIn(JOHN_DEERE_30, read_profiles().machines)

    def test_vertex_minimum_uses_the_shared_value_and_migrates_older_profiles(self):
        settings = QgsSettings(self.profile_ini, QSettings.Format.IniFormat)
        machines = {
            "Anterior": {"vertex_spacing": 1.5, "minimum_vertex_spacing": 1},
            "Compartido": {"vertex_spacing": 1.5, "minimum_vertex_spacing": 1, "verification_minimum_spacing": 0.6},
            "Sin mínimo": {"vertex_spacing": 1.5, "minimum_vertex_spacing": 1, "verification_minimum_spacing": 0},
        }
        settings.setValue(PROFILE_KEY, json.dumps({"active": "Compartido", "machines": machines}))
        settings.sync()

        profiles = read_profiles()
        for name, minimum in (("Anterior", 1), ("Compartido", 0.6), ("Sin mínimo", 0)):
            self.assertEqual(profiles.machines[name].minimum_vertex_spacing, minimum)
        dialog = PreferencesDialog(profiles)
        field = dialog.fields["minimum_vertex_spacing"]
        self.assertTrue(dialog.tabs.widget(0).isAncestorOf(field))
        self.assertEqual(field.value(), 0.6)
        save_profiles(profiles)
        self.assertEqual(read_profiles().settings.minimum_vertex_spacing, 0.6)

    def test_upgrade_adds_presets_without_replacing_existing_profiles(self):
        settings = QgsSettings(self.profile_ini, QSettings.Format.IniFormat)
        settings.setValue(
            "iturn/machines",
            '{"active":"Tractor","machines":{'
            '"Tractor":{"minimum":12,"fixed":13,"lower":15,"upper":25,"fillet_min":20,"fillet_max":45},'
            '"PV CaseIH 30M":{"width":32,"concordance_radius":25}}}',
        )
        settings.sync()

        profiles = read_profiles()

        self.assertEqual(profiles.active, "Tractor")
        self.assertEqual(profiles.settings.minimum, 12)
        self.assertEqual((profiles.settings.fixed, profiles.settings.fillet_min, profiles.settings.fillet_max),
                         (13, 20, 45))
        self.assertEqual(profiles.machines["PV CaseIH 30M"].width, 32)
        self.assertEqual((profiles.machines["PV CaseIH 30M"].fillet_min, profiles.machines["PV CaseIH 30M"].fillet_max),
                         (25, 25))
        self.assertIn("PV John Deere 36,576M", profiles.machines)
        remaining = {name: preset for name, preset in profiles.machines.items() if name != "PV John Deere 36,576M"}
        save_profiles(MachineProfiles(profiles.active, remaining))
        self.assertNotIn("PV John Deere 36,576M", read_profiles().machines)

    def test_map_clicks_record_repeated_passages_and_publish_both_modes(self):
        headers = self.layer("Cabeceras", "LineString", "LINESTRING (-100 0,200 0)")
        guides = self.layer("Pasadas", "LineString", "LINESTRING (0 0,0 -150)", "LINESTRING (80 0,80 -150)")
        target = self.layer("Objetivo", "Polygon", "POLYGON ((-5 -29,5 -29,5 -24,-5 -24,-5 -29))")
        self.canvas.setLayers([headers, guides, target])
        self.canvas.setExtent(QgsRectangle(-110, -165, 205, 25))
        self.canvas.refresh()

        self.panel.start_picking("headers")
        self.click(-60, 0)
        self.assertEqual(len(self.panel.headers), 1, self.panel.status.text())
        self.panel.start_picking("passes")
        self.click(0, -45)
        self.click(80, -42)
        self.click(0, -40)
        self.assertEqual(len(self.panel.references), 3, self.panel.status.text())
        self.assertEqual(self.panel.references[0], self.panel.references[2])
        self.assertEqual([label.number for label in self.panel.preview_labels], ["1 / 3", "2"])
        self.panel.start_picking("start")
        self.click(0, -146)
        self.assertIs(self.panel.directions[0], True, self.panel.status.text())

        self.configure(minimum=10)
        self.panel.run()
        self.wait_for_result()
        layers = self.results()
        self.assertEqual(layers["Pasadas"].featureCount(), 3, self.panel.status.text())
        self.assertEqual(layers["Maniobras"].featureCount(), 1)
        self.assertEqual(layers["Saltos pendientes"].featureCount(), 1)
        route = layers["Recorrido"]
        self.assertTrue(route.startEditing())
        self.assertTrue(route.rollBack())
        self.assertTrue(layers["Maniobras"].readOnly())
        numbers = layers["Números de pasada"]
        self.assertTrue(numbers.labelsEnabled())
        settings = QgsMapSettings()
        settings.setLayers([numbers])
        settings.setDestinationCrs(self.project.crs())
        settings.setExtent(QgsRectangle(-15, -30, 95, 1))
        settings.setOutputSize(QSize(850, 330))
        render = QgsMapRendererSequentialJob(settings)
        render.start()
        render.waitForFinished()
        self.assertEqual({label.labelText for label in render.takeLabelingResults().allLabels()}, {"1 / 3", "2"})
        sections = sorted(layers["Recorrido"].getFeatures(), key=lambda feature: feature["desde"])
        self.assertEqual([feature.attributes() for feature in sections], [[1, 2], [3, 3]])
        self.assertGreater(sections[0].geometry().length(), 300)
        self.assertAlmostEqual(sections[1].geometry().length(), 150)
        first_result_ids = {layer.id() for layer in layers.values()}

        self.panel.mode.setCurrentIndex(self.panel.mode.findData("BOTA"))
        self.assertEqual(self.panel.mode.currentText(), "BOTA · Buscar cobertura total")
        self.configure(width=36.578)
        self.panel.start_picking("target")
        self.click(0, -26)
        self.assertIsNotNone(self.panel.target, self.panel.status.text())
        self.panel.run()
        self.wait_for_result()
        self.assertIn("Cobertura completa en los giros evaluados", self.panel.status.text())
        self.assertEqual(self.results()["Huecos de cobertura"].featureCount(), 0)
        self.assertTrue(first_result_ids.issubset(self.project.mapLayers()))
        previous_ids = set(self.project.mapLayers())
        self.panel.clear_target()
        self.panel.run()
        self.wait_for_result()
        self.assertTrue(previous_ids.issubset(self.project.mapLayers()))
        groups = self.project.layerTreeRoot().findGroups()
        self.assertIn("QBotaHelp · Máquina de prueba · BOTA (2)", [group.name() for group in groups])
        self.assertEqual(guides.featureCount(), 2)
        self.assertEqual(headers.featureCount(), 1)
