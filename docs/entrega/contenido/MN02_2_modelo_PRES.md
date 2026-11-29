# Modelo PRES y presupuesto maestro

## 1. Primera síntesis: cédulas del presupuesto maestro

El presupuesto no se calcula en un motor paralelo. Las cédulas son vistas de la programación y los movimientos de la misma corrida, organizadas por concepto, unidad, período y total o saldo. Se exportan antes de las hojas de programación operativa:

| Cédula | Contenido |
|---|---|
| Ventas | Demanda o cantidades seleccionadas, precio declarado y ventas devengadas |
| Producción | Cantidades y existencias iniciales/finales cuando están publicadas |
| Compras MP | Consumo previsto, compras, importe y saldo |
| Consumo MP | Requerimientos físicos y valoración suministrada |
| Mano de obra directa | Horas, tasa y MOD cuando existen datos clasificados |
| CIF | Aplicado, incurrido y ajuste; en Marbell base de pagos del impreso |
| Gastos operativos | Gasto devengado por período |
| Flujo de caja | Apertura, cobros, pagos, financiación y saldo |
| Estado de resultados | Ventas y gastos devengados, intereses, IR, resultado |
| Balance proyectado | Rubros de activo, pasivo y patrimonio con conciliación |

Marbell es el caso académico de réplica: se respetan sus préstamos publicados y se presenta por separado la versión Correcto B, con puente M1/M2 al PDF. Los totales de movimientos se suman; los saldos de cierre no se suman. Cuando C39 no distingue MOD de CIF o no provee apertura contable, se muestra el faltante y no se simula un desglose.

## 2. Parque y síntesis

Los compromisos futuros reservan recursos; los hechos consumados actualizan los saldos afectados. Los parámetros tienen vigencia. VERSIÓN-PRESUPUESTO y CORRIDA conservan linaje; CUENTA-PARTIDA y CAJA-PROGRAMADA distinguen devengo y caja; RUBRO-ESTADO permite la síntesis financiera. Se reutilizan las entidades PRES y el contrato de datos existente; no se crea un kardex contable paralelo.

## 3. Optimización como evolución del presupuesto

Una vez que el plan tiene datos explícitos y cédulas conciliadas, el MILP busca una solución que cumpla compromisos y caja mínima; después minimiza atraso, multa y maximiza utilidad. La programación detallada permite proponer qué actividad, recurso y período se modifica. El modelo integrado multinivel S14 se entrega como evolución experimental apagada por defecto. El motor V3 de S12 sigue siendo la referencia de operación académica.
