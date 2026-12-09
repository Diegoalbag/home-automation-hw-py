# 1. Portada

[[PENDIENTE: logo de la institución]]

**Institución:** [[PENDIENTE: nombre de la institución]]

**Asignatura:** Proyecto Integrador (Ingeniería en Sistemas) [[PENDIENTE: confirmar el nombre oficial de la asignatura]]

**Proyecto:** Casa Domótica: maqueta de vivienda con iluminación automática controlada por sensores

**Integrante:** [[PENDIENTE: nombre del estudiante]]

**Matrícula:** [[PENDIENTE: matrícula]]

**Docente:** [[PENDIENTE: nombre del docente]]

**Fecha de entrega:** [[PENDIENTE: fecha de entrega]]

Borrador inicial, 16 de noviembre de 2026

# 2. Introducción

**Nota sobre este borrador:** este documento describe el proyecto tal como está el 16 de noviembre de 2026, durante la fase 1 de 4 del plan de trabajo. Los elementos marcados como Planificado o En desarrollo todavía no están construidos o no están terminados; los marcadores resaltados en amarillo, con la palabra PENDIENTE entre corchetes dobles, señalan datos personales, fotografías, capturas, resultados y conclusiones que se completarán en la versión final.

Casa Domótica es una maqueta de vivienda impresa en 3D, de una sola habitación (la Sala), cuya iluminación reacciona en tiempo real a lo que miden tres sensores: un fotorresistor (LDR) que mide la luz ambiente, un sensor de movimiento PIR HC-SR501 y un sensor de distancia ultrasónico HC-SR04. Una placa ESP8266 con MicroPython lee los sensores, aplica una regla y enciende o apaga la luz. Una aplicación web en Python, hecha con FastAPI, permitirá a un usuario registrado elegir para cada habitación entre el modo Automático, con umbrales editables, y el modo Manual, con un interruptor en pantalla, además de ver el estado en vivo y consultar el historial, las alertas y los reportes guardados en una base de datos PostgreSQL local.

El propósito del proyecto es integrar en una sola solución los tres elementos que pide el curso: una maqueta funcional, una aplicación para gestionar y consultar el sistema, y una documentación formal. Es importante porque obliga a resolver el problema completo, desde la lectura de un sensor hasta el dato guardado y mostrado, y porque el sistema funciona dentro de una red local sin depender de internet.

El valor central del proyecto, que orienta todas las decisiones, es el siguiente: en la defensa en vivo, un cambio en un sensor de la maqueta cambia visiblemente la luz y aparece en la aplicación, y un ajuste hecho en la aplicación cambia el comportamiento de la casa.

# 3. Planteamiento del problema

## 3.1 ¿Cuál es el problema?

En una vivienda las luces suelen quedar encendidas en habitaciones vacías, o hay que buscar el interruptor en la oscuridad al entrar. Las soluciones comerciales de domótica resuelven esa necesidad, pero muchas dependen de servicios en la nube, requieren conexión permanente a internet o tienen un costo elevado para un uso doméstico sencillo. Además, suelen ser cajas cerradas que no permiten entender ni ajustar la regla que decide cuándo se enciende una luz.

## 3.2 ¿A quién afecta?

Afecta a los hogares que desperdician energía por luces olvidadas, a las personas con movilidad reducida para quienes accionar un interruptor es una molestia real, y a quienes desean automatizar su vivienda con un sistema local, económico y comprensible. En el ámbito académico, afecta también a los estudiantes que necesitan un ejemplo completo y verificable de integración entre hardware, software y base de datos.

## 3.3 ¿Por qué es importante solucionarlo?

Automatizar la iluminación de forma local contribuye al ahorro de energía, mejora la comodidad al evitar gestos repetitivos y aumenta la seguridad al iluminar un espacio cuando alguien entra en la oscuridad. Estas ventajas se plantean de forma cualitativa; el proyecto no pretende medir un ahorro. Resolverlo en una maqueta permite además demostrar el principio con bajo costo y repetirlo en cualquier habitación real.

## 3.4 Justificación

El proyecto se justifica por cuatro razones. Primera, usa hardware abierto y de bajo costo: una placa ESP8266, sensores comunes y piezas impresas. Segunda, opera en una red local mediante el punto de acceso de un teléfono, de modo que la demostración no depende de internet. Tercera, emplea un solo lenguaje, Python en el servidor y MicroPython en la placa, lo que reduce la cantidad de herramientas que hay que dominar y explicar. Cuarta, entrega una maqueta que muestra una respuesta automatizada medible, tal como exige el documento del curso: la maqueta no es decorativa, ya que sus luces reaccionan a lecturas de sensores.

# 4. Objetivos

## 4.1 Objetivo general

Desarrollar un sistema de domótica compuesto por una maqueta impresa en 3D, una aplicación web y una base de datos, en el que la iluminación de la maqueta responda en tiempo real a sensores de luz, presencia y distancia, y en el que el usuario pueda configurar y supervisar ese comportamiento desde la aplicación.

## 4.2 Objetivos específicos

- Diseñar y construir una maqueta funcional de una habitación (la Sala) con un canal de luz controlado por la placa.
- Integrar un fotorresistor, un sensor de movimiento PIR HC-SR501 y un sensor de distancia HC-SR04 con una placa ESP8266 programada en MicroPython.
- Implementar en la placa un motor de reglas con histéresis y tiempos mínimos de encendido y apagado que evite el parpadeo de la luz.
- Desarrollar una aplicación web en español con registro, inicio de sesión, modo Automático y Manual por habitación, umbrales editables y vista en vivo.
- Implementar una base de datos PostgreSQL que almacene usuarios, configuración, sensores, reglas, lecturas, eventos y alertas, y exportar su esquema como entregable.
- Generar alertas de dispositivo desconectado, de lectura fuera de rango y de sensor sin datos, y permitir su reconocimiento.
- Ofrecer historial, gráficas y un reporte imprimible que se pueda guardar como PDF desde el navegador.
- Realizar y documentar pruebas de funcionamiento con evidencia trazada a los requerimientos.

# 5. Alcance del proyecto

El proyecto incluye una maqueta de una sola habitación con una luz, el firmware de la placa, el servidor con su base de datos PostgreSQL local, una aplicación web en español y la documentación con sus evidencias. La demostración funciona sobre el punto de acceso de un teléfono, sin internet. La tabla resume cada funcionalidad y su estado a la fecha; los estados usados son Implementado y probado, Probado en portátil pendiente en placa, En desarrollo y Planificado.

| Funcionalidad | Descripción | Estado a la fecha |
|---------------|-------------|-------------------|
| Maqueta de la Sala con un canal de luz | Maqueta impresa de una habitación con frente abierto, techo a dos aguas y muebles; una luz conmutada mediante un transistor (DEC-01, D-06) | En desarrollo |
| Bucle de control del firmware | Lectura de sensores y regla con histéresis y tiempos mínimos, sin esperar a la red | Probado en portátil, pendiente en placa |
| Sincronización con el backend | La placa envía lecturas, estado de la luz y eventos cada segundo y recibe la configuración cuando cambia | En desarrollo |
| Registro e inicio de sesión | Cuentas de usuario con contraseña guardada como hash | Planificado |
| Modo Automático y Manual por habitación | Cambio de modo y encendido manual desde la aplicación | Planificado |
| Umbrales y configuración de sensores editables | Edición de la regla Automática, de cada sensor y de los parámetros globales | Planificado |
| Vista en vivo | Lecturas, estado de la luz, motivo y última señal de la placa sin recargar la página | Planificado |
| Alertas | Dispositivo desconectado, lectura fuera de rango y sensor sin datos, con reconocimiento | Planificado |
| Historial y reportes | Consulta filtrada, gráficas y reporte imprimible | Planificado |
| Esquema de la base de datos PostgreSQL | Nueve tablas con restricciones, exportadas en `docs/schema.sql` | Implementado y probado |
| Registro de lecturas y eventos en la base de datos | Almacenamiento con marca de tiempo del servidor | Planificado |
| Operación sin conexión sobre el punto de acceso del teléfono | Reconexión automática y cambio de dirección con un solo comando | En desarrollo |
| Documentación y evidencias | Este borrador, el registro de decisiones, el contrato y las tablas de pruebas | En desarrollo |

# 6. Limitaciones

- El sistema es un prototipo y funciona en un ambiente controlado.
- La maqueta es una representación a escala de una sola habitación (DEC-01), no de una vivienda completa.
- Hay un solo canal de luz de encendido y apagado; no hay atenuación ni iluminación de color.
- La placa ESP8266 tiene una única entrada analógica, por lo que admite un solo sensor analógico; con las reglas de pines actuales caben como máximo dos canales de luz (DEC-07).
- Todo ocurre en la red local: no hay conexión a la nube.
- Hay un solo dispositivo y un solo tipo de usuario.
- La comunicación usa HTTP sin cifrado en una red cerrada y se autentica con un token del dispositivo guardado como hash.
- La latencia entre un cambio en la aplicación y la respuesta de la maqueta es de aproximadamente 1 s, por el periodo de sincronización.
- Los umbrales dependen de la iluminación del lugar y deben calibrarse en la sala de la presentación.
- Quedan fuera de alcance: piezas móviles como puertas o ventanas, zumbador u otros actuadores, aplicación móvil o de escritorio nativa, notificaciones por correo, mensaje o push, inteligencia artificial y actualización del firmware por aire.

# 7. Descripción de la solución propuesta

## 7.1 Funcionamiento de la maqueta

La maqueta es una habitación, la Sala, con una luz. La regla automática por defecto (D-09) se lee así: la luz se enciende si está oscuro y hay presencia. Está oscuro cuando el valor del LDR es menor de 16000, con una histéresis de 4000. Hay presencia cuando la distancia medida por el HC-SR04 es menor de 10 cm (histéresis de 4 cm), es decir, una mano cerca del sensor, o cuando el sensor PIR detecta movimiento. Una vez cumplida la regla, la luz se mantiene encendida 25 s; además, la luz permanece al menos 3 s encendida y 1 s apagada antes de poder cambiar, para evitar el parpadeo. El PIR necesita 60 s de calentamiento tras el arranque. Estos valores están en `shared/sala_config.json` y se recalibrarán en la placa con el LDR y los sensores reales, de modo que son valores de partida y no resultados medidos.

## 7.2 Funcionamiento de la aplicación

La aplicación está planificada (fases 2 y 3 del plan de trabajo) y todavía no existe como interfaz. Permitirá registrarse e iniciar sesión, ver un panel en vivo con la lectura de cada sensor, el estado de la luz, el motivo del estado y la última señal de la placa, cambiar cada habitación entre Automático y Manual, editar la regla y los umbrales, configurar los sensores, consultar alertas, historial y gráficas, y abrir un reporte imprimible. Estado: Planificado. Lo que existe hoy es el servidor con su ruta de sincronización con la placa, descrito en la sección 11.

## 7.3 Relación entre hardware, software y base de datos

La placa siempre inicia la comunicación: aproximadamente cada segundo envía `POST /api/device/sync` con las lecturas, el estado de la luz, los eventos y datos de diagnóstico, e incluye la cabecera `X-Device-Token`. El backend valida el token y responde con `config_version` y, solo cuando la versión cambió, con el documento de configuración completo. El navegador recibirá actualizaciones en vivo del backend. La base de datos PostgreSQL guarda usuarios, configuración, lecturas, eventos y alertas. Hoy existen la ruta de sincronización, el esquema de la base de datos y la semilla de la Sala; la escritura de lecturas y eventos, la configuración servida por el backend y las actualizaciones en vivo son parte de las fases 2 y 3 (Planificado).

## 7.4 Procesos principales del sistema

1. Bucle de control local: la placa lee los sensores y aplica la regla de la habitación sin esperar nunca a la red (probado en portátil, pendiente en placa).
2. Sincronización: tarea de red de la placa que reporta y recibe respuestas, con un tiempo límite duro de 3 s (En desarrollo).
3. Cambio de configuración por versión: el backend entrega el documento completo solo cuando su versión difiere de la de la placa (Planificado).
4. Generación de alertas: apertura y resolución de alertas por desconexión, lectura fuera de rango o sensor sin datos (Planificado).
5. Consulta de historial y reportes: filtros, gráficas y reporte imprimible sobre lecturas y eventos guardados (Planificado).

# 8. Requerimientos del sistema

Leyenda de estados: Implementado y probado (hay pruebas que pasan para todo el requerimiento), Probado en portátil, pendiente en placa (las pruebas del lado del portátil pasan y la parte de hardware está pendiente), En desarrollo (existe parte del código) y Planificado (todavía no existe). En esta tabla, «la placa» es la placa ESP8266 del proyecto (DEC-07); los requerimientos originales hablaban del ESP32 previsto al inicio. La columna Origen cita los identificadores de `.planning/REQUIREMENTS.md`.

## 8.1 Requerimientos funcionales

| ID | Requerimiento | Origen | Estado |
|----|---------------|--------|--------|
| REQ1 | El usuario puede registrar una cuenta con nombre de usuario y contraseña | AUTH-01 | Planificado |
| REQ2 | El usuario puede iniciar sesión y permanecer en sesión al recargar la página | AUTH-02 | Planificado |
| REQ3 | El usuario puede cerrar sesión desde cualquier página | AUTH-03 | Planificado |
| REQ4 | Las páginas distintas de inicio de sesión y registro exigen un usuario con sesión y las contraseñas se guardan con hash | AUTH-04 | Planificado |
| REQ5 | El usuario puede cambiar cada habitación entre modo Automático y Manual | CTRL-01 | Planificado |
| REQ6 | En modo Manual el usuario enciende o apaga la luz desde la aplicación y la maqueta responde en unos 2 s | CTRL-02 | Planificado |
| REQ7 | El usuario puede editar la regla Automática de una habitación (sensor, comparación, umbral e histéresis) y la placa aplica la regla nueva | CTRL-03 | Planificado |
| REQ8 | El usuario puede configurar cada sensor (nombre, habitación, unidad, habilitado, mínimo y máximo válidos) viendo su valor en vivo | CTRL-04 | Planificado |
| REQ9 | El usuario puede editar parámetros globales (periodo de sincronización y tiempo para considerar fuera de línea al dispositivo) | CTRL-05 | Planificado |
| REQ10 | La placa lee sus sensores y conmuta la luz por la regla Automática sin parpadeo cerca del umbral, mediante histéresis y tiempos mínimos | DEV-01 | Probado en portátil, pendiente en placa |
| REQ11 | La placa sigue aplicando la última configuración recibida si el backend o el punto de acceso no están disponibles, también tras un reinicio | DEV-02 | En desarrollo |
| REQ12 | La placa informa lecturas, estado de la luz y eventos aproximadamente una vez por segundo y recoge los cambios de configuración | DEV-03 | En desarrollo |
| REQ13 | La placa se reconecta sola cuando vuelve el punto de acceso o el backend, sin volver a grabar el firmware, y la dirección del backend se cambia con un comando | DEV-04 | En desarrollo |
| REQ14 | Un simulador con el mismo protocolo y el mismo motor de reglas puede sustituir a la placa para demostrar la aplicación sin hardware | DEV-05 | Planificado |
| REQ15 | El usuario ve las lecturas y el estado de la luz de cada habitación actualizarse sin recargar la página | LIVE-01 | Planificado |
| REQ16 | El usuario ve si la placa está en línea y cuánto hace de su última señal | LIVE-02 | Planificado |
| REQ17 | Cada tarjeta de habitación muestra por qué la luz está en su estado actual | LIVE-03 | Planificado |
| REQ18 | El usuario ve una línea de tiempo de eventos de luz, modo, configuración y conexión | LIVE-04 | Planificado |
| REQ19 | Las lecturas de los sensores se guardan en la base de datos, reducidas para que la tabla no crezca sin control | DATA-01 | Planificado |
| REQ20 | Los eventos (cambio de luz, de modo, de configuración, conexión y desconexión, inicio de sesión) se guardan con la hora del servidor | DATA-02 | Planificado |
| REQ21 | La base de datos contiene usuarios, habitaciones, sensores, reglas, configuración, lecturas, eventos y alertas, y su esquema se exporta como `schema.sql` | DATA-03 | Implementado y probado |
| REQ22 | Se abre una alerta de dispositivo desconectado tras 15 s de silencio de la placa y se resuelve sola al volver | ALRT-01 | Planificado |
| REQ23 | Se abre una alerta de fuera de rango cuando una lectura sale del mínimo y máximo válidos del sensor | ALRT-02 | Planificado |
| REQ24 | Se abre una alerta de sensor sin datos cuando un sensor habilitado deja de reportar con la placa en línea | ALRT-03 | Planificado |
| REQ25 | El usuario puede listar alertas por estado y reconocerlas; solo queda una alerta abierta por tipo y origen | ALRT-04 | Planificado |
| REQ26 | El usuario puede consultar el historial de lecturas y eventos filtrado por habitación, sensor y fecha, con paginación | RPT-01 | Planificado |
| REQ27 | El usuario puede ver una gráfica de los valores de cada sensor en el tiempo | RPT-02 | Planificado |
| REQ28 | El usuario puede abrir un reporte imprimible (mínimo, promedio y máximo por sensor, horas de luz encendida y número de alertas) y guardarlo como PDF desde el navegador | RPT-03 | Planificado |
| REQ29 | Se puede cargar un historial de demostración claramente etiquetado como simulado | RPT-04 | Planificado |
| REQ30 | La maqueta de la Sala está impresa y es la base del proyecto (en lugar de un modelo paramétrico generado) | MAQ-01 | En desarrollo |
| REQ31 | El ajuste de los alojamientos del LED y de los sensores se valida sobre la maqueta impresa | MAQ-02 | En desarrollo |
| REQ32 | La maqueta armada tiene la luz conmutada por transistor y los sensores montados | MAQ-03 | Planificado |
| REQ33 | La placa se conecta al portátil por el punto de acceso real del teléfono desde un arranque en frío, con el cortafuegos de macOS permitiéndolo | MAQ-04 | Probado en portátil, pendiente en placa |
| REQ34 | Los umbrales se calibran en la sala de la presentación con los valores crudos en vivo de la aplicación | MAQ-05 | Planificado |

## 8.2 Requerimientos no funcionales

| ID | Requerimiento | Origen | Estado |
|----|---------------|--------|--------|
| NREQ1 | Operación sin internet: todos los recursos (estilos, scripts y tipografías) se sirven localmente | QUAL-01 | Planificado |
| NREQ2 | Interfaz en español, legible en un proyector de 1280 por 720 y en un teléfono | QUAL-02 | Planificado |
| NREQ3 | Los formularios validan los datos y muestran mensajes de error claros en español | QUAL-03 | Planificado |
| NREQ4 | Rendimiento: la maqueta responde a una orden manual en unos 2 s y la placa sincroniza cada segundo | CTRL-02, DEV-03 | Planificado |
| NREQ5 | Disponibilidad sin conexión: la luz sigue funcionando con la última configuración y la placa se reconecta sola | DEV-02, DEV-04 | En desarrollo |
| NREQ6 | Seguridad: contraseñas y token del dispositivo guardados solo como hash (DEC-02) y páginas protegidas por sesión | AUTH-04, DATA-03 | En desarrollo |
| NREQ7 | Mantenibilidad y portabilidad del motor: un solo motor de reglas para backend, simulador y firmware, con un esquema genérico que no cambia al agregar sensores (DEC-02, DEC-03) | DEV-01, DEV-05 | En desarrollo |

# 9. Tecnologías utilizadas

El proyecto usa Python en el servidor y MicroPython en la placa. Las versiones de la tabla son las fijadas en `pyproject.toml` y `uv.lock`, o las de las herramientas instaladas, a la fecha del borrador. La columna Estado distingue lo que ya se usa de lo que está planificado para las fases siguientes.

| Categoría | Tecnología | Versión | Uso en el proyecto | Estado |
|-----------|------------|---------|--------------------|--------|
| Lenguaje | Python | 3.14.7 | Backend, herramientas y pruebas | En uso |
| Gestor de entorno | uv | 0.10.2 | Entorno virtual, dependencias fijadas y ejecución de comandos | En uso |
| Framework web | FastAPI | 0.162.2 | Servidor HTTP: `/ping` y `POST /api/device/sync` | En uso |
| Servidor ASGI | Uvicorn | 0.54.0 | Ejecuta el backend en `0.0.0.0:8000` | En uso |
| Validación | Pydantic | 2.14.3 | Validación de la petición y la respuesta de sincronización | En uso |
| ORM | SQLAlchemy | 2.1.8 | Modelos de las nueve tablas y `create_all` | En uso |
| Controlador de base de datos | psycopg | 3.3.9 | Conexión a PostgreSQL (`postgresql+psycopg`) | En uso |
| Configuración | python-dotenv | 1.2.4 | Lectura del archivo de entorno ignorado por git | En uso |
| Base de datos | PostgreSQL (Homebrew `postgresql@18`) | 18.7 | Servidor local con las bases `casa` y `casa_test` | En uso |
| Pruebas | pytest | 9.2.0 | 70 pruebas automáticas | En uso |
| Firmware | MicroPython (imagen `ESP8266_GENERIC`) | 1.29.0 | Programa de la placa; la grabación en la placa es el plan 01-05 | En desarrollo |
| Herramienta de grabación | esptool | 5.6.0 | Identificación del chip y grabación de la imagen | En uso |
| Herramienta de la placa | mpremote | 1.29.0 | Copia de archivos y consola de la placa | En uso |
| Cliente HTTP del firmware | `firmware/httpmini.py` | propio | Cliente HTTP/1.0 sobre asyncio con tiempo límite duro (DEC-04) | En uso |
| Control de versiones | Git | 2.47.1 | Historial del código y de la documentación | En uso |
| Documentación | Markdown y python-docx | 1.2.0 | Fuente de este documento y su versión en Word | En uso |
| Plantillas | Jinja2 | sin fijar | Páginas HTML del servidor | Planificado |
| Interfaz | HTMX | 2.0.11 | Formularios y actualizaciones parciales | Planificado |
| Estilos | Pico CSS | 2.1.1 | Estilos locales y adaptables | Planificado |
| Gráficas | Chart.js | 4.6.1 | Gráficas del panel y de los reportes | Planificado |
| Tiempo real | sse-starlette | 3.7.0 | Eventos enviados por el servidor para el panel en vivo | Planificado |
| Autenticación | pwdlib con Argon2 y SessionMiddleware de Starlette | sin fijar | Hash de contraseñas y sesión por cookie firmada | Planificado |
| Diagramas | Mermaid | sin fijar | Diagrama entidad-relación y diagramas de flujo | Planificado |
| Microcontrolador | Placa ESP8266EX con 4 MB de flash y puente USB CP2102 | ESP8266EX | Lee los sensores y conmuta la luz; sustituye al ESP32 previsto al inicio (DEC-07) | En uso |
| Sensor de luz | Fotorresistor (LDR) con resistencias | sin aplicar | Mide la luz ambiente en la entrada A0 | Planificado |
| Sensor de movimiento | PIR HC-SR501 | sin aplicar | Detecta movimiento en la habitación | Planificado |
| Sensor de distancia | HC-SR04 | sin aplicar | Detecta una mano cerca midiendo distancia | Planificado |
| Actuador | LED con transistor NPN o MOSFET de nivel lógico | sin aplicar | Luz de la Sala | Planificado |
| Montaje | Resistencias, protoboard y cables | sin aplicar | Cableado del prototipo | Planificado |
| Red | Punto de acceso del teléfono | sin aplicar | Red local de la demostración | Planificado |
| Servidor | Portátil | sin aplicar | Ejecuta el backend y la base de datos | En uso |
| Diseño de la maqueta | [[PENDIENTE: software de diseño 3D, laminador e impresora usados para la maqueta]] | sin aplicar | Diseño e impresión de la maqueta | En uso |

# 10. Diseño del proyecto

## 10.1 Diseño de la maqueta

La maqueta es la que el propio estudiante diseñó e imprimió en 3D (DEC-01): una sola habitación, la Sala, con el frente abierto para ver el interior, techo a dos aguas y muebles. No se generó un modelo paramétrico; el ajuste de los alojamientos se valida sobre la maqueta terminada. La colocación prevista de los sensores es la siguiente: el LDR se protege de la luz del LED de la propia habitación para que no mida su propia luz, el HC-SR04 se orienta a través de la habitación para detectar una mano cerca, y la lente del PIR se cubre con un tubo para que apunte hacia el piso. Las fotografías y el croquis se agregan en la versión final.

[[PENDIENTE: fotografía de la maqueta impresa (vista frontal)]]

[[PENDIENTE: fotografía de la maqueta impresa (vista superior)]]

[[PENDIENTE: croquis de planta de la Sala]]

## 10.2 Componentes utilizados

| Componente | Cantidad | Función | Notas |
|------------|----------|---------|-------|
| Placa ESP8266EX con 4 MB de flash y puente USB CP2102 | 1 | Lee los sensores, aplica la regla y se comunica con el backend | Sustituye al ESP32 previsto al inicio (DEC-07); una sola entrada analógica |
| Fotorresistor (LDR) con resistencias del divisor | 1 | Mide la luz ambiente | Entrada analógica A0; se protege de la luz del LED |
| Sensor PIR HC-SR501 | 1 | Detecta movimiento | Alimentación de 5 V, salida de 3,3 V; 60 s de calentamiento; lente cubierta |
| Sensor ultrasónico HC-SR04 | 1 | Mide la distancia a una mano | Alimentación de 5 V; el pin ECHO pasa por un divisor de 1 kΩ y 2 kΩ porque las entradas del ESP8266 no toleran 5 V |
| Transistor NPN BC337 o 2N2222, o MOSFET de nivel lógico | 1 | Conmuta la corriente de la luz | La salida de la placa no alimenta los LED directamente |
| Resistencia de base de 1 kΩ | 1 | Limita la corriente de la base del transistor | |
| Resistencia de 100 kΩ | 1 | Mantiene apagada la luz mientras la placa arranca | Conectada a tierra |
| LED con su resistencia | [[PENDIENTE: cantidad de LEDs]] | Luz de la Sala | Cada LED lleva su propia resistencia desde 5 V |
| Protoboard y cables | según el montaje | Cableado del prototipo | Tierra común |
| Cable USB | 1 | Alimentación y grabación de la placa | Debe ser de buena calidad: los picos de consumo del Wi-Fi pueden reiniciar la placa |
| Teléfono con punto de acceso | 1 | Red local de la demostración | Banda de 2,4 GHz |
| Portátil | 1 | Ejecuta el backend y la base de datos | Escucha en el puerto 8000 |

## 10.3 Diagrama de conexión

El mapa de pines está Planificado: se confirma con `esptool chip-id` y con la serigrafía de la placa en el plan 01-05, y hasta entonces el repositorio mantiene los pines en `null`. Como Wokwi no tiene el ESP8266 (DEC-07), el diagrama de conexión se deriva de la tabla de pines. La tabla siguiente es el mapa planificado; no es un cableado ya verificado.

| Pin de la placa | GPIO | Componente | Conexión |
|-----------------|------|------------|----------|
| A0 | canal ADC 0 | LDR | 3,3 V, LDR, nodo A0, resistencia de 10 kΩ, tierra (la variante exacta depende del rango de A0 de la placa) |
| D7 | GPIO13 | Sensor PIR HC-SR501 | Salida OUT directa; alimentación a 5 V |
| D6 | GPIO12 | HC-SR04, pin TRIG | Directo |
| D5 | GPIO14 | HC-SR04, pin ECHO | A través de un divisor de 1 kΩ y 2 kΩ |
| D1 | GPIO5 | Luz de la Sala | 1 kΩ a la base del transistor NPN o a la compuerta del MOSFET, con 100 kΩ a tierra |
| 5V o VIN | no aplica | PIR, HC-SR04 y LED | Alimentación de 5 V desde el USB |
| 3V3 | no aplica | Divisor del LDR | Alimentación de 3,3 V |
| GND | no aplica | Todos los componentes | Tierra común |

Pines que no se usan, por sus funciones de arranque o de comunicación:

- D3 (GPIO0) y D4 (GPIO2): definen el modo de arranque de la placa.
- D8 (GPIO15): debe estar en nivel bajo al arrancar y el PIR podría estar en alto al encender.
- D0 (GPIO16): no tiene resistencia interna ni interrupciones.
- TX y RX (GPIO1 y GPIO3): son la comunicación USB con el portátil.

El siguiente diagrama Mermaid muestra el flujo entre sensores, placa, transistor y luces.

```mermaid
flowchart LR
    LDR[LDR en A0] --> PLACA[Placa ESP8266]
    PIR[PIR HC-SR501 en D7] --> PLACA
    SONAR[HC-SR04 en D6 y D5] --> PLACA
    PLACA -->|D1| T[Transistor NPN o MOSFET]
    T --> LED[LED de la Sala]
```

[[PENDIENTE: fotografía del protoboard cableado]]

## 10.4 Diseño de pantallas principales

Las pantallas son parte de las fases 2 y 3 y todavía no existen (Planificado). El diseño previsto, tomado de los requerimientos, es el siguiente:

- Inicio de sesión y registro: formularios con usuario y contraseña y mensajes de error claros en español. [[PENDIENTE: captura de la pantalla de inicio de sesión]]
- Panel en vivo: una tarjeta por habitación con las lecturas de los sensores, el estado de la luz, el motivo (por ejemplo «Auto: luminosidad 120 < umbral 300» o «Manual desde la app») y una insignia «última señal hace N s». [[PENDIENTE: captura de la pantalla del panel en vivo]]
- Editor de regla: sensor, comparación, umbral e histéresis de la regla Automática de una habitación. [[PENDIENTE: captura de la pantalla del editor de regla]]
- Configuración de sensores: nombre, habitación, unidad, habilitado y mínimo y máximo válidos, con el valor en vivo junto a los campos. [[PENDIENTE: captura de la pantalla de configuración de sensores]]
- Parámetros globales: periodo de sincronización y tiempo para considerar fuera de línea a la placa. [[PENDIENTE: captura de la pantalla de parámetros globales]]
- Alertas: lista filtrable por estado con la acción de reconocer. [[PENDIENTE: captura de la pantalla de alertas]]
- Historial: lecturas y eventos filtrados por habitación, sensor y fecha, con paginación y gráficas. [[PENDIENTE: captura de la pantalla de historial]]
- Reporte imprimible: mínimo, promedio y máximo por sensor, horas de luz encendida y conteo de alertas. [[PENDIENTE: captura de la pantalla del reporte imprimible]]

## 10.5 Modelo de base de datos

El modelo de datos consta de nueve tablas y es genérico, según la decisión DEC-02: ningún campo pertenece a un sensor en particular, de modo que agregar un sensor o una habitación consiste en insertar filas y no en cambiar el esquema. Las tablas las crea SQLAlchemy con `create_all` sobre PostgreSQL 18 y el esquema se exporta con `pg_dump` mediante `tools/export_schema.py` hacia `docs/schema.sql`.

| Tabla | Propósito | Columnas principales | Relaciones |
|-------|-----------|----------------------|------------|
| `users` | Usuarios de la aplicación | `id`, `username`, `email`, `password_hash`, `role`, `created_at` | Referenciada por `events.user_id` y `alerts.acknowledged_by` |
| `devices` | Placas que se sincronizan con el backend | `id`, `name`, `token_hash`, `last_seen_at`, `online`, `applied_version` | Una placa tiene varias habitaciones y varios sensores |
| `rooms` | Habitaciones con su modo y su regla de tiempos | `id`, `name`, `device_id`, `light_pin`, `light_active_high`, `mode`, `manual_on`, `default_on`, `hold_s`, `min_on_s`, `min_off_s`, `light_on`, `light_reason`, `light_at` | Pertenece a un dispositivo; tiene sensores, reglas, eventos y alertas |
| `sensors` | Sensores configurables mediante `driver` y `params_json` | `id`, `room_id`, `device_id`, `name`, `driver`, `pin`, `params_json`, `unit`, `poll_ms`, `deadband`, `enabled`, `valid_min`, `valid_max`, `last_value`, `last_at` | Pertenece a un dispositivo y, opcionalmente, a una habitación; tiene lecturas, reglas, eventos y alertas |
| `rules` | Condiciones de la regla automática de cada habitación | `id`, `room_id`, `sensor_id`, `role`, `op`, `threshold`, `hysteresis`, `position`, `enabled` | Une una habitación con un sensor |
| `settings` | Parámetros globales de clave y valor, como `config_version` y `sync_ms` | `key`, `value` | Ninguna |
| `readings` | Lecturas históricas de los sensores | `id`, `sensor_id`, `value`, `ts` | Pertenece a un sensor |
| `events` | Cambios de luz, de modo, de configuración y de conexión | `id`, `ts`, `type`, `room_id`, `sensor_id`, `user_id`, `payload_json` | Referencia opcionalmente habitación, sensor y usuario |
| `alerts` | Alertas con estado y reconocimiento | `id`, `ts`, `type`, `severity`, `room_id`, `sensor_id`, `message`, `value`, `status`, `acknowledged_by`, `acknowledged_at`, `resolved_at` | Referencia opcionalmente habitación, sensor y el usuario que la reconoce |

Reglas de integridad que existen en el esquema exportado:

- Restricciones CHECK: `ck_rules_op` (operadores `<`, `<=`, `>`, `>=` y `==`), `ck_rules_role` (`require` o `trigger`), `ck_rooms_mode` (`auto` o `manual`), `ck_alerts_status` (`open`, `acknowledged` o `resolved`), `ck_alerts_severity` (`info`, `warning` o `critical`) y `ck_users_role` (`admin` o `user`).
- El índice único parcial `uq_alert_open` permite una sola alerta abierta o reconocida por tipo, sensor y habitación.
- Los índices `idx_readings_sensor_ts` (sensor y fecha) e `idx_events_ts` (fecha) aceleran el historial y los reportes.
- Las claves foráneas de `readings` y de `rules` usan `ON DELETE CASCADE`: al borrar un sensor o una habitación se borran sus lecturas y sus reglas.
- Solo se guardan hashes: `users.password_hash` y `devices.token_hash`; nunca la contraseña ni el token en claro.

El bloque siguiente es el diagrama entidad-relación en sintaxis Mermaid; la figura renderizada se agrega en la versión final.

```mermaid
erDiagram
    devices ||--o{ rooms : "device_id"
    devices ||--o{ sensors : "device_id"
    rooms |o--o{ sensors : "room_id"
    rooms ||--o{ rules : "room_id"
    sensors ||--o{ rules : "sensor_id"
    sensors ||--o{ readings : "sensor_id"
    rooms |o--o{ events : "room_id"
    sensors |o--o{ events : "sensor_id"
    users |o--o{ events : "user_id"
    rooms |o--o{ alerts : "room_id"
    sensors |o--o{ alerts : "sensor_id"
    users |o--o{ alerts : "acknowledged_by"
    settings {
        text key
        text value
    }
```

## 10.6 Flujo general del sistema

El flujo se basa en el contrato de sincronización de `docs/contract.md`. La placa lee los sensores y decide la luz por su cuenta, sin esperar a la red; en paralelo, cada segundo reporta al backend y recibe la configuración solo si cambió. El diagrama marca con «(planificado)» los pasos que todavía no están construidos.

```mermaid
sequenceDiagram
    participant P as Placa ESP8266
    participant B as Backend FastAPI
    participant D as PostgreSQL
    participant N as Navegador
    P->>P: Lee sensores y aplica la regla (luz encendida o apagada)
    P->>B: POST /api/device/sync con X-Device-Token
    B->>B: Valida el token y el cuerpo
    B-->>P: config_version y, si cambió, la configuración completa (la configuración servida es planificado)
    B->>D: Guarda lecturas y eventos (planificado)
    B-->>N: Envía el estado en vivo (planificado)
    N->>B: Cambia el modo o un umbral (planificado)
    B->>D: Guarda la configuración y sube la versión (planificado)
    B->>D: Abre o resuelve alertas (planificado)
```

# 11. Desarrollo e implementación

## 11.1 Desarrollo de la aplicación

El backend existente es un esqueleto de la fase 1, hecho con FastAPI y ejecutado con Uvicorn en `0.0.0.0:8000` para que la placa pueda alcanzarlo desde la red del teléfono. Ofrece dos rutas: `GET /ping`, que la placa usa al arrancar para comprobar el alcance, y `POST /api/device/sync`, que recibe el informe de la placa. Los modelos pydantic `SyncRequest` y `SyncResponse` validan los cuerpos; el token del dispositivo se compara en tiempo constante con `X-Device-Token`; la respuesta es 401 cuando el token falta o es incorrecto y también cuando el servidor no tiene token configurado (falla cerrado), y 422 cuando el cuerpo es inválido.

La capa de datos está en `backend/app/db.py`, que solo acepta la URL con el controlador `postgresql+psycopg`, y en `backend/app/models.py`, con las nueve tablas. El comando `python -m backend.app.seed` carga la Sala desde `shared/sala_config.json`, y con `--reset` borra y recrea las tablas.

La interfaz web (inicio de sesión, panel en vivo, edición de reglas, alertas, historial y reportes) está Planificada para las fases 2 y 3 y no existe todavía.

## 11.2 Programación del microcontrolador

El firmware está escrito en MicroPython para la placa ESP8266 y se entrega como archivos `.py`, sin compilador (DEC-07). Sus piezas son:

- `firmware/main.py`: guardia de arranque con una ventana segura de 1,5 s que permite interrumpir la placa desde `mpremote`; captura solo `Exception`, imprime el error y reinicia la placa tras 5 s (DEC-06).
- `firmware/app.py`: bucle de control y tarea de red bajo `asyncio`. El bucle de control nunca espera a la red; la tarea de red reintenta indefinidamente si algo falla.
- `firmware/drivers.py`: lectura analógica `adc` en el canal 0 con sobremuestreo, entrada `digital` para el PIR y `hcsr04` con mediana.
- `firmware/net.py`: lista de redes conocidas probadas en orden, punto de acceso de fábrica apagado antes de unirse y nombre de host `casa-sala`.
- `firmware/httpmini.py`: cliente HTTP/1.0 sobre asyncio con tiempo límite duro de 3 s y límite de 4096 bytes en la respuesta (DEC-04), de modo que un backend caído no congela las luces.
- `shared/engine.py`: el motor de reglas, un solo archivo usado por el backend, el simulador y el firmware (DEC-03).

La herramienta `tools/device.py` administra la placa con los subcomandos `deploy`, `compile`, `token`, `set-host`, `ip`, `watch` y `engine-cases`. La grabación de MicroPython 1.29.0 en la placa y la prueba de memoria están En desarrollo (plan 01-05).

## 11.3 Configuración de la base de datos

La base de datos es un servidor PostgreSQL 18 local, instalado con Homebrew como `postgresql@18` y escuchando solo en localhost (DEC-05). Hay dos bases: `casa`, para la aplicación, y `casa_test`, para las pruebas. Las URLs de conexión están en las variables `DATABASE_URL` y `TEST_DATABASE_URL` del archivo de entorno que git ignora; este documento nunca reproduce sus valores. El esquema se crea con `create_all` de SQLAlchemy, se siembra la Sala con el comando de la sección 11.1 y se exporta con `tools/export_schema.py`, que usa `pg_dump --schema-only` y no expone la contraseña. Las pruebas usan una guarda que rechaza cualquier base cuyo nombre no termine en `_test`. No se usa Alembic: un cambio de esquema se resuelve reiniciando y sembrando de nuevo.

## 11.4 Integración entre la maqueta y el sistema

El contrato entre la placa y el backend está en `docs/contract.md` y `tests/test_contract.py` lo valida contra el código: los ejemplos de petición y respuesta deben cumplir los modelos pydantic y cada clave del documento de configuración debe estar documentada. A continuación se muestra un extracto de la petición de sincronización del contrato.

```json
{
  "device_id": "casa-sala",
  "config_version": 1,
  "readings": [
    {"sensor_id": 1, "value": 21000, "age_ms": 40}
  ],
  "lights": [
    {"room_id": 1, "on": false, "reason": "auto:idle"}
  ],
  "events": [
    {"type": "boot", "age_ms": 0}
  ]
}
```

Las pruebas con sockets reales en el portátil comprueban el cliente de la placa contra Uvicorn y el lazo de control con el backend inalcanzable. La prueba del punto de acceso del teléfono desde un arranque en frío y la sesión de calibración en el protoboard están En desarrollo (planes 01-05 y 01-06).

## 11.5 Funcionalidades implementadas

| Funcionalidad | Estado | Evidencia |
|---------------|--------|-----------|
| Esquema de nueve tablas en PostgreSQL con restricciones | Implementado y probado | `docs/evidence/01-03-pytest.txt`, `docs/schema.sql` |
| Exportación del esquema con `pg_dump` | Implementado y probado | `docs/schema.sql`, `tools/export_schema.py` |
| Motor de reglas con histéresis y tiempos mínimos | Probado en portátil, pendiente en placa | `docs/evidence/01-01-pytest.txt` |
| Bucle de control sin esperar a la red | Probado en portátil, pendiente en placa | `docs/evidence/01-02-pytest.txt` |
| Cliente HTTP del firmware con tiempo límite | Probado en portátil, pendiente en placa | `docs/evidence/01-01-pytest.txt` |
| Ruta de sincronización con token y validación | Probado en portátil, pendiente en placa | `docs/evidence/01-01-pytest.txt` |
| Herramienta de la placa (`deploy`, `set-host`, `token`) | Probado en portátil, pendiente en placa | `docs/evidence/01-04-pytest.txt` |
| Contrato validado contra el código | Implementado y probado | `docs/evidence/01-03-pytest.txt` |
| Maqueta impresa y su validación | En desarrollo | `docs/evidence/maqueta/` (fotos pendientes, fila F1-03-8) |
| Conexión de la placa por el punto de acceso del teléfono | En desarrollo | `docs/evidence/` (plan 01-05) |
| Registro e inicio de sesión | Planificado | Ninguna |
| Panel en vivo, modo Automático y Manual | Planificado | Ninguna |
| Alertas, historial y reportes | Planificado | Ninguna |

# 12. Pruebas realizadas

El método de prueba combina `pytest` con una base de datos PostgreSQL real de pruebas (`casa_test`), sockets reales contra Uvicorn y falsos fieles al puerto ESP8266 para el hardware que todavía no está conectado. Cada fase cierra con filas de una tabla de pruebas y con archivos de evidencia en `docs/evidence/`. Hasta la fecha las pruebas se ejecutaron en el portátil, sin la placa conectada y sin el punto de acceso del teléfono. La suite completa, ejecutada con `uv run pytest -q -rs` el 15 de noviembre de 2026, da como resultado 70 pruebas que pasan, ninguna omitida y ninguna fallida (`docs/evidence/01-04-pytest.txt`). La tabla condensa las filas de `docs/pruebas/01-01.md` a `docs/pruebas/01-04.md`, con su estado tal como figura allí.

| ID | Requisito | Prueba | Resultado obtenido | Estado |
|----|-----------|--------|--------------------|--------|
| F1-01-1 | MAQ-04 | `/ping` responde al cliente HTTP/1.0 del firmware | 200 y `ok=true` por loopback y por la IP de la LAN | Pasa |
| F1-01-2 | MAQ-04 | `POST /api/device/sync` valida token y cuerpo | 200 con token correcto; 401 con token incorrecto o ausente; 422 sin `device_id`; sin token en el servidor todo es 401 | Pasa |
| F1-01-3 | MAQ-04 | Una dirección sin respuesta no detiene el bucle | Termina en menos de 1,5 s y el temporizador nunca se detiene más de 50 ms; puerto cerrado falla en menos de 1 s; respuesta larga lanza `ValueError` | Pasa |
| F1-01-4 | DEV-01 | Regla por defecto de la Sala (D-09) | Secuencia exacta de estados `auto:trigger`, `auto:hold` y `auto:idle`; con luz ambiente no enciende; el PIR solo también enciende | Pasa |
| F1-01-5 | DEV-01 | Histéresis y tiempos mínimos (D-11) | La luz no cambia dentro de la banda; el apagado temprano se bloquea con `auto:dwell`; el primer encendido no espera | Pasa |
| F1-01-6 | DEV-01 | Casos límite del motor | Cada límite cambia exactamente donde se define; lectura `None` conserva el estado | Pasa |
| F1-01-7 | DEV-01 | Portabilidad del motor a MicroPython | `shared/engine.py` no usa construcciones no portables; la ejecución en la placa queda para después | Pasa |
| F1-01-8 | DATA-03 | Conexión a PostgreSQL local con psycopg 3.3.9 | `postgres ok 180007 casa_test` | Pasa |
| F1-02-1 | DEV-01 | El lazo de control sigue con el backend inalcanzable | Al menos 15 ciclos, hueco máximo menor que 300 ms, luz encendida con `auto:trigger` | Pasa |
| F1-02-2 | MAQ-04 | La tarea de red reporta al backend real | `net_ok >= 1` con `POST /api/device/sync` | Pasa |
| F1-02-3 | MAQ-04 | Redes conocidas en el orden de la lista (D-13) | Conecta a la segunda red; intentos `phone` y `backup` | Pasa |
| F1-02-4 | DEV-01 | El lazo de control no espera a la red (análisis AST) | Ninguna referencia a la red y un solo tipo de `await` | Pasa |
| F1-02-5 | DEV-01 | Sin números de GPIO antes de `chip-id` (D-07) | Sin literales; error en español «pin sin asignar» | Pasa |
| F1-02-6 | MAQ-04 | `set-host` valida la IP y usa una sola llamada (D-13) | IP inválida da código 2 sin llamar a `mpremote`; una sola llamada con `exec` y `reset` | Pasa |
| F1-02-7 | MAQ-04 | `deploy` en una llamada y secretos fuera de git | Una llamada con todos los archivos; ejemplos con `CHANGE-ME`; archivos reales ignorados | Pasa |
| F1-03-1 | DATA-03 | Nueve tablas creadas en PostgreSQL | Las nueve tablas esperadas; una URL que no sea `postgresql+psycopg` se rechaza | Pasa |
| F1-03-2 | DATA-03 | Claves foráneas y restricciones CHECK en el servidor | `IntegrityError` en todos los casos inválidos | Pasa |
| F1-03-3 | DATA-03 | Una sola alerta abierta por tipo y origen | Las combinaciones repetidas fallan por `uq_alert_open`; tras resolver se permite una nueva | Pasa |
| F1-03-4 | DATA-03 | Semilla de la Sala fiel al documento de configuración | 1 dispositivo, 1 habitación, 3 sensores y 3 reglas; la segunda semilla no cambia nada | Pasa |
| F1-03-5 | DATA-03 | Token del dispositivo guardado como hash | `token_hash` es el hash sha256 y no el token; `users` solo tiene `password_hash` | Pasa |
| F1-03-6 | DATA-03 | `docs/schema.sql` exportado con `pg_dump` | `schema ok 9 tablas`, sin contraseña ni cadena de conexión | Pasa |
| F1-03-7 | DATA-03 | Contrato validado contra el código | Los ejemplos validan y las claves coinciden (7 pruebas) | Pasa |
| F1-03-8 | MAQ-01, MAQ-02 | Fotos de la maqueta impresa | No hay fotos todavía; queda pendiente, no es un fallo ni un pase | Pendiente (fotos diferidas por el usuario al final de la fase) |
| F1-04-1 | DEV-01 | Driver analógico en el canal ADC 0 con un falso fiel al puerto | Con el canal 0 se construye `ADC(0)`; con otro canal se lanza `ValueError` | Pasa |
| F1-04-2 | DEV-01 | Ruta del compilador confirmada por el usuario | Ruta c, sin compilador; nada compilado ni instalado | Pasa |
| F1-04-3 | DEV-01 | Despliegue en una llamada que borra los archivos del otro formato | Una sola llamada de `mpremote` con `exec`, copias y `reset` | Pasa |
| F1-04-4 | MAQ-04 | Punto de acceso de fábrica apagado y nombre de host `casa-sala` | Interfaz de punto de acceso inactiva y nombre registrado; la comprobación en la placa real queda para el plan 01-05 | Pasa |
| F1-04-5 | DEV-01 | Memoria libre (`memgc`) y valores filtrados en la línea de estado | `memgc=20000` en la línea de estado y `-1` antes de la primera sincronización | Pasa |
| F1-04-6 | MAQ-04 | Token generado sin imprimirlo y sincronizado con el archivo de entorno | Token de 32 caracteres en ambos archivos y ausente de la salida | Pasa |
| F1-04-7 | DATA-03 | Dispositivo renombrado a `casa-sala` | Sin coincidencias del nombre anterior; la semilla crea `casa-sala` | Pasa |
| F1-04-8 | DEV-01 | Documento de configuración y contrato sin atenuación | Siete pruebas de contrato pasan; pines en `null` hasta `chip-id` | Pasa |
| F1-04-9 | DEV-01, MAQ-04, DATA-03 | Suite completa sin omitidas | 70 passed | Pasa |

La tabla siguiente relaciona las categorías de prueba del curso con lo que existe hoy.

| Categoría del curso | Estado | Pruebas relacionadas |
|---------------------|--------|----------------------|
| Prueba de registro de datos | En desarrollo: pasan las pruebas de esquema y semilla; el registro de lecturas y eventos es Planificado | F1-03-1 a F1-03-6 |
| Prueba de sensores | Probado en portátil, pendiente en placa: la lectura real de los sensores en la placa no se ha probado | F1-01-4 a F1-01-7, F1-02-1, F1-04-1, F1-04-5 |
| Prueba de conexión con la base de datos | Implementado y probado | F1-01-8, F1-03-1, F1-03-2 |
| Prueba de reportes | Planificado | Ninguna |
| Prueba de alertas | Planificado: solo existe la restricción de una alerta abierta por origen | F1-03-3 |
| Prueba de funcionamiento de la maqueta | En desarrollo: fotos pendientes y conexión por el punto de acceso sin probar | F1-03-8 |

# 13. Resultados obtenidos

Los resultados definitivos (capturas, fotografías, datos registrados y reportes) dependen de las fases 2 a 4 y todavía no existen. Se listan solo los resultados parciales respaldados por archivos de evidencia, y se dejan marcados los que faltan.

Resultados parciales a la fecha:

- 70 pruebas automáticas pasan, sin omitidas (`docs/evidence/01-04-pytest.txt`).
- El esquema de la base de datos se exportó desde PostgreSQL 18.7 con nueve tablas (`docs/schema.sql`).
- El contrato de sincronización está validado contra el código (`tests/test_contract.py`).

[[PENDIENTE: capturas de pantalla del panel en funcionamiento]]

[[PENDIENTE: fotografías de la maqueta en funcionamiento]]

[[PENDIENTE: datos registrados en la base de datos]]

[[PENDIENTE: reporte generado]]

# 14. Conclusiones

Las conclusiones se redactan al terminar el proyecto. Evaluarán en qué medida se logró integrar hardware, software y base de datos en una sola solución, si el sistema opera sin conexión a internet sobre el punto de acceso del teléfono, qué se aprendió durante el desarrollo y qué importancia tiene la solución. Por ahora no se formula ninguna conclusión sobre resultados que todavía no existen.

[[PENDIENTE: conclusiones personales del estudiante al finalizar el proyecto]]

# 15. Recomendaciones

Posibles mejoras futuras, tomadas de los requerimientos diferidos y de las decisiones del proyecto:

- Agregar más habitaciones y sensores, con una placa que tenga más entradas analógicas o un convertidor analógico-digital externo, porque la placa actual tiene una sola entrada analógica (DEC-07).
- Incorporar atenuación de las luces mediante modulación por ancho de pulso.
- Crear una versión móvil de la aplicación.
- Integrar notificaciones por correo, mensaje o push.
- Conectar el sistema a la nube para acceso remoto.
- Incorporar inteligencia artificial, por ejemplo para aprender los hábitos de uso.
- Actualizar el firmware por aire, en lugar de por cable USB.
- Cifrar la comunicación con HTTPS.
- Exportar el historial a CSV (EXT-02).
- Descubrir automáticamente la dirección del portátil cuando cambia la IP del punto de acceso (EXT-04).
- Generar el reporte como archivo PDF en el servidor (EXT-07).
- Agregar una calibración por sensor (EXT-03) y confirmar en la aplicación que la placa aplicó un cambio de configuración (EXT-01).

# 16. Bibliografía

Fuentes oficiales consultadas, en orden alfabético.

- Astral. (s. f.). *uv documentation*. https://docs.astral.sh/uv/
- Chart.js. (s. f.). *Chart.js documentation*. https://www.chartjs.org/docs/latest/
- Components101. (s. f.). *HC-SR501 PIR sensor*. https://components101.com/sensors/hc-sr501-pir-sensor
- Curso de Ingeniería en Sistemas. (s. f.). *Proyecto Integrador: plantilla del proyecto a entregar* [Documento del curso, sin URL]
- Elecfreaks. (s. f.). *Ultrasonic ranging module HC-SR04* [Hoja de datos]. https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf
- Encode. (s. f.). *Uvicorn*. https://uvicorn.dev/
- Espressif Systems. (s. f.). *ESP8266EX datasheet*. https://www.espressif.com/sites/default/files/documentation/0a-esp8266ex_datasheet_en.pdf
- Espressif Systems. (s. f.). *esptool documentation (ESP8266)*. https://docs.espressif.com/projects/esptool/en/latest/esp8266/
- HTMX. (s. f.). *HTMX documentation*. https://htmx.org/docs/
- Mermaid. (s. f.). *Entity relationship diagrams*. https://mermaid.js.org/syntax/entityRelationshipDiagram.html
- MicroPython. (s. f.). *asyncio: asynchronous I/O scheduler*. https://docs.micropython.org/en/latest/library/asyncio.html
- MicroPython. (s. f.). *Download MicroPython firmware for ESP8266_GENERIC*. https://micropython.org/download/ESP8266_GENERIC/
- MicroPython. (s. f.). *mpremote: command line tool*. https://docs.micropython.org/en/latest/reference/mpremote.html
- MicroPython. (s. f.). *Quick reference for the ESP8266*. https://docs.micropython.org/en/latest/esp8266/quickref.html
- Pico CSS. (s. f.). *Pico CSS documentation*. https://picocss.com/docs
- Psycopg. (s. f.). *Psycopg 3 documentation*. https://www.psycopg.org/psycopg3/docs/
- Pydantic. (s. f.). *Pydantic documentation*. https://docs.pydantic.dev/latest/
- pytest-dev. (s. f.). *pytest documentation*. https://docs.pytest.org/en/stable/
- Python-docx. (s. f.). *python-docx documentation*. https://python-docx.readthedocs.io/en/latest/
- Ramírez, S. (s. f.). *FastAPI*. https://fastapi.tiangolo.com/
- SQLAlchemy. (s. f.). *SQLAlchemy 2.1 documentation*. https://docs.sqlalchemy.org/en/21/
- The PostgreSQL Global Development Group. (s. f.). *PostgreSQL 18 documentation*. https://www.postgresql.org/docs/18/index.html
