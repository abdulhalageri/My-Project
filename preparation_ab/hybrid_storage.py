from pathlib import PurePosixPath
from uuid import uuid4
import re
from django.core.files.utils import validate_file_name

from django.core.files.storage import Storage, FileSystemStorage
from django.core.files.storage import storages
from django.conf import settings


class HybridPrivateStorage(Storage):
    """Keep legacy files local and route new cloud files to Supabase."""

    @staticmethod
    def is_cloud_name(name):
        parts = PurePosixPath(name).parts
        return (
            len(parts) >= 2
            and parts[0] in ("resumes", "interview_recordings")
            and re.fullmatch(r"cloud_[0-9a-f]{32}(?:\.[a-zA-Z0-9]+)?", parts[-1]) is not None
        )

    def backend_for(self, name):
        if self.is_cloud_name(name):
            if not settings.SUPABASE_STORAGE_ENABLED:
                raise OSError("Cloud storage is unavailable.")

            return storages["supabase"]

        return FileSystemStorage()

    def save(self, name, content, max_length=None):
        name = name or content.name
        name = str(name).replace("\\", "/")
        validate_file_name(name, allow_relative_path=True)

        if not settings.SUPABASE_STORAGE_ENABLED:
            if self.is_cloud_name(name):
                path = PurePosixPath(name)
                name = str(path.with_name(
                    f"local_{uuid4().hex}{path.suffix}"
                ))

            return FileSystemStorage().save(
                name, content, max_length=max_length
            )

        path = PurePosixPath(name)

        if not path.parts or path.parts[0] not in (
            "resumes", "interview_recordings"
        ):
            raise ValueError("Invalid private media location.")

        if content.size > 50_000_000:
            raise ValueError("File exceeds the cloud storage limit.")

        cloud_name = str(
            path.with_name(
                f"cloud_{uuid4().hex}{path.suffix.lower()}"
            )
        )

        return storages["supabase"].save(
            cloud_name, content, max_length=max_length
        )

    def _open(self, name, mode="rb"):
        return self.backend_for(name).open(name, mode)

    def exists(self, name):
        return self.backend_for(name).exists(name)

    def delete(self, name):
        return self.backend_for(name).delete(name)

    def size(self, name):
        return self.backend_for(name).size(name)

    def path(self, name):
        return self.backend_for(name).path(name)

    def url(self, name):
        return FileSystemStorage().url(name)
