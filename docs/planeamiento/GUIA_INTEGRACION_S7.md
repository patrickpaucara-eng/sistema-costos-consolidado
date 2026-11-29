# Integración y manual breve — servidor único MN 02

## 1. Frontera y permisos
`planeamiento.puente.PuenteB` es la API interna propuesta. No sirve HTTP, no autentica por sí mismo, no escribe en A. El anfitrión elige ruta privada de snapshot por empresa/sesión, autoriza actor autenticado, valida permisos y entrega mensajes de negocio sin traceback. No aceptar rutas de archivos ni actores desde el navegador. No publicar JSON original C39 al operario. Bloqueo de fichero local + CAS: ante `ConflictoEstado`, reabrir, leer revisión y reintentar decisión/recepción solo si sigue siendo válida. No borrar `.lock` durante uso.

## 2. Ejemplo de flujo de ensayo
```python
from pathlib import Path
from planeamiento.puente import PuenteB, paquete_publicacion
api = PuenteB('sesiones_privadas/ensayo.json')
# plan = políticas PLAN validadas (diccionario, no el XLSX crudo)
# fixture = tests/datos/c39/fixture_B.json
r = api.cargar(Path(fixture).read_bytes(), plan, modo_prueba=True)
api.inicial(tiempo=10)  # CBC
v = api.gerente()['propuesta']
if v:
    api.decidir('aprobar', v['id'], v['revision'], actor=actor_autenticado)
# Instrucciones en fixture SIEMPRE vacías; no ejecutar.
api.operario('R1', 0)
contenido_xlsx = api.excel()
# En evento, nueva publicación A + PLAN que reflejan el hecho; fecha corte igual al hecho.
pub = paquete_publicacion(bytes_c39_actualizado, plan_actualizado, r['version_a'])
api.evento(hecho, publicacion=pub)
```
El ejemplo usa variables que el anfitrión debe proveer. La última huella se obtiene de la sesión/gerente, no se conserva indefinidamente la huella inicial. Para producción `modo_prueba=False`: C39 completo con identidad y moneda, no fixture. `api.gerente()` muestra huella, pendientes, riesgos, diferencias, propuesta y revisión; `api.decidir` admite aprobar/rechazar/ajustar; ajuste exige fijaciones y revisión vigente. `api.rectificar(original, hecho_nuevo, publicacion=..., actor=..., motivo=...)` conserva el original y reproduce la cadena; si la rectificación cambia la huella que referencian hechos posteriores, estos deben volver a conciliarse explícitamente. `api.conciliar(clave, actor=..., motivo=..., hecho_corregido=..., publicacion=...)` atiende rechazos, no borra hechos aceptados. `api.reintentar()` no inventa C39 faltante. Ver `test_puente_cbc_c39_rectificar_y_exportar` como receta verificable.

## 3. Datos que debe publicar o proporcionar cada sistema
A: C39-1 con capacidad libre mensual, tasas, costos, stock, recetas, órdenes y consumos pendientes según esquema del coordinador. B/PLAN: fecha_corte ISO, períodos contiguos, caja inicial y mínima, M, almacenes, venta/pago/multa/cobranza por OT; consumo pendiente directo, reglas de financiación/impuestos, y partidas si se requiere ER/balance. Nunca reemplazar un dato de A con cifra de conveniencia. PLAN puede autorizar compra con `politica_compras` por material (`limite_compra`, `precio_compra_a`, `llegadas` explícitas si existen). Sin política, compras deshabilitadas.

### Horizonte fino opcional
- `desagregacion.calendario`: filas `nivel`, `desde`, `hasta` ISO local, contiguas, cortadas en cada mes. `desagregacion.capacidad`: horas por recurso y por fila; total mensual ≤ libre_h. No repartir automáticamente horas ni caja.
- `cercano`: mapeo `periodos`, capacidad binaria por slot, `tareas` con OT, actividad, duración, recursos, precedencias, `fechas_slots` y `duracion_slot_h` coherentes. Ver `calendario.validar_slots_fechados` y pruebas para nombres/dimensiones.
- `cercano.reserva_intraperiodo`: `primera_actividad` OT→tarea raíz que precede a todas las demás, `llegadas_confirmadas` por material y slot, `cobros_confirmados` externos por slot. Reservar consumo y pago completos al comienzo; no contar compras, préstamos ni cobros optimizados como ya disponibles. Solo con reserva y calendario certificados, versión vigente actual y sin pendientes puede el puente emitir instrucción real. Si no, conserva proyección agregada, no instrucción operativa.
- Cobranza diferida `cobranza_dias`, pagos diferidos `plazo_pago_dias`, IGV `igv_plazo_dias`; no interpretar un índice de mes como un turno. Perfil de préstamo explícito por período modelado, ejercicios IR declarados. No duplicar ambos tipos de plazo.

## 4. Uso por el gerente / operario
Gerente: 1) revisar datos/alertas y corrida; 2) revisar propuesta y diferencia; 3) decidir aprobar, ajustar o rechazar. En operación real AUTO requiere autorización por tipo de evento y ausencia de cambio monetario o temporal; de lo contrario K4 manual. El servidor no ejecuta compras ni pagos por aprobar programación. Operario: seleccionar recurso y turno, leer instrucción vigente; ante retención consultar al gerente. La plantilla estática S6 puede consumir estos datos; el cableado de rutas y autenticación corresponde al servidor único. No se crea EXE independiente.

## 5. Aceptación local del coordinador
Aplicar script, instalar dependencias del proyecto de fuente autorizada, ejecutar pytest completo y compuerta original. Después conectar publicación real de A, comprobar mismo corte, moneda y huella, validar política de reserva y calendario reales con el dueño, probar en servidor único y cotejar estados y orden de tareas con oráculos. Aprobación de S7 no equivale a puesta en marcha industrial ni porcentaje certificado.
