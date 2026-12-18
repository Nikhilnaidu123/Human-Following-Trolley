import base64
import binascii
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np


PHOTO_GROUPS = {
    "face_photos": ("face", 3),
    "clothing_photos": ("clothing", 3),
}
MAX_PHOTO_BYTES = 1536 * 1024
MAX_IMAGE_DIMENSION = 4096


class EnrollmentError(ValueError):
    pass


class PhotoEnrollmentStore:
    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        validated: dict[str, list[tuple[bytes, str]]] = {}
        for field, (folder, expected_count) in PHOTO_GROUPS.items():
            images = payload.get(field)
            if not isinstance(images, list) or len(images) != expected_count:
                raise EnrollmentError(
                    f"{field} must contain exactly {expected_count} photos"
                )
            validated[folder] = [self._validate_image(image) for image in images]

        self.directory.parent.mkdir(parents=True, exist_ok=True)
        temp_directory = Path(
            tempfile.mkdtemp(prefix=".enrollment-", dir=self.directory.parent)
        )
        backup_directory = self.directory.with_name(self.directory.name + ".previous")
        try:
            for folder, images in validated.items():
                image_directory = temp_directory / folder
                image_directory.mkdir()
                for index, (image_data, extension) in enumerate(images, start=1):
                    image_path = image_directory / f"{folder}_{index}{extension}"
                    image_path.write_bytes(image_data)
                    self._set_private_permissions(image_path, is_directory=False)
                self._set_private_permissions(image_directory, is_directory=True)

            metadata = {
                "face_photos": len(validated["face"]),
                "clothing_photos": len(validated["clothing"]),
                "recognition_active": False,
            }
            metadata_path = temp_directory / "profile.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            self._set_private_permissions(metadata_path, is_directory=False)
            self._set_private_permissions(temp_directory, is_directory=True)

            if backup_directory.exists():
                shutil.rmtree(backup_directory)
            if self.directory.exists():
                self.directory.replace(backup_directory)
            temp_directory.replace(self.directory)
            if backup_directory.exists():
                shutil.rmtree(backup_directory)
        except OSError:
            if not self.directory.exists() and backup_directory.exists():
                backup_directory.replace(self.directory)
            raise
        finally:
            if temp_directory.exists():
                shutil.rmtree(temp_directory)

        return {
            "stored": True,
            "face_photos": len(validated["face"]),
            "clothing_photos": len(validated["clothing"]),
            "recognition_active": False,
        }

    def delete(self) -> None:
        if self.directory.exists():
            shutil.rmtree(self.directory)

    def status(self) -> dict[str, Any]:
        metadata_path = self.directory / "profile.json"
        if not metadata_path.is_file():
            return {
                "enrollment_complete": False,
                "face_photos": 0,
                "clothing_photos": 0,
                "recognition_active": False,
            }
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Could not read the Pi photo profile: {error}") from error
        return {
            "enrollment_complete": True,
            "face_photos": metadata["face_photos"],
            "clothing_photos": metadata["clothing_photos"],
            "recognition_active": False,
        }

    @staticmethod
    def _validate_image(value: Any) -> tuple[bytes, str]:
        if not isinstance(value, str):
            raise EnrollmentError("Each photo must be base64-encoded text")
        try:
            image_data = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error) as error:
            raise EnrollmentError("A photo is not valid base64 data") from error
        if not image_data or len(image_data) > MAX_PHOTO_BYTES:
            raise EnrollmentError("Each photo must be at most 1.5 MB")

        if image_data.startswith(b"\xff\xd8\xff"):
            extension = ".jpg"
        elif image_data.startswith(b"\x89PNG\r\n\x1a\n"):
            extension = ".png"
        else:
            raise EnrollmentError("Photos must be JPEG or PNG images")

        width, height = PhotoEnrollmentStore._image_dimensions(image_data, extension)
        if (
            width < 160
            or height < 160
            or width > MAX_IMAGE_DIMENSION
            or height > MAX_IMAGE_DIMENSION
        ):
            raise EnrollmentError("Photo dimensions must be between 160 and 4096 pixels")
        image = cv2.imdecode(np.frombuffer(image_data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or min(image.shape[:2]) < 160:
            raise EnrollmentError("Each photo must be a readable image at least 160 pixels wide and tall")
        return image_data, extension

    @staticmethod
    def _image_dimensions(image_data: bytes, extension: str) -> tuple[int, int]:
        if extension == ".png":
            if len(image_data) < 24:
                raise EnrollmentError("PNG photo is incomplete")
            return (
                int.from_bytes(image_data[16:20], "big"),
                int.from_bytes(image_data[20:24], "big"),
            )

        position = 2
        while position + 4 <= len(image_data):
            if image_data[position] != 0xFF:
                position += 1
                continue
            while position < len(image_data) and image_data[position] == 0xFF:
                position += 1
            if position >= len(image_data):
                break
            marker = image_data[position]
            position += 1
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            if position + 2 > len(image_data):
                break
            segment_length = int.from_bytes(image_data[position:position + 2], "big")
            if segment_length < 2 or position + segment_length > len(image_data):
                break
            if marker in {
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            }:
                if segment_length < 7:
                    break
                height = int.from_bytes(image_data[position + 3:position + 5], "big")
                width = int.from_bytes(image_data[position + 5:position + 7], "big")
                return width, height
            position += segment_length
        raise EnrollmentError("JPEG photo does not contain valid dimensions")

    @staticmethod
    def _set_private_permissions(path: Path, *, is_directory: bool) -> None:
        if os.name == "posix":
            path.chmod(0o700 if is_directory else 0o600)
