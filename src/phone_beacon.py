import asyncio
import logging
import threading
import time

if __package__:
    from .status_api import StatusStore
else:
    from status_api import StatusStore


LOGGER = logging.getLogger(__name__)


class PhoneBeaconMonitor:
    def __init__(
        self,
        store: StatusStore,
        service_uuid: str,
        stale_after_seconds: float = 6,
    ) -> None:
        if not service_uuid:
            raise ValueError("BLE service UUID must not be empty")
        if stale_after_seconds <= 0:
            raise ValueError("BLE stale timeout must be positive")
        self._store = store
        self._service_uuid = service_uuid.lower()
        self._stale_after_seconds = stale_after_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_seen: float | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._store.set_ble_status("starting")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            from bleak import BleakScanner
            from bleak.exc import BleakError
        except ImportError as error:
            self._store.set_ble_status("unavailable", str(error))
            LOGGER.error("BLE presence scanning is unavailable: %s", error)
            return

        async def scan() -> None:
            def on_advertisement(device, advertisement_data) -> None:
                service_uuids = {
                    item.lower() for item in (advertisement_data.service_uuids or [])
                }
                if self._service_uuid in service_uuids:
                    self._last_seen = time.monotonic()

            async with BleakScanner(detection_callback=on_advertisement):
                self._store.set_ble_status("scanning")
                while not self._stop_event.is_set():
                    now = time.monotonic()
                    present = (
                        self._last_seen is not None
                        and now - self._last_seen <= self._stale_after_seconds
                    )
                    self._store.set_phone_presence(present)
                    await asyncio.sleep(0.5)

        try:
            asyncio.run(scan())
        except (BleakError, OSError, RuntimeError) as error:
            self._store.set_phone_presence(False)
            self._store.set_ble_status("error", str(error))
            LOGGER.error("BLE presence scanning failed: %s", error)
            return

        self._store.set_phone_presence(False)
        self._store.set_ble_status("stopped")

    def close(self) -> None:
        if self._thread is None:
            return
        self._stop_event.set()
        self._thread.join(timeout=3)
        if self._thread.is_alive():
            raise RuntimeError("BLE presence scanner did not stop in time")
        self._thread = None
