# QBotaHelp

[Español](README.md) | English | [Português (Brasil)](README.pt-BR.md)

QBotaHelp brings BotaHelp, a project for AutoCAD and Civil 3D, to QGIS. [Original BotaHelp repository on GitHub](https://github.com/MaiconJ97/BotaHelp)

Mark the field passes and headlands on the map. QBotaHelp draws an editable route for the machine. In BOTA mode, it also checks coverage around turns.

## Turn modes

| Mode | What it generates |
| --- | --- |
| **Simple** | Tangent turns along the headland using the machine profile's minimum turning radius and fillet radii. If the turn does not fit, it can use the U-turn or the loop. |
| **BOTA · Aim for full coverage** | Aims to cover the entire turn area. It tries BOTAFILLET first, uses BOTA3 when needed, and reports any remaining gaps. |
| **Bulb loop** | Offsets the turn to one side and joins the passes tangentially. Set the opening on each side and choose whether the loop touches the headland or starts at the ends of the passes. Under **Advanced → Turn shape**, choose a U-turn, the loop or the automatic option, which uses the U-turn when it fits between the passes. You can also add a straight before and after the turn to align the seeder. On the headland it looks for the shortest possible setback, and the U-turn joins the headland tangentially and follows it. |

**Manual connection** connects one pass to a headland using **Simple turn** (`BOTAFILLET`) or **BOTA** (`BOTA3`). Under **Preferences**, you can save separate machine profiles with their radii, working widths, and maximum spacing between vertices.

### Included machine profiles

| Profile | Working width | Min. vertex spacing | Max. spacing on the BOTA3 main arc |
| --- | --- | --- | --- |
| PV John Deere 36,576M | 36.576 m | 0.5 m | 0.7 m |
| PV John Deere 30M | 30 m | 0.5 m | 0.7 m |
| PV CaseIH 30M | 30 m | 0.8 m | 1.1 m |

All three profiles set a minimum turning radius and BOTA3 main arc radius of 10 m, an initial guide line clearance of 0.150 m and fillet radii from 10 to 30 m. The shared maximum vertex spacing is 1.5 m. BOTA3 applies the minimum spacing where there is room between tangency points.

## Installation

Requires **QGIS 4.2 or later**. The plugin was tested on QGIS 4.2.3 for Windows.

1. Download `QBotaHelp-<version>.zip` from **Releases** on GitHub.
2. In the QGIS plugin manager, select **Install from ZIP**.
3. Select the ZIP file, then open **Vector → QBotaHelp → QBotaHelp**.

Open the flag menu in **Preferences** (**Preferencias** in Spanish) and select **English**. QBotaHelp remembers the language in your QGIS profile.

## Generate a route

1. Open a project with field passes and headlands. Use a projected coordinate reference system (CRS) in metres. You can select lines from any vector line layer, regardless of its name.
2. Click **Select headlands**, then select the lines where the machine can turn. Each headland must be an open line.
3. Click **Select passes**, then select the passes in working order. Drag across several passes to select them together, or select a pass again if the machine needs to traverse it more than once.
4. Check the pass numbers and proposed travel direction. Use **Set start** to choose the starting endpoint.
5. Choose a machine profile and turn mode, then click **Generate route**.

QGIS groups the editable route, numbered passes and turns into temporary layers. If two passes share no headland or a turn doesn't fit, QBotaHelp records the reason in **Pending transitions** and continues from the next pass. To keep the layers, export them to a GeoPackage.

## Development

See the developer notes in Spanish for the code structure, tests using QGIS Python, and the installation ZIP layout. [Developer notes](agent.md)

## License

QBotaHelp is distributed under the MIT License. [QBotaHelp license](LICENSE)

The `BOTAFILLET` and `BOTA3` methods come from BotaHelp, the original project for AutoCAD and Civil 3D. The connection options in QBotaHelp call them **Simple turn** and **BOTA**. The package includes the original project's MIT notice. [BotaHelp license notice](qbotahelp/BOTAHELP-LICENSE.txt)
