"""Machine preferences saved in the active QGIS user profile."""

import json
from dataclasses import asdict, dataclass, replace

from qgis.core import QgsSettings

from .planner import Settings
from .turns import FilletBand, validate_fillet_bands

# These storage keys also cover machine profiles saved by earlier versions.
PROFILE_KEY = "iturn/machines"
LEGACY_BANDS_KEY = "iturn/botafillet/bands"
DEFAULT_MACHINE = "Máquina 1"
DEFAULT_SETTINGS = Settings("Simple", 0, 1, fillet_min=30, fillet_max=30)
JOHN_DEERE = "PV John Deere 36,576M"
JOHN_DEERE_30 = "PV John Deere 30M"
CASE_IH = "PV CaseIH 30M"
SPRAYER_SETTINGS = Settings(
    "Simple", 10, DEFAULT_SETTINGS.tolerance, fixed=10, fillet_min=10, fillet_max=30,
    vertex_spacing=1.5, guide_clearance=0.150,
)


def _sprayer_bands(spacings):
    return tuple(replace(band, vertex_spacing=spacing)
                 for band, spacing in zip(SPRAYER_SETTINGS.fillet_bands, spacings, strict=True))


JOHN_DEERE_SETTINGS = replace(
    SPRAYER_SETTINGS, width=36.576, minimum_vertex_spacing=0.5, bota_turn_vertex_spacing=0.7,
    fillet_bands=_sprayer_bands((0.7, 1.0, 1.2, 1.5)),
)
MACHINE_PRESETS = {
    JOHN_DEERE: JOHN_DEERE_SETTINGS,
    JOHN_DEERE_30: replace(JOHN_DEERE_SETTINGS, width=30.0),
    CASE_IH: replace(SPRAYER_SETTINGS, width=30.0, minimum_vertex_spacing=0.8, bota_turn_vertex_spacing=1.1,
                     fillet_bands=_sprayer_bands((1.1, 1.1, 1.5, 1.5))),
}
ROUTE_KEYS = {"mode", "loop_cut", "loop_openings", "loop_on_headland", "loop_openings_from_passes",
              "loop_openings_by_headland", "loop_shape", "loop_straight", "turn_fallback", "verify_vertices"}


@dataclass(frozen=True, slots=True)
class MachineProfiles:
    active: str
    machines: dict[str, Settings]

    @property
    def settings(self):
        return self.machines[self.active]


def _read_machine(data):
    """Normalize saved machine settings and prefer the shared minimum when present."""
    defaults = asdict(DEFAULT_SETTINGS)
    radius = data.get("concordance_radius")
    if type(radius) in (int, float) and 0 < radius <= 100000:
        data = {"fillet_min": radius, "fillet_max": radius, **data}
    values = {}
    for key in defaults.keys() - ROUTE_KEYS - {"fillet_bands"}:
        value = data.get(key, defaults[key])
        minimum = 0.001 if key == "vertex_spacing" else 0
        if type(value) in (int, float) and minimum <= value <= 100000:
            values[key] = value
    # Profiles with two minimums already have an explicit shared value.
    shared_minimum = data.get("verification_minimum_spacing")
    maximum = values.get("vertex_spacing", DEFAULT_SETTINGS.vertex_spacing)
    if type(shared_minimum) in (int, float) and 0 <= shared_minimum <= maximum:
        values["minimum_vertex_spacing"] = shared_minimum
    try:
        bands = validate_fillet_bands(FilletBand(**row) for row in data["fillet_bands"])
    except (KeyError, TypeError, ValueError):
        bands = DEFAULT_SETTINGS.fillet_bands
    return replace(DEFAULT_SETTINGS, fillet_bands=bands, **values)


def _with_machine_presets(machines, presets=MACHINE_PRESETS):
    names = {name.casefold() for name in machines}
    return {**machines, **{name: preset for name, preset in presets.items() if name.casefold() not in names}}


def read_profiles():
    """Load saved profiles, adding newly shipped presets without replacing existing entries."""
    settings = QgsSettings()
    try:
        data = json.loads(settings.value(PROFILE_KEY, "", type=str))
        machines = {
            name: _read_machine(values)
            for name, values in data["machines"].items()
            if name.strip() and isinstance(values, dict)
        }
        if machines:
            active = data.get("active")
            if not isinstance(active, str) or active not in machines:
                active = next(iter(machines))
            if not data.get("machine_presets_added"):
                machines = _with_machine_presets(machines)
            elif not data.get("john_deere_30_preset_added"):
                machines = _with_machine_presets(machines, {JOHN_DEERE_30: MACHINE_PRESETS[JOHN_DEERE_30]})
            return MachineProfiles(active, machines)
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    try:
        rows = json.loads(settings.value(LEGACY_BANDS_KEY, "", type=str))
        bands = validate_fillet_bands(FilletBand(*row) for row in rows)
    except (TypeError, ValueError):
        return MachineProfiles(CASE_IH, MACHINE_PRESETS.copy())
    default = replace(DEFAULT_SETTINGS, fillet_bands=bands)
    return MachineProfiles(DEFAULT_MACHINE, _with_machine_presets({DEFAULT_MACHINE: default}))


def save_profiles(profiles):
    """Store machine settings and record which preset additions have been applied."""
    machines = {}
    for name, settings in profiles.machines.items():
        values = asdict(settings)
        for key in ROUTE_KEYS:
            del values[key]
        machines[name] = values
    QgsSettings().setValue(PROFILE_KEY, json.dumps({
        "active": profiles.active, "machines": machines, "machine_presets_added": True,
        "john_deere_30_preset_added": True,
    }))
