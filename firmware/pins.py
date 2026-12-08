# Mapa de pines de la placa ESP8266 (fuente unica, D-04, D-05, D-06, D-07).
# Sin imports: se despliega tal cual en la placa y se lee desde las pruebas.
#
# VARIANT es la linea "Chip type:" de docs/evidence/chip-id.txt. CHIP_ID_SHA256 es el sha256 de ese
# archivo, calculado antes de escribir cualquier pin: las pruebas lo recalculan, asi este archivo
# solo puede venir de la salida final de `esptool chip-id` (D-07).
VARIANT = "ESP8266EX"
CHIP_ID_SHA256 = "bf5de2791f0263ef5ae813c2af90cf6e6a48bb9ccf613de692531f705776303b"

# Placa y etiquetas serigrafiadas confirmadas por el usuario: A0, D1, D5, D6, D7.
BOARD = "NodeMCU"

# Pin(n) usa el numero GPIO, nunca la etiqueta Dn. LDR es el canal ADC (pin A0), no un GPIO.
LDR = 0           # A0
PIR = 13          # D7 (no D8: GPIO15 debe estar en bajo al arrancar y la salida del PIR puede estar alta)
IR_OBST = 14      # D5, modulo IR de obstaculos (DEC-11)
LIGHT_SALA = 5    # D1, en bajo al arrancar: la luz queda apagada mientras la placa arranca

ADC_CHANNELS = (0,)
GPIO_OK = (4, 5, 12, 13, 14)
# Prohibidos: 0, 2, 15 (arranque), 1 y 3 (UART del USB), 6-11 (bus de la flash), 16 (sin pull ni interrupcion).
AVOID = (0, 1, 2, 3, 6, 7, 8, 9, 10, 11, 15, 16)
DLABEL = {5: "D1", 13: "D7", 14: "D5"}

# Notas de cableado (todo con tierra comun):
#
# LDR en A0, dos variantes; la prueba del rango de A0 del plan 01-06 decide cual, antes de conectar la LDR.
#   Variante A (placa con divisor 220k/100k en A0):  3V3 -> LDR -> nodo A0 -> 10 kOhm -> GND
#   Variante B (A0 sin divisor, maximo 1,0 V):       3V3 -> 27 kOhm -> LDR -> nodo A0 -> 10 kOhm -> GND
#   En ambas, mas luz da una lectura mayor. Proteger la LDR de la luz del LED del cuarto.
#
# PIR HC-SR501 (D-04): VCC a 5V/VIN, OUT directo a D7 (logica de 3,3 V), puente en H, los dos
#   potenciometros al minimo, 60 s de calentamiento, lente cubierta con un tubo.
#
# Modulo IR de obstaculos (comparador LM393, DEC-11): GND -> GND, + -> 3V3 (riel + derecho de la
#   protoboard), OUT -> D5, EN sin conectar (puente puesto). OUT queda en bajo con un obstaculo y el
#   firmware lo invierte (params.invert), asi 1 = obstaculo. Alimentado a 3,3 V, la salida no necesita
#   divisor. D6 (GPIO12) queda libre.
#
# Luz de la Sala (D-06), un solo canal: D1 -> 1 kOhm -> base de un NPN (BC337/2N2222) o compuerta de un
#   MOSFET de nivel logico con 100 kOhm a GND; los LED con su propia resistencia desde 5 V.
#
# Nunca cablear D3, D4, D8, D0, TX ni RX.
# El USB comparte los 5 V: usar un buen cable (las rafagas de Wi-Fi provocan reinicios por caida de tension).
