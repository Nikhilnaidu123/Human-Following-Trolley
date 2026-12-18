# Hardware wiring

## Recommended controller

Use a Raspberry Pi or laptop for YOLO and vision. Send `F`, `B`, `L`, `R`, or `S`
commands over USB serial to an Arduino. This is safer and more stable than running
motors directly from a high-level computer.

## Minimum parts

- Arduino Uno or Nano
- 2 x DC geared motors
- Motor driver: L298N, L293D, or BTS7960
- HC-SR04 ultrasonic sensor
- USB camera or Raspberry Pi camera
- 12 V battery for motors
- 5 V regulator for logic and controller
- Trolley frame, 2 or 4 wheels, caster wheel
- Common ground connection

## Arduino pins

| Connection | Arduino pin |
|---|---|
| Left motor IN1 / BTS7960 LPWM | D5 |
| Left motor IN2 / BTS7960 RPWM | D6 |
| Right motor IN1 / BTS7960 LPWM | D9 |
| Right motor IN2 / BTS7960 RPWM | D10 |
| HC-SR04 TRIG | D11 |
| HC-SR04 ECHO | D12 |

## Wiring rules

1. Connect all grounds together.
2. Do not power motors from Arduino 5 V or 3.3 V pins.
3. Use a battery and regulator sized for the motor stall current.
4. Connect motor-driver enable pins high for L298N/L293D, or the direction pins
   required by the selected board.
5. Keep motor wires away from camera and sensor wiring.
6. Add a fuse and emergency stop switch.
7. Set `MOTOR_DRIVER` in `trolley_controller.ino` to `MOTOR_L298N`,
   `MOTOR_L293D`, or `MOTOR_BTS7960`.

## Ultrasonic placement

Mount HC-SR04 in the front centre. Keep it 15-30 cm above the floor and away from
moving wheels or vibrating parts.

The firmware stops when the sensor reports an obstacle within the threshold or
returns no echo. Test this behavior with the wheels raised before any floor test.
