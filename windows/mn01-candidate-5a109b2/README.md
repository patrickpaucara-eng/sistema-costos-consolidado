# Kit Windows de REYNA MN01 — candidato 5a109b2

Paquete de fuentes curado para preparar una compilación externa de Windows x64. Se publica en una rama independiente basada en `main@6fb639268d2daee81496dcde11bf010769dfb262`. `main` permanece intacta. No se ejecutó GitHub Actions.

- Candidato privado de origen: `5a109b2c629923dc21d260dd53ce2fc277108ff1`
- Árbol de origen: `2e979d60b54e1fc415569206cf499cf23c53b982`
- Archivos de fuente: 306
- ZIP: `REYNA_MN01_WIN_SOURCES_5a109b2.zip` (33,195,682 bytes)
- SHA-256: `a062af78e946897ecd41bb0db76965e28a894c4bccbb48e7049b0aa8c865b2bf`
- Preflight Linux de demo sintética: PASS
- Compilación EXE y verificación en Windows: PENDIENTE

## Pasos en Windows

1. Descarga el ZIP y confirma el hash con PowerShell:

```powershell
Get-FileHash .\REYNA_MN01_WIN_SOURCES_5a109b2.zip -Algorithm SHA256
```

2. Extrae y compila desde la carpeta del paquete:

```powershell
Expand-Archive -LiteralPath .\REYNA_MN01_WIN_SOURCES_5a109b2.zip -DestinationPath .\reyna-mn01
Set-Location .\reyna-mn01
py -3.12 -c "import sys,platform; assert sys.version_info[:3] == (3,12,10); assert platform.machine().lower() in ('amd64','x86_64')"
py -3.12 tools/windows/build.py
```

El builder fija versiones y hashes; accede a PyPI durante la compilación. No se necesita Python ni conexión para usar el EXE ya construido. El propio builder ejecuta su smoke aislado y genera `dist/ReynaCostos-Windows-x64.zip`.

## Límite de publicación

El paquete excluye libros y resultados empresariales del repositorio privado, Frenosa, resultados reales exportados, credenciales y `fuente/Datos_Iniciales.xlsx` (contiene filas empresa/proveedor). Conserva los libros y semillas sintéticos existentes de Ensambladora, el esquema DBD y casos metodológicos requeridos. El preflight Linux probó inicio vacío, demo HIST-36, cálculo con seis meses y cinco escenarios. No acredita Windows, `file://`, EXE ni aceptación humana. Algunas funciones de metadatos que dependan de `Datos_Iniciales.xlsx` no se verificaron.

Dentro del ZIP, `README_WINDOWS_PUBLIC.md` describe la curación y `SHA256SUMS.txt` verifica sus archivos.
