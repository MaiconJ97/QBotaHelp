# QBotaHelp

QBotaHelp es un complemento Python para QGIS 4.2. Genera y revisa recorridos de maquinaria a partir de pasadas y cabeceras seleccionadas en el mapa. Las pruebas se ejecutan con QGIS 4.2.3 en Windows.

## Redacción

Usa la skill humanizer para revisar los textos de QBotaHelp en el idioma de sus lectores. Escribe de forma directa y conserva los términos de campo, los nombres de controles, las cifras y los enlaces.

El menú de la bandera permite elegir español, portugués de Brasil o inglés. Para los textos nuevos de la interfaz, pasa el original en español por `tr()` y añade las traducciones en `qbotahelp/pt_br.py` y `qbotahelp/en.py`. Usa los datos de los selectores para decidir el modo de maniobra. Las capas publicadas muestran nombres y alias en el idioma elegido, con los mismos identificadores de campo.

## Selección y recorrido

- En el panel, abre **Configurar parámetros** desde **Preferencias**. Las pestañas siguen el orden de BOTAC para los controles que usa QBotaHelp. Primero aparecen los parámetros compartidos, luego BOTA3 y BOTAFILLET. El modo de maniobra y la selección del mapa quedan en el panel.
- En **Configurar parámetros** se crean, editan, renombran y eliminan perfiles de máquina. Cada perfil guarda los parámetros de las tres pestañas en el perfil de usuario de QGIS. El selector **Máquina** del panel activa un perfil y su nombre identifica los recorridos nuevos. Una instalación nueva incluye **PV CaseIH 30M** como perfil activo y los perfiles **PV John Deere 36,576M** y **PV John Deere 30M**. Las actualizaciones conservan los perfiles guardados e incorporan una sola vez los nuevos perfiles incluidos. La tabla BOTAFILLET de versiones anteriores se recupera en **Máquina 1**.
- Cada cabecera es una línea abierta. **Marcar cabeceras** rechaza las líneas cerradas y muestra un aviso.
- El usuario marca las cabeceras y después las pasadas en el orden de trabajo. La selección depende de la geometría elegida, sea cual sea el nombre de la capa. Las pasadas pueden pertenecer a distintas capas o ser tramos de una misma polilínea.
- QBotaHelp conserva el punto elegido en cada pasada y vuelve a delimitar el tramo si cambia la selección de cabeceras. Usa el cruce real como extremo de la pasada y conserva el extremo original cuando ya termina dentro de la tolerancia. Un tramo que solo pasa cerca de la cabecera sigue siendo parte de la pasada. Si la línea coincide con la cabecera o vuelve en sentido contrario dentro de la tolerancia, el cálculo conserva el tramo necesario para comprobar si puede reutilizar el giro dibujado.
- Cada clic agrega una pasada. La secuencia `1 → 6 → 1 → 2` contiene cuatro pasadas. La línea 1 puede tener un sentido y unos empalmes distintos en cada aparición. Los números del mapa deben coincidir con los de la lista. Si una línea se repite, su etiqueta reúne los números correspondientes.
- En **Marcar pasadas**, un arrastre con el botón izquierdo agrega las pasadas que cruza en el orden del trazo. Cada pasada se agrega una sola vez por arrastre. El usuario puede incorporarla otra vez con otro arrastre o clic.
- **Orden de pasadas** muestra el orden aplicado en el mapa antes de generar. **1-3-5-2-4** opera en bloques de hasta cinco pasadas y **Cada N** recorre primero cada grupo separado por N posiciones. Ambos patrones conservan todas las apariciones seleccionadas.
- El mapa muestra **Inicio propuesto** al seleccionar la primera pasada. El extremo se confirma con **Marcar inicio** y el marcador cambia a **Inicio**. QBotaHelp propone el sentido de las siguientes pasadas y permite invertirlo. Cada salto se evalúa entre el extremo de salida y el extremo de entrada previstos.
- **QBotaHelp manual** permite unir una cabecera con una sola pasada. Cada clic define el brazo que se conserva. Se puede invertir el sentido del recorrido y elegir **Automático**, **BOTAFILLET** o **BOTA3** para ese empalme. Los resultados se agregan a la capa editable **QBotaHelp · Empalmes manuales** con los radios aplicados. Las geometrías originales y la selección del recorrido se conservan.
- Un giro requiere una cabecera seleccionada que conecte ambos extremos. Se admite una cadena inequívoca de tramos unidos por sus extremos. Si falta cabecera, la conexión es ambigua o el giro es inviable, se omite ese giro y se registra el motivo. El cálculo continúa desde la siguiente pasada en su sentido previsto. La capa **Recorrido** queda cortada en ese salto.

## Geometría de las maniobras

- Cada maniobra tiene dos empalmes independientes. Uno une la pasada de salida con la cabecera y el otro une la cabecera con la pasada siguiente. El tramo entre ambos sigue la cabecera seleccionada.
- Calcula el ángulo interior entre los brazos que conserva el recorrido. Usa un CRS proyectado en metros y comprueba que la máquina avance hacia adelante, que las uniones sean tangentes y que se respete el radio mínimo. Los recortes de las maniobras contiguas deben caber en la pasada que comparten. Si el usuario selecciona un límite de circulación, comprueba el eje del giro contra ese polígono.
- Si los redondeos individuales de vértices cercanos de la cabecera se solapan, QBotaHelp prueba un arco tangente común para ese grupo. El arco respeta el radio mínimo de la máquina y la tolerancia de la cabecera en ambos sentidos.
- **Compartidos** fija el máximo general entre vértices. Cada franja de BOTAFILLET y cada arco de BOTA3 pueden fijar su propio máximo. El valor cero en un arco indica que usa el máximo compartido. La casilla **Verificar y ajustar vértices** aplica el menor de los dos máximos en cada arco y el compartido en el resto del giro.
- La separación mínima de **Compartidos** se usa en BOTA3 y al verificar toda la maniobra. Se mide sobre los segmentos publicados en QGIS y se aplica según el espacio disponible entre los puntos fijos. En BOTA3, el margen de seguridad se suma a la mitad del ancho de la máquina al calcular el desfase de la línea guía.
- **Lazo-Lámpara** (`Lazo` en el código) usa la cabecera común y recorta las pasadas para unirlas por tangencia. El primer arco se abre hacia afuera de la pasada que llega a la cabecera. La abertura **Al entrar en la cabecera** corresponde a esa pasada. **Al salir de la cabecera** corresponde a la pasada siguiente. El cálculo asigna las dos aberturas según el sentido de cada giro. **Maniobras** guarda las aberturas pedidas y logradas, el recorte y el radio central. Su criterio de aceptación es geométrico, igual que en **Simple**.
- El panel se abre en modo **BOTA**. En el modo Lazo-Lámpara muestra **Ubicación del lazo** y **Recta antes y después**. La sección **Avanzado**, cerrada al inicio, contiene la forma del giro, el recorte y las aberturas. La forma y la abertura empiezan en **Automática**. Sus valores se aplican también con la sección cerrada, y el título cambia a **Avanzado (modificado)** si alguno difiere del inicial.
- **Forma del giro** ofrece **Automática**, **U** y **Lazo-Lámpara** (`loop_shape`). La U gira hacia un solo lado y, con pasadas paralelas, requiere una separación de al menos dos radios. **Automática** prueba primero la U y usa el lazo si no cabe. Si se elige **U** y no cabe, el salto queda pendiente. Las aberturas solo se aplican al lazo.
- **Recta antes y después** (`loop_straight`) reserva un tramo para levantar, alinear y bajar la sembradora. Con **Final de las pasadas**, la recta prolonga la pasada hacia afuera. Con **Sobre la cabecera**, ocupa el final de la pasada y aumenta el recorte publicado.
- Con **Sobre la cabecera**, cada pasada tiene su propio recorte. La U y el lazo con abertura automática eligen el menor recorte total, sumando las dos pasadas, que cabe dentro de la cabecera. El lazo evita los arcos más cortos que la distancia mínima entre vértices.
- El recorte no tiene un máximo configurable. La búsqueda llega hasta el desfase entre los extremos de las dos pasadas más `Settings.long_cut`, que son cuatro radios de giro más el ancho de trabajo. Si el borde forma menos de 12° con las pasadas (`PARALLEL_ANGLE`), el desfase no se suma y el salto puede quedar pendiente con el motivo `borde_paralelo`. Un giro que recorta más que `long_cut` se publica en la capa **Recortes largos**.
- Con **Sobre la cabecera** y forma **Automática** o **U**, el cálculo prueba primero un giro que entra tangente a la cabecera, sigue su trazado y sale tangente, con el radio de la máquina en los dos empalmes (`_turn_along_headland`). **Maniobras** lo publica como **Sigue la cabecera**. Si no cabe, o si seguirla da un rodeo de más de 1,5 veces el giro directo y este no tiene un recorte largo, usa la U o el lazo apoyados en la cabecera, que solo la tocan en su punto de contacto. Con forma **U** y el borde casi paralelo a las pasadas no se sigue la cabecera.
- En **Simple**, la casilla **Usar U o lazo si no cabe** (`turn_fallback`) prueba la U y después el lazo sobre la cabecera en los saltos pendientes, salvo los que tienen un ajuste por empalme. Un giro Simple necesita al menos dos radios entre pasadas paralelas, con cualquier ángulo de la cabecera.
- Los giros sobre la cabecera tampoco pueden cruzar las otras cabeceras seleccionadas que estén cerca.
- La **Ubicación del lazo** puede ser **Final de las pasadas** o **Sobre la cabecera**. La primera aplica el recorte A indicado. La segunda usa A como mínimo y puede incrementarlo para apoyar la cabeza del lazo en la cabecera seleccionada. **Maniobras** guarda la ubicación y el recorte aplicado.
- Con **Sobre la cabecera**, el cálculo prueba primero una cabeza circular apoyada en la cabecera. Busca por separado el arco tangente a cada pasada, según su dirección en el punto de unión y el radio mínimo de la máquina. Los recortes pueden ser distintos.
- La abertura **Desde las pasadas** mide cuánto sobresale el lazo perpendicularmente a cada pasada, según su dirección en la tangencia. Con pasadas paralelas a 30 m, pedir 5 m y 10 m produce un ancho total de 45 m si la geometría lo permite. **Desde el eje de salida** mide ambas aberturas desde el eje de la pasada de salida. Las medidas pedidas y logradas se publican en la misma referencia.
- Con **Sobre la cabecera** y **Desde las pasadas**, QBotaHelp afina el círculo y da preferencia a la unión directa de los tres arcos cuando respeta las dos aberturas. El lazo se abre hacia afuera de cada pasada y vuelve por tangencia.
- Con **Sobre la cabecera** y abertura **Desde las pasadas**, si los tramos son paralelos, QBotaHelp prueba tangencias independientes para incorporar antes la máquina a la siguiente pasada, con el radio mínimo y la abertura configurada. **Maniobras** publica el recorte de salida en `recorte_a_m` y el de entrada en `recorte_entrada_m`.
- Con **Sobre la cabecera** y abertura **Desde el eje de salida**, QBotaHelp prueba unir directamente los arcos a las dos pasadas. Usa la variante más corta que conserva el apoyo en la cabecera, el radio mínimo y la precisión de la abertura alcanzable.
- **BOTAFILLET** es el primer intento automático. Las franjas angulares predeterminadas provienen de BotaHelp. La pestaña **BOTAFILLET** de **Configurar parámetros** permite editar el ángulo, el radio y la distancia máxima de cada franja. Fuera de las franjas, o si el radio angular no cabe, se prueba el radio mínimo de la máquina con la distancia compartida. En **Simple** también se prueba el radio mínimo en los dos empalmes si cada uno cabe por separado pero no juntos.
- En **Simple**, si la búsqueda local de BOTAFILLET no encuentra un empalme, un ángulo agudo puede ampliar la búsqueda según el radio y la distancia estimada hasta la tangencia. Los puntos de empalme deben seguir dentro de los tramos seleccionados.
- **BOTA3** se evalúa después de BOTAFILLET. Si hay un giro normal viable, prueba BOTA3 solo en el extremo con un hueco y conserva la variante que lo cierre sin abrir otro. Si el giro normal no cabe, BOTA3 también puede aportar una conexión viable. La cobertura que quede pendiente se informa en el resultado.
- BOTA3 usa el cruce de los desfases de las curvas reales de la cabecera y la guía. Una recta une por tangencia el arco principal y el arco de concordancia. El cálculo prueba primero 10 m, conserva las longitudes intermedias que caben en el intervalo según el radio principal y prueba 1 m al final. El alcance exterior del arco principal es su radio más la mitad del ancho de trabajo.
- En **Configurar parámetros → BOTA3**, la **Seguridad máxima de la línea guía** permite probar márgenes mayores si el margen inicial deja un giro pendiente o un hueco de cobertura. El valor cero deja el rango desactivado. El rango se usa para construir candidatos con los radios configurados. El recorrido solo acepta un ajuste que cubra la franja evaluada y conserve la cobertura de los giros vecinos. **Maniobras** guarda el margen aplicado en cada empalme BOTA3.
- Si ningún giro BOTA encaja porque falta espacio para redondear la cabecera, prueba desplazar la tangencia del arco principal sobre el mismo segmento. El desplazamiento se limita a la tolerancia configurada y a la holgura de BOTA3. Conserva los radios y solo acepta la variante si conecta con las otras maniobras, cumple el límite de circulación y cierra la cobertura evaluada. La capa **Maniobras** registra las rectas intermedias y el desplazamiento máximo de la tangencia.
- BOTA3 usa el **Radio de giro de la máquina** para el arco principal en ambos sentidos. Para el arco que enlaza con la pasada, prueba valores entre **Concordancia mínima** y **Concordancia máxima**. Entre las variantes que cumplen la geometría y la cobertura se prefiere la recta más larga. Para la misma longitud, se prefiere el radio de concordancia mayor. Los atributos de la maniobra guardan los radios aplicados.
- El usuario puede elegir **Automático**, **BOTAFILLET** o **BOTA3** por empalme. El radio de entrada o de salida de la cabecera fija el empalme de BOTAFILLET o el arco principal de BOTA3, según el método aplicado. Si elige BOTA3, puede fijar aparte el radio de concordancia. Si el ajuste pedido no cabe, regístralo como inviable. Conserva su asociación con las dos apariciones del salto al editar la secuencia.

QBotaHelp adapta las rutinas `BOTA3` y `BOTAFILLET` de `bota_help.lsp` al encadenamiento de pasadas en QGIS. Consulta esas rutinas al modificar la geometría. El paquete incluye la [licencia de BotaHelp](qbotahelp/BOTAHELP-LICENSE.txt). [Proyecto BotaHelp](https://github.com/MaiconJ97/BotaHelp)

## Cobertura y publicación

- La cabecera se considera cubierta por una pasada propia con el ancho de trabajo configurado. Evalúa la franja de cada pasada conectada que queda fuera de esa cobertura, cerca de su empalme. Un polígono de recorte opcional puede limitar la superficie evaluada.
- Calcula los huecos sobre la huella del recorrido resultante, con las pasadas recortadas y las maniobras válidas. Mide y registra los huecos por salto y por pasada. Un porcentaje completo se refiere a la cobertura geométrica de esas franjas.
- Cada generación crea un grupo nuevo de capas temporales, incluso para la misma máquina. Conserva los grupos anteriores y lee las capas de entrada sin modificarlas. El grupo contiene **Recorrido**, **Pasadas**, **Maniobras**, **Saltos pendientes** y **Números de pasada**. Si hay recortes largos, agrega **Recortes largos**. Cuando se evalúa cobertura, también contiene **Huecos de cobertura**.
- **Recorrido** es editable en QGIS. Tras una edición manual, las capas de detalle y de cobertura siguen mostrando el cálculo original.

## Código

| Archivo | Responsabilidad |
| --- | --- |
| [qbotahelp/plugin.py](qbotahelp/plugin.py) | Panel de QGIS, clics en el mapa, secuencia y ajustes por empalme. |
| [qbotahelp/preferences.py](qbotahelp/preferences.py) | Gestión de perfiles y edición de parámetros compartidos, BOTA3 y BOTAFILLET. |
| [qbotahelp/profiles.py](qbotahelp/profiles.py) | Guardado y recuperación de perfiles de máquina en QGIS. |
| [qbotahelp/fillet_config.py](qbotahelp/fillet_config.py) | Editor de ángulos, radios y distancias de BOTAFILLET. |
| [qbotahelp/planner.py](qbotahelp/planner.py) | Sentidos, candidatos de giro, selección de radios, recortes y cobertura. |
| [qbotahelp/turns.py](qbotahelp/turns.py) | Geometría de BOTAFILLET y BOTA3. |
| [qbotahelp/loop.py](qbotahelp/loop.py) | Geometría del lazo y apoyo de su arco central en la cabecera. |
| [qbotahelp/geometry.py](qbotahelp/geometry.py) y [qbotahelp/headlands.py](qbotahelp/headlands.py) | Geometría plana y búsqueda de cabeceras comunes. |
| [qbotahelp/qgis_io.py](qbotahelp/qgis_io.py) | Lectura de geometrías, tarea de cálculo y publicación de capas. |
| [qbotahelp/labels.py](qbotahelp/labels.py) | Etiquetas durante la selección y numeración de las capas publicadas. |
| [qbotahelp/metadata.txt](qbotahelp/metadata.txt) | Metadatos y versión del complemento. |

### Flujo del cálculo

1. `Panel` resuelve las referencias seleccionadas en el CRS de trabajo y reúne las apariciones de las pasadas en su orden de trabajo. Cada `Passage` conserva su propia orientación y, cuando corresponde, el intervalo de la geometría de origen.
2. `GenerationTask` ejecuta `generate()` en segundo plano. Recibe los datos de la selección y reconstruye a partir de WKB los polígonos opcionales de circulación y cobertura. El motor orienta las pasadas, resuelve la cabecera de cada salto y elige giros compatibles con los recortes de las pasadas vecinas.
3. `_finalize_vertices()` prepara los puntos que se publicarán. Los candidatos conservan sus arcos analíticos en `vertex_arcs`. Con la verificación activada, el remuestreo fija los extremos, las tangencias de los arcos principales, los quiebres y los puntos de apoyo. `merge_vertices()` trata como una sola trayectoria los tramos rectos y los redondeos individuales de la cabecera que conservan holgura de tolerancia. Los vértices nuevos quedan sobre el trazado calculado y cada cuerda se aparta como máximo 5 cm (`MERGE_TOLERANCE`), o menos si la tolerancia de la cabecera deja menos holgura. `collapse_contacts()` une los contactos separados por menos de 1 cm (`ARC_TOLERANCE`), que también es la precisión de muestreo de los arcos. Con un mínimo de cero se conservan los vértices interiores. Para los giros reutilizados trabaja sobre la polilínea original y solo redistribuye puntos en tramos colineales. Si el mínimo no cabe, el máximo y la precisión geométrica tienen prioridad. Si la nueva polilínea falla una comprobación geométrica o de cobertura, se usa la geometría válida anterior y se registra el motivo.
4. El motor mide la cobertura sobre los giros definitivos. En el hilo principal, `publish()` reúne las capas temporales. **Maniobras** y **Recorrido** comparten los puntos finales de cada giro. `vertices_fuera_rango` cuenta las separaciones fuera de rango y `motivo_vertices` registra las observaciones. Ambos campos quedan vacíos cuando la verificación está desactivada.

`Result.pending` explica cada salto sin giro con las maniobras probadas y sus medidas. `log_result()` escribe un aviso por salto en el registro de QGIS, pestaña **QBotaHelp**, con las coordenadas, el motivo y qué cambiar. El campo `detalle` de **Saltos pendientes** guarda la misma explicación.

`Result.geometries` sigue el índice de las pasadas. `Result.maneuvers` y `Result.reasons` siguen el índice de los saltos. El salto `i` conecta las pasadas `i` e `i + 1`. `route_sections()` abre una sección nueva cuando falta un giro.

### Compatibilidad de perfiles

`profiles.py` guarda los parámetros de máquina en `iturn/machines` del perfil de usuario de QGIS. El modo, las opciones de lazo y la casilla de verificación pertenecen al cálculo actual. Si un perfil guardó dos separaciones mínimas, la lectura conserva el mínimo compartido cuando es válido. Las marcas de incorporación evitan volver a agregar un perfil incluido que el usuario eliminó y guardó.

## Verificación y distribución

Desde la raíz del proyecto, ejecuta las pruebas con el Python de QGIS. Ajusta la ruta a la instalación local si corresponde.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& 'C:/Program Files/QGIS 4.2.3/bin/python-qgis.bat' -m unittest discover -s tests -v
ruff check --no-cache qbotahelp tests
```

- Al cambiar el motor, comprueba en [tests/test_planner.py](tests/test_planner.py) las tangencias, los radios, los giros en vértices, las pasadas repetidas y los saltos pendientes.
- Al cambiar el flujo de QGIS, comprueba en [tests/test_plugin.py](tests/test_plugin.py) la selección por clic, los ajustes por empalme, la conservación de grupos y la numeración renderizada.
- Para cambios de cobertura, compara la geometría de los huecos de la misma selección antes y después. `PulverizacaoFinal.dwg` es una referencia real para comprobar cabeceras curvas y el salto entre las pasadas 7 y 8 de la selección de 13 pasadas.
- Para distribuir una versión, empaqueta el directorio `qbotahelp/` como raíz del ZIP `QBotaHelp-<versión>.zip` e incluye `qbotahelp/metadata.txt` y `qbotahelp/__init__.py`. Copia la [licencia MIT de QBotaHelp](LICENSE) como `qbotahelp/LICENSE` dentro del ZIP e incluye el aviso de BotaHelp. Excluye cachés de Python y archivos de prueba. Comprueba que QGIS cargue el complemento desde el ZIP generado.
