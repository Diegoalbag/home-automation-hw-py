# Pines de la maqueta

Tabla generada por `tools/design_artifacts.py` desde `shared/sala_config.json`. No editar a mano.

| Señal | Componente | Pin de la placa | GPIO o canal | Estado |
|-------|------------|-----------------|--------------|--------|
| Luminosidad | LDR (fotorresistencia) con divisor de tensión | A0 | A0 (canal ADC 0) | confirmado (shared/sala_config.json) |
| Movimiento | PIR HC-SR501 | D7 | GPIO 13 | confirmado (shared/sala_config.json) |
| Distancia (TRIG) | HC-SR04 (ultrasónico) | D6 | GPIO 12 | confirmado (shared/sala_config.json) |
| Distancia (ECHO) | HC-SR04 (ultrasónico) | D5 | GPIO 14 | confirmado (shared/sala_config.json) |
| Luz Sala | LED de la habitación con transistor | D1 | GPIO 5 | confirmado (shared/sala_config.json) |

El canal analógico (A0) es un pin aparte de los GPIO: no compite con ellos.

Cuando el plan 01-05 escriba los pines definitivos en `shared/sala_config.json` y `firmware/pins.py`, vuelve a generar esta tabla con `uv run python tools/design_artifacts.py`.
