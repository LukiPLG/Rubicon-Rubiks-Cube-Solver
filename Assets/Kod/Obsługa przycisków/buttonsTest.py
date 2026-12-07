import time
import RPi.GPIO as GPIO
from RPLCD.i2c import CharLCD

# Inicjalizacja LCD 16x2 (zmień 0x27 na 0x3F, jeśli taki adres pokazuje i2cdetect)
lcd = CharLCD(
    i2c_expander="PCF8574",
    address=0x27,
    port=1,
    cols=16,
    rows=2,
    dotsize=8,
    charmap="A02",
    auto_linebreaks=False,
    backlight_enabled=True,
)

# Numeracja pinów BCM
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

# S1 - zwykły przycisk
S1 = 18
GPIO.setup(S1, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# S2, S3, S4 - przełączniki
switches = {
    "S2": {"com": 25, "l1": 11, "l2": 15},
    "S3": {"com": 24, "l1": 9, "l2": 14},
    "S4": {"com": 23, "l1": 10, "l2": 7},

}

for switch in switches.values():
    GPIO.setup(switch["com"], GPIO.OUT)
    GPIO.output(switch["com"], GPIO.LOW)
    GPIO.setup(switch["l1"], GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(switch["l2"], GPIO.IN, pull_up_down=GPIO.PUD_UP)

# KY-040 - enkoder obrotowy
ENC_CLK = 17
ENC_DT = 21
ENC_SW = 22

GPIO.setup(ENC_CLK, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENC_DT, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENC_SW, GPIO.IN, pull_up_down=GPIO.PUD_UP)

enc_pos = 0
last_clk = GPIO.input(ENC_CLK)
last_rot_time = 0.0
previous = None

try:
    while True:
        # 1. Odczyt enkodera KY-040 (detekcja zbocza opadającego na CLK)
        clk_state = GPIO.input(ENC_CLK)
        now = time.monotonic()

        if last_clk == GPIO.HIGH and clk_state == GPIO.LOW:
            if now - last_rot_time > 0.005:  # filtr drgań styków (5 ms)
                if GPIO.input(ENC_DT) == GPIO.HIGH:
                    enc_pos += 1  # obrót w prawo (CW)
                else:
                    enc_pos -= 1  # obrót w lewo (CCW)
                last_rot_time = now

        last_clk = clk_state

        # Przycisk SW wbudowany w KY-040 (wciśnięcie zeruje licznik)
        if GPIO.input(ENC_SW) == GPIO.LOW:
            sw_text = "SW:1"
            enc_pos = 0
        else:
            sw_text = "SW:0"

        # 2. Odczyt przycisku S1
        if GPIO.input(S1) == GPIO.LOW:
            s1_text = "S1:ON "
        else:
            s1_text = "S1:OFF"

        # 3. Odczyt przełączników S2, S3, S4
        states = {}
        for name, pins in switches.items():
            l1 = GPIO.input(pins["l1"])
            l2 = GPIO.input(pins["l2"])

            if l1 == GPIO.LOW and l2 == GPIO.HIGH:
                states[name] = "L1"
            elif l1 == GPIO.HIGH and l2 == GPIO.LOW:
                states[name] = "L2"
            else:
                states[name] = "??"

        # Odświeżanie LCD tylko przy zmianie dowolnego stanu
        current = (s1_text, sw_text, enc_pos, tuple(states.items()))

        if current != previous:
            # Linia 1 (16 znaków): S1, przycisk enkodera SW oraz licznik E
            line1 = f"{s1_text} {sw_text} E:{enc_pos:>2}".ljust(16)[:16]
            # Linia 2 (16 znaków): pozycje przełączników S2, S3, S4
            line2 = f"2:{states['S2']}  3:{states['S3']}  4:{states['S4']}".ljust(16)[:16]

            lcd.cursor_pos = (0, 0)
            lcd.write_string(line1)
            lcd.cursor_pos = (1, 0)
            lcd.write_string(line2)

            previous = current

        time.sleep(0.002)

except KeyboardInterrupt:
    pass

finally:
    lcd.clear()
    lcd.backlight_enabled = False
    GPIO.cleanup()