#ifndef RUBICON_TEST_ARDUINO_H
#define RUBICON_TEST_ARDUINO_H

#include <stdint.h>
#include <sstream>
#include <string>

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define F(value) value

void digitalWrite(uint8_t pin, uint8_t value);
void pinMode(uint8_t pin, uint8_t mode);
void delayMicroseconds(unsigned int duration);
void delay(unsigned long duration);
unsigned long millis();

class TestSerial {
 public:
  unsigned long baud = 0;
  std::string input;
  std::string output;

  void begin(unsigned long value) { baud = value; }
  int available() { return static_cast<int>(input.size()); }
  int read() {
    if (input.empty()) {
      return -1;
    }
    const char value = input[0];
    input.erase(0, 1);
    return value;
  }
  template <typename T> void print(const T &value) {
    std::ostringstream stream;
    stream << value;
    output += stream.str();
  }
  template <typename T> void println(const T &value) {
    print(value);
    output += '\n';
  }
};

extern TestSerial Serial;

#endif
