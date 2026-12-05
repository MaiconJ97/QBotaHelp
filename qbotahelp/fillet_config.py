"""Edit BOTAFILLET's automatic angle bands."""

from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr
from .turns import DEFAULT_FILLET_BANDS, FilletBand, validate_fillet_bands


class FilletBandsEditor(QWidget):
    def __init__(self, bands, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Desde (°)"), tr("Hasta (°)"), tr("Radio (m)"),
                                              tr("Distancia máx. entre vértices (m)")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self.table)
        self.set_bands(bands)

        actions = QHBoxLayout()
        for title, callback in (
            ("Añadir rango", self._add),
            ("Quitar rango", self._remove),
            ("Restablecer valores de BotaHelp", lambda: self.set_bands(DEFAULT_FILLET_BANDS)),
        ):
            button = QPushButton(tr(title))
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        help_text = QLabel(tr(
            "Cada rango incluye el ángulo inicial y excluye el final, salvo 180°. "
            "Fuera de los rangos, QBotaHelp usa el radio mínimo de la máquina."
        ))
        help_text.setWordWrap(True)
        layout.addWidget(help_text)

    def _append(self, band):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, (value, minimum, maximum) in enumerate(
            ((band.lower, 0, 180), (band.upper, 0, 180), (band.radius, 0.001, 100000),
             (band.vertex_spacing, 0, 100000)),
        ):
            field = QDoubleSpinBox()
            field.setDecimals(3)
            field.setRange(minimum, maximum)
            field.setSingleStep(0.5)
            if column == 3:
                field.setSingleStep(0.1)
                field.setSpecialValueText(tr("Usar máximo compartido"))
            field.setValue(value)
            self.table.setCellWidget(row, column, field)

    def set_bands(self, bands):
        self.table.setRowCount(0)
        for band in bands:
            self._append(band)

    def _add(self):
        self._append(FilletBand(0, 0, 10))
        row = self.table.rowCount() - 1
        self.table.setCurrentCell(row, 0)
        self.table.selectRow(row)
        self.table.cellWidget(row, 0).setFocus()

    def _remove(self):
        selected = self.table.selectedRanges()
        if selected:
            self.table.removeRow(selected[0].topRow())

    def bands(self):
        bands = []
        for row in range(self.table.rowCount()):
            fields = [self.table.cellWidget(row, column) for column in range(self.table.columnCount())]
            for field in fields:
                field.interpretText()
            values = [field.value() for field in fields]
            bands.append(FilletBand(*values))
        return validate_fillet_bands(bands)
