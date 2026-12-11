# Contribuir

## Entorno de desarrollo

El entorno de pruebas de Home Assistant necesita un sistema POSIX. En Windows se usa WSL:

```bash
scripts/wsl_setup.sh   # una vez: crea ~/ripree-venv con Python 3.14 + pytest-homeassistant-custom-component
scripts/wsl_test.sh    # ejecuta los tests
```

En Linux o macOS basta con instalar `pytest-homeassistant-custom-component` y `ruff` y ejecutar `pytest`.

Antes de abrir un PR:

```bash
ruff format custom_components tests
ruff check custom_components tests
pytest
```

`scripts/smoke_search.py <ruta al XML de RIPREE>` prueba el motor de búsqueda con el registro completo y
`scripts/generate_brand.py` regenera los iconos de `custom_components/ripree/brand/`.

## Traducciones

`strings.json` es la fuente (en inglés). `translations/en.json`, `es.json` y `pt.json` deben tener exactamente las mismas
claves; un test lo comprueba. Al añadir una opción hay que tocar los dos bloques `user` y `reconfigure` de la búsqueda.

## Versionado y publicación

Se usa [SemVer](https://semver.org/lang/es/). La versión de referencia es `version` en
`custom_components/ripree/manifest.json`.

1. Sube la versión en `manifest.json`.
2. Añade la entrada `## [X.Y.Z] - AAAA-MM-DD` al principio de `CHANGELOG.md` (un test comprueba que coincide con el manifest).
3. Haz commit y push a `main`; espera a que pasen los tests y la validación.
4. Crea y sube la etiqueta:

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

El workflow `Release` comprueba que la etiqueta coincide con el manifest y con el changelog, y publica la release de
GitHub con las notas de esa entrada. HACS ofrece a los usuarios la última release.
