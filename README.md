# QBotaHelp

Español | [English](README.en.md) | [Português (Brasil)](README.pt-BR.md)

QBotaHelp es la adaptación a QGIS de BotaHelp, un proyecto para AutoCAD y Civil 3D. [Repositorio original de BotaHelp en GitHub](https://github.com/MaiconJ97/BotaHelp)

Marca las pasadas y las cabeceras en el mapa. QBotaHelp genera un recorrido editable para la máquina y, en modo BOTA, calcula la cobertura alrededor de los giros.

## Maniobras

| Modo | Qué genera |
| --- | --- |
| **Simple** | Giros tangentes sobre la cabecera con el radio mínimo y los radios de concordancia del perfil. Si no cabe, puede usar la U o el lazo. |
| **BOTA · Buscar cobertura total** | Busca cubrir el 100 % de la zona de cada giro. Prueba BOTAFILLET primero y recurre a BOTA3 si hace falta. El resultado muestra los huecos que quedan. |
| **Lazo-Lámpara** | Desplaza el giro hacia un lado y lo empalma por tangencia con las pasadas. En **Sobre la cabecera**, coloca el círculo primero y busca por separado cada empalme. Puedes ajustar las aberturas al entrar y al salir de la cabecera, o partir de los extremos de las pasadas. En **Avanzado → Forma del giro** puedes elegir la U, el lazo o la opción automática, que usa la U cuando cabe entre las pasadas. También puedes agregar una recta antes y después del giro para alinear la sembradora. Sobre la cabecera busca el menor recorte posible, y la U entra tangente a la cabecera y sigue su trazado. |

**QBotaHelp manual** conecta una sola pasada con la cabecera mediante **Giro simple** (`BOTAFILLET`) o **BOTA** (`BOTA3`).

### Perfiles incluidos

QBotaHelp incluye perfiles de máquina con parámetros precargados. En **Preferencias → Configurar parámetros** puedes ajustar los radios, el ancho de trabajo y la distancia entre vértices, o crear tus propios perfiles.

## Instalación

Requiere **QGIS 4.2 o posterior**. El complemento se verificó con QGIS 4.2.3 en Windows.

1. Descarga `QBotaHelp-<versión>.zip` desde **Releases** en GitHub.
2. En QGIS, abre **Complementos → Administrar e instalar complementos → Instalar a partir de ZIP**.
3. Selecciona el ZIP y abre **Vectorial → QBotaHelp → QBotaHelp**.

Abre el selector con la bandera en **Preferencias** para elegir español, portugués de Brasil o inglés. QBotaHelp recuerda el idioma en el perfil de QGIS.

## Generar un recorrido

1. Abre un proyecto con líneas de pasadas y cabeceras. Usa un CRS proyectado en metros. Puedes elegir las líneas en cualquier capa vectorial de líneas, independientemente de su nombre.
2. Pulsa **Marcar cabeceras** y selecciona las líneas sobre las que se puede girar. Cada cabecera debe ser una línea abierta.
3. Pulsa **Marcar pasadas** y selecciona las líneas en el orden de trabajo. Puedes arrastrar el ratón para seleccionar varias líneas y volver a elegir una pasada si la máquina debe recorrerla otra vez.
4. Revisa la numeración y el sentido propuesto. Usa **Marcar inicio** para elegir el extremo inicial.
5. Elige el perfil de máquina y el modo. Pulsa **Generar recorrido**.

En **Ajustar empalmes**, puedes elegir el radio de entrada y el de salida de la cabecera para el giro seleccionado. En **Giro simple** (`BOTAFILLET`) es el radio del empalme. En **BOTA** (`BOTA3`) es el radio del arco principal, y la concordancia tiene su propio campo.

QGIS agrupa el recorrido editable, las pasadas numeradas y las maniobras en capas temporales. Si falta una cabecera común o el giro no cabe, QBotaHelp registra el motivo en **Saltos pendientes** y continúa desde la siguiente pasada. Para conservar las capas, expórtalas a un GeoPackage.

## Desarrollo

Consulta [agent.md](agent.md) para conocer la estructura del código, las pruebas con Python de QGIS y el formato del ZIP de instalación.

## Licencia

QBotaHelp se distribuye bajo la licencia MIT. [Licencia de QBotaHelp](LICENSE)

Los métodos `BOTAFILLET` y `BOTA3` provienen de BotaHelp, el proyecto original para AutoCAD y Civil 3D. En las opciones de empalme de QBotaHelp aparecen como **Giro simple** y **BOTA**. El paquete conserva el aviso MIT del proyecto original. [Aviso de licencia de BotaHelp](qbotahelp/BOTAHELP-LICENSE.txt)
