import json
import base64
import cv2
import numpy as np
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.status_api import StatusApiServer, StatusStore, is_local_network_address


class StatusApiTests(unittest.TestCase):
    def test_api_allows_only_private_local_network_addresses(self):
        self.assertTrue(is_local_network_address("192.168.29.140"))
        self.assertTrue(is_local_network_address("127.0.0.1"))
        self.assertFalse(is_local_network_address("8.8.8.8"))
        self.assertFalse(is_local_network_address("invalid"))

    def test_status_endpoint_returns_current_read_only_state(self):
        store = StatusStore()
        store.update(
            running=True,
            person_visible=False,
            motion_code="S",
            reason="Person not found",
        )
        store.set_phone_presence(True)
        server = StatusApiServer(store, "127.0.0.1", 0)
        server.start()

        try:
            host, port = server.address
            with urlopen(f"http://{host}:{port}/api/status", timeout=2) as response:
                status = json.loads(response.read().decode("utf-8"))
            self.assertTrue(status["running"])
            self.assertFalse(status["person_visible"])
            self.assertTrue(status["phone_present"])
            self.assertEqual(status["motion_code"], "S")
            self.assertEqual(status["reason"], "Person not found")
            self.assertFalse(status["enrollment_complete"])
            self.assertFalse(status["recognition_active"])
        finally:
            server.close()

    def test_unknown_paths_return_not_found(self):
        server = StatusApiServer(StatusStore(), "127.0.0.1", 0)
        server.start()

        try:
            host, port = server.address
            with self.assertRaises(HTTPError) as error:
                urlopen(f"http://{host}:{port}/", timeout=2)
            self.assertEqual(error.exception.code, 404)
        finally:
            server.close()

    def test_photo_enrollment_stores_six_images_without_terminal_code(self):
        with tempfile.TemporaryDirectory() as directory:
            server = StatusApiServer(
                StatusStore(),
                "127.0.0.1",
                0,
                enrollment_directory=f"{directory}/profile",
            )
            server.start()
            try:
                host, port = server.address
                image = np.zeros((200, 200, 3), dtype=np.uint8)
                ok, encoded = cv2.imencode(".jpg", image)
                self.assertTrue(ok)
                image_text = base64.b64encode(encoded.tobytes()).decode("ascii")
                body = json.dumps({
                    "face_photos": [image_text] * 3,
                    "clothing_photos": [image_text] * 3,
                }).encode("utf-8")

                request = Request(
                    f"http://{host}:{port}/api/enrollment",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=2) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertEqual(response.status, 201)
                self.assertEqual(result["face_photos"], 3)
                self.assertEqual(result["clothing_photos"], 3)
                self.assertFalse(result["recognition_active"])
                self.assertEqual(len(list((Path(directory) / "profile" / "face").glob("*.jpg"))), 3)
                self.assertEqual(
                    len(list((Path(directory) / "profile" / "clothing").glob("*.jpg"))),
                    3,
                )
                with urlopen(f"http://{host}:{port}/api/status", timeout=2) as response:
                    status = json.loads(response.read().decode("utf-8"))
                self.assertTrue(status["enrollment_complete"])
                self.assertFalse(status["recognition_active"])
            finally:
                server.close()

    def test_photo_enrollment_can_be_deleted_without_terminal_code(self):
        with tempfile.TemporaryDirectory() as directory:
            server = StatusApiServer(
                StatusStore(),
                "127.0.0.1",
                0,
                enrollment_directory=f"{directory}/profile",
            )
            server.start()
            try:
                host, port = server.address
                image = np.zeros((200, 200, 3), dtype=np.uint8)
                ok, encoded = cv2.imencode(".jpg", image)
                self.assertTrue(ok)
                image_text = base64.b64encode(encoded.tobytes()).decode("ascii")
                body = json.dumps({
                    "face_photos": [image_text] * 3,
                    "clothing_photos": [image_text] * 3,
                }).encode("utf-8")
                upload = Request(
                    f"http://{host}:{port}/api/enrollment",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(upload, timeout=2) as response:
                    self.assertEqual(response.status, 201)

                request = Request(
                    f"http://{host}:{port}/api/enrollment",
                    method="DELETE",
                )
                with urlopen(request, timeout=2) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertTrue(result["deleted"])
                self.assertFalse((Path(directory) / "profile").exists())
            finally:
                server.close()


if __name__ == "__main__":
    unittest.main()
