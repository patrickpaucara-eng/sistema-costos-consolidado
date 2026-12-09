# REYNA MN01 — fuentes Windows del candidato 711e1c3

Candidato privado: `711e1c35e76156852f2d47a00ca1011f4d6c5a6b`  
Árbol: `e0ae280dd6a3bd990d8a50d60d825b48b2003dc5`  
Rama privada: `consolidacion/mn01-t17-20261209`

El ZIP contiene el código fuente curado para compilar el candidato en Windows x64. Se verificó cada archivo contra el candidato; desde la instantánea pública anterior solo cambió el HTML principal de la aplicación. No contiene un EXE ni evidencia de compilación Windows.

- ZIP: `REYNA_MN01_WIN_SOURCES_711e1c3.zip`
- Tamaño: 33,160,774 bytes
- SHA-256: `a567a69d00ec789aaf3c5f1e5cda240bed8a46bb9b1c8b248e11d1668a764e34`
- Archivos curados más instrucciones: 306
- `CANDIDATO.json` conserva la identidad que debe acompañar al artefacto compilado.

## Compilación en Windows

Requiere Windows x64, CPython 3.12.10 de 64 bits y acceso temporal a PyPI para instalar dependencias fijadas con hashes.

```powershell
Get-FileHash .\REYNA_MN01_WIN_SOURCES_711e1c3.zip -Algorithm SHA256
Expand-Archive -LiteralPath .\REYNA_MN01_WIN_SOURCES_711e1c3.zip -DestinationPath .\reyna-mn01
Copy-Item .\CANDIDATO.json .\reyna-mn01\CANDIDATO.json
Set-Location .\reyna-mn01
py -3.12 -c "import sys,platform; assert sys.version_info[:3] == (3,12,10); assert platform.machine().lower() in ('amd64','x86_64')"
py -3.12 tools/windows/build.py
Get-FileHash .\dist\ReynaCostos-Windows-x64.zip -Algorithm SHA256
```

Comparte `CANDIDATO.json` y el ZIP generado con C0. El builder incluye un smoke aislado; la compilación y aceptación Windows siguen pendientes. No usar GitHub Actions.

## Privacidad

Se excluyen fuentes y resultados empresariales reales, credenciales, `fuente/Datos_Iniciales.xlsx` y libros de Frenosa. El fixture histórico de smoke es una copia de bytes idéntica al libro sintético `casos/libros/ensambladora.xlsx`. Ningún dato del paquete acredita desempeño empresarial real.
