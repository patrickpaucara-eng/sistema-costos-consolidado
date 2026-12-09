# Compilación y comprobación Windows de REYNA MN01

## Requisitos de compilación

- Windows x64 y una cuenta estándar, sin elevación.
- CPython 3.12.10 x64 instalado y accesible con `py -3.12`.
- Conexión temporal a PyPI para descargar las ruedas fijadas en `requirements-build.txt`.
- Espacio libre suficiente para el entorno de compilación y el EXE de una sola pieza.

La compilación instala dependencias con versiones y hashes fijados. El EXE resultante incluye Python y sus dependencias; el aplicativo se ejecuta sin Python instalado ni internet.

## Compilar y ejecutar el smoke

Desde la raíz exacta del candidato autorizado, haz doble clic en:

```text
tools\windows\REYNA_MN01_EMERGENCIA.bat
```

El BAT verifica la versión y arquitectura de Python, ejecuta `tools/windows/build.py`, valida el ZIP y sus SHA-256 internos, y abre el EXE resultante. También puede usarse desde una terminal normal:

```powershell
py -3.12 -c "import platform,sys; assert sys.version_info[:3] == (3,12,10) and sys.maxsize > 2**32 and platform.system() == 'Windows'"
py -3.12 tools\windows\build.py
```

El builder ejecuta el smoke aislado con red bloqueada y cuenta estándar simulada: arranque, solicitud explícita de demo, cálculo REAL/CONTABLE, seis meses de proyección, cinco escenarios, PLAN, exportación, cierre y reapertura. Resultado y registro quedan bajo `dist\`.

## Comprobación manual de aceptación

Después del build, desconecta internet e inicia el EXE con doble clic. Confirma que aparece la portada sin crear datos antes de tu elección. Selecciona «Explorar demo sintética» o carga un libro propio. Comprueba navegación y cálculo, exportaciones, cierre y reapertura. El log está en `%LOCALAPPDATA%\ReynaCostos\logs\reyna.log`; los datos están en `%LOCALAPPDATA%\ReynaCostos\datos`.

Este procedimiento no usa GitHub Actions. La validación de Windows, Office nativo, escalado real y usuario estándar requiere que el build se ejecute en Windows; un smoke de Linux no sustituye esa evidencia.
