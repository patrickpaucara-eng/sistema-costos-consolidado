# REYNA MN01 — build Windows parametrizado

El workflow `.github/workflows/reyna-mn01-windows-parametrizado.yml` solo se ejecuta por `workflow_dispatch` en `patrickpaucara-eng/sistema-costos-consolidado`. No consulta ni ejecuta Actions en `sistema-costos-reyna`. El build corre en `windows-2022`, CPython 3.12.10 x64, y conserva la receta del respaldo 711e1c3: requirements con hashes, `pip check`, smoke del EXE, `TEMP/TMP` en `RUNNER_TEMP`, wrapper para los temporales de PyInstaller y logs preservados. Después, una campaña TDEMO sintética ejercita API fuente y EXE, cierre/reapertura, proyección, informe DOCX, presentación ejecutiva HTML, e `ac03_autonomo.html` en Chromium offline mediante `file://`.

## Gate de autorización

El despachador debe leer el comentario vigente del integrador en el issue #280 y usar sus valores exactos: SHA privado, árbol, rama y URL del comentario. El kit público se fija además a un commit Git independiente. El workflow rechaza `8ac3b3297f2584a8d44860eadf8326ed9d354195`, exige la rama `consolidacion/mn01-t17-20261209`, compara el SHA/árbol/rama con tres manifiestos y valida cada archivo fuente antes de compilar. No tiene disparador por `push`.

## Paquete fuente curado

Publicar el kit bajo `windows/mn01-candidates/<SHA privado>/` en un commit nuevo del repositorio público. El directorio debe contener:

- `CANDIDATO.json`: `commit`, `tree`, `branch`, `source_snapshot_commit`, `source_snapshot_tree`, `source_archive`, `source_archive_sha256`, `source_scope`, `exe_sha256` (null antes del build).
- `PUBLICACION_MANIFEST.json`: `candidate_commit`, `candidate_tree`, `candidate_branch`, `archive`, `archive_sha256`, `archive_bytes`, `source_files`, `source_bytes`, `private_business_data`.
- `SOURCE_FILES_MANIFEST.json`: `candidate_commit`, `candidate_tree`, `candidate_branch`, y `files[]` con `path`, `bytes`, `sha256`, `git_blob` para cada miembro del ZIP.
- `SHA256SUMS.txt`: sumas de los tres manifiestos y del ZIP fuente.
- El ZIP indicado por `source_archive`, sin rutas absolutas, `..`, symlinks, `.env`, credenciales, secretos, claves privadas, `Datos_Iniciales.xlsx`, Frenosa ni fuentes/resultados empresariales reales.

Curar desde el SHA privado exacto, con datos sintéticos necesarios para TDEMO. El ZIP no debe incluir el checkout completo ni su historia. El workflow verifica que su contenido coincide con el manifiesto de archivos, con SHA-256, Git blob y tamaño; también comprueba que `pyproject.toml`, builder, requirements, smoke, DBD TDEMO e interfaces HTML están presentes. Un rechazo de cualquier hash o ruta detiene el build.

## Despacho tras autorización

Con el nuevo comentario de autorización y el commit público del kit, ejecutar desde una sesión con `gh` autenticado:

```bash
gh workflow run reyna-mn01-windows-parametrizado.yml \
  --repo patrickpaucara-eng/sistema-costos-consolidado \
  --ref main \
  -f candidate_sha='<SHA autorizado>' \
  -f candidate_tree='<tree autorizado>' \
  -f candidate_branch='consolidacion/mn01-t17-20261209' \
  -f candidate_kit_commit='<commit público exacto del kit>' \
  -f candidate_kit_path='windows/mn01-candidates/<SHA autorizado>' \
  -f authorization_comment_url='https://github.com/patrickpaucara-eng/sistema-costos-reyna/issues/280#issuecomment-<id>' \
  -f publish_release=true
```

`publish_release` queda por defecto en `false`; activarlo solo para el candidato autorizado después de inspeccionar el manifiesto. Con `true`, un job separado publica un prerelease con un tag nuevo que incluye SHA y run ID. Adjunta EXE, ZIP portable, `index.html`, `ac03_autonomo.html`, resultado, sumas y log. No publica el ZIP de fuentes. El release de respaldo anterior no se modifica.

El `BUILD_RESULT.json` declara PASS para la aceptación TDEMO EXE y la comprobación Chromium `file://` únicamente si corren y terminan bien los pasos correspondientes. El artefacto contiene `08_PRESENTACION_EJECUTIVA.html` generado por el EXE, el informe de resultado, sumas, JUnit y logs. El nombre de artefacto consumido por el job de publicación coincide con el nombre producido por el job Windows. No se ha despachado esta campaña: queda para el SHA nuevo autorizado.
