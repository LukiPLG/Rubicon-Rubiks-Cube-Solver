#include "Arduino.h"
#include <cassert>
#include <cstdint>
#include <string>

FakeSerial Serial;
static unsigned pulses[32] = {};
static unsigned pinModes[32] = {};
void digitalWrite(uint8_t pin, uint8_t value) {
  if (value == LOW) ++pulses[pin];
}
void pinMode(uint8_t pin, uint8_t) { ++pinModes[pin]; }
void delayMicroseconds(unsigned int) {}
unsigned long millis() { return 0; }
#include <Arduino_Protocol.ino>

static std::string command(const char *text) {
  Serial.output.clear();
  Serial.input = text;
  loop();
  return Serial.output;
}

int main() {
  setup();
  assert(command("H,ABCD1234*2C9F\n") == "H,ABCD1234,1,DISABLED*EDB0\n");
  assert(command("G,ABCD1234*7A2E\n") == "G,ABCD1234,ARMED*BC86\n");
  for (unsigned pin = 0; pin < 32; ++pin) assert(pinModes[pin] == 0);
  assert(command("M,ABCD1234,1,1,90*91DA\n") ==
         "A,ABCD1234,1*4CF9\nD,ABCD1234,1*4258\n");
  assert(command("M,ABCD1234,2,2,-90*6CA0\n") ==
         "A,ABCD1234,2*7C9A\nD,ABCD1234,2*723B\n");
  assert(pulses[2] == 100 && pulses[3] == 100);
  assert(pinModes[2] == 1 && pinModes[8] == 1 && pinModes[3] == 1 && pinModes[9] == 1);
  for (unsigned pin = 4; pin <= 7; ++pin) assert(pulses[pin] == 0 && pinModes[pin] == 0);
  assert(command("!").empty());
  assert(command("G,ABCD1234*7A2E\n") == "G,ABCD1234,DISABLED*A847\n");
}
