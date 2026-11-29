# S9: cierre de contraejemplos y robustez de S8

Cambios exclusivos de B y sus pruebas/documentación. No se publica ni se une desde este entorno.

- 37 casos nuevos: 34 pasan directamente sin solver, tres requieren CBC. Diagnóstico HiGHS: 278 aprobadas (241 base disponibles + 37); se excluyen dos módulos legado que importan PuLP. Ejecución oficial local: 223 aprobadas, 55 fallidas, dos errores de recolección. Las 52 pruebas fallidas de S8 son las mismas; las tres nuevas fallidas necesitan CBC. No se alteró ninguna prueba heredada. 433 funciones, ninguna mayor de 40 líneas.
- El reporte de 252/252 de S7 corresponde al coordinador, no a esta copia; no se deduce el total exacto del repositorio a partir de ambos conteos.
- Reproducción concreta de ocho defectos S8, 10 medidas S9, auditoría de ocho riesgos residuales. Consultar REVISION_MEDIDAS_S9.md y GUIA_INTEGRACION_S9.md.
- Nueva preimagen completa A+PLAN para sesiones reales nuevas, conservar compatibilidad histórica explícita. La integración del anfitrión debe adaptarse al parámetro `anterior_publicacion` y a las huellas actuales. No se altera el contrato C39 ni el motor A.
- No se intenta construir el proceso conjunto de fundición ni transferencias internas endógenas con datos ausentes. El diagnóstico de infactibilidad es una cota necesaria, no IIS. Los ensayos de ensambladora no son demanda histórica.
- Pendiente: CBC oficial, compuerta completa, montaje HTTP y PLAN operativo con datos reales. No se ha certificado seguridad industrial, ni se han ejecutado pruebas en el navegador real. No se asigna porcentaje global de MN02.
