# Fuentes de datos (hallazgos de la Fase 0)

Verificado el 2026-12-08.

## RIPREE (MITERD): registro, sin credenciales

- Publicado a través del Punto de Acceso Nacional de la DGT como DATEX II v3 `EnergyInfrastructureTablePublication`:
  `https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml`
- Público, sin autenticación, ~84 MB sin comprimir / ~2,7 MB con gzip. No devuelve `ETag` ni `Last-Modified`, así que la
  integración lo descarga como máximo una vez cada 24 h y guarda el resultado en `.storage/ripree_stations.json`.
- 12 182 sitios / 36 222 puntos de recarga / 86 870 conectores. Muchos sitios son un único cargador en el mismo lugar
  físico, así que la integración fusiona los sitios del mismo operador a menos de 40 m (→ ~10,5k estaciones).
- Por sitio: nombre, operador (`ES*IBD` = Iberdrola…), dirección (líneas de texto libre), coordenadas, horario (etiqueta
  de texto), tipo de emplazamiento y métodos de autenticación. Por punto: tipo de conector, modo (AC/DC) y potencia máxima (W).
- **No disponible:** precio ni estado/disponibilidad en tiempo real. `accessibility` está vacío en todos los sitios.

## Open Charge Map: estado y texto de tarifa (clave API gratuita)

- `https://api.openchargemap.io/v3/poi` requiere clave API (HTTP 403 sin ella); las claves son gratuitas.
- Aporta `StatusType.IsOperational` y un `UsageCost` en texto libre. La tarifa se interpreta en la medida de lo posible
  (`0,45 €/kWh`, `€0.39/kWh`, `45 cent/kWh`, `gratis`). Muchas entradas españolas no tienen una tarifa utilizable.
- No es disponibilidad en tiempo real por conector.

## Otros datasets del NAP

El NAP solo publica el dataset RIPREE para puntos de recarga; no hay feed de precios ni de estado.

## Precios por operador

Como no existe un feed oficial de precios, el usuario puede declarar precios por operador (`Iberdrola = 0.45`).
Prioridad: precio del usuario > precio interpretado de Open Charge Map > desconocido.

## Interfaces de coche

La documentación de Android Auto indica que la pantalla de navegación lista las entidades `zone`, `person`, `sensor` y
`device_tracker` que tienen ubicación. Por eso los sensores de mejor estación llevan los atributos
`latitude`/`longitude` y su nombre visible incluye la estación, la potencia y el precio. El comportamiento de CarPlay
no se ha verificado (la página de documentación no estaba disponible); véase la hoja de ruta del README.
