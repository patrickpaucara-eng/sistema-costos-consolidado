# Checkpoint de distribución MN01 — candidato 711e1c3

## Identidad y publicación

- Candidato: `711e1c35e76156852f2d47a00ca1011f4d6c5a6b`
- Árbol: `e0ae280dd6a3bd990d8a50d60d825b48b2003dc5`
- Kit público curado: `REYNA_MN01_WIN_SOURCES_711e1c3.zip`
- SHA-256 del kit: `a567a69d00ec789aaf3c5f1e5cda240bed8a46bb9b1c8b248e11d1668a764e34`
- Rama pública independiente: `distribution/mn01-exe-711e1c3-20261209`
- Commit de distribución compilado: `43864e39f82c622cea5df91c4a91287aa473f8fa`
- Build Windows: [run 48356897096](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/actions/runs/48356897096)
- Release: [mn01-win-711e1c3-backup-48356897096-1](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/releases/tag/mn01-win-711e1c3-backup-48356897096-1)

## Artefactos

- [ReynaCostos.exe](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/releases/download/mn01-win-711e1c3-backup-48356897096-1/ReynaCostos.exe) — 125,197,832 bytes; SHA-256 `2141059a946f9bac8935a2b4994e31ebcdeb18488dbdaaeb8ec818b0a6e2f903`.
- [ZIP portable listo para ejecutar](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/releases/download/mn01-win-711e1c3-backup-48356897096-1/ReynaCostos-Windows-x64.zip) — 154,982,878 bytes; SHA-256 `3de3bb02561fd262f7ad1c15a84534930a1227867bf3351c4d20b7258373781b`.
- [Resultado de build](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/releases/download/mn01-win-711e1c3-backup-48356897096-1/BUILD_RESULT.json) y [archivo SHA256](https://github.com/patrickpaucara-eng/sistema-costos-consolidado/releases/download/mn01-win-711e1c3-backup-48356897096-1/BUILD_SHA256SUMS.txt).

## Pruebas ejecutadas

El run verificó el manifiesto y SHA del kit, privacidad de 307 entradas, CPython 3.12.10 x64, dependencias fijadas por hash y `pip check`; construyó un PE x64 en Windows Server 2022. El smoke del EXE aprobó arranque sin red, demo sintética, cálculos REAL/CONTABLE, seis meses predictivos, cinco escenarios, exportación, preferencias, persistencia, cierre y reapertura. También pasó la ruta HTTP de plan SEM-00 y la distribución incluye CBC.

La especificación runtime PRES de este candidato no estaba dentro del ZIP curado. Con autorización explícita del propietario se añadió únicamente el archivo exacto `tools/mapa_b/spec.py` a esta rama pública: blob Git `9768280d8e8f276390b0d1f71485d782c485e7c8`; SHA-256 de los bytes incorporados al build `2fb370848a3bb69335b672dfdf91d8e9cbf229e6245fdc1c7970e12736686715`. El ZIP de fuentes y el código de motores permanecen intactos. Solo se modificó el repositorio público de distribución; no se activó Actions en el repositorio privado ni se modificó la rama oficial del integrador.

## Alcance pendiente

- El ZIP incluye `ac03_autonomo.html` y el build confirmó que coincide byte a byte con el origen. La ejecución de navegador por `file://` no se hizo en este run; el test focal existente requiere `casos/libros/segundo.xlsx`, excluido del kit público. No se declara comportamiento autónomo validado.
- `tools/entrega/armar.py` define los 13 grupos, pero no se ejecutó ni se generó aquí un paquete académico final ligado a 711e1c3. El cotejo académico disponible es histórico y registra vacíos de procedencia, chats, detalle NIIF 18, pruebas integrales y aceptación.
- No se localizaron originales de Dot en el árbol del candidato ni en los archivos conectados consultados; por tanto, no se incorporaron.
- `INICIO.txt` concuerda con las pruebas del EXE. El README del kit conserva la instrucción general “No usar Actions”; esta compilación fue una excepción autorizada para el repositorio público curado.
- Este es el primer respaldo Windows funcional probado en runner. La validación directa del propietario en su PC y la recepción del checkpoint estable de Codex 1 siguen pendientes.

