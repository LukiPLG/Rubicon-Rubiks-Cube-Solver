#ifndef RUBICON_UART_TEST_ARDUINO_H
#define RUBICON_UART_TEST_ARDUINO_H
#include <cstddef>
#include <cstdint>
#include <string>
#define HIGH 1
#define LOW 0
#define OUTPUT 1

struct FakeSerial {
  std::string input, output;
  unsigned long baud = 0;
  void begin(unsigned long rate) { baud = rate; }
  size_t write(const uint8_t *bytes, size_t count) {
    output.append(reinterpret_cast<const char *>(bytes), count);
    return count;
  }
  int available() { return static_cast<int>(input.size()); }
  int read() { char ch = input[0]; input.erase(0, 1); return ch; }
};
extern FakeSerial Serial;
void digitalWrite(uint8_t, uint8_t);
void pinMode(uint8_t, uint8_t);
void delayMicroseconds(unsigned int);
unsigned long millis();
#endif
