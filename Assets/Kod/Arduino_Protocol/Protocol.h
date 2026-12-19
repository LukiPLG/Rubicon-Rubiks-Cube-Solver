#ifndef RUBICON_PROTOCOL_H
#define RUBICON_PROTOCOL_H
#include <stddef.h>
#include <stdint.h>

// Device-independent parser. No pin configuration or motor driver is included.
class Protocol {
 public:
  typedef void (*Send)(const char *, size_t);
  typedef bool (*Enabled)();
  typedef bool (*Move)(uint8_t, int);
  typedef bool (*PairAllowed)(uint8_t, uint8_t);
  typedef bool (*MovePair)(uint8_t, int, uint8_t, int);
  typedef bool (*Arm)();
  Protocol(Send send, Enabled enabled, Move move,
           PairAllowed pair_allowed = nullptr, MovePair move_pair = nullptr,
           const char *firmware_identity = nullptr, const char *profile_identity = nullptr,
           Arm arm = nullptr);
  void receive(char byte, uint32_t now_ms);
 private:
  void line();
  void reply(const char *body);
  Send send_;
  Enabled enabled_;
  Move move_;
  PairAllowed pair_allowed_;
  MovePair move_pair_;
  const char *firmware_identity_;
  const char *profile_identity_;
  Arm arm_;
  char input_[96];
  size_t used_;
  uint32_t last_byte_;
  bool dropping_;
  bool session_set_;
  char session_[9];
  unsigned long last_sequence_;
  char last_request_[80];
  char last_result_;
};
#endif
