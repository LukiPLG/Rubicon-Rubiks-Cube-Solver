"""Bounded ASCII frames for the experimental Arduino protocol, version 1."""
from binascii import crc_hqx

MAX_FRAME = 96


def encode(body):
    raw = body.encode("ascii")
    if not raw or any(c < 33 or c > 126 or c == 42 for c in raw):
        raise ValueError("invalid frame body")
    wire = raw + b"*%04X\n" % crc_hqx(raw, 0xffff)
    if len(wire) > MAX_FRAME:
        raise ValueError("frame too long")
    return wire


def decode(wire):
    if len(wire) > MAX_FRAME or not wire.endswith(b"\n"):
        raise ValueError("invalid frame length or terminator")
    try:
        body, crc = wire[:-1].rsplit(b"*", 1)
        if len(crc) != 4 or any(c not in b"0123456789ABCDEF" for c in crc):
            raise ValueError("invalid checksum")
        if int(crc, 16) != crc_hqx(body, 0xffff):
            raise ValueError("checksum mismatch")
        text = body.decode("ascii")
        if encode(text) != wire:
            raise ValueError("noncanonical frame")
        return text
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid frame") from exc
