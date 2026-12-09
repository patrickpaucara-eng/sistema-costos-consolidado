# REYNA MN01 — fuentes para compilación Windows

- Candidato privado exacto: `711e1c35e76156852f2d47a00ca1011f4d6c5a6b`
- Árbol: `e0ae280dd6a3bd990d8a50d60d825b48b2003dc5`
- Rama: `consolidacion/mn01-t17-20261209`
- ZIP: `REYNA_MN01_WIN_SOURCES_711e1c3.zip`
- La identidad completa y SHA-256 del ZIP se publican en `CANDIDATO.json` y `SHA256SUMS.txt`.

Este paquete curado se actualizó desde el candidato indicado. Respecto a la instantánea 5a109b2, el único cambio bajo `src/`, `tools/`, `tests/`, `casos/` o `pyproject.toml` es `src/reyna_local/web/index.html`; se verificaron los demás contenidos incluidos. El libro del fixture histórico se conserva como copia sintética idéntica a `casos/libros/ensambladora.xlsx`.

## Compilar en Windows

Requiere Windows x64, CPython 3.12.10 de 64 bits y acceso temporal a PyPI para descargar dependencias fijadas con hashes. La aplicación resultante puede operar localmente sin instalar Python ni internet.

1. Descarga este ZIP de fuentes y `CANDIDATO.json`. Verifica el ZIP con `Get-FileHash .\REYNA_MN01_WIN_SOURCES_711e1c3.zip -Algorithm SHA256` y comprueba el valor de `CANDIDATO.json`.
2. Descomprime, copia el manifiesto al directorio de fuentes y valida CPython:

   `Expand-Archive -LiteralPath .\REYNA_MN01_WIN_SOURCES_711e1c3.zip -DestinationPath .\reyna-mn01`

   `Copy-Item .\CANDIDATO.json .\reyna-mn01\CANDIDATO.json`

   `Set-Location .\reyna-mn01`

   `py -3.12 -c "import sys,platform; assert sys.version_info[:3] == (3,12,10); assert platform.machine().lower() in ('amd64','x86_64')"`

3. Compila y ejecuta el smoke aislado incorporado:

   `py -3.12 tools/windows/build.py`

   `Get-FileHash .\dist\ReynaCostos-Windows-x64.zip -Algorithm SHA256`

Conserva `CANDIDATO.json` junto al artefacto y comparte ambos con C0. Este kit no contiene EXE; compilación, prueba en Windows, usuario estándar y aceptación humana siguen pendientes. No usar Actions.

## Alcance y privacidad

Se excluyen resultados, libros y fuentes empresariales reales, credenciales, `fuente/Datos_Iniciales.xlsx` y carpetas de Frenosa. Se incluyen datos de demostración y fixtures sintéticos de Ensambladora, código, herramientas y dependencias fijadas. La publicación no declara funcionamiento de Windows ni de `file://`.
