"""Almacenamiento local controlado para evidencias adjuntas a tickets."""

import hashlib
import mimetypes
import os
import shutil
import uuid
from pathlib import Path
from typing import Any

MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    ".docx",
    ".jpg",
    ".jpeg",
    ".pdf",
    ".png",
    ".txt",
    ".csv",
    ".xlsx",
}


class AttachmentStorage:
    """Guarda archivos con nombre aleatorio y conserva metadatos de auditoria."""

    def __init__(self) -> None:
        configured = os.environ.get("TRANSVEL_ATTACHMENTS_DIR")
        if configured:
            self.root = Path(configured).expanduser().resolve()
        else:
            app_data = os.environ.get("APPDATA")
            base = Path(app_data) if app_data else Path.home() / "AppData" / "Roaming"
            self.root = base / "TransVel" / "files"

    def save(self, source: str | Path) -> dict[str, Any]:
        source_path = Path(source)
        if not source_path.is_file():
            raise ValueError(f"No se encontró el archivo seleccionado: {source_path}")
        extension = source_path.suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise ValueError(
                "Tipo de archivo no permitido. Usa JPG, PNG, PDF, TXT, DOCX o XLSX."
            )
        size = source_path.stat().st_size
        if size <= 0 or size > MAX_ATTACHMENT_BYTES:
            raise ValueError("Cada archivo debe pesar más de 0 y hasta 25 MB.")

        key = f"{uuid.uuid4().hex}{extension}"
        self.root.mkdir(parents=True, exist_ok=True)
        destination = self.root / key
        shutil.copyfile(source_path, destination)
        digest = hashlib.sha256(destination.read_bytes()).hexdigest()
        return {
            "original_name": source_path.name[:255],
            "storage_key": key,
            "mime_type": mimetypes.guess_type(source_path.name)[0]
            or "application/octet-stream",
            "size_bytes": size,
            "sha256": digest,
            "path": destination,
        }

    def remove(self, attachment: dict[str, Any]) -> None:
        path = self._resolve(attachment["storage_key"])
        if path.is_file():
            path.unlink()

    def open(self, storage_key: str) -> Path:
        path = self._resolve(storage_key)
        if not path.is_file():
            raise FileNotFoundError(f"No se encontró el adjunto almacenado: {storage_key}")
        return path

    def _resolve(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError as error:
            raise ValueError("La clave del adjunto no es válida.") from error
        return candidate
