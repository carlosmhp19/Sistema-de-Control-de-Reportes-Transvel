"""Pruebas de manejo seguro de adjuntos sin PostgreSQL."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mantenimiento.services.attachment_storage import AttachmentStorage


class AttachmentStorageTests(unittest.TestCase):
    def test_saves_and_removes_file_with_generated_storage_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "evidencia.png"
            source.write_bytes(b"image-data")
            with patch.dict(
                "os.environ",
                {"TRANSVEL_ATTACHMENTS_DIR": str(root / "stored")},
            ):
                storage = AttachmentStorage()
                attachment = storage.save(source)

                saved_path = storage.open(attachment["storage_key"])
                self.assertEqual(saved_path.read_bytes(), b"image-data")
                self.assertEqual(attachment["original_name"], "evidencia.png")
                self.assertEqual(len(attachment["sha256"]), 64)

                storage.remove(attachment)
                self.assertFalse(saved_path.exists())

    def test_rejects_unapproved_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "program.exe"
            source.write_bytes(b"binary")
            with patch.dict(
                "os.environ",
                {"TRANSVEL_ATTACHMENTS_DIR": str(Path(temporary_directory) / "stored")},
            ):
                with self.assertRaisesRegex(ValueError, "Tipo de archivo"):
                    AttachmentStorage().save(source)

    def test_rejects_path_traversal_storage_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch.dict(
                "os.environ",
                {"TRANSVEL_ATTACHMENTS_DIR": temporary_directory},
            ):
                with self.assertRaisesRegex(ValueError, "clave"):
                    AttachmentStorage().open("..\\outside.png")


if __name__ == "__main__":
    unittest.main()
