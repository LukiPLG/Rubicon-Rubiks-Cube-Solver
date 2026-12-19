#include "Arduino.h"
#include <cassert>
#include <iostream>

FakeSerial Serial;
static unsigned pulses[32] = {};
static unsigned pinModes[32] = {};
void digitalWrite(uint8_t pin, uint8_t value) { if (value == LOW) ++pulses[pin]; }
void pinMode(uint8_t pin, uint8_t) { ++pinModes[pin]; }
void delayMicroseconds(unsigned int) {}
unsigned long millis() { return 0; }
#include "../../Assets/Kod/Arduino_Protocol/Arduino_Protocol.ino"

static std::string command(const char *text) {
  Serial.output.clear(); Serial.input = text; loop(); return Serial.output;
}
int main() {
  setup();
  assert(Serial.baud == 115200);
  for (auto count : pinModes) assert(count == 0);
  assert(command("H,ABCD1234*2C9F\n") == "H,ABCD1234,1,READY*6A4D\n");
  assert(command("P,ABCD1234,1,1,90,5,-90*17E4\n") ==
         "A,ABCD1234,1*4CF9\nD,ABCD1234,1*4258\n");
  assert(pulses[2] == 100 && pulses[6] == 100);
  assert(command("P,ABCD1234,1,1,90,5,-90*17E4\n") == "D,ABCD1234,1*4258\n");
  assert(pulses[2] == 100);
  assert(command("M,ABCD1234,2,2,-90*6CA0\n") ==
         "A,ABCD1234,2*7C9A\nD,ABCD1234,2*723B\n");
  assert(pulses[3] == 100);
  assert(motionEnabled());
  assert(command("!").empty());
  assert(!motionEnabled());
  std::cout << "PASS: multiple commands and latched stop\n";
}
