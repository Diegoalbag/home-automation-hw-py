# Contrato de sincronización y documento de configuración

Referencia única para el backend (Fase 2), el firmware y el simulador. Los identificadores van tal cual en inglés. Las pruebas de `tests/test_contract.py` validan los ejemplos de la sección 7 contra los modelos pydantic de `backend/app/main.py` y comprueban que cada clave de `shared/sala_config.json` está documentada aquí (D-10).

## 1. Transporte

- La placa (ESP8266) siempre inicia la comunicación. El backend nunca se conecta al dispositivo.
- HTTP/1.0 con `Connection: close`, cuerpo JSON en UTF-8. Cliente: `firmware/httpmini.py`.
- El backend se direcciona con una IP literal y el puerto 8000. Sin nombres de host y sin mDNS.
- Cada petición tiene un tiempo límite duro de 3 s en el dispositivo.
- Peticiones y respuestas de unos 4 KB como máximo: el dispositivo lee como mucho 4096 bytes (`max_resp`). Si el documento de configuración crece, hay que subir `max_resp` de forma deliberada.
- El dispositivo ignora cualquier respuesta que no sea 200 y sigue ejecutando su configuración actual. El bucle de control nunca espera a la red.

## 2. `GET /ping?dev=<device_id>&up=<uptime_ms>`

Comprobación de alcance que el dispositivo envía al arrancar hasta recibir el primer 200.

- Respuesta: `{"ok": true, "t": "<UTC ISO>"}`.
- La línea del registro de acceso del backend (IP del cliente, `dev`, `up`) es la evidencia del arranque en frío.

## 3. `POST /api/device/sync`

Cabecera obligatoria `X-Device-Token`. El servidor busca el dispositivo cuyo nombre es `device_id` y compara el sha256 del token con `devices.token_hash` en tiempo constante. Dispositivo desconocido, token ausente o incorrecto: 401 (falla cerrado, sin distinguir los casos). Cuerpo inválido: 422.

### Petición

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `device_id` | texto (1 a 32) | Nombre del dispositivo, p. ej. `casa-sala` |
| `config_version` | entero >= 0 | Versión del documento que el dispositivo está aplicando |
| `uptime_ms` | entero | Milisegundos desde el arranque |
| `heap_free` | entero | Memoria libre, -1 si no se conoce |
| `readings[]` | lista, máximo 32 | Lecturas: `sensor_id`, `value` (`null` si aún no hay muestra), `age_ms` |
| `lights[]` | lista, máximo 16 | Estado de las luces: `room_id`, `on`, `reason` (código de la sección 5) |
| `events[]` | lista, máximo 16 | Eventos: `type`, `age_ms`; `boot` en el primer informe |
| `diag` | objeto | Diagnóstico: `ticks`, `max_gap_ms`, `net_ok`, `net_fail`, `hc_fails`, `mem_free` |
| `sim` | booleano, opcional | Solo el simulador (`tools/simulator.py`) envía `true`; el servidor lo guarda en `settings.device_source` y la interfaz lo rotula "simulador". La placa real no lo envía (vale `false`) |

`max_gap_ms` es el mayor intervalo entre vueltas del bucle de control desde el último informe aceptado. Debe ser pequeño aunque la red falle.

### Respuesta

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `server_time` | texto | Hora UTC del servidor en ISO 8601 |
| `config_version` | entero | Versión vigente en el servidor |
| `config` | objeto | Solo cuando `config_version` del servidor difiere de la del dispositivo, sea mayor o menor. Siempre el documento completo, nunca un parche. Compacto, mide menos de 3500 bytes (el dispositivo lee como mucho 4096) |

### Reglas

- El servidor pone la hora y deduce el instante de cada lectura a partir de `age_ms`. El dispositivo nunca envía hora de reloj.
- El modo Manual es estado deseado dentro de la configuración (`mode`, `manual_on`) y cada cambio incrementa `version`.
- El servidor guarda el documento en la base de datos y lo construye con `build_device_config()`. Envía `config` siempre que la `config_version` del dispositivo difiera de `settings.config_version` (más antigua o más nueva); si coinciden, responde sin `config`.
- Cada sincronización aceptada actualiza `devices` (`last_seen_at`, `online`, `applied_version`), `sensors.last_value` y `sensors.last_at` (hora del servidor menos `age_ms`; un `value` nulo conserva el anterior), `rooms.light_on`, `rooms.light_reason` y `rooms.light_at`, y `settings.device_source` (`sim` o `board`). Los ids de sensor o habitación desconocidos se ignoran. Desde la Fase 3 cada sincronización también guarda lecturas submuestreadas, eventos y alertas, según `docs/decisiones.md` DEC-10.
- El indicador "en línea" de la interfaz se calcula solo con `devices.last_seen_at`: en línea mientras la última señal tenga menos de 5 s.

## 4. Documento de configuración

`shared/sala_config.json` es el ejemplo canónico y también la configuración que el firmware lleva por defecto.

### Raíz

| Clave | Descripción |
|-------|-------------|
| `version` | Entero; sube con cada cambio |
| `sync_ms` | Periodo entre sincronizaciones, en milisegundos |
| `sensors` | Lista de sensores |
| `rooms` | Lista de habitaciones |

### `sensors[]`

| Clave | Descripción |
|-------|-------------|
| `id` | Identificador del sensor |
| `room_id` | Habitación a la que pertenece |
| `name` | Nombre visible |
| `unit` | Unidad (`raw`, `cm`) o `null` |
| `driver` | `adc`, `digital` o `hcsr04` |
| `pin` | Número GPIO del chip identificado; para el driver `adc`, el canal ADC (0, pin A0, en el ESP8266); o `null` |
| `poll_ms` | Periodo de muestreo |
| `deadband` | Cambio mínimo para informar un valor nuevo |
| `params` | Parámetros del driver, ver abajo |

Claves de `params`:

| Clave | Driver | Descripción |
|-------|--------|-------------|
| `oversample` | `adc` | Muestras promediadas por lectura |
| `smooth` | todos | Tamaño de la ventana del filtro |
| `median` | `hcsr04` | `true` usa la mediana superior en lugar de la media |
| `warmup_s` | `digital` | Segundos de calentamiento del PIR |
| `invert` | `digital` | `true` invierte el nivel leído, para salidas activas en bajo como el módulo IR de obstáculos; así 1 = detectado |
| `echo_pin` | `hcsr04` | GPIO del pin ECHO, o `null` |
| `timeout_us` | `hcsr04` | Tiempo máximo de espera del eco |
| `max_cm` | `hcsr04` | Distancia máxima válida |

### `rooms[]`

| Clave | Descripción |
|-------|-------------|
| `id` | Identificador de la habitación |
| `name` | Nombre visible |
| `light` | Objeto con `pin` (GPIO o `null`) y `active_high` (`true` si el nivel alto enciende) |
| `mode` | `auto` o `manual` |
| `manual_on` | Estado pedido en modo Manual |
| `default_on` | Estado cuando no hay bloque `auto` |
| `auto` | Reglas automáticas: `require`, `trigger`, `hold_s`, `min_on_s`, `min_off_s` |

### Condición (elementos de `require` y `trigger`)

| Clave | Descripción |
|-------|-------------|
| `sensor_id` | Sensor evaluado |
| `op` | `<`, `<=`, `>`, `>=` o `==` |
| `threshold` | Umbral |
| `hyst` | Histéresis |

### Semántica de los pines (D-07)

`pin`, `echo_pin` y `light.pin` son números GPIO del chip identificado (para el driver `adc`, `pin` es el canal ADC, el 0, que es el pin A0). `Pin(n)` usa el número GPIO, nunca la etiqueta `Dn` de la placa. El ESP8266 tiene un solo canal analógico, así que una placa admite como máximo un sensor `adc`. Valen `null` hasta que se ejecuta `esptool chip-id` y se escribe `firmware/pins.py`. El firmware se niega a iniciar un sensor o una luz cuyo pin sea `null`. Las pruebas comparan solo conjuntos de claves, así que escribir pines o recalibrar el LDR no deja obsoleto el ejemplo de la sección 7.

## 5. Semántica del motor (D-09, D-10, D-11)

Implementada en `shared/engine.py`, la misma para backend, simulador y firmware.

- Todas las condiciones de `require` activas Y alguna de `trigger` activa: la luz se enciende.
- `hold_s`: la luz se mantiene encendida durante `hold_s` segundos tras el último momento en que se cumplieron ambas partes.
- Si `require` deja de cumplirse (hay luz ambiente), la luz se apaga de inmediato, sujeta a `min_on_s`.
- Histéresis por operador: `<` y `<=` se liberan en `threshold + hyst`; `>` y `>=` se liberan en `threshold - hyst`; `==` ignora `hyst`.
- Una lectura `null` conserva el estado anterior de esa condición.
- `min_on_s` y `min_off_s` bloquean un cambio hasta que pasa ese tiempo desde el último cambio. El primer cambio tras el arranque es inmediato.
- El modo Manual ignora los sensores y los tiempos mínimos.
- Sin bloque `auto`, la luz sigue `default_on`.

### Códigos de motivo

La interfaz construye el texto en español a partir de estos códigos.

| Código | Significado |
|--------|-------------|
| `manual` | Modo Manual, manda `manual_on` |
| `default` | Sin bloque `auto`, manda `default_on` |
| `auto:trigger` | Se cumplen `require` y algún `trigger` |
| `auto:hold` | Se mantiene encendida durante `hold_s` |
| `auto:idle` | Apagada, no se cumple la regla |
| `auto:dwell` | Un cambio queda bloqueado por `min_on_s` o `min_off_s` |

## 6. Correspondencia con la base de datos

| Documento | Base de datos |
|-----------|---------------|
| `rooms[].auto.hold_s` | `rooms.hold_s` |
| `rooms[].auto.min_on_s` | `rooms.min_on_s` |
| `rooms[].auto.min_off_s` | `rooms.min_off_s` |
| `rooms[].light.pin` | `rooms.light_pin` |
| `rooms[].light.active_high` | `rooms.light_active_high` |
| `require` o `trigger` | `rules.role` |
| posición en la lista | `rules.position` |
| `hyst` | `rules.hysteresis` |
| `sensors[].params` | `sensors.params_json` |
| `version` | `settings.config_version` |
| `sync_ms` | `settings.sync_ms` |
| origen del último informe (`sim` o `board`) | `settings.device_source` |

## 7. Ejemplos

Petición:

```json request
{
  "device_id": "casa-sala",
  "config_version": 1,
  "uptime_ms": 123456,
  "heap_free": 18000,
  "readings": [
    {"sensor_id": 1, "value": 21000, "age_ms": 40},
    {"sensor_id": 2, "value": 0, "age_ms": 80},
    {"sensor_id": 3, "value": null, "age_ms": 0}
  ],
  "lights": [
    {"room_id": 1, "on": false, "reason": "auto:idle"}
  ],
  "events": [
    {"type": "boot", "age_ms": 0}
  ],
  "diag": {
    "ticks": 1200,
    "max_gap_ms": 112,
    "net_ok": 3,
    "net_fail": 0,
    "hc_fails": 0,
    "mem_free": 18000
  }
}
```

Respuesta cuando las versiones coinciden (sin `config`):

```json response
{
  "server_time": "2026-11-14T12:00:00+00:00",
  "config_version": 1
}
```

Respuesta con una versión nueva (documento completo):

```json response
{
  "server_time": "2026-11-14T12:00:01+00:00",
  "config_version": 2,
  "config": {
    "version": 2,
    "sync_ms": 1000,
    "sensors": [
      {
        "id": 1,
        "room_id": 1,
        "name": "Luminosidad",
        "unit": "raw",
        "driver": "adc",
        "pin": null,
        "poll_ms": 200,
        "deadband": 500,
        "params": {"oversample": 16, "smooth": 8}
      },
      {
        "id": 2,
        "room_id": 1,
        "name": "Movimiento",
        "unit": null,
        "driver": "digital",
        "pin": null,
        "poll_ms": 100,
        "deadband": 0,
        "params": {"warmup_s": 60, "smooth": 1}
      },
      {
        "id": 3,
        "room_id": 1,
        "name": "Obstáculo",
        "unit": null,
        "driver": "digital",
        "pin": null,
        "poll_ms": 100,
        "deadband": 0,
        "params": {"invert": true, "smooth": 1}
      }
    ],
    "rooms": [
      {
        "id": 1,
        "name": "Sala",
        "light": {"pin": null, "active_high": true},
        "mode": "auto",
        "manual_on": false,
        "default_on": false,
        "auto": {
          "require": [
            {"sensor_id": 1, "op": "<", "threshold": 16000, "hyst": 4000}
          ],
          "trigger": [
            {"sensor_id": 3, "op": "==", "threshold": 1, "hyst": 0},
            {"sensor_id": 2, "op": "==", "threshold": 1, "hyst": 0}
          ],
          "hold_s": 25,
          "min_on_s": 3,
          "min_off_s": 1
        }
      }
    ]
  }
}
```

## 8. Aplicación de la configuración en el dispositivo

Qué hace la placa con el `config` de la sección 3 y cómo lo conserva (Plan 02-03). El dispositivo trata el documento recibido como entrada no confiable.

- Del `config` el dispositivo toma solo `version`, `sync_ms` (limitado a 500..60000 ms) y, por cada habitación con el mismo `id`, `mode`, `manual_on`, `default_on` y `auto`. Una habitación que llega sin `auto` pierde las reglas y sigue `default_on`.
- Los pines (`pin`, `echo_pin`), los drivers, `active_high` y la lista de sensores salen solo del `sala_config.json` desplegado. Cambiar el hardware significa editar ese archivo y volver a desplegar (`tools/device.py deploy`). Las habitaciones que solo existen en el documento recibido se ignoran.
- Aplica cualquier versión distinta de la suya, mayor o menor. Un documento inválido (sin `version` entera, con `mode` distinto de `auto` o `manual`, con un `op` fuera de `<`, `<=`, `>`, `>=`, `==` o con un umbral no numérico) se rechaza, se imprime `cfg rechazada` y sigue corriendo el documento actual.
- Cada versión nueva aceptada se guarda en la memoria flash como `sala_config.json`: primero se escribe `sala_config.json.tmp` y después se renombra sobre el archivo principal (si el sistema de archivos no deja renombrar sobre uno existente, se borra el principal y se renombra de nuevo). Solo se escribe cuando cambia la versión, nunca en cada sincronización. Se imprime `cfg v=<versión>`.
- Al arrancar, antes de cualquier actividad de red, la placa carga ese documento (si el principal falta o no se puede leer, usa el `.tmp`) y el bucle de control ya enciende o apaga según el último modo guardado. La luz nunca espera al Wi-Fi ni al backend.
- Al perderse el Wi-Fi se imprime `net perdida` y la placa vuelve a unirse recorriendo su lista de redes conocidas en orden (primero el hotspot, después la red de respaldo). Si el backend rechaza o no contesta, la sincronización se reintenta cada `sync_ms` sin reiniciar.
- La salida serie solo muestra SSID, IP, versiones y contadores; nunca el token del dispositivo ni una contraseña de Wi-Fi (D-13).
- La dirección del backend se cambia con `tools/device.py set-host <ip>` (una sola llamada a mpremote) y la placa se reinicia.
- `device_config.json` admite la clave opcional `join_s` (segundos de espera por red al unirse, 15 por omisión).
