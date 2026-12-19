"""Attended, single-shot USB camera access on the Pi's cooperative bench lock."""
from contextlib import contextmanager
import json
import os
from pathlib import Path

from RPI.communication.transmitter import BENCH_LOCK
from .esp32_usb import BAUD_RATE, capture


DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config/camera.rubik-rpi.json"


def camera_port(config_path=DEFAULT_CONFIG):
    """Read the configured device path without opening hardware."""
    config = json.loads(Path(config_path).read_text())
    if not isinstance(config, dict) or type(config.get("version")) is not int or config["version"] != 1:
        raise ValueError("expected a version 1 camera configuration")
    port = config.get("port")
    if not isinstance(port, str) or not port.strip():
        raise ValueError("camera configuration requires a serial port")
    return port


@contextmanager
def open_camera(port=None, *, timeout=15):
    """Own the bench and camera port for the context lifetime.

    Opening USB serial may reset the ESP32. The caller must establish local
    motion exclusion and resolve relevant operator reviews before calling.
    The cooperative lock cannot establish physical safety.
    """
    import fcntl
    import serial

    if port is None:
        port = camera_port()
    if not isinstance(port, str) or not port.strip():
        raise ValueError("a camera serial port is required")
    if type(timeout) not in (int, float) or not 0 < timeout < float("inf"):
        raise ValueError("timeout must be positive and finite")
    descriptor = os.open(BENCH_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("the bench is already in use") from exc
        with serial.Serial(port, BAUD_RATE, timeout=timeout, write_timeout=timeout,
                           exclusive=True) as device:
            yield device
    finally:
        os.close(descriptor)


def capture_once(port=None, *, timeout=15):
    """Request one diagnostic image and close the connection, including on failure."""
    with open_camera(port, timeout=timeout) as device:
        return capture(device)
