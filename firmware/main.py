# Boot guard for the ESP32. No f-strings on purpose.
import time

# Safe window: lets mpremote interrupt (Ctrl-C) before the application starts.
time.sleep_ms(1500)

try:
    import app
    app.run()
except Exception as e:
    # Only Exception is caught on purpose: KeyboardInterrupt and CancelledError are
    # BaseException and must pass through, or the board cannot be interrupted again.
    print("fatal", repr(e))
    time.sleep(5)
    import machine
    machine.reset()
