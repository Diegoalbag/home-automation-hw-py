**Proyecto Integrador — Ingeniería en Sistemas**

**Casa Domótica: maqueta de vivienda con iluminación automática controlada por sensores**

**Alumno:** [[PENDIENTE: nombre]] | **Matrícula:** [[PENDIENTE: matrícula]] | **Docente:** [[PENDIENTE: nombre del docente]] | **Fecha:** [[PENDIENTE: fecha]]

# Informe de avance

## 1. Resumen del proyecto

El proyecto integra una maqueta física, una aplicación web y una base de datos. La maqueta es una vivienda impresa en 3D (una habitación, la Sala) cuya luz reacciona en tiempo real a tres sensores: un fotorresistor (LDR) para la luz ambiente, un sensor de movimiento PIR HC-SR501 y un sensor ultrasónico HC-SR04 que detecta la mano cerca. Un microcontrolador ESP8266 con MicroPython lee los sensores, aplica la regla de iluminación y se comunica con un servidor en Python que corre en la laptop, conectados por el hotspot de un celular para no depender de la red del aula.

Desde la aplicación web, un usuario registrado podrá elegir el modo de cada habitación (Automático, con umbrales editables, o Manual, con un interruptor), ver las lecturas en vivo y consultar el historial, las alertas y los reportes almacenados en la base de datos.

**Objetivo central:** durante la defensa, un cambio en un sensor de la maqueta cambia la luz y aparece en la aplicación, y un ajuste hecho en la aplicación cambia el comportamiento de la casa.

## 2. Arquitectura

| Capa | Componente | Función |
|---|---|---|
| Maqueta | ESP8266 + MicroPython 1.29 | Lee sensores, evalúa la regla y controla el LED; sigue funcionando con la última configuración si pierde la conexión |
| Comunicación | HTTP + JSON (`POST /api/device/sync`) | La placa envía lecturas y estado; el servidor responde con la configuración vigente cuando cambia su versión |
| Servidor | Python 3.14, FastAPI, Uvicorn | API del dispositivo, páginas web y actualizaciones en vivo (SSE) |
| Base de datos | PostgreSQL 18, SQLAlchemy 2.1 | Usuarios, dispositivos, habitaciones, sensores, reglas, configuración, lecturas, eventos y alertas |
| Interfaz | Jinja2, HTMX, Pico CSS, Chart.js | Panel en español, sin paso de compilación ni dependencias de internet |

La regla de iluminación vive en un solo archivo (`shared/engine.py`) que usan la placa, el servidor y el simulador, así el comportamiento es idéntico en los tres. La regla de la Sala es «oscuro **Y** (mano cerca **O** movimiento)», con histéresis en cada umbral, un tiempo de mantenimiento (`hold_s`) y tiempos mínimos de encendido y apagado para evitar parpadeos.

## 3. Estado actual

El trabajo se divide en cuatro fases. La fase 1 (base técnica y conexión real) lleva 4 de 6 planes terminados.

| Componente | Estado | Detalle |
|---|---|---|
| Maqueta impresa | Terminada | Una habitación con frente abierto, techo a dos aguas y muebles; falta montar la electrónica |
| Servidor y API del dispositivo | Terminado (base) | `/ping` y `/api/device/sync` funcionando y probados |
| Motor de reglas compartido | Terminado | Casos de prueba comunes para portátil y placa |
| Firmware de la placa | Terminado en portátil | Probado con hardware simulado contra el servidor real; adaptado al ESP8266 |
| Base de datos | Terminada (esquema) | 9 tablas genéricas; agregar un sensor es insertar filas, no cambiar el esquema |
| Contrato de comunicación | Documentado | Formato de mensajes, regla y versiones de configuración (`docs/contract.md`) |
| Placa real y hotspot | Siguiente paso | Grabar MicroPython, medir memoria y probar la conexión por el hotspot |
| Sensores en protoboard | Pendiente | Cableado, calibración del LDR y prueba física completa |
| Inicio de sesión y panel en vivo | Planificado (fase 2) | Modo Automático/Manual desde la aplicación |
| Historial, alertas y reportes | Planificado (fase 3) | Gráficas, alertas con reconocimiento y reporte imprimible |

**Pruebas:** 70 pruebas automáticas con pytest, todas aprobadas. Cubren el motor de reglas, el cliente HTTP de la placa contra el servidor real, el bucle de control con fallas de red simuladas, la herramienta de despliegue, los modelos de base de datos y el contrato de comunicación. Cada prueba queda registrada con su evidencia en `docs/pruebas/`.

## 4. Decisiones técnicas relevantes

- **ESP8266 en lugar de ESP32:** la placa disponible es un ESP8266. Se adaptó el firmware a su única entrada analógica (A0) y a su memoria más limitada (unos 38 KB); se agregó la medición de memoria libre para validarlo en la placa real.
- **PostgreSQL en lugar de SQLite:** base de datos local en la laptop, con claves foráneas y restricciones de integridad.
- **Cliente HTTP propio para la placa:** con tiempo límite estricto, para que un servidor caído nunca congele el control de la luz.
- **Sondeo HTTP en lugar de MQTT:** menos piezas que instalar y configurar, y más fácil de depurar para una demostración sin internet.
- **Seguridad básica:** el esquema guarda las contraseñas y la clave del dispositivo solo como hash; el inicio de sesión (fase 2) usará Argon2 y una sesión firmada.

## 5. Próximos pasos

1. Identificar y grabar la placa con MicroPython, validar la memoria libre (mínimo 10 KB durante 5 minutos) y probar la conexión por el hotspot.
2. Cablear los sensores y el LED en la protoboard, calibrar el LDR y realizar la prueba física completa.
3. Fase 2: inicio de sesión, panel en vivo y control Automático/Manual desde la aplicación.
4. Fase 3: almacenamiento de lecturas y eventos, alertas, parámetros de sensores, gráficas y reporte imprimible.
5. Fase 4: montaje y calibración de la maqueta, documentación final, presentación y ensayo de la defensa.

## 6. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Memoria insuficiente en el ESP8266 | Medición de memoria en la placa; alternativa de enviar el código precompilado |
| Conexión por el hotspot del celular | Red de respaldo configurada y prueba temprana con el firewall en su estado del día de la defensa |
| Falla del servidor durante la demo | La placa sigue aplicando las últimas reglas sin conexión |
| Tiempo de entrega | Avance por fases que siempre dejan algo demostrable |
