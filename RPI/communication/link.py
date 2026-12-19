"""Stop-and-wait transport; caller owns the bench and port.

This module does not establish physical validation or automatic recovery.
"""
import secrets
import threading
from .frame import MAX_FRAME, decode, encode


class ProtocolError(RuntimeError):
    pass


class MotionUncertain(ProtocolError):
    def __init__(self, message, completed, command):
        super().__init__(message)
        self.completed = tuple(completed)
        self.command = command


class TurnNotAccepted(MotionUncertain):
    """The pulse command completed but physical acceptance was withheld."""


class CommandRejected(ProtocolError):
    def __init__(self, completed, command, message="device refused command before execution"):
        super().__init__(message)
        self.completed = tuple(completed)
        self.command = command


class ArduinoLink:
    """One outstanding command; a batch is sent as individual ordered moves."""
    def __init__(self, port, confirm=None):
        if getattr(port, "timeout", None) is None or getattr(port, "write_timeout", None) is None:
            raise ValueError("finite serial timeouts required")
        self._confirm = confirm
        self._port = port
        self._session = secrets.token_hex(4).upper()
        self._next = 1
        self._ready = False
        self._motion_enabled = False
        self._poisoned = False
        self._lock = threading.Lock()
        self._stop_requested = threading.Event()

    def __enter__(self):
        self.open_session()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        # The owner of the supplied serial port retains responsibility for
        # closing it and for bench ownership. A used session is never resumed.
        self._poisoned = True
        return False

    def _send(self, body):
        wire = encode(body)
        if self._port.write(wire) != len(wire):
            raise ProtocolError("partial write")
        self._port.flush()

    def _read(self):
        raw = self._port.readline(MAX_FRAME + 1)
        if not raw:
            raise ProtocolError("reply timeout")
        try:
            return decode(raw)
        except ValueError as exc:
            raise ProtocolError("bad response frame") from exc

    def open_session(self, *, allow_disabled=False):
        if not self._lock.acquire(blocking=False):
            raise ProtocolError("another operation is active")
        try:
            return self._open_session(allow_disabled)
        finally:
            self._lock.release()

    def _open_session(self, allow_disabled):
        if self._ready or self._poisoned or self._stop_requested.is_set():
            raise ProtocolError("session already used")
        self._poisoned = True
        self._send(f"H,{self._session}")
        response = self._read()
        if response == f"H,{self._session},1,READY":
            self._motion_enabled = True
        elif response == f"H,{self._session},1,DISABLED" and allow_disabled:
            self._motion_enabled = False
        else:
            raise ProtocolError(f"device is not ready: {response}")
        if self._stop_requested.is_set():
            raise ProtocolError("stop requested")
        self._ready = True
        self._poisoned = False
        return "READY" if self._motion_enabled else "DISABLED"

    def stop(self):
        """Request a software stop. Delivery or a physical stop is not proven."""
        self._stop_requested.set()
        self._poisoned = True
        try:
            if self._port.write(b"!") != 1:
                raise ProtocolError("incomplete stop request")
            self._port.flush()
        except ProtocolError:
            raise
        except Exception as exc:
            raise ProtocolError("stop request could not be sent") from exc

    def verify_identity(self, firmware_identity, profile_identity):
        """Require a correlated device identity before dispatching commands."""
        if not self._lock.acquire(blocking=False):
            raise ProtocolError("another operation is active")
        try:
            if not self._ready or self._poisoned or self._stop_requested.is_set():
                raise ProtocolError("no usable session")
            self._poisoned = True
            self._send(f"I,{self._session}")
            response = self._read()
            if response != f"I,{self._session},{firmware_identity},{profile_identity}":
                raise ProtocolError("firmware or motion profile identity mismatch")
            self._poisoned = False
        finally:
            self._lock.release()

    def arm(self):
        """Request a session arm once; any lost response invalidates the link."""
        if not self._lock.acquire(blocking=False):
            raise ProtocolError("another operation is active")
        try:
            if not self._ready or self._poisoned or self._stop_requested.is_set():
                raise ProtocolError("no usable session")
            if self._motion_enabled:
                return
            self._poisoned = True
            self._send(f"G,{self._session}")
            if self._read() != f"G,{self._session},ARMED":
                raise ProtocolError("device refused the arm request")
            if self._stop_requested.is_set():
                raise ProtocolError("stop requested")
            self._motion_enabled = True
            self._poisoned = False
        finally:
            self._lock.release()

    def send_batch(self, commands, *, safe=False, accept=None):
        """Return completed pulse commands. Does not establish physical movement.

        On lost/invalid replies, partial writes or I/O errors, permanently stop
        this link and report the last command as uncertain. Never auto-replay.
        """
        if not self._lock.acquire(blocking=False):
            raise ProtocolError("another operation is active")
        try:
            return self._send_batch(commands, safe, accept)
        finally:
            self._lock.release()

    def _send_batch(self, commands, safe, accept):
        if not self._ready or self._poisoned or self._stop_requested.is_set():
            raise ProtocolError("no usable session")
        if not self._motion_enabled:
            raise ProtocolError("device motion is disabled")
        if safe and not callable(accept):
            raise ValueError("safe mode requires a post-completion acceptance callback")
        commands = tuple(tuple(item) if isinstance(item, (list, tuple)) else item for item in commands)
        for command in commands:
            if not isinstance(command, (list, tuple)) or len(command) not in (2, 4):
                raise ValueError("expected one motor/angle or a coordinated pair")
            motors = []
            for motor, angle in zip(command[::2], command[1::2]):
                if type(motor) is not int or motor not in range(1, 7) or type(angle) is not int or angle not in (-180, -90, 90, 180):
                    raise ValueError("invalid motor or angle")
                motors.append(motor)
            if len(set(motors)) != len(motors):
                raise ValueError("coordinated motors must be distinct")
        if len(commands) > 0xffffffff - self._next + 1:
            raise ValueError("sequence exhausted")
        completed = []
        for command in commands:
            if self._stop_requested.is_set():
                raise MotionUncertain("stop requested; review required", completed, command)
            if self._confirm is not None and not self._confirm(command):
                raise CommandRejected(completed, command, "operator declined command")
            seq = self._next
            # Set before writing so even process interruption cannot leave this
            # live object usable after a possibly delivered movement.
            self._poisoned = True
            try:
                kind = "M" if len(command) == 2 else "P"
                fields = ",".join(str(item) for item in command)
                self._send(f"{kind},{self._session},{seq},{fields}")
                seen_ack = False
                for _ in range(4):
                    response = self._read()
                    if response == f"A,{self._session},{seq}":
                        seen_ack = True
                        continue
                    if response == f"D,{self._session},{seq}":
                        if self._stop_requested.is_set():
                            raise ProtocolError("stop requested during movement")
                        break
                    if response == f"N,{self._session},{seq}":
                        if seen_ack:
                            raise ProtocolError("refusal conflicts with prior acknowledgement")
                        raise CommandRejected(completed, command)
                    raise ProtocolError("unexpected or uncertain command response")
                else:
                    raise ProtocolError("response limit exceeded")
            except Exception as exc:
                self._poisoned = True
                if isinstance(exc, CommandRejected):
                    raise
                raise MotionUncertain("completion unknown; review required", completed, command) from exc
            completed.append(command)
            self._next += 1
            self._poisoned = self._stop_requested.is_set()
            if self._poisoned:
                raise MotionUncertain("stop requested; review required", completed, command)
            if safe:
                # A completed pulse sequence leaves physical agreement unverified.
                self._poisoned = True
                try:
                    accepted = accept(command)
                except Exception as exc:
                    raise TurnNotAccepted("acceptance failed; review required", completed, command) from exc
                if accepted is not True:
                    raise TurnNotAccepted("physical turn was not accepted; review required", completed, command)
                if self._stop_requested.is_set():
                    raise MotionUncertain("stop requested; review required", completed, command)
                self._poisoned = False
        return tuple(completed)
