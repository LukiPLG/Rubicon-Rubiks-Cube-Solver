# Konfiguracja środowiska Arduino CLI

Instrukcja instalacji i konfiguracji Arduino CLI na Raspberry Pi oraz kompilowania i wgrywania programów na płytki Arduino Uno i ESP32 XIAO ESP32S3.

## 1. Instalacja Arduino CLI

Pobierz i zainstaluj Arduino CLI:

```bash
curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | BINDIR=/usr/local/bin sh
```

Sprawdź poprawność instalacji:

```bash
arduino-cli version
```

Zainicjalizuj plik konfiguracyjny Arduino CLI:

```bash
arduino-cli config init
```

Zaktualizuj indeks dostępnych pakietów:

```bash
arduino-cli core update-index
```

Zainstaluj obsługę Arduino AVR:
```bash
arduino-cli core install arduino:avr
```

## 2. Konfiguracja ESP32

Dodaj repozytorium płytek ESP32:

```bash
arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
```

Zaktualizuj indeks dostępnych pakietów:

```bash
arduino-cli core update-index
```

Zainstaluj pakiet ESP32:

```bash
arduino-cli core install esp32:esp32
```

## 3. Sprawdzenie numeru portu podłączonych płytek

Aby sprawdzić, pod jakim portem system wykrył podłączoną płytkę, wykonaj:

```bash
arduino-cli board list
```

Możesz również wyświetlić dostępne porty szeregowe:

```bash
ls -l /dev/ttyACM* /dev/ttyUSB*
```

Aby uzyskać bardziej szczegółowe informacje o urządzeniach USB:

```bash
ls -l /dev/serial/by-id/
```

Przykładowy wynik:

```text
/dev/ttyACM0
/dev/ttyACM1
```

Porty mogą się zmieniać w zależności od kolejności podłączania urządzeń. Przed kompilacją i wgrywaniem programu sprawdź aktualny numer portu.

## 4. Wgrywanie kodu na Arduino Uno

Kompilacja programu:

```bash
arduino-cli compile --fqbn arduino:avr:uno <ścieżka_do_pliku_lub_folderu>
```

Wgrywanie programu (przykładowy port `/dev/ttyACM1`):

```bash
arduino-cli upload -p /dev/ttyACM1 --fqbn arduino:avr:uno <ścieżka_do_pliku_lub_folderu>
```

Uruchomienie monitora portu szeregowego:

```bash
arduino-cli monitor -p /dev/ttyACM1 -c baudrate=115200
```

## 5. Wgrywanie kodu na ESP32 XIAO ESP32S3

Kompilacja programu:

```bash
arduino-cli compile --fqbn esp32:esp32:XIAO_ESP32S3 <ścieżka_do_pliku_lub_folderu>
```

Wgrywanie programu (przykładowy port `/dev/ttyACM0`):

```bash
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:XIAO_ESP32S3 <ścieżka_do_pliku_lub_folderu>
```

Uruchomienie monitora portu szeregowego:

```bash
arduino-cli monitor -p /dev/ttyACM0 -c baudrate=115200
```

## 6. Przydatne informacje

- `<ścieżka_do_pliku_lub_folderu>` – ścieżka do katalogu zawierającego plik `.ino` lub bezpośrednio do pliku.
- `--fqbn` – określa typ płytki, dla której kompilowany jest program.
- `-p` – określa port szeregowy, do którego podłączona jest płytka.
- `-c baudrate=115200` – ustawia prędkość komunikacji szeregowej na 115200 baud.

**Uwaga:** Nie uruchamiaj monitora portu szeregowego i nie wgrywaj programu jednocześnie na tę samą płytkę. Port szeregowy może być w danej chwili używany tylko przez jeden proces.
