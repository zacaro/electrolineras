# Cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versionado [SemVer](https://semver.org/lang/es/).
La versión de referencia es la de `custom_components/ripree/manifest.json`; cada versión `X.Y.Z` se publica con la
etiqueta `vX.Y.Z`.

## [Sin publicar]

### Añadido
- Reautenticación: si Open Charge Map rechaza la clave, HA pide una nueva; la búsqueda sigue con los datos de RIPREE y
  no reintenta con la clave rechazada.
- Avisos en Reparaciones: registro RIPREE sin actualizar durante más de 3 días y origen de una búsqueda sin ubicación.
- Diagnósticos descargables, con la clave de OCM y la ubicación del origen ocultas.

## [0.1.0] - 2026-12-11

Primera versión.

### Añadido
- Registro **RIPREE** (MITERD) descargado una vez al día del NAP de la DGT y guardado en caché (con versión de formato):
  ~10 500 estaciones, conectores, potencia, horario y métodos de pago. Los sitios del mismo operador a menos de 40 m se fusionan.
- **Open Charge Map** opcional (clave gratuita): estaciones fuera de servicio, tipo de uso y texto de tarifa convertido a €/kWh.
  El cruce con RIPREE exige coincidencia de operador entre 40 y 120 m.
- **Precios por operador** configurables (`Iberdrola = 0.45`), con prioridad sobre el precio de OCM.
- **Búsquedas** por zona, persona o rastreador, con radio, potencia mínima, conectores, puntos mínimos, 24 h, abiertas ahora,
  precio máximo y preferencia (equilibrado, más cercana, más barata, más rápida).
- Filtros de calidad: solo operativas, solo públicas, solo con precio conocido y solo con pago directo (tarjeta/NFC).
- Entidades: sensores `1 … N` con coordenadas (navegables desde Android Auto), sensor resumen, marcadores `geo_location`
  para el mapa nativo y sensor de diagnóstico del registro.
- Nombres pensados para el coche: `posición - nombre de la estación`, icono según la potencia (menos de 22, 22-50, 50 o más kW)
  y precio como estado.
- Enlaces `maps_url` y `ocm_url` en los atributos.
- Servicio `ripree.find_along_route` (ruta como lista de puntos, o tramo directo entre origen y destino).
- Traducciones en español, inglés y portugués; documentación en los tres idiomas.
- Integración continua: tests, Hassfest y validación de HACS.

### Notas
- Las distancias y los desvíos son en línea recta: una referencia para comparar y ordenar estaciones. La ruta y la
  distancia reales las calcula el navegador (Waze, Google Maps…) al elegir la estación.
- RIPREE es un registro y no publica precios ni disponibilidad en tiempo real; esos datos salen de Open Charge Map y de
  los precios por operador que configura el usuario.
- Comportamiento en CarPlay pendiente de verificar.
