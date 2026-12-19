"""Client for the repository's legacy XIAO ESP32-S3 USB camera sketch.

The caller supplies an already-owned, timeout-configured serial connection.
The legacy wire format has no correlation or freshness evidence; never use its
output as a qualified scan capture without an independently verified barrier.
"""
from dataclasses import dataclass
from math import isfinite


PROTOCOL = "esp32-legacy-usb-v1"
BAUD_RATE = 115200
CAPTURE_REQUEST = b"CAPTURE\n"


class CaptureError(RuntimeError):
    pass


@dataclass(frozen=True)
class Capture:
    jpeg: bytes
    freshness: str = "UNVERIFIED"
    protocol: str = PROTOCOL


def capture(serial_port, max_bytes=1_000_000):
    """Request one image; on any error discard the session, not just the frame.

    The port must have finite read and write timeouts. Its owner must prevent
    concurrent motion and capture for the entire transaction. Timeout or partial
    data can leave a late reply in the stream: never automatically retry it.
    """
    if type(max_bytes) is not int or max_bytes < 4:
        raise ValueError("max_bytes must be an integer of at least four")
    for name in ("timeout", "write_timeout"):
        timeout = getattr(serial_port, name, None)
        if type(timeout) not in (int, float) or not isfinite(timeout) or timeout <= 0:
            raise ValueError("positive finite serial read and write timeouts are required")
    try:
        if serial_port.write(CAPTURE_REQUEST) != len(CAPTURE_REQUEST):
            raise CaptureError("incomplete capture request; discard serial session")
        serial_port.flush()
        header = serial_port.readline(64)
        if not header.endswith(b"\n"):
            raise CaptureError("missing or oversized image header; discard serial session")
        parts = header.strip().split(b" ")
        if len(parts) != 2 or parts[0] != b"IMG" or not parts[1].isdigit():
            raise CaptureError("invalid camera response; discard serial session")
        size = int(parts[1])
        if not 4 <= size <= max_bytes:
            raise CaptureError("invalid image size; discard serial session")
        data = bytearray()
        while len(data) < size:
            chunk = serial_port.read(size - len(data))
            if not chunk:
                raise CaptureError("truncated image; discard serial session")
            data.extend(chunk)
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise CaptureError("invalid JPEG envelope; discard serial session")
        return Capture(bytes(data))
    except CaptureError:
        raise
    except OSError as exc:
        raise CaptureError("camera I/O failed; discard serial session") from exc
