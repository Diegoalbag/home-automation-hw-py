# Wi-Fi join for the ESP32 (MicroPython 1.29). No f-strings on purpose.
# Known networks are tried in list order (D-13): the phone hotspot is networks[0],
# the backup is networks[1]. The WLAN scan call is never used: it blocks the whole
# interpreter, and the backend is always reached by IP literal (no name lookup).
import network
import asyncio


async def _sleep_ms(ms):
    if hasattr(asyncio, "sleep_ms"):
        await asyncio.sleep_ms(ms)
    else:
        await asyncio.sleep(ms / 1000)


async def connect_known(networks, per_net_s=15):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        wlan.config(pm=network.WLAN.PM_NONE)  # lower latency
    except (AttributeError, ValueError, OSError):
        pass
    while not wlan.isconnected():
        for n in networks:
            ssid = n["ssid"]
            print("net try", ssid)
            wlan.connect(ssid, n["password"])
            waited = 0
            while waited < per_net_s * 1000:
                if wlan.isconnected():
                    print("net ok", ssid, wlan.ifconfig()[0])
                    return wlan
                await _sleep_ms(250)
                waited += 250
            if wlan.isconnected():
                print("net ok", ssid, wlan.ifconfig()[0])
                return wlan
            print("net fail", ssid, wlan.status())
            wlan.disconnect()
    return wlan
