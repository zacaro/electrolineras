# Electrolineras España (RIPREE) para Home Assistant

[![hacs](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Tests](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml)
[![Validate](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml)

🇪🇸 Español · [🇬🇧 English](README.en.md) · [🇵🇹 Português](README.pt.md)

Encuentra la **mejor electrolinera de España** según tus criterios (cerca de ti o a lo largo de una ruta), con datos
oficiales del **RIPREE** (Registro de Instalaciones de Puntos de Recarga Eléctrica, MITERD) enriquecidos con
**Open Charge Map**. Los mejores resultados aparecen como destinos navegables en la app de Home Assistant para
**Android Auto**, con el precio del kWh.

> Estado: `0.1.0`, primera versión funcional ([cambios](CHANGELOG.md)). Qué aporta cada fuente: [docs/data-sources.es.md](docs/data-sources.es.md).

## Cómo funciona

- El registro RIPREE (unas 10 000 estaciones y 36 000 puntos de recarga) se descarga una vez al día del Punto de Acceso
  Nacional de la DGT y se guarda en caché. Incluye ubicación, operador, tipos de conector, potencia y horario,
  **pero no precio ni disponibilidad en tiempo real**.
- Opcionalmente, una [clave API gratuita de Open Charge Map](https://openchargemap.org/site/develop/api) añade la
  detección de estaciones fuera de servicio y el texto de la tarifa (se convierte a €/kWh cuando es posible).
- También puedes indicar **precios por operador** (`Iberdrola = 0.45`), que tienen prioridad sobre cualquier otro precio.
- Cada *búsqueda* ordena las estaciones alrededor de una entidad (zona, persona o rastreador) y se actualiza cuando esta se mueve.

## Instalación (HACS)

[![Abrir tu Home Assistant e instalar este repositorio desde HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=zacaro&repository=electrolineras&category=integration)

El botón abre tu Home Assistant (la primera vez te pide la URL de tu instancia) y te lleva a este repositorio en HACS. O bien, a mano:

1. HACS → Integraciones → ⋮ → Repositorios personalizados → añade `https://github.com/zacaro/electrolineras` como *Integración*.
2. Instala **Electrolineras España (RIPREE)** y reinicia Home Assistant.
3. Ajustes → Dispositivos y servicios → Añadir integración → **Electrolineras España (RIPREE)**, o directamente con este botón:
   [![Añadir la integración a tu Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ripree)
   El primer arranque descarga el registro (~3 MB).

## Configuración

Añade búsquedas desde la página de la integración (**Añadir búsqueda**). Cada una tiene:

| Opción | Descripción |
|---|---|
| Origen | `zone`, `person`, `device_tracker` o `sensor` con coordenadas |
| Radio | Radio de búsqueda en km |
| Potencia mínima / conectores / puntos mínimos | Filtros duros (Tipo 2, CCS2, CHAdeMO…) |
| Solo 24h / solo abiertas ahora | Filtros de horario |
| Solo operativas / solo públicas | Usan el estado y el tipo de uso de Open Charge Map: «operativas» exige que OCM confirme que funciona (sin clave de OCM no habrá resultados); «públicas» descarta las que OCM marque como privadas. RIPREE no informa del tipo de acceso |
| Solo con precio conocido | Descarta las que no tengan precio (de OCM o de tus precios por operador) |
| Solo con pago directo | Solo estaciones que RIPREE indica que aceptan tarjeta bancaria o NFC, sin app ni tarjeta RFID. Si RIPREE no informa del método, se descarta |
| Precio máximo | Solo se aplica cuando el precio es conocido |
| Qué priorizar | Equilibrado, más cercana, más barata o más rápida (pesos de la puntuación) |
| Número de sensores | Cuántos sensores de «mejor estación» crear (1–9) |

Opciones de la integración: clave API de Open Charge Map y precios por operador (uno por línea, `operador = €/kWh`; el
operador puede ser el código RIPREE, como `ES*TSL`, o parte de su nombre).

## Entidades

Por cada búsqueda:

- `sensor.<nombre>_1 … _N`: las N mejores estaciones. Estado = precio en €/kWh (desconocido si no hay precio).
  Los atributos incluyen `latitude`/`longitude`, operador, dirección, distancia, `max_power_kw`, `power_tier`, conectores,
  puntos, `open_now`, `price_source` y `score`. El `entity_id` se mantiene estable.
- `sensor.<nombre>_matching_stations`: número y lista de resultados (sin coordenadas).
- `geo_location.<nombre>_1 … _N`: un marcador por estación (estado = distancia en km), para el **mapa nativo** de HA.
- Diagnóstico: número de estaciones en el registro.

### Nombres e iconos en el coche

Android Auto **ordena las entidades alfabéticamente por nombre**, corta el nombre a unos 13 caracteres y muestra el
estado (el precio) debajo. Por eso el nombre es `posición - nombre de la estación` (p. ej. `1 - Mercado de abastos`):
la posición va primero para que el orden alfabético coincida con el ranking y para que salgan antes que otras
entidades. Si el nombre de RIPREE es solo un código, se usa la dirección. Por esto el máximo es de 9 sensores por
búsqueda (`10` se ordenaría antes que `2`).

La potencia la indica el icono, calculada con los conectores que hayas filtrado: menos de 22 kW
`battery-charging-low`, de 22 a 50 kW `battery-charging-medium` y 50 kW o más `battery-charging-high`. El color lo
decide la app del coche, no la integración.

### Enlaces y mapa

Cada estación incluye en sus atributos `maps_url` (Google Maps) y, si coincide con un punto de Open Charge Map,
`ocm_url`. HA no muestra los atributos como enlaces, pero puedes usarlos en una tarjeta Markdown:

```yaml
type: markdown
content: >
  {% for s in state_attr('sensor.casa_matching_stations', 'stations') %}
  - [{{ s.operator }} · {{ s.max_power_kw }} kW]({{ s.maps_url }})
    {%- if s.ocm_url %} ([OCM]({{ s.ocm_url }})){% endif %}
  {% endfor %}
```

Los marcadores `geo_location` salen solos en el panel **Mapa** de HA. Para una tarjeta de mapa propia usa
`geo_location_sources: [ripree]` o lista directamente los sensores (tienen `latitude`/`longitude`).

### Android Auto

La app de Home Assistant lista en su pantalla de navegación las entidades `sensor` con ubicación. Añade los sensores de
mejor estación como *favoritos de Android Auto* en la app y se ofrecerán como destino.

La integración te da la referencia para decidir: posición, icono, precio y distancia **en línea recta** desde tu origen.
La ruta y la distancia reales las calcula tu navegador (Waze, Google Maps…) cuando eliges la estación.

### Servicio `ripree.find_along_route`

Encuentra estaciones cerca de tu trayecto. Le das la ruta como una lista de puntos (`route`) o como `origin` y
`destination`, y devuelve las estaciones que quedan dentro de un desvío máximo (`max_detour_km`). Admite los mismos
filtros y devuelve `{results: [...]}` con `detour_km` y `route_position_km`.

Con `origin` y `destination` el trayecto de referencia es el tramo directo entre ambos, y los desvíos se miden en línea
recta: es una referencia para comparar y ordenar estaciones, y el navegador se encarga del camino exacto. Si conoces el
recorrido, pásalo en `route` con los puntos que quieras.

Ejemplo:

```yaml
action: ripree.find_along_route
data:
  origin: person.yo
  destination: zone.casa
  max_detour_km: 5
  min_power_kw: 50
  connectors: [ccs2]
response_variable: estaciones
```

## Avisos y diagnósticos

- **Clave de Open Charge Map rechazada:** Home Assistant abre un flujo de reautenticación para introducir una clave nueva.
  Mientras tanto la búsqueda sigue con los datos de RIPREE y no se reintenta con la clave mala.
- **Registro desactualizado:** si el registro RIPREE lleva más de 3 días sin actualizarse, aparece un aviso en
  *Ajustes → Sistema → Reparaciones*. Se descarga cada 24 h y se borra solo cuando vuelve a actualizarse.
- **Origen sin ubicación:** si la entidad de origen de una búsqueda no tiene coordenadas durante unos 45 minutos, también
  aparece un aviso con su nombre.
- **Diagnósticos:** en la página de la integración, *Descargar diagnósticos* incluye el estado del registro, los criterios y
  los resultados de cada búsqueda. La clave de OCM y la ubicación del origen se ocultan.

## Traducciones

Español, inglés y portugués.

## Aviso

- Proyecto no oficial: no está afiliado ni respaldado por el MITERD, la DGT ni Open Charge Map.
- Parte del código y de la documentación se ha desarrollado con ayuda de herramientas de IA, y ha sido revisado y probado por el autor.
- Los datos de RIPREE y de Open Charge Map pueden estar desactualizados o ser incorrectos (estado, precio, acceso). Los precios por operador los introduces tú.
- No manipules la pantalla del coche mientras conduces.
- El software se ofrece «tal cual», sin garantías (véase la [licencia MIT](LICENSE)).

## Atribución

RIPREE: Ministerio para la Transición Ecológica y el Reto Demográfico, publicado a través del NAP de la DGT.
Datos en vivo: Open Charge Map. Licencia del código: [MIT](LICENSE).
