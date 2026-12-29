"""English translations of QBotaHelp's Spanish interface."""

TRANSLATIONS = {
    # Parameter diagrams
    "Ayuda de parámetros": "Parameter Help",
    "Esquema de parámetros": "Parameter diagram",
    "Esquema de parámetros · {tab}": "Parameter diagram · {tab}",
    "Esquema fuera de escala. Las distancias se miden en metros.":
        "Diagram not to scale. Distances are in metres.",
    "Cerrar": "Close",
    "Pasada": "Pass",
    "Pasada de salida": "Departure pass",
    "Pasada de entrada": "Arrival pass",
    "Cabecera": "Headland",
    "Desfase de la línea guía": "Guide line offset",
    "Mitad del ancho de trabajo": "Half the working width",
    "Ángulo": "Angle",
    "Es el menor radio de giro que admite la máquina.":
        "The smallest turning radius the machine can follow.",
    "Mide el ancho completo de la franja de trabajo, de borde a borde.":
        "The full working width from edge to edge.",
    "Limita la longitud de los segmentos rectos entre puntos consecutivos del recorrido.":
        "Limits the length of each straight segment between consecutive route vertices.",
    "Se aplica en BOTA3 y al verificar toda la maniobra, según el espacio disponible. Con cero, se usa solo el máximo.":
        "Applies in BOTA3 and when checking the whole turn, where space allows. With zero, only the maximum applies.",
    "Permite reconocer el extremo de una pasada como conectado a una cabecera cercana.":
        "Sets how close a pass endpoint must be to count as connected to the headland.",
    "Fija el radio del arco principal, tangente a la cabecera.":
        "Sets the radius of the main arc that meets the headland tangentially.",
    "Limita la longitud del segmento recto entre dos vértices consecutivos de este arco. "
    "Un máximo menor puede añadir puntos a la curva. Con cero, se usa el máximo compartido.":
        "Limits the straight-line distance between consecutive vertices on this arc. "
        "A smaller limit can add points to the curve. Use zero to inherit the shared maximum.",
    "Delimitan los radios que BOTA3 prueba para unir la recta intermedia con la pasada.":
        "Set the range of fillet radii BOTA3 tries when joining the straight segment to the pass.",
    "Es el margen inicial que se suma a la mitad del ancho de trabajo para desplazar la guía.":
        "Adds the initial clearance to half the working width to offset the guide line.",
    "Limita los márgenes que se prueban si queda un giro pendiente o un hueco de cobertura. Cero desactiva el rango.":
        "Caps the clearance BOTA3 tries if a turn is pending or a gap remains. Use zero to disable the range.",
    "El rango se aplica al ángulo interior entre los tramos de cabecera y de pasada que se conservan en el recorrido. "
    "Incluye el ángulo inicial y excluye el final, salvo 180°.":
        "The range applies to the inside angle between the headland and pass segments retained in the route. "
        "It includes the lower bound and excludes the upper bound. An upper bound of 180° is inclusive.",
    "Es el radio del arco tangente que se prueba para ese rango de ángulos.":
        "The radius of the tangent arc QBotaHelp tries for that angle range.",
    "Limita la separación entre puntos consecutivos del arco. Con cero, se usa el máximo compartido.":
        "Limits the distance between consecutive vertices on the arc. Use zero to inherit the shared maximum.",

    # Panel and controls
    "Idioma": "Language",
    "Cambiar idioma": "Change language",
    "Preferencias": "Preferences",
    "Máquina": "Machine",
    "Configurar parámetros": "Configure parameters",
    "Crear perfiles y ajustar sus radios, ancho de trabajo y vértices.":
        "Create profiles and set turning radii, working width and vertex spacing.",
    "Maniobras": "Turns",
    "Simple": "Simple",
    "U": "U",
    "Sigue la cabecera": "Follows the headland",
    "El giro no cabe aunque se recorten mucho las pasadas":
        "The turn does not fit even with a long setback on the passes",
    "El borde es casi paralelo a las pasadas":
        "The field edge runs almost parallel to the passes",
    "El giro cruza una de las dos pasadas": "The turn crosses one of the two passes",
    "El giro cruza otra cabecera seleccionada":
        "The turn crosses another selected headland",
    "Marca una cabecera que una los extremos de las dos pasadas, o une las cabeceras en la esquina.":
        "Select a headland that connects the ends of both passes, or join the headlands at the corner.",
    "Deja seleccionada una sola cabecera entre las dos pasadas.":
        "Keep only one headland selected between the two passes.",
    "Cambia el orden de las pasadas o resuelve este giro con QBotaHelp manual.":
        "Change the pass order or solve this turn with Manual connection.",
    "Une las cabeceras en la esquina o resuelve este giro con QBotaHelp manual.":
        "Join the headlands at the corner or solve this turn with Manual connection.",
    "Salta pasadas o elige la forma de giro Automática.":
        "Skip passes or set the turn shape to Automatic.",
    "Suaviza la cabecera en este punto o aumenta la tolerancia.":
        "Smooth the headland at this point or increase the tolerance.",
    "Cambia el ajuste de este empalme o vuelve a Automático.":
        "Change the setting for this junction or return it to Automatic.",
    "Amplía el límite de circulación o reduce el radio de giro.":
        "Expand the travel boundary or reduce the turning radius.",
    "La pasada es demasiado corta para los dos giros. Cambia el orden o quítala.":
        "The pass is too short for both turns. Change the order or remove it.",
    "Salta pasadas para separarlas, reduce el radio de giro o usa QBotaHelp manual.":
        "Skip passes to space them out, reduce the turning radius or use Manual connection.",
    "Intentos: {attempts}.":
        "Tried: {attempts}.",
    "Separación entre pasadas: {separation:.1f} m. Desfase entre sus extremos: {offset:.1f} m. Ángulo con el borde: {angle:.0f}°.":
        "Pass spacing: {separation:.1f} m. Offset between their ends: {offset:.1f} m. Angle to the edge: {angle:.0f}°.",
    "Simple y la U necesitan al menos {required:.1f} m entre pasadas.":
        "Simple and the U-turn need at least {required:.1f} m between passes.",
    "{context} · Salto {first} → {last} pendiente en X {x:.2f}, Y {y:.2f} ({crs}). Motivo: {reason}. {detail}":
        "{context} · Transition {first} → {last} pending at X {x:.2f}, Y {y:.2f} ({crs}). Reason: {reason}. {detail}",
    "{context} · Salto {first} → {last}: el giro cabe con un recorte largo, de {departure:.1f} m en la pasada {first} y {arrival:.1f} m en la pasada {last}.":
        "{context} · Transition {first} → {last}: the turn fits with a long setback of {departure:.1f} m on pass {first} and {arrival:.1f} m on pass {last}.",
    "Recortes largos":
        "Long setbacks",
    "Usar U o lazo si no cabe":
        "Use a U-turn or loop if it does not fit",
    "Si un giro Simple no cabe, prueba la U y después el lazo sobre la cabecera, con el menor recorte posible.":
        "If a Simple turn does not fit, tries the U-turn and then the loop on the headland with the shortest possible setback.",
    "Consulta los motivos en el registro de QGIS, pestaña QBotaHelp.":
        "See the reasons in the QGIS log, QBotaHelp tab.",
    "Giros con recorte largo: {count}. Consulta la capa Recortes largos.":
        "Turns with a long setback: {count}. See the Long setbacks layer.",
    "Avanzado": "Advanced",
    "Avanzado (modificado)": "Advanced (modified)",
    "Forma del giro, recorte y aberturas. Los valores se aplican aunque la sección esté cerrada.":
        "Turn shape, setback and openings. The values apply even when the section is closed.",
    "Forma del giro": "Turn shape",
    "Usa la U si cabe entre las pasadas. Si no cabe, usa el lazo. Sobre la cabecera, la U sigue su trazado.":
        "Uses a U-turn if it fits between the passes. Otherwise, uses the loop. On the headland, the U-turn follows its path.",
    "Requiere una separación entre pasadas de al menos dos radios de giro.":
        "Requires passes at least two turning radii apart.",
    "Recta antes y después (m)": "Straight before and after (m)",
    "Tramo recto para levantar la sembradora, alinearla y volver a bajarla.":
        "Straight section to raise the seeder, align it and lower it again.",
    "La U no cabe entre estas pasadas. Salta pasadas o usa Lazo-Lámpara":
        "The U-turn does not fit between these passes. Skip passes or use Bulb loop",
    "Elige la forma de giro Automática, U o Lazo-Lámpara.": "Choose the Automatic, U or Bulb loop turn shape.",
    "La recta antes y después del giro debe ser positiva o cero.":
        "Set the straight before and after the turn to zero or higher.",
    "Lazo-Lámpara": "Bulb loop",
    "Empalmes con BOTAFILLET.": "Connects passes to headlands with BOTAFILLET.",
    "BOTA · Buscar cobertura total": "BOTA · Aim for full coverage",
    "Busca el 100 % de cobertura en la zona de cada giro. Prueba BOTAFILLET y recurre a BOTA3 si hace falta.":
        "Aims for 100% coverage around each turn. Tries BOTAFILLET first and uses BOTA3 as needed.",
    "Tipo de maniobra": "Turn mode",
    "Final de las pasadas": "At pass endpoints",
    "Sobre la cabecera": "On the headland",
    "Aumenta el recorte si hace falta apoyar la cabeza del lazo en la cabecera.":
        "Increases the setback as needed to place the tip of the loop on the headland.",
    "Ubicación del lazo": "Loop position",
    "Recorte A (m)": "Setback A (m)",
    "Recorte mín. A (m)": "Min. setback A (m)",
    "Automática": "Automatic",
    "Desde las pasadas": "From the passes",
    "Desde el eje de salida": "From the departure pass centreline",
    "Abertura": "Opening",
    "Al entrar en la cabecera (m)": "Entering the headland (m)",
    "Al salir de la cabecera (m)": "Leaving the headland (m)",
    "Distancia extra por fuera de cada pasada.": "Extra distance beyond each pass.",
    "Ambas distancias se miden desde el eje de la pasada que llega a la cabecera.":
        "Both distances are measured from the centreline of the pass approaching the headland.",
    "Cabeceras y pasadas": "Headlands and passes",
    "Marcar cabeceras": "Select headlands",
    "Quitar última": "Remove last",
    "Marcar pasadas": "Select passes",
    "Haz clic en una pasada o arrastra el mouse cruzando varias.":
        "Click a pass or drag across several passes.",
    "Marcar inicio": "Set start",
    "Selección": "Selection",
    "Cada N": "Every N",
    "Orden de pasadas": "Pass order",
    "Orden de las pasadas": "Pass order",
    "Cada N pasadas": "Every N passes",
    "Subir": "Move up",
    "Bajar": "Move down",
    "Invertir": "Reverse",
    "Quitar": "Remove",
    "Ajustar empalmes": "Adjust connections",
    "Nueva selección": "New selection",
    "Área de trabajo": "Work area",
    "CRS del proyecto": "Project CRS",
    "CRS de trabajo": "Working CRS",
    "Elegir límite": "Select boundary",
    "Límite de circulación": "Travel boundary",
    "Elegir polígono": "Select polygon",
    "Recorte de cobertura": "Coverage area",
    "Generar recorrido": "Generate route",
    "Cancelar": "Cancel",
    "Marca las cabeceras y las pasadas en el mapa.": "Select the headlands and passes on the map.",
    "Perfil activo: {name}.": "{name} is the active profile.",
    "Perfil guardado: {name}.": "Saved profile {name}.",
    "Marca primero la primera pasada.": "Select the first pass.",
    "Haz clic en las cabeceras. Otro clic sobre la misma cabecera la quita.":
        "Click a headland to select it. Click it again to remove it.",
    "Haz clic en una pasada o mantén el botón izquierdo y arrastra cruzando varias.":
        "Click a pass or hold the left mouse button and drag across several passes.",
    "Haz clic cerca del extremo inicial de la primera pasada.":
        "Click near the starting end of the first pass.",
    "Haz clic en el polígono que limita la cobertura de los giros.":
        "Click the polygon that bounds the coverage check around the turns.",
    "Haz clic en el polígono de circulación dentro del mapa.":
        "Click the travel boundary polygon on the map.",
    "QBotaHelp manual. Haz clic en el tramo de cabecera que quieres conservar.":
        "Click the headland section to keep.",
    "Haz clic en el lado de la pasada que quieres conectar con la cabecera.":
        "Click the side of the pass to connect to the headland.",
    "Clic derecho para terminar.": "Right-click to finish.",
    "El arrastre no cruzó ninguna pasada.": "The drag did not cross any passes.",
    "Extremo inicial actualizado.": "Starting endpoint updated.",
    "No hay capas visibles del tipo solicitado.": "No visible layers of the required type.",
    "No se encontró una geometría en ese punto.": "No feature geometry found at that point.",
    "Polígono elegido": "Polygon selected",
    "Límite elegido": "Boundary selected",
    "{headers} cabeceras · {passes} pasadas": "Headlands ({headers}) · Passes ({passes})",
    "{count} cabeceras": "Headlands ({count})",
    "Inicio": "Start",
    "Inicio propuesto": "Suggested start",
    "QBotaHelp manual": "Manual connection",
    "Cabecera → pasada": "Headland → pass",
    "Pasada → cabecera": "Pass → headland",
    "Sentido": "Direction",
    "Empalme": "Connection",
    "Generar empalme": "Generate connection",
    "Empalme añadido a {layer}.": "Added the connection to {layer}.",
    "Cobertura pendiente: {area:.2f} m².": "{area:.2f} m² remain uncovered.",
    "QBotaHelp manual cancelado.": "Manual connection cancelled.",
    "Empalmes del salto {first} → {last}": "Connections for passes {first} → {last}",
    "Pasada {number} → cabecera": "Pass {number} → headland",
    "Cabecera → pasada {number}": "Headland → pass {number}",
    "Aplicar y recalcular": "Apply and recalculate",
    "Automático": "Automatic",
    "Tipo": "Type",
    "Radio de entrada en la cabecera (m)": "Headland entry radius (m)",
    "Radio de salida de la cabecera (m)": "Headland exit radius (m)",
    "Radio de giro en el empalme (m)": "Connection radius (m)",
    "Giro simple": "Simple turn",
    "Radio de concordancia de BOTA (m)": "BOTA fillet radius (m)",
    "En Giro simple ajusta el empalme. En BOTA ajusta el arco principal.":
        "Sets the connection radius for Simple turn and the main arc radius for BOTA.",
    "{error} Abre Configurar parámetros para ajustarlos.": "{error} Open Configure parameters to change these values.",
    "Calculando el recorrido…": "Calculating route…",
    "Cancelando el cálculo…": "Cancelling calculation…",
    "El giro recortaría menos que el recorte mínimo A":
        "The turn would cut less than the minimum setback A",
    "Error interno ({name}). Consulta el registro de QGIS, pestaña QBotaHelp.":
        "Internal error ({name}). See the QGIS log, QBotaHelp tab.",
    "{context} · Salto {first} → {last}: la recta antes o después del giro sigue una curva de la pasada.":
        "{context} · Transition {first} → {last}: the straight before or after the turn follows a bend in the pass.",
    "Rectas sobre un tramo curvo de la pasada: {count}. Consulta el registro de QGIS.":
        "Straights on a curved part of the pass: {count}. See the QGIS log.",
    "Aviso: hay arcos con una distancia máxima menor que la mínima entre vértices. En ellos se aplica la máxima.":
        "Warning: some arcs have a maximum spacing below the minimum between vertices. The maximum applies to them.",
    "Cálculo cancelado.": "Calculation cancelled.",
    "pasada": "pass",
    "pasadas": "passes",
    "maniobra": "turn",
    "maniobras": "turns",
    "salto pendiente": "pending transition",
    "saltos pendientes": "pending transitions",
    "Cobertura de las pasadas en los giros {percent} · {area} m² pendientes.":
        "Pass coverage around turns {percent} · {area} m² uncovered.",
    "Cobertura completa en los giros evaluados.": "Full coverage around the evaluated turns.",
    "Sin región de giro para evaluar.": "No turn area to evaluate.",
    "Abertura distinta de la pedida en {count} de los giros. Consulta Maniobras.":
        "The opening differs from the requested value. Check the Turns layer for details ({count} affected).",

    # Preferences
    "Indicar": "Enter value",
    "QBotaHelp — Configurar parámetros": "QBotaHelp — Configure parameters",
    "Perfil de máquina": "Machine profile",
    "Nuevo perfil": "New profile",
    "Renombrar": "Rename",
    "Eliminar": "Delete",
    "La eliminación se aplica al guardar los cambios.": "The profile is deleted when you save.",
    "Compartidos": "Shared parameters",
    "Radio mínimo de la máquina (m)": "Minimum turning radius (m)",
    "Ancho de trabajo (m)": "Working width (m)",
    "Distancia máx. entre vértices (m)": "Max. vertex spacing (m)",
    "Tolerancia de conexión (m)": "Connection tolerance (m)",
    "Radio de giro de la máquina (m)": "Machine turning radius (m)",
    "Concordancia mínima (m)": "Min. fillet radius (m)",
    "Concordancia máxima (m)": "Max. fillet radius (m)",
    "Seguridad de la línea guía (m)": "Guide line clearance (m)",
    "Seguridad máxima de la línea guía (m)": "Max. guide line clearance (m)",
    "Sin rango": "No range",
    "BOTA3 prueba márgenes mayores si queda un giro pendiente o un hueco de cobertura.":
        "BOTA3 tries more clearance if a turn is pending or a coverage gap remains.",
    "La seguridad máxima debe ser igual o mayor que la inicial, o cero para desactivar el rango.":
        "Set the maximum clearance at or above the initial clearance. Use zero to disable the range.",
    "Seguridad de la línea guía aplicada: {margin:.3f} m.": "Applied {margin:.3f} m of guide line clearance.",
    "Distancia mín. entre vértices (m)": "Min. vertex spacing (m)",
    "Se usa en BOTA3 y al verificar toda la maniobra. Con cero, se aplica solo el máximo.":
        "Applies in BOTA3 and when checking the whole turn. With zero, only the maximum applies.",
    "Guardar": "Save",
    "Nombre de la máquina": "Machine name",
    "Indica un nombre para el perfil.": "Enter a name for the profile.",
    "Ya existe un perfil con ese nombre.": "A profile with that name already exists.",
    "Renombrar perfil": "Rename profile",
    "Desde (°)": "From (°)",
    "Hasta (°)": "To (°)",
    "Radio (m)": "Radius (m)",
    "Añadir rango": "Add range",
    "Quitar rango": "Remove range",
    "Restablecer valores de BotaHelp": "Restore BotaHelp defaults",
    "Cada rango incluye el ángulo inicial y excluye el final, salvo 180°. "
    "Fuera de los rangos, QBotaHelp usa el radio mínimo de la máquina.":
        "Ranges include their lower bound and exclude their upper bound. An upper bound of 180° is inclusive. "
        "Outside these ranges, QBotaHelp uses the machine's minimum turning radius.",

    # Published results
    "QBotaHelp · Generar recorrido": "QBotaHelp · Generate route",
    "Números de pasada": "Pass numbers",
    "Saltos pendientes": "Pending transitions",
    "Recorrido": "Route",
    "Pasadas": "Passes",
    "Huecos de cobertura": "Coverage gaps",
    "Trazado existente": "Existing path",
    "QBotaHelp · Empalmes manuales": "QBotaHelp · Manual connections",
    "Añadir empalme QBotaHelp": "Add QBotaHelp connection",
    "Sin cabecera común": "No shared headland",
    "Conexión de cabecera ambigua": "More than one headland connection is possible",
    "El giro no cabe con estos parámetros": "The turn cannot fit with these settings",
    "El lazo no se puede apoyar en la cabecera con estos parámetros":
        "The loop cannot touch the headland with these settings",
    "El lazo no cabe junto a la cabecera con el radio de la máquina":
        "The loop cannot fit next to the headland with the machine's turning radius",
    "El recorte del lazo agota una de las pasadas": "The loop setback uses the entire length of one pass",
    "El redondeo de la cabecera no cabe con el radio mínimo y la tolerancia configurados":
        "The headland curve cannot fit with the selected minimum radius and tolerance",
    "El tipo o radio elegido para el empalme no cabe": "The selected connection type or radius cannot fit",
    "El giro sale del límite de circulación": "The turn extends beyond the travel boundary",
    "Los giros se superponen en la pasada": "The turns overlap on the pass",

    # Errors shown by the panel and the preferences dialog
    "Elige un CRS proyectado en metros.": "Choose a projected CRS that uses metres.",
    "Elige un CRS de trabajo proyectado en metros.": "Choose a projected working CRS that uses metres.",
    "La cabecera está cerrada. Usa una línea abierta.": "The headland is closed. Use an open line.",
    "Elige una pasada diferente de la cabecera.": "Choose a pass on a separate line from the headland.",
    "Marca al menos una pasada.": "Select at least one pass.",
    "Marca el extremo inicial de la primera pasada.": "Set the starting end of the first pass.",
    "La línea contiene una coordenada inválida.": "The line contains an invalid coordinate.",
    "La línea debe tener al menos dos vértices distintos.": "The line needs at least two distinct vertices.",
    "Cada N requiere un entero positivo.": "Enter a positive whole number for Every N.",
    "Cada rango debe tener ángulos entre 0° y 180°, un inicio menor que el fin y un radio positivo.":
        "For each range, enter angles between 0° and 180° with From below To, and a positive radius.",
    "Los rangos de ángulo no pueden superponerse.": "Angle ranges cannot overlap.",
    "Indica un radio mínimo positivo y una tolerancia válida.": "Enter a positive minimum radius and a valid tolerance.",
    "Elige el modo Simple, BOTA o Lazo-Lámpara.": "Choose Simple, BOTA or Bulb loop mode.",
    "La distancia máxima entre vértices debe ser positiva.": "Enter a positive maximum vertex spacing.",
    "La distancia mínima entre vértices debe estar entre cero y la máxima.":
        "Set the minimum vertex spacing between zero and the maximum.",
    "La seguridad de la línea guía debe ser mayor o igual a cero.": "Set guide line clearance to zero or higher.",
    "El recorte A debe ser positivo o cero.": "Set setback A to zero or higher.",
    "Las aberturas deben ser mayores o iguales a cero.": "Set both openings to zero or higher.",
    "BOTA requiere un ancho positivo y radios válidos, iguales o mayores al mínimo.":
        "BOTA needs a positive working width and valid radii at or above the machine minimum.",
    "El máximo de concordancia debe ser igual o mayor al mínimo.":
        "Set the maximum fillet radius at or above the minimum.",
    "Tipo de empalme inválido.": "Invalid connection type.",
    "Los radios de cada empalme deben respetar el mínimo de la máquina.":
        "Set each connection radius at or above the machine minimum.",
    "No se pudo calcular el cruce de la cabecera con la pasada.":
        "Could not calculate the intersection of the headland and the pass.",
    "La cabecera y la pasada se superponen. Elige dos tramos con un cruce definido.":
        "The headland and the pass overlap. Choose two segments that intersect at one point.",
    "La pasada debe tocar la cabecera dentro de la tolerancia configurada.":
        "The pass must meet the headland within the connection tolerance.",
    "El empalme no cabe en los tramos elegidos con los parámetros de la máquina.":
        "The connection cannot fit on the selected segments with the current machine settings.",
    "Los ajustes por empalme se aplican en Simple y BOTA.": "Connection adjustments apply in Simple and BOTA modes.",
    "Selecciona al menos una pasada.": "Select at least one pass.",
    "El salto ajustado ya no pertenece al recorrido.": "The adjusted transition is no longer part of the route.",
    "El polígono seleccionado tiene una geometría inválida.": "The selected polygon has invalid geometry.",
    "La capa de {label} ya no está en el proyecto.": "The layer for {label} is no longer in the project.",
    "La geometría de {label} ya no está disponible.": "The geometry for {label} is no longer available.",
    "El tramo de {label} ya no existe.": "The segment for {label} no longer exists.",
    "El tramo de {label} cambió. Vuelve a seleccionarlo.": "The segment for {label} changed. Select it again.",
    "No se pudo reproyectar {label}.": "Could not reproject {label}.",
    "el arrastre": "the drag",
    "No se pudo seleccionar sobre {layer}.": "Could not select lines on {layer}.",
    "No se pudo localizar el contacto con las cabeceras seleccionadas.":
        "Could not find where the pass meets the selected headlands.",
    "No se pudo delimitar la pasada en la cabecera.": "Could not trim the pass at the headland.",
    "No se pudo leer el polígono seleccionado.": "Could not read the selected polygon.",
    "No se pudo crear la capa {name}.": "Could not create the {name} layer.",
    "No se pudieron crear los campos de {name}.": "Could not create the fields for {name}.",
    "No se pudieron escribir los resultados de {name}.": "Could not write results to {name}.",
    "No se pudo agregar el empalme a la capa manual.": "Could not add the connection to the manual connections layer.",
    "tramo {number}": "segment {number}",
    "Verificar y ajustar vértices": "Check and adjust vertices",
    "Revisa la distancia entre vértices de cada maniobra generada.":
        "Checks the distance between vertices in each generated turn.",
    "Dist. máx. entre vértices del arco de giro (m)": "Max. vertex spacing on main arc (m)",
    "Dist. máx. entre vértices de la concordancia (m)": "Max. vertex spacing on fillet (m)",
    "Usar máximo compartido": "Use shared maximum",
    "Las distancias máximas de los arcos deben ser positivas o usar el máximo compartido.":
        "Enter a positive maximum vertex spacing for each arc or use the shared maximum.",
    "La distancia máxima por rango debe ser positiva o usar el máximo compartido.":
        "Enter a positive maximum vertex spacing for the range or use the shared maximum.",
    "Separación menor que la mínima": "Spacing below minimum",
    "Separación mayor que la máxima": "Spacing above maximum",
    "El ajuste sale del límite de circulación": "The adjustment extends beyond the travel boundary",
    "El ajuste introduce un cruce en la maniobra": "The adjustment creates a crossing in the turn",
    "El ajuste pierde el apoyo en la cabecera": "The adjustment breaks contact with the headland",
    "El ajuste supera la tolerancia de la cabecera": "The adjustment exceeds the headland tolerance",
    "El ajuste aumenta el hueco de cobertura": "The adjustment increases the coverage gap",
    "Maniobras con excepciones de vértices ({count}). Consulta la capa Maniobras.":
        "Check the Turns layer for vertex spacing exceptions ({count} turns affected).",
}

FIELD_ALIASES = {
    "vertices_fuera_rango": "Vertex spacings out of range",
    "motivo_vertices": "Vertex spacing notes",
    "recorte_salida_m": "Departure setback (m)",
    "detalle": "Details",
    "ajuste_cabecera_m": "Headland adjustment (m)",
    "angulo": "Angle (°)",
    "angulo_entrada": "Entry angle (°)",
    "angulo_salida": "Exit angle (°)",
    "area_m2": "Area (m²)",
    "cabeceras": "Headlands",
    "cobertura_pct": "Coverage (%)",
    "concord_entrada_m": "Entry fillet radius (m)",
    "concord_salida_m": "Exit fillet radius (m)",
    "concordancia_m": "Fillet radius (m)",
    "der_lograda_m": "Actual right opening (m)",
    "der_pedida_m": "Requested right opening (m)",
    "desde": "From pass",
    "entrada_lograda_m": "Actual headland entry opening (m)",
    "entrada_pedida_m": "Requested headland entry opening (m)",
    "hasta": "To pass",
    "hueco_m2": "Uncovered area (m²)",
    "invertida": "Reversed",
    "izq_lograda_m": "Actual left opening (m)",
    "izq_pedida_m": "Requested left opening (m)",
    "longitud_m": "Length (m)",
    "maquina": "Machine",
    "motivo": "Reason",
    "numero": "Number",
    "orden": "Order",
    "origen": "Source",
    "pasada": "Pass",
    "radio_bota_m": "BOTA3 radius (m)",
    "radio_central_m": "Central radius (m)",
    "radio_concord_m": "Fillet radius (m)",
    "radio_fijo": "BOTA3 radius towards the headland (m)",
    "radio_variable": "BOTA3 radius away from the headland (m)",
    "recorte_a_m": "Setback A (m)",
    "recorte_entrada_m": "Arrival setback (m)",
    "recta_entrada_m": "Entry straight length (m)",
    "recta_salida_m": "Exit straight length (m)",
    "seguridad_salida_m": "Exit guide line clearance (m)",
    "seguridad_entrada_m": "Entry guide line clearance (m)",
    "referencia_abertura": "Opening reference",
    "salida_lograda_m": "Actual headland exit opening (m)",
    "salida_pedida_m": "Requested headland exit opening (m)",
    "sentido": "Direction",
    "tipo": "Type",
    "tipo_entrada": "Entry connection type",
    "tipo_salida": "Exit connection type",
    "ubicacion_lazo": "Loop position",
}
