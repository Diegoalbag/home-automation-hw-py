"""firmware/pins.py: ESP8266 pin rules, agreement with shared/sala_config.json, and D-07 order by content."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _pins():
    spec = importlib.util.spec_from_file_location("pins_under_test", ROOT / "firmware" / "pins.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _config():
    return json.loads((ROOT / "shared" / "sala_config.json").read_text(encoding="utf-8"))


def _by_role(config):
    """adc = LDR; any digital sensor = PIR (DEC-12: the Sala has exactly these two)."""
    roles = {}
    for s in config["sensors"]:
        if s["driver"] == "adc":
            roles["adc"] = s
        elif s["driver"] == "digital":
            roles["pir"] = s
    return roles


EXPECTED_CONSTANTS = {
    "VARIANT", "CHIP_ID_SHA256", "BOARD", "LDR", "PIR", "LIGHT_SALA",
    "ADC_CHANNELS", "GPIO_OK", "AVOID", "DLABEL",
}


def test_pins_match_config_and_rules():
    p = _pins()
    cfg = _config()
    sensors = _by_role(cfg)

    # Every pin in the config document is set (no null left) and equals its pins.py constant.
    assert len(cfg["sensors"]) == 2
    assert sensors["adc"]["pin"] == p.LDR
    assert sensors["pir"]["pin"] == p.PIR
    assert cfg["rooms"][0]["light"]["pin"] == p.LIGHT_SALA
    for s in cfg["sensors"]:
        assert s["pin"] is not None, s["name"]
    assert cfg["rooms"][0]["light"]["pin"] is not None

    # The pin map defines exactly these constants and nothing else (DEC-12).
    assert {n for n in dir(p) if n.isupper()} == EXPECTED_CONSTANTS
    assert p.DLABEL == {5: "D1", 13: "D7"}

    # The LDR is the single ADC channel, not a GPIO.
    assert p.LDR in p.ADC_CHANNELS

    # The two GPIOs are unique, safe, and labelled.
    gpios = [p.PIR, p.LIGHT_SALA]
    assert len(set(gpios)) == len(gpios), gpios
    for g in gpios:
        assert g in p.GPIO_OK, g
        assert g not in p.AVOID, g
        assert g in p.DLABEL, g
    assert set(p.GPIO_OK).isdisjoint(p.AVOID)

    # D5 (GPIO14) and D6 (GPIO12) are free: usable but not assigned.
    for free in (12, 14):
        assert free in p.GPIO_OK and free not in p.DLABEL


def test_variant_matches_chip_id():
    p = _pins()
    chip_id = (ROOT / "docs" / "evidence" / "chip-id.txt").read_text(encoding="utf-8")
    assert p.VARIANT and "ESP8266" in p.VARIANT
    assert p.VARIANT in chip_id


def test_chip_id_digest_matches():
    p = _pins()
    raw = (ROOT / "docs" / "evidence" / "chip-id.txt").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == p.CHIP_ID_SHA256
