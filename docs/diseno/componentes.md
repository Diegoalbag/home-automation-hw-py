# Lista de componentes

Escrita a mano a partir de `.planning/phases/01-print-started-and-hotspot-proven/01-RESEARCH.md` (sección 3) y del plan `01-06`. Los valores que solo conoce quien armó la maqueta quedan marcados como `[[PENDIENTE: valor usado en la maqueta]]` para completarlos antes de entregar. Las conexiones por pin salen de `pines.md` (generado).

| Componente | Cantidad | Función | Conexión | Notas |
|------------|----------|---------|----------|-------|
| Placa ESP8266 (ESP8266MOD, puente USB CP2102) | 1 | Ejecuta el firmware MicroPython: lee los sensores, aplica las reglas con `shared/engine.py` y habla con el servidor | USB al portátil para flashear y alimentar | Un solo canal analógico (A0). Modelo exacto de la placa: `[[PENDIENTE: valor usado en la maqueta]]` |
| LDR (fotorresistencia) | 1 | Mide la luz de la sala: la regla automática enciende la luz cuando está oscuro | Variante A (la placa ya divide A0): 3V3, LDR, A0, 10 kΩ, GND. Variante B (A0 sin divisor): 3V3, 27 kΩ, LDR, A0, 10 kΩ, GND | La variante la decide la prueba de rango de A0 (`tools/calibrate.py`) antes de conectar el LDR. Resistencias usadas: `[[PENDIENTE: valor usado en la maqueta]]` |
| Sensor de movimiento PIR HC-SR501 | 1 | Detecta presencia: es uno de los dos disparadores de la regla (noche O movimiento, DEC-14) | Alimentación a VIN (5 V), salida OUT al pin de la tabla `pines.md` (3,3 V, directo al GPIO), GND común | Puente en posición H y los dos potenciómetros al mínimo; el sensor necesita unos 60 s de calentamiento tras un encendido en frío |
| Luz de la Sala: LED con su resistencia, transistor NPN o MOSFET de nivel lógico | 1 canal de luz | Es la luz que enciende y apaga la placa | GPIO de luz a la base o compuerta con 1 kΩ, resistencia de 100 kΩ de la base o compuerta a GND, el LED con su resistencia desde 5 V al colector o drenador | Tipo de transistor y valor de la resistencia del LED: `[[PENDIENTE: valor usado en la maqueta]] ` |
| Protoboard y cables de conexión | `[[PENDIENTE: valor usado en la maqueta]]` | Unen la placa, los sensores y la luz | Tierra común para todos los componentes | No se conectan los pines D3, D4, D8, D0, TX ni RX (arranque y programación) |
| Cable USB y cargador | 1 | Alimentan la placa y permiten flashearla | USB del portátil o de un cargador | La prueba de corte de energía se hace desconectando este cable |
| Teléfono con punto de acceso Wi-Fi (hotspot) | 1 | Red a la que se conectan la placa y el portátil en la defensa | Wi-Fi de 2,4 GHz | No se depende del Wi-Fi del salón ni de internet |
| Portátil con el backend y PostgreSQL 18 | 1 | Ejecuta la aplicación web (FastAPI), la base de datos y el simulador de pruebas | Mismo hotspot que la placa | El servidor escucha en todas las interfaces, puerto 8000 |
