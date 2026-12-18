import ipaddress
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

if __package__:
    from .photo_enrollment import EnrollmentError, PhotoEnrollmentStore
else:
    from photo_enrollment import EnrollmentError, PhotoEnrollmentStore


LOGGER = logging.getLogger(__name__)
MAX_ENROLLMENT_REQUEST_BYTES = 14 * 1024 * 1024


def is_local_network_address(address: str) -> bool:
    try:
        parsed_address = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(parsed_address, ipaddress.IPv6Address) and parsed_address.ipv4_mapped:
        parsed_address = parsed_address.ipv4_mapped
    return (
        parsed_address.is_private
        or parsed_address.is_loopback
        or parsed_address.is_link_local
    )


class StatusStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: dict[str, Any] = {
            "running": False,
            "person_visible": False,
            "phone_present": False,
            "ble_status": "disabled",
            "motion_code": "S",
            "reason": "Not started",
            "updated_at": time.time(),
        }

    def update(
        self,
        *,
        running: bool,
        person_visible: bool,
        motion_code: str,
        reason: str,
    ) -> None:
        with self._lock:
            self._status.update(
                running=running,
                person_visible=person_visible,
                motion_code=motion_code,
                reason=reason,
                updated_at=time.time(),
            )

    def set_phone_presence(self, present: bool) -> None:
        with self._lock:
            self._status["phone_present"] = present
            self._status["updated_at"] = time.time()

    def set_ble_status(self, status: str, error: str | None = None) -> None:
        with self._lock:
            self._status["ble_status"] = status
            self._status["ble_error"] = error
            self._status["updated_at"] = time.time()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._status)


class StatusApiServer:
    def __init__(
        self,
        store: StatusStore,
        host: str,
        port: int,
        enrollment_directory: str | Path = "data/enrollment",
    ) -> None:
        if not host:
            raise ValueError("Status API host must not be empty")
        if not 0 <= port <= 65535:
            raise ValueError("Status API port must be between 0 and 65535")
        self.enrollment = PhotoEnrollmentStore(enrollment_directory)
        enrollment = self.enrollment

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path != "/api/status":
                    self.send_error(404)
                    return
                if not is_local_network_address(self.client_address[0]):
                    self._respond_json(
                        403,
                        {"error": "API is available only on a private local network"},
                    )
                    return

                payload = json.dumps(
                    {**store.snapshot(), **enrollment.status()}
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_POST(self) -> None:
                if self.path != "/api/enrollment":
                    self.send_error(404)
                    return
                if not is_local_network_address(self.client_address[0]):
                    self._respond_json(
                        403,
                        {"error": "Photo operations are available only on a private local network"},
                    )
                    return

                try:
                    content_length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._respond_json(400, {"error": "Invalid content length"})
                    return
                if not 0 < content_length <= MAX_ENROLLMENT_REQUEST_BYTES:
                    self._respond_json(413, {"error": "Enrollment request is too large"})
                    return

                try:
                    payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise EnrollmentError("Enrollment data must be a JSON object")
                    result = enrollment.save(payload)
                except (UnicodeDecodeError, json.JSONDecodeError, EnrollmentError) as error:
                    self._respond_json(400, {"error": str(error)})
                    return
                except OSError as error:
                    LOGGER.error("Could not save Pi photo enrollment: %s", error)
                    self._respond_json(500, {"error": "Could not save photos on the Pi"})
                    return
                self._respond_json(201, result)

            def do_DELETE(self) -> None:
                if self.path != "/api/enrollment":
                    self.send_error(404)
                    return
                if not is_local_network_address(self.client_address[0]):
                    self._respond_json(
                        403,
                        {"error": "Photo operations are available only on a private local network"},
                    )
                    return
                try:
                    enrollment.delete()
                except OSError as error:
                    LOGGER.error("Could not delete Pi photo enrollment: %s", error)
                    self._respond_json(500, {"error": "Could not delete Pi photos"})
                    return
                self._respond_json(200, {"deleted": True})

            def _respond_json(self, status_code: int, response: dict[str, Any]) -> None:
                body = json.dumps(response).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format_string: str, *args: Any) -> None:
                LOGGER.debug("Status API: " + format_string, *args)

        try:
            self._server = ThreadingHTTPServer((host, port), Handler)
        except OSError as error:
            raise RuntimeError(f"Could not start status API on {host}:{port}: {error}") from error
        self._server.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._server.server_address[:2]
        return host, port

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        if self._thread is not None:
            self._server.shutdown()
            self._thread.join(timeout=2)
            self._thread = None
        self._server.server_close()
