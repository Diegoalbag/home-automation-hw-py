# Sensor drivers for the ESP8266 (MicroPython 1.29 only). No f-strings on purpose.
# D-07: no pin number lives in this file. Every pin comes from the config document
# (shared/sala_config.json), whose pin keys are null until esptool chip-id (Plan 01-05).
# The ESP8266 has a single analog input (A0, ADC channel 0) and no attenuation API.
from machine import Pin, ADC, time_pulse_us
import time


class Adc:
    """Analog sensor (LDR divider) on A0. Mean of `oversample` read_u16() calls (0-65535)."""

    def __init__(self, pin=0, oversample=16, **_):
        # `pin` is the ADC channel taken from the config document; only channel 0 exists.
        if pin != 0:
            raise ValueError("el ESP8266 solo tiene el canal ADC 0 (A0): pin=%s" % pin)
        self.a = ADC(pin)
        self.n = oversample

    def read(self, now_ms):
        t = 0
        for _ in range(self.n):
            t += self.a.read_u16()
        return t / self.n


class Digital:
    """Digital input for the PIR and the IR obstacle module.

    invert=True is for active-low outputs such as the LM393 module (OUT low = obstacle), so 1.0 always
    means detected (DEC-11). Reads 0.0 during the warm-up window (D-04).
    """

    def __init__(self, pin, warmup_s=0, invert=False, **_):
        self.p = Pin(pin, Pin.IN)
        self.warm_ms = warmup_s * 1000
        self.invert = 1 if invert else 0

    def read(self, now_ms):
        if now_ms < self.warm_ms:
            return 0.0
        return float((1 if self.p.value() else 0) ^ self.invert)


class Hcsr04:
    """Ultrasonic distance in cm. No echo means "no object" (max_cm), never raises (D-05)."""

    def __init__(self, pin, echo_pin, timeout_us=12000, max_cm=200, **_):
        self.trig = Pin(pin, Pin.OUT, value=0)
        self.echo = Pin(echo_pin, Pin.IN)
        self.to = timeout_us
        self.max = max_cm
        self.fails = 0

    def read(self, now_ms):
        self.trig.value(0)
        time.sleep_us(5)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        t = time_pulse_us(self.echo, 1, self.to)
        if t < 0:  # -2: echo never started, -1: pulse too long
            self.fails += 1
            return float(self.max)
        return min(t / 58.3, float(self.max))


REGISTRY = {"adc": Adc, "digital": Digital, "hcsr04": Hcsr04}


def make(scfg):
    """Build the driver for one sensor entry of the config document."""
    params = scfg.get("params", {})
    missing = scfg.get("pin") is None
    if scfg["driver"] == "hcsr04" and params.get("echo_pin") is None:
        missing = True
    if missing:
        raise ValueError("pin sin asignar para el sensor %d: ejecuta chip-id (Plan 01-05, D-07)" % scfg["id"])
    return REGISTRY[scfg["driver"]](scfg["pin"], **params)
