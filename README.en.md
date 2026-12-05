# QBotaHelp

[Español](README.md) | English | [Português (Brasil)](README.pt-BR.md)

QBotaHelp brings BotaHelp, Maicon Marcarini's project for AutoCAD and Civil 3D, to QGIS. [Original BotaHelp repository on GitHub](https://github.com/MaiconJ97/BotaHelp)

Mark the field passes and headlands on the map. QBotaHelp draws an editable route for the machine. In BOTA mode, it also checks coverage around turns.

## Turn modes

| Mode | What it generates |
| --- | --- |
| **Simple** | Tangent turns along the headland using the machine profile's minimum turning radius and fillet radii. |
| **BOTA · Buscar cobertura total** (Aim for full coverage) | Aims to cover the entire turn area. It tries BOTAFILLET first, uses BOTA3 when needed, and reports any remaining gaps. |
| **Lazo** (Loop) | Offsets the turn to one side and joins the passes tangentially. With **Sobre la cabecera** (On the headland), it places the circle first and fits each connection separately. You can set the headland entry and exit openings or start at the ends of the passes. |

**QBotaHelp manual** connects one pass to a headland using BOTAFILLET or BOTA3. Under **Preferencias** (Preferences), you can save separate machine profiles with their radii, working widths, and maximum spacing between vertices.

### Included machine profiles

| Profile | Working width | Minimum BOTA3 vertex spacing |
| --- | --- | --- |
| PV John Deere 36,576M | 36.567 m | 0.7 m |
| PV CaseIH 30M | 30 m | 1 m |

Both profiles have a minimum turning radius of 10 m. BOTA3 uses 0.150 m of clearance along the guide line and fillet radii from 10 to 60 m. Its main arc has a radius of 10 m entering the headland and 10 to 18 m leaving it. The maximum distance between vertices is 1.5 m. BOTA3 applies the minimum spacing where there's enough room between tangency points.

## Installation

Requires **QGIS 4.2 or later**. The plugin was tested on QGIS 4.2.3 for Windows.

1. Download `QBotaHelp-<version>.zip` from **Releases** on GitHub.
2. In the QGIS plugin manager, select **Install from ZIP**.
3. Select the ZIP file, then open **Vector → QBotaHelp → QBotaHelp**.

Open the flag menu in **Preferencias** (Preferences) to choose Spanish or Brazilian Portuguese. QBotaHelp remembers the language in your QGIS profile.

## Generate a route

The button names below match the plugin's Spanish interface.

1. Open a project with field passes and headlands. Use a projected coordinate reference system (CRS) in metres. You can select lines from any vector line layer, regardless of its name.
2. Click **Marcar cabeceras** (Select headlands), then select the lines where the machine can turn.
3. Click **Marcar pasadas** (Select passes), then select the passes in working order. Drag across several passes to select them together, or select a pass again if the machine needs to traverse it more than once.
4. Check the pass numbers and proposed travel direction. Use **Marcar inicio** (Set start) to choose the starting endpoint.
5. Choose a machine profile and turn mode, then click **Generar recorrido** (Generate route).

Use **Ajustar empalmes** (Adjust connections) to set the headland entry and exit radii for the selected turn. In BOTAFILLET, this sets the radius of the connection. In BOTA3, it sets the main arc radius, and the fillet has its own field.

QGIS groups the editable route, numbered passes and turns into temporary layers. If two passes share no headland or a turn doesn't fit, QBotaHelp records the reason in **Saltos pendientes** (Pending transitions) and continues from the next pass. To keep the layers, export them to a GeoPackage.

## Development

See the developer notes in Spanish for the code structure, tests using QGIS Python, and the installation ZIP layout. [Developer notes](agent.md)

## License

QBotaHelp is distributed under the MIT License. [QBotaHelp license](LICENSE)

QBotaHelp adapts the BOTAFILLET and BOTA3 methods from BotaHelp. The package includes the original project's MIT notice. [BotaHelp license notice](qbotahelp/BOTAHELP-LICENSE.txt)
