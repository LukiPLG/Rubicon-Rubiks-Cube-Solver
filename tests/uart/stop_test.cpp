#include "Arduino.h"
#include "../../Assets/Kod/Arduino_Protocol/MotorDriver.h"
#include <cassert>
#include <cstdint>
#include <iostream>

FakeSerial Serial;
static unsigned pulses = 0;
static unsigned stopAt = 0;
static uint8_t states[32] = {};
void digitalWrite(uint8_t pin, uint8_t value) {
  states[pin] = value;
  if ((pin == 2 || pin == 3) && value == LOW) ++pulses;
}
void pinMode(uint8_t, uint8_t) {}
void delayMicroseconds(unsigned int) {}
unsigned long millis() { return 0; }
bool shouldStop() { return pulses >= stopAt; }

int main() {
  const MotorDriver first = {2, 8, false};
  const MotorDriver second = {3, 9, false};
  beginMotor(first);
  beginMotor(second);
  stopAt = 3;
  assert(!moveMotorInterruptible(first, 90, shouldStop));
  assert(pulses == 3 && states[2] == HIGH);
  pulses = 0;
  stopAt = 6;
  assert(!moveMotorPairInterruptible(first, 90, second, 90, shouldStop));
  assert(pulses == 6 && states[2] == HIGH && states[3] == HIGH);
  pulses = 0;
  stopAt = 0;
  assert(!moveMotorInterruptible(first, 90, shouldStop));
  assert(pulses == 0);
  pulses = 0;
  stopAt = 100;
  assert(!moveMotorInterruptible(first, 90, shouldStop));
  assert(pulses == 100 && states[2] == HIGH);
  std::cout << "PASS: a stop interrupts simulated pulses with pins idle\n";
}
