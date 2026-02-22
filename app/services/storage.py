from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings


@dataclass
class StoredFile:
    key: str
    original_name: str
    mime_type: str
    size_bytes: int


class StorageProvider(Protocol):
    def save_endpoint_image(self, endpoint_id: uuid.UUID, upload: UploadFile) -> StoredFile:
        ...

    def resolve(self, key: str) -> Path:
        ...


class LocalStorageProvider:
    def __init__(self, root: Path | None = None) -> None:
        settings = get_settings()
        self.root = root or settings.upload_dir
        self.root.mkdir(parents=True, exist_ok=True)

    def save_endpoint_image(self, endpoint_id: uuid.UUID, upload: UploadFile) -> StoredFile:
        settings = get_settings()
        mime_type = upload.content_type or "application/octet-stream"
        if not mime_type.startswith("image/"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only image uploads allowed")

        endpoint_dir = self.root / str(endpoint_id)
        endpoint_dir.mkdir(parents=True, exist_ok=True)

        suffix = Path(upload.filename or "image").suffix or ".png"
        file_key = f"{uuid.uuid4()}{suffix}"
        destination = endpoint_dir / file_key

        with destination.open("wb") as output:
            shutil.copyfileobj(upload.file, output)

        size_bytes = destination.stat().st_size
        if size_bytes > settings.max_upload_size_bytes:
            destination.unlink(missing_ok=True)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image exceeds max upload size")

        return StoredFile(
            key=str(destination.relative_to(self.root)),
            original_name=upload.filename or "image",
            mime_type=mime_type,
            size_bytes=size_bytes,
        )

    def resolve(self, key: str) -> Path:
        return self.root / key
