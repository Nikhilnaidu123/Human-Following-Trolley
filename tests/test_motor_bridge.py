import unittest
from unittest.mock import patch

from src.motor_bridge import MotorBridge


class FakeSerial:
    def __init__(self):
        self.writes = []
        self.closed = False

    def write(self, payload):
        self.writes.append(payload)
        return len(payload)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class MotorBridgeTests(unittest.TestCase):
    def test_dry_run_does_not_open_a_serial_port(self):
        bridge = MotorBridge(port=None, dry_run=True)
        bridge.connect()
        bridge.send("F", 80)
        bridge.stop()
        self.assertTrue(bridge.connected)

    def test_sends_the_existing_line_protocol(self):
        fake_serial = FakeSerial()
        with (
            patch("src.motor_bridge.serial.Serial", return_value=fake_serial),
            patch("src.motor_bridge.time.sleep"),
        ):
            bridge = MotorBridge(port="COM3", dry_run=False)
            bridge.connect()
            bridge.send("F", 120)
            bridge.stop()
            bridge.close()

        self.assertEqual(fake_serial.writes, [b"F,120\n", b"S,0\n"])
        self.assertTrue(fake_serial.closed)

    def test_rejects_unknown_command_and_invalid_speed(self):
        bridge = MotorBridge(port=None, dry_run=True)
        with self.assertRaises(ValueError):
            bridge.send("X", 10)
        with self.assertRaises(ValueError):
            bridge.send("F", 256)
        with self.assertRaises(ValueError):
            bridge.send("S", 1)


if __name__ == "__main__":
    unittest.main()
