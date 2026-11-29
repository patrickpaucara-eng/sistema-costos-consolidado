@echo off
REM Ejecutar desde la raiz del repositorio. Propuesta no verificada en Windows.
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
python -m PyInstaller --name Planeamiento_B --onedir --paths src --add-data "src\planeamiento\pantallas_B.html;planeamiento" src\planeamiento\lanzador.py
REM El despliegue debe incluir fuentes y configuracion requeridas; validar en Windows.
