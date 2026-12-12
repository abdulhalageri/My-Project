
"""
Memory-efficient HTTP Range streaming for private media files.

Supports full-file and single-range responses without loading
the entire recording into memory.
"""

import os
import re

from django.http import (
    FileResponse,
    HttpResponse,
    StreamingHttpResponse,
)


CHUNK_SIZE = 64 * 1024

RANGE_PATTERN = re.compile(
    r"bytes=([0-9]*)-([0-9]*)",
    re.ASCII,
)


class InvalidByteRange(ValueError):
    """Raised when a requested byte range is invalid."""


def parse_byte_range(range_header, file_size):
    """
    Return inclusive start and end positions for a single
    HTTP byte range.
    """

    if not range_header or len(range_header) > 128:
        raise InvalidByteRange("Invalid range header")

    match = RANGE_PATTERN.fullmatch(
        range_header.strip()
    )

    if match is None:
        raise InvalidByteRange("Unsupported byte range")

    if file_size <= 0:
        raise InvalidByteRange("Empty file")

    start_text, end_text = match.groups()

    if not start_text and not end_text:
        raise InvalidByteRange("Empty byte range")

    # Suffix range: bytes=-500
    if not start_text:
        suffix_length = int(end_text)

        if suffix_length <= 0:
            raise InvalidByteRange("Invalid suffix length")

        start = max(0, file_size - suffix_length)
        end = file_size - 1

        return start, end

    # Explicit or open-ended range.
    start = int(start_text)

    if start >= file_size:
        raise InvalidByteRange("Range exceeds file size")

    if end_text:
        end = min(
            int(end_text),
            file_size - 1,
        )
    else:
        end = file_size - 1

    if end < start:
        raise InvalidByteRange("Invalid range boundaries")

    return start, end


class BoundedFileIterator:
    """
    Stream only the requested portion of an open file.

    The close method allows Django to release the underlying
    file handle when the response is closed.
    """

    def __init__(
        self,
        file_handle,
        start,
        length,
        chunk_size=CHUNK_SIZE,
    ):
        self.file_handle = file_handle
        self.remaining = length
        self.chunk_size = chunk_size

        self.file_handle.seek(start)

    def __iter__(self):
        return self

    def __next__(self):
        if self.remaining <= 0:
            self.close()
            raise StopIteration

        try:
            data = self.file_handle.read(
                min(self.chunk_size, self.remaining)
            )
        except Exception:
            self.close()
            raise

        if not data:
            self.close()
            raise StopIteration

        self.remaining -= len(data)

        if self.remaining <= 0:
            self.close()

        return data

    def close(self):
        if not self.file_handle.closed:
            self.file_handle.close()


def apply_private_media_headers(response):
    """Prevent shared caching of private media responses."""

    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"

    return response


def private_video_response(
    request,
    file_path,
    content_type="video/mp4",
):
    """
    Serve an already-authorized video file.

    Authentication and ownership validation must be performed
    by the calling view before invoking this function.
    """

    if request.method not in ("GET", "HEAD"):
        response = HttpResponse(status=405)
        response["Allow"] = "GET, HEAD"

        return apply_private_media_headers(response)

    file_handle = open(file_path, "rb")

    try:
        # Determine file size without reading file contents.
        file_size = os.fstat(
            file_handle.fileno()
        ).st_size

        # HEAD requests return metadata without a body.
        if request.method == "HEAD":
            file_handle.close()

            response = HttpResponse(
                content_type=content_type,
                status=200,
            )

            response["Content-Length"] = str(file_size)

            return apply_private_media_headers(response)

        range_header = request.headers.get("Range")

        # Standard full-file streaming.
        if not range_header:
            response = FileResponse(
                file_handle,
                content_type=content_type,
            )

            response["Content-Length"] = str(file_size)

            return apply_private_media_headers(response)

        # Validate requested byte range.
        try:
            start, end = parse_byte_range(
                range_header,
                file_size,
            )
        except InvalidByteRange:
            file_handle.close()

            response = HttpResponse(status=416)

            response["Content-Range"] = (
                f"bytes */{file_size}"
            )

            response["Content-Length"] = "0"

            return apply_private_media_headers(response)

        # Stream only the requested bytes.
        content_length = end - start + 1

        iterator = BoundedFileIterator(
            file_handle=file_handle,
            start=start,
            length=content_length,
        )

        response = StreamingHttpResponse(
            iterator,
            status=206,
            content_type=content_type,
        )

        response["Content-Range"] = (
            f"bytes {start}-{end}/{file_size}"
        )

        response["Content-Length"] = str(content_length)

        return apply_private_media_headers(response)

    except Exception:
        file_handle.close()
        raise
