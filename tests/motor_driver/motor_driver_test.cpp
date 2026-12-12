#include <Arduino.h>

#include <algorithm>
#include <cassert>
#include <climits>
#include <iostream>
#include <vector>

// Run the real sketch as well as the real MotorDriver.cpp on the host.
#include "../../Assets/Kod/Arduino_Motor_Test/Arduino_Motor_Test.ino"

namespace {
enum EventType { WRITE, MODE, WAIT_US, WAIT_MS };
struct Event {
  EventType type;
  uint8_t pin;
  unsigned long value;
};
std::vector<Event> events;
uint64_t elapsedUs = 0;

void expectEvent(size_t index, EventType type, uint8_t pin,
                 unsigned long value) {
  assert(index < events.size());
  assert(events[index].type == type);
  assert(events[index].pin == pin);
  assert(events[index].value == value);
}

void checkMove(const MotorDriver &driver, int angle, size_t expectedSteps,
               uint8_t expectedDirection) {
  events.clear();
  assert(moveMotor(driver, angle));
  assert(events.size() == 2 + 4 * expectedSteps);
  expectEvent(0, WRITE, driver.directionPin, expectedDirection);
  expectEvent(1, WAIT_US, 0, 10);

  std::vector<unsigned long> stepDelays;
  for (size_t step = 0; step < expectedSteps; ++step) {
    const size_t start = 2 + 4 * step;
    expectEvent(start, WRITE, driver.pulsePin, LOW);
    expectEvent(start + 1, WAIT_US, 0, 5);
    expectEvent(start + 2, WRITE, driver.pulsePin, HIGH);
    assert(events[start + 3].type == WAIT_US);
    const unsigned long stepDelay = events[start + 3].value;
    assert(stepDelay >= 350 && stepDelay <= 500);
    stepDelays.push_back(stepDelay);
  }
  assert(stepDelays.front() == 500 && stepDelays.back() == 500);
  for (size_t step = 0; step < expectedSteps / 2; ++step) {
    assert(stepDelays[step] == stepDelays[expectedSteps - 1 - step]);
    assert(stepDelays[step] >= stepDelays[step + 1]);
    assert(stepDelays[step] - stepDelays[step + 1] <= 10);
  }
  if (expectedSteps >= 31) {
    assert(*std::min_element(stepDelays.begin(), stepDelays.end()) == 350);
  }
}

void checkPairMove(const MotorDriver &first, int firstAngle,
                   const MotorDriver &second, int secondAngle,
                   size_t expectedFirstSteps, size_t expectedSecondSteps,
                   uint8_t firstDirection, uint8_t secondDirection) {
  events.clear();
  assert(moveMotorPair(first, firstAngle, second, secondAngle));
  expectEvent(0, WRITE, first.directionPin, firstDirection);
  expectEvent(1, WRITE, second.directionPin, secondDirection);
  expectEvent(2, WAIT_US, 0, 10);

  std::vector<size_t> pulseTicks[2];
  std::vector<unsigned long> stepDelays;
  size_t cursor = 3;
  size_t tick = 0;
  while (cursor < events.size()) {
    bool active[2] = {false, false};
    std::vector<uint8_t> pins;
    while (cursor < events.size() && events[cursor].type == WRITE) {
      const Event &event = events[cursor++];
      assert(event.value == LOW);
      assert(event.pin == first.pulsePin || event.pin == second.pulsePin);
      const size_t motor = event.pin == first.pulsePin ? 0 : 1;
      assert(!active[motor]);
      active[motor] = true;
      pulseTicks[motor].push_back(tick);
      pins.push_back(event.pin);
    }
    assert(!pins.empty());
    expectEvent(cursor++, WAIT_US, 0, 5);
    for (uint8_t pin : pins) {
      expectEvent(cursor++, WRITE, pin, HIGH);
    }
    assert(cursor < events.size() && events[cursor].type == WAIT_US);
    stepDelays.push_back(events[cursor++].value);
    ++tick;
  }
  assert(pulseTicks[0].size() == expectedFirstSteps);
  assert(pulseTicks[1].size() == expectedSecondSteps);
  assert(tick == std::max(expectedFirstSteps, expectedSecondSteps));
  for (const auto &ticks : pulseTicks) {
    // Both pulse streams start within the first two ticks and finish together.
    assert(ticks.front() <= 1 && ticks.back() == tick - 1);
    for (size_t pulse = 1; pulse < ticks.size(); ++pulse) {
      assert(ticks[pulse] - ticks[pulse - 1] <= 2);
    }
  }
  assert(stepDelays.front() == 500 && stepDelays.back() == 500);
  assert(*std::min_element(stepDelays.begin(), stepDelays.end()) == 350);
  for (size_t step = 0; step < stepDelays.size(); ++step) {
    assert(stepDelays[step] >= 350 && stepDelays[step] <= 500);
    assert(stepDelays[step] == stepDelays[stepDelays.size() - 1 - step]);
  }
}

void checkConfiguredPairTests(const MotorPair &pair) {
  events.clear();
  assert(testMotorPair(pair));
  const int expectedAngles[][2] = {
      {90, 90}, {-90, -90}, {90, -90}, {-90, 90},
      {180, 180}, {180, 180}, {90, 180}, {-90, 180},
  };
  size_t move = 0;
  size_t pulses[2] = {0, 0};
  for (const Event &event : events) {
    if (event.type == WRITE) {
      assert(move < 8);
      const MotorDriver drivers[] = {MOTORS[pair.firstMotor - 1],
                                     MOTORS[pair.secondMotor - 1]};
      for (size_t motor = 0; motor < 2; ++motor) {
        if (event.pin == drivers[motor].directionPin) {
          const bool high = (expectedAngles[move][motor] < 0) !=
                            drivers[motor].reverseDirection;
          assert(event.value == (high ? HIGH : LOW));
        } else if (event.pin == drivers[motor].pulsePin && event.value == LOW) {
          ++pulses[motor];
        }
      }
    } else if (event.type == WAIT_MS) {
      assert(event.value == 500 && move < 8);
      for (size_t motor = 0; motor < 2; ++motor) {
        const int angle = expectedAngles[move][motor];
        assert(pulses[motor] == ((angle == 90 || angle == -90) ? 100 : 200));
        pulses[motor] = 0;
      }
      ++move;
    }
  }
  assert(move == 8);
}

struct ObservedMove {
  size_t motor;
  int steps;
};

std::vector<ObservedMove> observedMoves() {
  std::vector<ObservedMove> moves;
  for (const Event &event : events) {
    if (event.type != WRITE) {
      continue;
    }
    for (size_t motor = 0; motor < MOTOR_COUNT; ++motor) {
      if (event.pin == MOTORS[motor].directionPin) {
        moves.push_back({motor, 0});
      } else if (event.pin == MOTORS[motor].pulsePin && event.value == LOW) {
        assert(!moves.empty() && moves.back().motor == motor);
        ++moves.back().steps;
      }
    }
  }
  return moves;
}

void checkPairDispatch(const MotorPair motorPairs[], size_t pairCount) {
  size_t expectedPulses[6] = {};
  size_t actualPulses[6] = {};
  size_t configured = 0;
  for (size_t pair = 0; pair < pairCount; ++pair) {
    const uint8_t first = motorPairs[pair].firstMotor;
    const uint8_t second = motorPairs[pair].secondMotor;
    if (first >= 1 && first <= 6 && second >= 1 && second <= 6 &&
        first != second) {
      ++configured;
      expectedPulses[first - 1] += 1000;
      expectedPulses[second - 1] += 1200;
    }
  }
  size_t pauses = 0;
  for (const Event &event : events) {
    if (event.type == WAIT_MS) {
      assert(event.value == 500);
      ++pauses;
    } else if (event.type == WRITE && event.value == LOW) {
      for (size_t motor = 0; motor < 6; ++motor) {
        if (event.pin == MOTORS[motor].pulsePin) {
          ++actualPulses[motor];
        }
      }
    }
  }
  assert(pauses == configured * 8);
  for (size_t motor = 0; motor < 6; ++motor) {
    assert(actualPulses[motor] == expectedPulses[motor]);
  }
  if (configured == 0) {
    assert(events.empty());
  }
}

void checkSuite() {
  // Separate the original 48 single-motor moves from configurable pair tests.
  size_t singleEnd = 0;
  size_t singlePauses = 0;
  while (singleEnd < events.size() && singlePauses < 48) {
    if (events[singleEnd++].type == WAIT_MS) {
      ++singlePauses;
    }
  }
  assert(singlePauses == 48);
  std::vector<Event> allEvents = events;
  events.resize(singleEnd);
  const std::vector<ObservedMove> moves = observedMoves();
  assert(moves.size() == 48);
  for (size_t motor = 0; motor < MOTOR_COUNT; ++motor) {
    // Individual +90/-90 and two half turns.
    const int expected[] = {100, 100, 200, 200};
    for (size_t turn = 0; turn < 4; ++turn) {
      assert(moves[4 * motor + turn].motor == motor);
      assert(moves[4 * motor + turn].steps == expected[turn]);
    }
    assert(moves[24 + motor].motor == motor);
    assert(moves[24 + motor].steps == 100);
    assert(moves[30 + motor].motor == 5 - motor);
    assert(moves[30 + motor].steps == 100);
    assert(moves[36 + motor].motor == motor);
    assert(moves[42 + motor].motor == 5 - motor);
  }

  // Decode actual DIR levels and pulse counts to check that every sequence
  // is undone in reverse order, including mixed quarter and half turns.
  std::vector<int> signedSteps;
  for (const Event &event : events) {
    if (event.type != WRITE) {
      continue;
    }
    for (size_t motor = 0; motor < MOTOR_COUNT; ++motor) {
      if (event.pin == MOTORS[motor].directionPin) {
        const size_t index = signedSteps.size();
        signedSteps.push_back(event.value == LOW ? moves[index].steps
                                                : -moves[index].steps);
      }
    }
  }
  for (size_t motor = 0; motor < MOTOR_COUNT; ++motor) {
    assert(signedSteps[4 * motor] == 100);
    assert(signedSteps[4 * motor + 1] == -100);
    assert(signedSteps[4 * motor + 2] == 200);
    assert(signedSteps[4 * motor + 3] == 200);
    assert(signedSteps[24 + motor] == 100);
    assert(signedSteps[35 - motor] == -100);
    const int mixedSteps[] = {100, -100, 200, -100, 100, 200};
    assert(signedSteps[36 + motor] == mixedSteps[motor]);
    const int inverse = mixedSteps[motor] == 200 ? 200 : -mixedSteps[motor];
    assert(signedSteps[47 - motor] == inverse);
  }
  size_t pauses = 0;
  for (const Event &event : events) {
    if (event.type == WAIT_MS) {
      assert(event.value == 500);
      ++pauses;
    }
  }
  assert(pauses == 48);
  events.assign(allEvents.begin() + singleEnd, allEvents.end());
  checkPairDispatch(pairs, PAIR_COUNT);
  events.swap(allEvents);
}
}

TestSerial Serial;

void digitalWrite(uint8_t pin, uint8_t value) {
  events.push_back({WRITE, pin, value});
}
void pinMode(uint8_t pin, uint8_t mode) {
  events.push_back({MODE, pin, mode});
}
void delayMicroseconds(unsigned int duration) {
  events.push_back({WAIT_US, 0, duration});
  elapsedUs += duration;
}
void delay(unsigned long duration) {
  events.push_back({WAIT_MS, 0, duration});
  elapsedUs += static_cast<uint64_t>(duration) * 1000;
}
unsigned long millis() {
  return static_cast<unsigned long>(elapsedUs / 1000);
}

int main() {
  // Pin mapping is checked against the schematic, independently of the code.
  for (size_t motor = 0; motor < 6; ++motor) {
    assert(MOTORS[motor].pulsePin == motor + 2);
    assert(MOTORS[motor].directionPin == motor + 8);
    events.clear();
    beginMotor(MOTORS[motor]);
    assert(events.size() == 4);
    expectEvent(0, WRITE, motor + 2, HIGH);
    expectEvent(1, WRITE, motor + 8, HIGH);
    expectEvent(2, MODE, motor + 2, OUTPUT);
    expectEvent(3, MODE, motor + 8, OUTPUT);
    checkMove(MOTORS[motor], 90, 100, LOW);
    checkMove(MOTORS[motor], -90, 100, HIGH);
    checkMove(MOTORS[motor], 180, 200, LOW);
    checkMove(MOTORS[motor], -180, 200, HIGH);
  }
  const MotorDriver reversed = {2, 8, true};
  checkMove(reversed, 90, 100, HIGH);
  checkMove(reversed, -90, 100, LOW);
  checkMove(reversed, 180, 200, HIGH);
  checkMove(reversed, -180, 200, LOW);

  // Electrical-only simulation; these IDs do not assert physical opposites.
  const MotorDriver &first = MOTORS[0];
  const MotorDriver &second = MOTORS[1];
  checkPairMove(first, 90, second, 90, 100, 100, LOW, LOW);
  checkPairMove(first, 90, second, -90, 100, 100, LOW, HIGH);
  checkPairMove(first, -90, second, 90, 100, 100, HIGH, LOW);
  checkPairMove(first, -90, second, -90, 100, 100, HIGH, HIGH);
  checkPairMove(first, 180, second, -180, 200, 200, LOW, HIGH);
  checkPairMove(first, 90, second, 180, 100, 200, LOW, LOW);
  checkPairMove(first, -180, second, 90, 200, 100, HIGH, LOW);
  checkPairMove(reversed, 90, second, -180, 100, 200, HIGH, HIGH);

  const uint64_t beforeSingle = elapsedUs;
  checkMove(first, 180, 200, LOW);
  const uint64_t singleDuration = elapsedUs - beforeSingle;
  const uint64_t beforePair = elapsedUs;
  checkPairMove(first, 90, second, 180, 100, 200, LOW, LOW);
  assert(elapsedUs - beforePair == singleDuration);

  for (int invalid : {0, 1, -1, 45, -45, 270, 360, INT_MIN, INT_MAX}) {
    events.clear();
    assert(!moveMotor(MOTORS[0], invalid));
    assert(events.empty());
    assert(!moveMotorPair(first, invalid, second, 90));
    assert(events.empty());
    assert(!moveMotorPair(first, 90, second, invalid));
    assert(events.empty());
  }
  const MotorDriver conflictingDrivers[] = {
      first, {2, 9, false}, {3, 8, false}, {8, 9, false},
      {3, 2, false}, {3, 3, false},
  };
  for (const MotorDriver &conflicting : conflictingDrivers) {
    events.clear();
    assert(!moveMotorPair(first, 90, conflicting, 90));
    assert(events.empty());
  }
  const MotorPair invalidPairs[] = {
      {0, 0}, {0, 2}, {1, 0}, {7, 1}, {1, 7}, {1, 1}, {255, 2},
  };
  for (const MotorPair &invalid : invalidPairs) {
    events.clear();
    assert(!testMotorPair(invalid));
    assert(events.empty());
  }
  events.clear();
  runPairTests(invalidPairs, sizeof(invalidPairs) / sizeof(invalidPairs[0]));
  assert(events.empty());
  assert(PAIR_COUNT == 3);
  for (const MotorPair &pair : pairs) {
    if (isConfiguredPair(pair)) {
      checkConfiguredPairTests(pair);
    }
  }
  // Exercise configured entries without guessing the real assembly's mapping.
  for (uint8_t motor = 1; motor < 6; ++motor) {
    checkConfiguredPairTests({motor, static_cast<uint8_t>(motor + 1)});
  }
  const MotorPair simulatedPairs[] = {{0, 0}, {1, 2}, {1, 1}, {3, 4}};
  events.clear();
  runPairTests(simulatedPairs, 4);
  checkPairDispatch(simulatedPairs, 4);

  // setup initializes all drivers and runs exactly one full test after 2.5 s.
  events.clear();
  Serial.output.clear();
  setup();
  assert(Serial.baud == 115200);
  assert(events.size() > 25);
  expectEvent(24, WAIT_MS, 0, 2500);
  events.erase(events.begin(), events.begin() + 25);
  checkSuite();
  for (size_t pair = 0; pair < PAIR_COUNT; ++pair) {
    if (!isConfiguredPair(pairs[pair])) {
      assert(Serial.output.find("Skipping pair " + std::to_string(pair + 1)) !=
             std::string::npos);
    }
  }
  events.clear();
  loop();
  assert(events.empty());

  Serial.input = "t";
  loop();
  checkSuite();
  for (char command : {'p', 'P'}) {
    events.clear();
    Serial.input = std::string(1, command);
    loop();
    checkPairDispatch(pairs, PAIR_COUNT);
  }
  for (char command = '1'; command <= '6'; ++command) {
    events.clear();
    Serial.input = std::string(1, command);
    loop();
    const std::vector<ObservedMove> moves = observedMoves();
    assert(moves.size() == 4);
    for (const ObservedMove &move : moves) {
      assert(move.motor == static_cast<size_t>(command - '1'));
    }
  }
  events.clear();
  Serial.input = "?\r\nx";
  while (Serial.available()) {
    loop();
  }
  assert(events.empty());
  assert(!testMove(6, 90));
  assert(events.empty());
  std::cout << "PASS: six motors, coordinated pairs, pulse counts, ramps, "
               "invalid requests, TODO skips, sequences and serial controls\n";
}
