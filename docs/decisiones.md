# Registro de decisiones

Decisiones de diseño del proyecto Casa Domótica. Cada entrada indica fecha, contexto, decisión, consecuencias y reversibilidad. `DEC-07` (placa ESP8266) la agregó el plan 01-04; `DEC-08` y `DEC-09` pertenecen a los planes 01-05 y 01-06; el plan 03-01 agrega `DEC-10`.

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

## DEC-07 Placa ESP8266 en lugar de ESP32

- **Fecha:** 2026-11-15
- **Contexto:** la placa conectada es un ESP8266EX con 4 MB de flash y puente CP2102 (sondas de RESEARCH, sección 1), no un ESP32. El usuario decidió adaptar el proyecto a esa placa.
- **Decisión:** imagen estándar `ESP8266_GENERIC-20260824-v1.29.0.bin` en el offset 0x0 (no las variantes de 1M/512K, que quitan asyncio). Un solo canal analógico, `ADC(0)` (pin A0), sin atenuación. Compilador confirmado por el usuario en la tarea 1 del plan 01-04, antes de compilar o instalar nada:
  - Ruta c (predeterminada y recomendada, la única que cumple la restricción «sin cadena de compilación»): sin compilador, los módulos van como `.py` y la prueba de memoria de 5 minutos del plan 01-05 decide. Si falla, se vuelve a esta decisión para elegir una excepción explícita (ruta a o b) y después recortar los diagnósticos de `app.py`.
  - Excepciones explícitas a la restricción, solo si el usuario las nombra: ruta a = mpy-cross v1.29.0 compilado desde la etiqueta oficial; ruta b = rueda `mpy-cross==1.29.0.post2` de PyPI instalada con `uv tool` fuera del proyecto tras la verificación del usuario (la auditoría la calificó de sospechosa).
  - Elegida: respuesta del usuario «c». Líneas literales de `firmware/bin/mpy-cross.txt`: `ruta=c` y `compilador=ninguno`.
  - Desviación: la restricción del proyecto «sin cadena de compilación» (`.claude/CLAUDE.md`) se mantiene. En la ruta c no hay desviación, no se clonó, compiló ni instaló nada. Las rutas a y b habrían usado un compilador nativo como herramienta de desarrollo y solo el bytecode llegaría a la placa.
  - `SHIP` en `tools/device.py` vale `py` en la ruta c (predeterminada) y `mpy` en las rutas a y b. El despliegue borra los archivos del otro formato con el mismo nombre para que no tapen a los nuevos (el importador prefiere `.py` sobre `.mpy`). No existe `test_compile_emits_mpy_v6`, porque no puede pasar sin compilador.
  - Punto de acceso de fábrica apagado antes de unirse a la red y nombre de host igual al id del dispositivo. CPU a 160 MHz. Sin watchdog en la fase 1 (su tiempo es fijo, 5 s, y reiniciaría la placa tras cualquier Ctrl-C de mpremote). Id del dispositivo `casa-sala`, neutro respecto del chip. `httpmini` conserva `max_resp` 4096, porque las respuestas de la fase 1 miden menos de 200 bytes.
- **Consecuencias:**
  - Como máximo un sensor analógico por placa.
  - Con las reglas de `firmware/pins.py` del plan 01-05 (`GPIO_OK` = 4, 5, 12, 13, 14; `AVOID` incluye GPIO15/D8 y GPIO16/D0) y con GPIO 5, 12, 13 y 14 ocupados por la luz, el HC-SR04 y el PIR, queda una sola salida libre, D2 (GPIO4): como máximo dos canales de luz en esta placa. Usar D8 o D0 exigiría una decisión nueva que cambie esas reglas.
  - Los pines siguen el mapa de RESEARCH sección 3 una vez confirmadas las etiquetas de la placa (plan 01-05).
  - La base de datos `casa` conserva el id anterior porque la semilla no reescribe una Sala que ya existe, así que el plan 01-05 la vuelve a sembrar con `uv run python -m backend.app.seed --reset` justo después de generar el token, y una consulta comprueba que su único dispositivo es `casa-sala` con el hash del token nuevo.
  - El diagrama de conexiones no puede salir de Wokwi (no tiene ESP8266) y se hará desde la tabla de pines.
  - «ESP32» en los requisitos, la hoja de ruta y los registros anteriores (DEC-04, `docs/pruebas/01-01.md` a `01-03.md`) se lee como «la placa del proyecto»; esos registros conservan el id anterior porque documentan lo ejecutado en su fecha.
  - `.claude/CLAUDE.md` queda desactualizado hasta que el usuario lo regenere.
- **Evidencia:** la ruta del compilador copiada en esta entrada, `docs/evidence/01-04-pytest.txt`, y en el plan 01-05 `chip-id.txt` y `flash.txt`.
- **Reversibilidad:** costly (mapa de pines, límite de un sensor analógico, imagen y herramienta de compilación).

## DEC-08 Estado del firewall de macOS en la defensa

- **Fecha:** 2026-12-08
- **Contexto:** MAQ-04 exige que la placa llegue a la laptop por el hotspot «con el firewall permitiéndolo». El firewall de macOS puede bloquear las conexiones entrantes al puerto 8000 de uvicorn, y es posible que vea el `Python.app` del framework y no el enlace simbólico del entorno virtual (RESEARCH, A7).
- **Decisión:** firewall de macOS **apagado** durante la defensa (`socketfilterfw --getglobalstate` responde `Firewall is disabled. (State = 0)`). Lo eligió el usuario entre las dos opciones del plan (encendido con regla para el Python del entorno virtual, o apagado); no se probó la regla de permiso.
- **Consecuencias:** antes de la defensa hay que comprobar que el estado sigue en 0 y la laptop debe estar solo en el hotspot del teléfono, una red privada con WPA2. Mientras el firewall esté apagado, cualquier cliente de esa red puede llegar al puerto 8000. Después de la defensa se puede volver a encender (`sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on`). Si hubiera que encenderlo, habría que permitir el Python real del entorno virtual y repetir la prueba de alcance.
- **Evidencia:** `docs/evidence/hotspot.txt`: estado del firewall, `laptop_ip=`, `device_ip=`, `device_ping_200=` y el registro de uvicorn de los arranques (sección `arranques`).
- **Reversibilidad:** reversible (un comando con `sudo` cambia el estado).

## DEC-10 Registro de datos y alertas (Fase 3)

- **Fecha:** 2026-12-02
- **Contexto:** desde la fase 3 la base de datos guarda lo que hizo la casa (lecturas, eventos y alertas). Esas filas llegan de varios productores: la placa, el simulador, el sembrador de datos de demostración (plan 03-03) y las acciones del usuario. El esquema de la fase 1 no distingue el origen, y los informes y gráficas necesitan etiquetar lo simulado.
- **Decisión:**
  - Columna `source` (`board`, `sim`, `demo`, `app`) en `readings`, `events` y `alerts`, con restricción `CHECK` (`ck_<tabla>_source`) y valor por defecto `board`. Se eligió una columna de cuatro valores y no un booleano `sim`, porque un booleano no distingue las filas vivas del simulador de las sembradas para la demostración, y el sembrador debe reemplazar solo las suyas.
  - Actualización en el lugar: `models.upgrade_schema` agrega la columna con `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`. Corre al iniciar el servidor y con `python -m backend.app.seed --upgrade`; no borra ni reescribe datos y es idempotente.
  - Almacenamiento submuestreado: una lectura de un sensor habilitado se guarda solo si el sensor no tiene fila, si el cambio respecto de la última fila guardada supera estrictamente su `deadband`, o si pasaron al menos 10 s (`HEARTBEAT_S`) desde esa fila. Un valor nulo, un sensor desconocido o uno deshabilitado no guardan nada.
  - Eventos con hora del servidor, cada uno en la misma transacción que el cambio que registra: `light` (cambia el estado reportado de una habitación), `mode`, `config` (encendido manual o edición de regla), `device_online`, `device_offline`, `login`, `logout` y `dev_<tipo>` (evento del dispositivo, a la hora del servidor menos `age_ms`). Los eventos de usuario llevan `user_id`; ninguno guarda contraseñas, el token del dispositivo ni datos de sesión.
  - Tres tipos de alerta: `device_offline` (crítica), `out_of_range` y `sensor_stale`. El umbral `offline_timeout_s` (15 s, tabla `settings`) sirve para la desconexión y también para «sensor sin datos». Los límites `valid_min` y `valid_max` son inclusivos y un límite nulo significa sin límite.
  - Una sola alerta activa (abierta o reconocida) por tipo y origen: el índice parcial único `uq_alert_open` y `INSERT ... ON CONFLICT DO NOTHING`. Reconocer no resuelve: la alerta sigue activa hasta que la condición desaparece y el sistema la resuelve.
  - Vigilante de desconexión en el proceso del servidor, cada 1 s (`ALERT_WATCHDOG=0` solo lo apaga en las pruebas). Tanto el vigilante como la sincronización bloquean la fila del dispositivo (`SELECT ... FOR UPDATE`) antes de decidir, y el vigilante resuelve también una alerta que ya no corresponde, de modo que una carrera perdida se corrige en el siguiente tick.
- **Consecuencias:** la historia crece como mucho una fila por sensor cada 10 s más los cambios mayores que la banda muerta. Un servidor caído no vigila: si el dispositivo sigue callado al volver a arrancar, la alerta se abre en el primer tick. La base `casa` existente se actualiza con `--upgrade`; sus sensores conservan `valid_min` y `valid_max` nulos (sin alerta de rango) hasta que se editen.
- **Reversibilidad:** costly (tres planes de la fase 3 leen `source`, el diagrama entidad-relación y `docs/schema.sql` lo muestran).

## DEC-11 Módulo IR de obstáculos en lugar del HC-SR04

- **Fecha:** 2026-12-08
- **Contexto:** el kit del usuario no incluye un HC-SR04 (previsto en D-05 y en DEC-07, en D6 y D5), pero sí un módulo IR de obstáculos con comparador LM393 (pines GND, +, OUT y EN).
- **Decisión:** el sensor 3 pasa a ser «Obstáculo»: driver `digital`, pin 14 (D5), `params` con `invert` verdadero y `smooth` 1. Se alimenta desde 3V3 y no lleva divisor; EN queda sin conectar con el puente puesto. El disparador es `obstáculo == 1` con `hyst` 0 y la regla de la Sala queda «oscuro Y (obstáculo O movimiento)». El driver `Digital` gana el parámetro `invert` (la salida OUT del módulo queda en bajo con un obstáculo, y con `invert` 1.0 significa siempre «detectado»). El driver `Hcsr04` se conserva en `firmware/drivers.py`, sin uso.
- **Consecuencias:**
  - D6 (GPIO12) queda libre, así que D2 y D6 son ahora las salidas libres (corrige la consecuencia de DEC-07 de una sola salida libre).
  - El divisor de 1 kΩ / 2 kΩ ya no hace falta.
  - La base `casa` se vuelve a sembrar con `seed --reset` y `demo_history --hours 24`; los usuarios deben registrarse de nuevo.
  - La placa debe recibir el firmware y la configuración nuevos antes de sincronizar con el servidor resembrado: el `Digital` anterior ignora `invert` y leería el obstáculo al revés.
  - Los registros anteriores (`docs/pruebas` 01-03, 02-02, 03-01 y 03-02) conservan «Distancia» porque documentan lo ejecutado en su fecha.
  - La distancia de detección se ajusta con el potenciómetro del módulo en la sesión de calibración.
- **Evidencia:** la corrida de pytest de esta tarea y la tabla regenerada `docs/diseno/pines.md`.
- **Reversibilidad:** reversible (cambia la configuración y un parámetro de un driver; el driver `Hcsr04` se conserva).
- **Estado:** reemplazada por DEC-12 (2026-12-08).

## DEC-12 Se retira el módulo IR de obstáculos: la Sala queda con LDR y PIR

- **Fecha:** 2026-12-08
- **Contexto:** el módulo IR de obstáculos de DEC-11 nunca detectó nada: con la mano delante y el potenciómetro girado, la placa leyó 1 en 90 de 90 muestras (según lo informó el usuario), y la calibración de 2026-12-08 registró `obstaculo_ok=no`.
- **Decisión:** el sensor 3 «Obstáculo» se retira de la configuración, del mapa de pines, de los casos del motor, de la herramienta de calibración y de los documentos de diseño. La Sala conserva Luminosidad (LDR, A0, sensor 1) y Movimiento (PIR, D7 / GPIO13, sensor 2). La regla es «oscuro Y movimiento»: `require` luminosidad < umbral con su histéresis (la banda calibrada no cambia) y el único disparador es movimiento == 1. DEC-11 queda reemplazada. El parámetro `invert` del driver `Digital` y el driver `Hcsr04` se conservan en `firmware/drivers.py`, sin uso.
- **Consecuencias:**
  - D5 (GPIO14) y D6 (GPIO12) quedan libres, así que D2, D5 y D6 son las salidas libres.
  - `tools/calibrate.py` pierde los pasos 3 y 4 y su `calibration.txt` pierde las tres líneas del módulo; `docs/evidence/calibration.txt` del 2026-12-08 las conserva porque registra esa corrida.
  - La luz solo se enciende con movimiento en la oscuridad, así que tras un arranque en frío la regla espera los 60 s de calentamiento del PIR.
  - La placa recibe el firmware y la configuración nuevos con `tools/device.py deploy`, sin copiar `device_config.json` (su configuración de red se queda en la placa).
  - La base `casa` no se vuelve a sembrar con este cambio: hasta un `seed --reset` la app sigue listando «Obstáculo» y puede abrir una alerta de sensor sin datos para él.
  - Los registros de pruebas anteriores conservan lo que se ejecutó en su fecha.
- **Evidencia:** la corrida de pytest de esta tarea, la tabla regenerada `docs/diseno/pines.md` y la salida del despliegue registrada en el SUMMARY de la tarea rápida 261208-jvs.
- **Reversibilidad:** reversible (cambia la configuración y documentos; los drivers se conservan).

## DEC-13 La luz de la Sala se mantiene 10 s tras el último movimiento (antes 25 s)

- **Fecha:** 2026-12-08
- **Contexto:** en la maqueta el PIR (HC-SR501, jumper en H, perilla de tiempo al mínimo) emite pulsos de 1 a 2 s mientras hay movimiento, con huecos de hasta unos 10 s entre pulsos (captura de banco del 2026-12-08: `000010000010000011000000000010000100000000010000001000011...`). El usuario quiere la luz encendida mientras haya movimiento y apagada poco después de que cese; con `hold_s` 25 la luz seguía encendida 25 s después del último pulso.
- **Decisión:** `auto.hold_s` de la Sala pasa de 25 a 10 s. Sigue cubriendo los huecos entre pulsos sin parpadeo y apaga la luz poco después de que se detiene el movimiento. El valor por defecto de `rooms.hold_s` (semilla y base) también pasa a 10. No cambian el umbral calibrado de luminosidad (14677, histéresis 3490), `min_on_s` ni `min_off_s`.
- **Consecuencias:**
  - `shared/sala_config.json`, el ejemplo de `docs/contract.md`, el valor por defecto de `backend/app/seed.py` y de `backend/app/models.py` y `docs/schema.sql` pasan a 10.
  - La base `casa` en marcha se actualiza sin `seed --reset`: se fija `rooms.hold_s = 10` de la Sala y se incrementa `config_version`; la placa recibe la configuración nueva en su siguiente sincronización.
  - Los casos del motor que pasan `hold_s` explícito no cambian.
  - Los registros de pruebas anteriores conservan lo que se ejecutó en su fecha.
- **Evidencia:** la corrida de pytest de la tarea rápida 261208-lok y su SUMMARY (versiones de configuración antes y después y `applied_version` de la placa).
- **Reversibilidad:** reversible (un valor de configuración; se vuelve a 25 desde la app o con otra versión de configuración).

## DEC-14 La luz de la Sala se enciende de noche O con movimiento (antes oscuro Y movimiento)

- **Fecha:** 2026-12-08
- **Contexto:** con la regla «oscuro Y movimiento» (DEC-12) la luz nunca se encendía de día ni solo por estar oscuro. El usuario pidió que los dos sensores sean independientes: la noche o el movimiento encienden la luz.
- **Decisión:** la condición de luminosidad (`<` 14539, histéresis 1952, los valores calibrados) pasa de `require` a `trigger`; `require` queda vacío y los disparadores son, en orden, luminosidad (posición 0) y movimiento (posición 1). Con la LDR tapada (Noche) la luz queda encendida mientras siga oscuro y se apaga `hold_s` (10 s, DEC-13) después de destaparla; con movimiento (de día o de noche) se enciende y se apaga 10 s después de que cesa. DEC-12 y DEC-13 conservan lo demás (sensores, retención, `min_on_s`, `min_off_s`).
- **Consecuencias:**
  - El motor (`shared/engine.py`) no cambia: un `require` vacío da `req_ok` verdadero y basta cualquier disparador. No hace falta volver a desplegar el firmware.
  - `shared/engine_cases.py` agrega los casos de oscuridad sola, movimiento solo con luz, ninguno y la histéresis del disparador de oscuridad.
  - El texto de motivo de la app dice «está oscuro (luminosidad X < umbral Y)» o «movimiento detectado»; la etiqueta Día / Noche busca la regla `<` en `require` o en `trigger`; el editor de regla sigue permitiendo editar umbral e histéresis de la luminosidad y explica la regla.
  - La base `casa` en marcha se actualiza sin `seed --reset`: la regla de luminosidad pasa a `trigger` (posición 0, movimiento posición 1) y se incrementa `config_version`; la placa recibe la configuración en su siguiente sincronización. El servidor web en marcha necesita reiniciarse para ver los cambios de la app.
  - Los registros de pruebas anteriores conservan lo que se ejecutó en su fecha.
- **Evidencia:** la corrida de pytest de la tarea rápida 261208-q09 y su SUMMARY (versiones de configuración antes y después y `applied_version` de la placa).
- **Reversibilidad:** reversible (mover la regla de luminosidad de nuevo a `require`).
