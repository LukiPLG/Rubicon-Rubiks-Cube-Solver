#include "Protocol.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace {
uint16_t crc16(const char *s) {
  uint16_t crc = 0xffff;
  while (*s) {
    crc ^= static_cast<uint16_t>(static_cast<uint8_t>(*s++)) << 8;
    for (int i = 0; i < 8; ++i)
      crc = crc & 0x8000 ? static_cast<uint16_t>((crc << 1) ^ 0x1021)
                         : static_cast<uint16_t>(crc << 1);
  }
  return crc;
}
bool sessionOk(const char *s) {
  if (strlen(s) != 8) return false;
  for (int i = 0; i < 8; ++i)
    if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'A' && s[i] <= 'F'))) return false;
  return true;
}
bool angleOk(int angle) {
  return angle == 90 || angle == -90 || angle == 180 || angle == -180;
}
bool identityOk(const char *s) {
  if (!s || !*s || strlen(s) > 16) return false;
  for (; *s; ++s)
    if (!((*s >= 'A' && *s <= 'Z') || (*s >= '0' && *s <= '9') || *s == '_' || *s == '-')) return false;
  return true;
}
}

Protocol::Protocol(Send send, Enabled enabled, Move move,
                   PairAllowed pair_allowed, MovePair move_pair,
                   const char *firmware_identity, const char *profile_identity, Arm arm)
    : send_(send), enabled_(enabled), move_(move), pair_allowed_(pair_allowed),
      move_pair_(move_pair), firmware_identity_(firmware_identity),
      profile_identity_(profile_identity), arm_(arm), used_(0), last_byte_(0),
      dropping_(false), session_set_(false), last_sequence_(0), last_result_(0) {
  session_[0] = last_request_[0] = '\0';
}

void Protocol::reply(const char *body) {
  char frame[96];
  int n = snprintf(frame, sizeof(frame), "%s*%04X\n", body, crc16(body));
  if (n > 0 && static_cast<size_t>(n) < sizeof(frame)) send_(frame, static_cast<size_t>(n));
}

void Protocol::receive(char byte, uint32_t now_ms) {
  // A partial/overlong message is discarded through the next newline.
  if (used_ && static_cast<uint32_t>(now_ms - last_byte_) > 1000) {
    used_ = 0; dropping_ = true;
  }
  last_byte_ = now_ms;
  if (byte == '\n') {
    if (!dropping_ && used_) { input_[used_] = '\0'; line(); }
    used_ = 0; dropping_ = false;
  } else if (!dropping_) {
    if (used_ >= sizeof(input_) - 1) { used_ = 0; dropping_ = true; }
    else input_[used_++] = byte;
  }
}

void Protocol::line() {
  size_t len = strlen(input_);
  if (len < 6 || input_[len - 5] != '*') return;
  const char *check = input_ + len - 4;
  for (int i = 0; i < 4; ++i)
    if (!((check[i] >= '0' && check[i] <= '9') || (check[i] >= 'A' && check[i] <= 'F'))) return;
  unsigned long supplied = strtoul(check, NULL, 16);
  input_[len - 5] = '\0';
  if (supplied != crc16(input_)) return;
  for (const char *p = input_; *p; ++p) if (*p < 33 || *p > 126 || *p == '*') return;
  char sid[9] = {}, extra = 0;
  if (sscanf(input_, "H,%8[0-9A-F]%c", sid, &extra) == 1 && sessionOk(sid)) {
    if (!session_set_) { memcpy(session_, sid, 9); session_set_ = true; }
    if (strcmp(sid, session_) == 0) {
      char response[48]; snprintf(response, sizeof(response), "H,%s,1,%s", sid,
                                  last_result_ != 'U' && enabled_() ? "READY" : "DISABLED"); reply(response);
    }
    return;
  }
  if (input_[0] == 'I' && input_[1] == ',') {
    char query[16];
    if (!session_set_) return;
    snprintf(query, sizeof(query), "I,%s", session_);
    if (strcmp(input_, query) || !identityOk(firmware_identity_) || !identityOk(profile_identity_)) return;
    char response[64];
    snprintf(response, sizeof(response), "I,%s,%s,%s", session_, firmware_identity_, profile_identity_);
    reply(response);
    return;
  }
  if (input_[0] == 'G' && input_[1] == ',') {
    char query[16];
    if (!session_set_) return;
    snprintf(query, sizeof(query), "G,%s", session_);
    if (strcmp(input_, query)) return;
    const bool armed = last_result_ != 'U' && arm_ && arm_();
    char response[32];
    snprintf(response, sizeof(response), "G,%s,%s", session_, armed ? "ARMED" : "DISABLED");
    reply(response);
    return;
  }
  unsigned long seq = 0; unsigned motor = 0, motor2 = 0; int angle = 0, angle2 = 0;
  bool pair = input_[0] == 'P';
  int parsed = pair ? sscanf(input_, "P,%8[0-9A-F],%lu,%u,%d,%u,%d%c", sid, &seq, &motor, &angle, &motor2, &angle2, &extra)
                    : sscanf(input_, "M,%8[0-9A-F],%lu,%u,%d%c", sid, &seq, &motor, &angle, &extra);
  if (parsed != (pair ? 6 : 4) || !session_set_ || strcmp(sid, session_) ||
      seq == 0 || seq > 0xffffffffUL || motor < 1 || motor > 6 || !angleOk(angle) ||
      (pair && (motor2 < 1 || motor2 > 6 || motor == motor2 || !angleOk(angle2)))) return;
  char canonical[80];
  int size = pair ? snprintf(canonical, sizeof(canonical), "P,%s,%lu,%u,%d,%u,%d", sid, seq, motor, angle, motor2, angle2)
                  : snprintf(canonical, sizeof(canonical), "M,%s,%lu,%u,%d", sid, seq, motor, angle);
  if (size <= 0 || static_cast<size_t>(size) >= sizeof(canonical) || strcmp(input_, canonical)) return;
  char response[64];
  if (seq == last_sequence_) {
    if (strcmp(input_, last_request_)) return;
    snprintf(response, sizeof(response), "%c,%s,%lu", last_result_, sid, seq); reply(response);
    return;
  }
  // An unsuccessful callback may have emitted a partial move. Never execute
  // a later command in this session after that uncertainty.
  if (last_result_ == 'U') return;
  if (last_sequence_ == 0xffffffffUL || seq != last_sequence_ + 1) return;
  if (!enabled_() || (pair && (!pair_allowed_ || !move_pair_ || !pair_allowed_(static_cast<uint8_t>(motor), static_cast<uint8_t>(motor2))))) {
    snprintf(response, sizeof(response), "N,%s,%lu", sid, seq); reply(response); return;
  }
  // Cache identity before execution. A reset discards the cache; never replay
  // after reset or uncertain completion. This protocol is not a safety interlock.
  last_sequence_ = seq;
  strcpy(last_request_, canonical);
  last_result_ = 'U';
  snprintf(response, sizeof(response), "A,%s,%lu", sid, seq); reply(response);
  bool completed = pair ? move_pair_(static_cast<uint8_t>(motor), angle, static_cast<uint8_t>(motor2), angle2)
                        : move_(static_cast<uint8_t>(motor), angle);
  last_result_ = completed ? 'D' : 'U';
  snprintf(response, sizeof(response), "%c,%s,%lu", last_result_, sid, seq); reply(response);
}
