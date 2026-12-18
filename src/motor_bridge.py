import logging
import time

import serial


LOGGER = logging.getLogger(__name__)
VALID_COMMANDS = {"F", "B", "L", "R", "S"}


class MotorBridge:
    def __init__(self, port: str | None, baud: int = 115200, dry_run: bool = True):
        if baud <= 0:
            raise ValueError("baud must be positive")
        self.port = port
        self.baud = baud
        self.dry_run = dry_run
        self.connection = None

    @property
    def connected(self) -> bool:
        return self.dry_run or self.connection is not None

    def connect(self) -> None:
        if self.dry_run or self.connection is not None:
            return
        if not self.port:
            raise RuntimeError("Serial port is not configured")
        try:
            self.connection = serial.Serial(self.port, self.baud, timeout=1)
        except serial.SerialException as error:
            raise RuntimeError(f"Could not open motor-controller port {self.port}: {error}") from error
        time.sleep(2)

    def send(self, code: str, speed: int) -> None:
        if code not in VALID_COMMANDS:
            raise ValueError(f"Unsupported motor command: {code}")
        if type(speed) is not int or not 0 <= speed <= 255:
            raise ValueError("Motor speed must be an integer between 0 and 255")
        if code == "S" and speed != 0:
            raise ValueError("Stop command speed must be 0")

        payload = f"{code},{speed}\n".encode("ascii")
        if self.dry_run:
            LOGGER.debug("Dry-run motor command: %s", payload.decode("ascii").strip())
            return
        if self.connection is None:
            raise RuntimeError("Motor controller is not connected")

        try:
            written = self.connection.write(payload)
            self.connection.flush()
        except serial.SerialException as error:
            raise RuntimeError(f"Could not send motor command: {error}") from error
        if written != len(payload):
            raise RuntimeError("Motor controller received an incomplete command")

    def stop(self) -> None:
        if self.connected:
            self.send("S", 0)

    def close(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None
