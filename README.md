# Automatic Human Following Trolley

The software prototype detects a person with YOLO, chooses the largest visible
person, and decides whether to turn, move forward, or stop. It can run with a
camera and without any motor controller connected.

## Project status

The current build is a **software prototype in safe dry-run mode**, not a
finished autonomous trolley. The Windows unit-test suite passed all 25 tests
on 2026-12-18.

### Implemented

- YOLO person detection and selection of the largest visible person.
- Basic left/right/forward/stop decisions using the person's image position
  and apparent size. Apparent size is not a measured distance.
- Safe dry-run operation, with stop-on-lost-target and desktop stop/resume
  controls.
- Serial motor-command bridge and Arduino firmware for command parsing,
  obstacle-stop input, and command timeout.
- Local status API, photo enrollment upload/delete endpoints, and optional
  phone BLE-presence monitoring.
- Raspberry Pi systemd service installer for headless dry-run startup.
- Unit tests for configuration, vision target selection, navigation, motor
  commands, and the status API.

The Android companion app is documented below but lives outside this project
folder, so it is not included in this repository.

### Pending before trolley movement

- Implement and validate matching of the enrolled person's face **and**
  clothing. Enrollment currently stores photos; it does not identify a person.
- Connect and test the selected motor controller, motors, battery, distance
  sensor, emergency stop, and other required safety hardware. The vision
  program does not currently feed real obstacle or distance-sensor readings
  into its navigation decisions.
- Compile and test the Arduino firmware on the selected controller, and verify
  the wiring, obstacle stop, command timeout, and physical stopping behavior.
- Run end-to-end tests on the Raspberry Pi with the camera, hotspot, status API,
  and (if used) BLE. Raspberry Pi performance and boot service have not been
  verified on hardware.
- Test following reliability, measured distance, obstacle handling, and safe
  stopping under controlled conditions. Do not enable motor mode until these
  items and person-specific recognition are complete and validated.
- Add device authentication to photo upload/delete before using the API outside
  an isolated, trusted hotspot. The current API restricts client IP addresses
  but does not authenticate individual devices.

## Set up on Windows

From the project directory, create the environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Activation is optional. Running the environment's Python directly avoids
PowerShell execution-policy issues.

## Run vision in safe dry-run mode

```powershell
.\.venv\Scripts\python.exe -m src.main --no-motor
```

On the first run, YOLO may download `yolo11n.pt`; an internet connection is
needed. Stand in front of the camera to see the selected-person box and
navigation status.

- Press `q` to quit.
- Press `s` to latch a stop.
- Press `r` to resume after a latched stop.

Motor output is disabled by default. `--enable-motors` is intentionally
separate and must not be used until the controller and safety hardware have
been selected and tested. It is currently blocked until person-specific face
and clothing recognition is implemented and validated.

## Automatic start on Raspberry Pi

After one-time setup, Raspberry Pi OS can start the headless vision service
automatically every time the Pi powers on. No laptop is needed during normal
operation.

1. Install Raspberry Pi OS, copy this project to the Pi, connect the camera,
   and configure the Pi hotspot to start automatically.
2. From the project directory on the Pi, create the Python environment and
   install the dependencies:

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   Keep the configured YOLO model file (normally `yolo11n.pt`) in the project
   directory.
3. Install and enable the startup service:

   ```sh
   sudo bash scripts/install_pi_service.sh
   ```

After that, powering on the Pi starts YOLO and the local status API in
headless safe dry-run mode. Check startup with
`sudo systemctl status human-following-trolley`; view logs with
`sudo journalctl -u human-following-trolley -f`. The service can be disabled
with `sudo systemctl disable --now human-following-trolley`.

The hotspot must also be configured to start at boot; the installer does not
configure Wi-Fi. Headless mode has no display or keyboard controls. This does
**not** enable trolley movement: motor mode remains blocked until face-and-
clothing recognition and the required physical safety hardware are implemented
and tested. Do not cut power while the Pi is running; use a safe shutdown
procedure to avoid damaging its storage.

## Android companion app

The Android Studio source is maintained separately and is not included in this
repository. Open that project in Android Studio, sync Gradle, connect an
Android phone with USB debugging enabled, then press **Run**. From the Android
project directory, you can build a debug APK from PowerShell:

```powershell
.\gradlew.bat :app:assembleDebug
```

The APK is written to
`app\build\outputs\apk\debug\app-debug.apk`.

To connect the app to the trolley:

1. Configure the Raspberry Pi hotspot separately and connect the phone to it.
   The app does not set up the hotspot.
2. Start the trolley software on the Pi. It serves read-only status at
   `http://<Pi-IP>:8765/api/status`; use the Pi's hotspot IP in place of
   `<Pi-IP>` (for example, `http://192.168.4.1:8765` if that is the IP you
   configured).
3. Enter `http://<Pi-IP>:8765` in the app and tap **Connect**. Grant notification
   permission if prompted.
4. To report phone presence, tap **Start BLE beacon** in the app and set
   `ble_presence_enabled` to `true` in `config.json` on the Pi. The Pi needs a
   working Bluetooth LE adapter and scanner support. The default is `false`.

Keep the app open during prototype tests: status polling and lost-person
notifications are not configured as a background service. BLE reports only
whether the phone beacon is nearby; it does not provide location, direction, or
distance. If the camera loses the person, the trolley stops and the app can
notify you; it does not navigate toward the phone. The API is limited to
private/local network addresses but has no per-device authentication. Use it
only on your own password-protected Pi hotspot and do not expose it to the
public internet. The Android unlock prompt protects actions in the app only;
another device able to reach the API over a private/local network can call the
photo API directly.

### Person-photo registration (prototype only)

Before the app enables Wi-Fi status connection or BLE advertising, it requires
three face photos and three full-body/clothing photos, plus confirmation that
the subject agreed. Capture clear face angles and full-body pictures in the
same clothing intended for testing. Photos stay in the app's private storage
until upload. The app requires the phone's fingerprint/biometric or screen-lock
PIN, password, or pattern before uploading or deleting photos. Android handles
that prompt locally; the phone does not send its fingerprint or lock credential
to the Pi. To upload:

1. Start the trolley software on the Pi.
2. In the app, confirm permission and capture all six photos.
3. Connect the phone to the Pi's own password-protected hotspot and enter the
   Pi's local URL in the app.
4. Tap **Upload 6 photos to Pi** and approve the Android unlock prompt. After a
   successful upload, the app deletes its private copies. The Pi stores the
   photos under `data/enrollment/`. Use **Delete registered photos from Pi**,
   then approve the unlock prompt, to remove them.

This prototype uses local HTTP rather than TLS. Transfer photos only over your
own password-protected, isolated Pi hotspot; do not use a public or shared Wi-Fi
network. The photo files are excluded from Git.

**Registration does not yet identify a person.** The current YOLO model detects
people generally and does not compare faces or clothing. Person-specific
recognition must be implemented and tested separately. The app/Pi report
`recognition_active: false`; hardware motor mode is blocked until face-and-
clothing matching is implemented and validated. The selected rule is to require
both matches and stop when either is missing or uncertain. Three photos per
group may not be enough for reliable recognition.

### Distance and location options

The app currently shows distance as unavailable; it does not invent a metre
reading from Wi-Fi or BLE signal strength. Real range reporting needs additional
hardware and integration:

- **Indoors:** UWB ranging hardware supported by both the phone and trolley,
  plus calibration and software to exchange ranging results.
- **Outdoors:** GPS/location readings from both the phone and trolley, with
  suitable GPS hardware on the trolley. GPS is unreliable indoors.

These are distance-reporting options, not permission for the trolley to move
blindly. The trolley must continue to stop if camera tracking is lost; any
future movement requires reliable obstacle sensing and controlled testing.

## Configuration

`config.json` controls the camera index, YOLO confidence, inference image size,
relative follow-area thresholds, and maximum PWM command. The image-size setting
is configurable because smaller values can improve performance on a Raspberry
Pi 4, with a possible reduction in detection quality.

The person-box area is only a **relative visual estimate** of distance; it is
not a measurement in centimetres. The current software therefore does not
guarantee a safe following distance. Actual sensor integration and physical
testing remain for the later hardware phase.

## Motor-controller firmware

The Arduino sketch accepts newline-terminated commands `F,<speed>`, `B,<speed>`,
`L,<speed>`, `R,<speed>`, and `S,0`. It rejects invalid commands, stops on a
front obstacle reading below its configured threshold, and stops if commands
are not received within 500 ms. The firmware has not yet been compiled or
tested on a physical controller.

## Tests

Run the software tests without a camera or motor controller:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

The tests cover target selection, navigation decisions, the serial command
format, and the local status API. They do not prove physical stopping distance,
motor performance, or Raspberry Pi frame rate.
