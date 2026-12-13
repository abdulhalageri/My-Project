"""Private Supabase S3 storage for PlacementHub."""

from botocore.config import Config
from storages.backends.s3 import S3Storage
from boto3.s3.transfer import TransferConfig
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateCloudStorage(S3Storage):

    def __init__(self, **kwargs):
        kwargs.setdefault(
            "client_config",
            Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=10,
                read_timeout=60,
                max_pool_connections=5,
            ),
        )

        kwargs.setdefault(
            "transfer_config",
            TransferConfig(
                multipart_threshold=64 * 1024 * 1024,
                max_concurrency=1,
                use_threads=False,
            ),
        )

        kwargs.setdefault("default_acl", None)
        kwargs.setdefault("file_overwrite", False)
        kwargs.setdefault("querystring_auth", True)
        kwargs.setdefault("querystring_expire", 300)
        kwargs.setdefault("max_memory_size", 1024 * 1024)

        super().__init__(**kwargs)

    def url(self, name, *args, **kwargs):
        # Keep media access behind Django authentication.
        return FileSystemStorage().url(name)
