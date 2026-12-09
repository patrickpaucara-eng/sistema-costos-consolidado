# Kit Windows curado para REYNA MN01 822a2ba6bc51

- Candidato: `822a2ba6bc51790619f5e044e97bec998809c8f1`
- Árbol: `550b8033be5136b013298cba2e719aeb47945ca3`
- Rama autorizada: `auditoria/mn01-cierre-rutas-20261209`
- Fuente: snapshot exacto del commit candidato.
- Archivos fuente/soporte: 311 (59966971 bytes sin comprimir).
- ZIP: `REYNA_MN01_WIN_SOURCES_822a2ba.zip` — SHA-256 `c3dcdf75b2b1da65335cdb5425cb407f3425fc47bbd61ffd86dcbe04fd265868`.
- Incluye la especificación canónica `tools/mapa_b/spec.py` exigida al cargar planeamiento en el EXE. Construcción Windows: pendiente de ejecutar en el workflow autorizado.

## Curación y privacidad

Incluye el código del candidato, herramientas de build/aceptación, TDEMO/Ensambladora sintéticos y fixtures metodológicos previamente curados. Excluye los libros empresariales privados, resultados reales exportados, `Datos_Iniciales.xlsx`, Frenosa y credenciales. `datos/.keep` es un marcador vacío reutilizado del kit anterior para que PyInstaller conserve el directorio de datos; no contiene datos empresariales.

El manifiesto enumera cada miembro con tamaño, SHA-256 y Git blob. El workflow verificará el commit/árbol/rama autorizados, los hashes, rutas seguras, miembros exactos y exclusiones antes de compilar.
