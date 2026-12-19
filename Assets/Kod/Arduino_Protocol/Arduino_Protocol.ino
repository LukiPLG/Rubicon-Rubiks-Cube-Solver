#include "Protocol.h"
#include "MotorDriver.h"

// Historical six-motor test wiring. Physical face assignments are unverified.
const MotorDriver motors[] = {
  {2, 8, false}, {3, 9, false}, {4, 10, false},
  {5, 11, false}, {6, 12, false}, {7, 13, false},
};
bool stopLatched = false;
bool motorInitialized[6] = {};

bool motionEnabled() { return !stopLatched; }
void sendFrame(const char *data, size_t size) {
  Serial.write(reinterpret_cast<const uint8_t *>(data), size);
}
bool stopRequested() {
  while (Serial.available()) {
    Serial.read();
    stopLatched = true;
  }
  return stopLatched;
}
bool runMotor(uint8_t motor, int angle) {
  if (motor < 1 || motor > 6 || stopRequested() || !motionEnabled()) return false;
  if (!motorInitialized[motor - 1]) {
    beginMotor(motors[motor - 1]);
    motorInitialized[motor - 1] = true;
  }
  return moveMotorInterruptible(motors[motor - 1], angle, stopRequested);
}
bool pairAllowed(uint8_t first, uint8_t second) {
  return (first == 1 && second == 5) || (first == 5 && second == 1) ||
         (first == 2 && second == 3) || (first == 3 && second == 2) ||
         (first == 4 && second == 6) || (first == 6 && second == 4);
}
bool runMotorPair(uint8_t first, int firstAngle, uint8_t second, int secondAngle) {
  if (!pairAllowed(first, second) || stopRequested() || !motionEnabled()) return false;
  if (!motorInitialized[first - 1]) {
    beginMotor(motors[first - 1]);
    motorInitialized[first - 1] = true;
  }
  if (!motorInitialized[second - 1]) {
    beginMotor(motors[second - 1]);
    motorInitialized[second - 1] = true;
  }
  return moveMotorPairInterruptible(motors[first - 1], firstAngle,
                                    motors[second - 1], secondAngle, stopRequested);
}
Protocol protocol(sendFrame, motionEnabled, runMotor, pairAllowed, runMotorPair);
void setup() { Serial.begin(115200); }
void loop() {
  while (Serial.available()) {
    const char byte = static_cast<char>(Serial.read());
    if (byte == '!') stopLatched = true;
    else protocol.receive(byte, millis());
  }
}
