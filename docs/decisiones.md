# Registro de decisiones

Decisiones de diseño del proyecto Casa Domótica. Cada entrada indica fecha, contexto, decisión, consecuencias y reversibilidad. El plan 01-04 agrega `DEC-07`.

## DEC-01 Maqueta ya impresa por el usuario (D-01)

- **Fecha:** 2026-11-14
- **Contexto:** el plan original generaba un modelo OpenSCAD paramétrico y una pieza de prueba de tolerancias. El usuario ya diseñó e imprimió su propia maqueta de una sola habitación (la Sala, frente abierto, techo a dos aguas y muebles).
- **Decisión:** MAQ-01 y MAQ-02 se consideran satisfechos por esa impresión. No se produce ningún modelo paramétrico, ningún STL generado ni pieza de prueba de tolerancias; el ajuste se validó sobre la maqueta terminada. DOC-02 usa fotos de la maqueta impresa y un croquis de planta. MAQ-03 aplica a una sola habitación con un canal de luz.
- **Evidencia:** las fotos van en `docs/evidence/maqueta/`. El usuario las difirió al final de la fase 1, así que la fila `F1-03-8` de `docs/pruebas/01-03.md` queda pendiente hasta que existan y se hayan revisado.
- **Consecuencias:** desaparecen las estimaciones de tiempo de impresión y los módulos por habitación. El esquema y el motor siguen siendo genéricos (DEC-02).
- **Reversibilidad:** reversible.

## DEC-02 Esquema genérico de base de datos (D-08)

- **Fecha:** 2026-11-14
- **Contexto:** la lista de sensores y de habitaciones puede cambiar, y la fase 2 y la fase 3 construyen la interfaz sobre el esquema.
- **Decisión:** nueve tablas (`users`, `devices`, `rooms`, `sensors`, `rules`, `settings`, `readings`, `events`, `alerts`) sin columnas propias de un sensor. Los sensores llevan `driver` y `params_json`; las reglas llevan `role` (`require` o `trigger`) y `position`; las habitaciones llevan `hold_s`, `min_on_s` y `min_off_s`. Restricciones CHECK para `op`, `role`, `mode`, `status`, `severity` y el rol de usuario. El índice único parcial `uq_alert_open` permite una sola alerta abierta o reconocida por tipo y origen.
- **Consecuencias:** agregar un sensor es insertar filas, no cambiar el esquema. Las contraseñas y el token del dispositivo se guardan solo como hash.
- **Reversibilidad:** costly. El contrato, la semilla, el documento de configuración y la interfaz de las fases 2 y 3 suponen este modelo.

## DEC-03 Forma de la regla `require` + `trigger` + `hold_s` (D-10)

- **Fecha:** 2026-11-14
- **Contexto:** la regla de la Sala necesita "oscuro Y (mano cerca O movimiento)" sin parpadeo.
- **Decisión:** una habitación en modo automático tiene una lista `require` (todas deben cumplirse) y una lista `trigger` (basta una), más `hold_s` para mantener la luz encendida tras el último momento en que se cumplió la regla, y `min_on_s`/`min_off_s` como tiempos mínimos entre cambios (D-11). Cada condición lleva `sensor_id`, `op`, `threshold` y `hyst`. La semántica completa está en `docs/contract.md`, sección 5, y la implementa `shared/engine.py`, el mismo archivo para backend, simulador y firmware.
- **Consecuencias:** el editor de reglas de la fase 2 edita esta forma; no hay constructor de reglas arbitrario.
- **Reversibilidad:** costly. El firmware, el simulador, el backend y el editor leen esta forma.

## DEC-04 Cliente HTTP propio `httpmini.py` sobre asyncio streams en lugar de aiohttp

- **Fecha:** 2026-11-14
- **Contexto:** el cliente `aiohttp` de micropython-lib no tiene parámetro de tiempo límite y no se había probado contra uvicorn.
- **Decisión:** `firmware/httpmini.py`, un cliente HTTP/1.0 mínimo sobre asyncio streams, con tiempo límite duro (`asyncio.wait_for`), límite de tamaño de respuesta y `wait_closed` al terminar. Se probó en el portátil contra `uvicorn[standard]` por sockets reales (`tests/test_httpmini.py`).
- **Consecuencias:** un backend caído no congela el bucle de control. La ejecución en el ESP32 se comprueba en el plan 01-04.
- **Reversibilidad:** reversible.

## DEC-05 PostgreSQL 18 local con SQLAlchemy 2.1.8 y psycopg 3.3.9, sin Alembic

- **Fecha:** 2026-11-14
- **Contexto:** el PDF del curso exige un servidor de base de datos (MySQL o PostgreSQL) y una base de datos en archivo no se acepta. Decisión del usuario del 2026-11-14.
- **Decisión:** servicio de Homebrew `postgresql@18` en el portátil, escuchando solo en localhost; bases `casa` (aplicación) y `casa_test` (pruebas). Las URLs están en `DATABASE_URL` y `TEST_DATABASE_URL` dentro de `.env`, fuera de git; el código solo acepta el controlador `postgresql+psycopg`. La exportación usa `pg_dump --schema-only --no-owner --no-privileges` (herramienta `tools/export_schema.py`, que no expone la contraseña). El reinicio es `python -m backend.app.seed --reset`, que borra todas las tablas.
- **Consecuencias:** el servidor debe estar iniciado antes de la defensa (launchd lo arranca al iniciar sesión) y las pruebas usan la base real `casa_test`, con una guarda que rechaza cualquier base cuyo nombre no termine en `_test`. `seed --reset` es destructivo; la fase 1 no tiene datos reales.
- **Reversibilidad:** costly, porque cambiar a MySQL obliga a rediseñar el índice parcial `uq_alert_open`.

## DEC-06 La guardia de arranque de `firmware/main.py` captura solo `Exception`

- **Fecha:** 2026-11-14
- **Contexto:** CLAUDE.md pide capturar todo y reiniciar, pero `KeyboardInterrupt` y `asyncio.CancelledError` son `BaseException` en MicroPython (RESEARCH, Pitfall 6).
- **Decisión:** `except Exception` más una ventana segura de 1,5 s al arrancar, sin watchdog en la fase 1.
- **Consecuencias:** un error del programa sigue reiniciando la placa, y Ctrl-C desde mpremote siempre interrumpe el bucle, así que la placa nunca queda bloqueada.
- **Reversibilidad:** reversible.
