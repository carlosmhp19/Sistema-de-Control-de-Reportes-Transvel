"""Pruebas del formato PDF de correcciones y registro de exportacion."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from mantenimiento.domain.auth import ADMIN_ROLE, AuthenticatedUser
from mantenimiento.services.attachment_storage import AttachmentStorage
from mantenimiento.services.report_export import ReportExporter


class ReportExporterTests(unittest.TestCase):
    def test_exports_pdf_and_registers_auditable_copy(self) -> None:
        user = AuthenticatedUser(
            id=1,
            username="sysadmin",
            cedula="28779488",
            first_name="Admin",
            last_name="TransVel",
            department="Sistemas",
            role=ADMIN_ROLE,
            role_id=1,
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            repository = Mock()
            storage = AttachmentStorage()
            storage.root = root / "stored"
            exporter = ReportExporter(repository, storage)
            destination = root / "caso.pdf"
            result = exporter.export_correction(
                actor=user,
                correction={
                    "id": 25,
                    "numero_caso": "TV-C-1234567890",
                    "tipo_nombre": "Error de usuario",
                    "estado_codigo": "COMPLETADA",
                    "intervenido_en": None,
                    "codigo_inventario": "PC-01",
                    "activo": "Equipo de oficina",
                    "usuario_involucrado": "Ana Rojas",
                    "titulo": "Falla de acceso",
                    "descripcion": "El usuario no podía acceder.",
                    "accion_aplicada": "Se restableció el acceso.",
                    "resultado": "Acceso validado.",
                },
                attachments=[],
                destination=destination,
            )

            self.assertEqual(result, destination)
            self.assertTrue(destination.read_bytes().startswith(b"%PDF"))
            repository.record_export.assert_called_once()
            self.assertEqual(
                repository.record_export.call_args.kwargs["filters"]["correction_id"],
                25,
            )


if __name__ == "__main__":
    unittest.main()
