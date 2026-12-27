"""QBotaHelp configuration, grouped in the order of BotaHelp's BOTAC."""

from dataclasses import replace

from qgis.PyQt.QtCore import QSignalBlocker
from qgis.PyQt.QtGui import QPalette
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .fillet_config import FilletBandsEditor
from .i18n import tr
from .parameter_diagrams import ARC_VERTEX_SPACING_HELP, ParameterDiagramDialog
from .profiles import DEFAULT_SETTINGS, MachineProfiles


def number_field(value, required=False):
    field = QDoubleSpinBox()
    field.setDecimals(3)
    field.setRange(0, 100000)
    field.setSingleStep(0.5)
    field.setValue(value)
    if required:
        field.setSpecialValueText(tr("Indicar"))
    return field


class PreferencesDialog(QDialog):
    def __init__(self, profiles, parent=None):
        super().__init__(parent)
        if parent is not None:
            self.setLocale(parent.locale())
        self.active = profiles.active
        self.machines = profiles.machines.copy()
        self.profiles = profiles
        self.setWindowTitle(tr("QBotaHelp — Configurar parámetros"))
        self.resize(520, 425)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.machine_combo = QComboBox()
        self.machine_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        form.addRow(tr("Perfil de máquina"), self.machine_combo)
        layout.addLayout(form)
        actions = QHBoxLayout()
        self.new_button = QPushButton(tr("Nuevo perfil"))
        self.rename_button = QPushButton(tr("Renombrar"))
        self.remove_button = QPushButton(tr("Eliminar"))
        self.remove_button.setToolTip(tr("La eliminación se aplica al guardar los cambios."))
        self.new_button.clicked.connect(self._new_profile)
        self.rename_button.clicked.connect(self._rename_profile)
        self.remove_button.clicked.connect(self._remove_profile)
        actions.addWidget(self.new_button)
        actions.addWidget(self.rename_button)
        actions.addWidget(self.remove_button)
        actions.addStretch()
        layout.addLayout(actions)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.fields = {}
        shared = self._form("Compartidos")
        self._field(shared, "Radio mínimo de la máquina (m)", "minimum", required=True)
        self._field(shared, "Ancho de trabajo (m)", "width", required=True)
        spacing = self._field(shared, "Distancia máx. entre vértices (m)", "vertex_spacing")
        spacing.setMinimum(0.001)
        spacing.setSingleStep(0.1)
        minimum_spacing = self._field(shared, "Distancia mín. entre vértices (m)", "minimum_vertex_spacing")
        minimum_spacing.setSingleStep(0.1)
        minimum_spacing.setToolTip(tr("Se usa en BOTA3 y al verificar toda la maniobra. Con cero, se aplica solo el máximo."))
        self._field(shared, "Tolerancia de conexión (m)", "tolerance")

        bota = self._form("BOTA3")
        self._field(bota, "Radio de giro de la máquina (m)", "fixed", required=True)
        self._arc_spacing(bota, "Dist. máx. entre vértices del arco de giro (m)", "bota_turn_vertex_spacing")
        self._field(bota, "Concordancia mínima (m)", "fillet_min")
        self._field(bota, "Concordancia máxima (m)", "fillet_max")
        self._arc_spacing(bota, "Dist. máx. entre vértices de la concordancia (m)", "bota_fillet_vertex_spacing")
        self._field(bota, "Seguridad de la línea guía (m)", "guide_clearance").setSingleStep(0.01)
        clearance_max = self._field(bota, "Seguridad máxima de la línea guía (m)", "guide_clearance_max")
        clearance_max.setSingleStep(0.01)
        clearance_max.setSpecialValueText(tr("Sin rango"))
        clearance_max.setToolTip(tr("BOTA3 prueba márgenes mayores si queda un giro pendiente o un hueco de cobertura."))
        self.fields["minimum"].valueChanged.connect(self._minimum_changed)

        self.fillet_bands = FilletBandsEditor(profiles.settings.fillet_bands)
        self.tabs.addTab(self.fillet_bands, "BOTAFILLET")
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("Guardar"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancelar"))
        self.diagram_button = buttons.addButton(tr("Ayuda de parámetros"), QDialogButtonBox.ButtonRole.HelpRole)
        self.diagram_button.setAutoDefault(False)
        background = self.diagram_button.palette().color(QPalette.ColorRole.Button)
        border = "#b42318" if background.lightness() >= 128 else "#ff8579"
        self.diagram_button.setStyleSheet(f"""
            QPushButton {{
                background-color: palette(button);
                border: 2px solid {border};
                border-radius: 4px;
                padding: 4px 10px;
            }}
            QPushButton:hover {{ background-color: palette(base); }}
            QPushButton:focus {{ border-style: dashed; }}
            QPushButton:pressed {{ background-color: palette(midlight); }}
        """)
        buttons.helpRequested.connect(self._show_diagram)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._update_profiles()
        self.machine_combo.currentTextChanged.connect(self._select_profile)

    def _show_diagram(self):
        titles = tuple(self.tabs.tabText(index) for index in range(self.tabs.count()))
        dialog = ParameterDiagramDialog(self.tabs.currentIndex(), titles, self)
        dialog.exec()
        dialog.deleteLater()

    def _form(self, title):
        page = QWidget()
        form = QFormLayout(page)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.tabs.addTab(page, tr(title))
        return form

    def _field(self, form, label, key, required=False):
        field = number_field(getattr(self.machines[self.active], key), required)
        form.addRow(tr(label), field)
        self.fields[key] = field
        return field

    def _arc_spacing(self, form, label, key):
        field = self._field(form, label, key)
        field.setSingleStep(0.1)
        field.setSpecialValueText(tr("Usar máximo compartido"))
        field.setToolTip(tr(ARC_VERTEX_SPACING_HELP))

    def _minimum_changed(self, minimum):
        for name in ("fixed", "fillet_min", "fillet_max"):
            field = self.fields[name]
            if field.value() < minimum:
                field.setValue(minimum)

    def _capture_profile(self):
        try:
            bands = self.fillet_bands.bands()
        except ValueError as error:
            self.tabs.setCurrentWidget(self.fillet_bands)
            self._show_error(str(error))
            return False
        for field in self.fields.values():
            field.interpretText()
        values = {name: field.value() for name, field in self.fields.items()}
        if values["minimum_vertex_spacing"] > values["vertex_spacing"]:
            self.tabs.setCurrentIndex(0)
            self._show_error(tr("La distancia mínima entre vértices debe estar entre cero y la máxima."))
            return False
        if 0 < values["guide_clearance_max"] < values["guide_clearance"]:
            self.tabs.setCurrentIndex(1)
            self._show_error(tr("La seguridad máxima debe ser igual o mayor que la inicial, o cero para desactivar el rango."))
            return False
        self.machines[self.active] = replace(self.machines[self.active], fillet_bands=bands, **values)
        self.error.hide()
        return True

    def _show_error(self, message):
        self.error.setText(tr(message))
        self.error.show()

    def _update_profiles(self):
        with QSignalBlocker(self.machine_combo):
            self.machine_combo.clear()
            self.machine_combo.addItems(list(self.machines))
            self.machine_combo.setCurrentText(self.active)
        self.machine_combo.setToolTip(self.active)
        self.remove_button.setEnabled(len(self.machines) > 1)

    def _load_profile(self, name):
        self.active = name
        settings = self.machines[name]
        with QSignalBlocker(self.fields["minimum"]):
            for key, field in self.fields.items():
                field.setValue(getattr(settings, key))
        self.fillet_bands.set_bands(settings.fillet_bands)
        self.machine_combo.setToolTip(name)
        self.error.hide()

    def _select_profile(self, name):
        if self._capture_profile():
            self._load_profile(name)
        else:
            with QSignalBlocker(self.machine_combo):
                self.machine_combo.setCurrentText(self.active)

    def _ask_name(self, title, current=""):
        name, accepted = QInputDialog.getText(self, tr(title), tr("Nombre de la máquina"), text=current)
        if not accepted:
            return None
        name = name.strip()
        if not name:
            self._show_error(tr("Indica un nombre para el perfil."))
        elif any(name.casefold() == item.casefold() for item in self.machines if item != current):
            self._show_error(tr("Ya existe un perfil con ese nombre."))
        else:
            return name
        return None

    def _new_profile(self):
        name = self._ask_name("Nuevo perfil")
        if name is not None and self._capture_profile():
            self.machines[name] = DEFAULT_SETTINGS
            self._load_profile(name)
            self._update_profiles()
            self.tabs.setCurrentIndex(0)
            self.fields["minimum"].setFocus()

    def _rename_profile(self):
        name = self._ask_name("Renombrar perfil", self.active)
        if name is not None and name != self.active and self._capture_profile():
            self.machines = {name if key == self.active else key: value for key, value in self.machines.items()}
            self.active = name
            self._update_profiles()

    def _remove_profile(self):
        if len(self.machines) > 1:
            del self.machines[self.active]
            self._load_profile(next(iter(self.machines)))
            self._update_profiles()

    def accept(self):
        if self._capture_profile():
            self.profiles = MachineProfiles(self.active, self.machines)
            super().accept()
