# Kit Windows de REYNA MN01 — candidato aeae58b

Kit de fuentes curado para preparar la compilación Windows x64 del candidato indicado. Se publica en una rama nueva del repositorio público; no se modifica `main` ni se usan GitHub Actions. La fuente de aplicación se tomó de `5a109b2c629923dc21d260dd53ce2fc277108ff1`. La diferencia hasta el candidato actual solo contiene evidencia/documentación, sin cambios en `src/`, `tools/`, `tests/`, `casos/` ni `pyproject.toml`.

- Candidato: `aeae58bc2aa45209f5bb55ffd0b2f5cef5b8cbe6`
- Árbol: `473e88431548faf55b20c8a4098c81695fa76177`
- Rama privada: `consolidacion/mn01-t17-20261209`
- Manifiesto exacto para el ensamblador: `CANDIDATO.json` (conservar junto al artefacto Windows)
- ZIP de fuentes: `REYNA_MN01_WIN_SOURCES_5a109b2.zip` (33,195,682 bytes)
- SHA-256 ZIP: `a062af78e946897ecd41bb0db76965e28a894c4bccbb48e7049b0aa8c865b2bf`
- Archivos fuente: 306 (59,472,368 bytes sin comprimir)
- Compilación EXE y aceptación en Windows: PENDIENTE

## Pasos en Windows

1. Descarga `CANDIDATO.json` y `REYNA_MN01_WIN_SOURCES_5a109b2.zip` desde esta carpeta pública. Confirma el SHA del ZIP:

```powershell
Get-FileHash .\REYNA_MN01_WIN_SOURCES_5a109b2.zip -Algorithm SHA256
```

2. Descomprime, coloca el manifiesto junto a las fuentes y verifica Python:

```powershell
Expand-Archive -LiteralPath .\REYNA_MN01_WIN_SOURCES_5a109b2.zip -DestinationPath .\reyna-mn01
Copy-Item .\CANDIDATO.json .\reyna-mn01\CANDIDATO.json
Set-Location .\reyna-mn01
py -3.12 -c "import sys,platform; assert sys.version_info[:3] == (3,12,10); assert platform.machine().lower() in ('amd64','x86_64')"
```

3. Compila y guarda la huella del artefacto. El comando usa el builder incluido y ejecuta su smoke aislado:

```powershell
py -3.12 tools/windows/build.py
Get-FileHash .\dist\ReynaCostos-Windows-x64.zip -Algorithm SHA256
```

Conserva `CANDIDATO.json` junto al ZIP generado y envía ambos a C0 para formar la entrega final con `tools/entrega/armar.py`. El builder no incorpora automáticamente ese manifiesto al ZIP de Windows. La compilación descarga dependencias desde PyPI; el EXE construido funciona sin instalar Python ni conexión a internet.

## Alcance del paquete

El ZIP excluye libros y resultados empresariales del repositorio privado, Frenosa, resultados reales exportados, credenciales y `fuente/Datos_Iniciales.xlsx` (contiene filas de empresas/proveedores). Conserva el DBD sintético Ensambladora, casos metodológicos y recursos de compilación. El preflight Linux verificó inicio vacío, opt-in explícito de HIST-36, seis meses proyectados y cinco escenarios; no acredita Windows, EXE, `file://` ni aceptación humana. Algunas funciones de metadatos que dependan de `Datos_Iniciales.xlsx` quedan fuera de esta validación.
