#include "../../Assets/Kod/Arduino_Protocol/Protocol.h"
#include <iostream>
#include <sstream>
#include <string>

static std::string output;
static int pulses = 0;
static bool fail_move = false;
static bool requires_arm = false;
static bool armed = false;
static void send(const char *data, size_t len) { output.append(data, len); }
static bool enabled() { return !requires_arm || armed; }
static bool move(uint8_t, int) { ++pulses; return !fail_move; }
static bool pairAllowed(uint8_t a, uint8_t b) { return (a == 1 && b == 5) || (a == 5 && b == 1); }
static bool movePair(uint8_t, int, uint8_t, int) { ++pulses; return !fail_move; }
static bool arm() { armed = true; return true; }

int main() {
  Protocol *device = new Protocol(send, enabled, move, pairAllowed, movePair, "TEST_FW", "TEST_PROFILE", arm);
  std::string line;
  uint32_t now = 0;
  while (std::getline(std::cin, line)) {
    output.clear();
    if (line == "RESET") { armed = false; delete device; device = new Protocol(send, enabled, move, pairAllowed, movePair, "TEST_FW", "TEST_PROFILE", arm); }
    else if (line == "WAIT") { now += 1001; }
    else if (line == "FAIL") { fail_move = true; }
    else if (line == "REQUIRE_ARM") { requires_arm = true; armed = false; }
    else {
      for (size_t i = 0; i + 1 < line.size(); i += 2) {
        unsigned value = 0;
        std::istringstream(line.substr(i, 2)) >> std::hex >> value;
        device->receive(static_cast<char>(value), now++);
      }
    }
    static const char digits[] = "0123456789ABCDEF";
    for (unsigned char c : output) std::cout << digits[c >> 4] << digits[c & 15];
    std::cout << "|" << pulses << std::endl;
  }
  delete device;
}
