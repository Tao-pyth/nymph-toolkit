"""Read the text layer of an explicitly selected page of a bounded local PDF."""

# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from nymph_toolkit.contracts import OperationFailure
from nymph_toolkit.contracts._memory_record import KINDS, SOURCES, RecordTooLarge, canonical, identifier, timestamp
from ._reader import read_file

MAX_FILE_BYTES = 1024 * 1024
MAX_PAGES = 32
MAX_TEXT_BYTES = 8192
_INGEST_FIELDS = {"path", "page", "record_id", "kind", "source_kind", "occurred_at"}


def read_page(root, path, page):
    """Return a selected page's text, source URI and digest, or a bounded input failure."""
    if type(page) is not int or not 1 <= page <= MAX_PAGES:
        return OperationFailure("document.pdf_page", f"PDF page requires an integer in 1..{MAX_PAGES}")
    try:
        source = read_file(root, path, (".pdf",), "PDF", MAX_FILE_BYTES)
    except (ValueError, TypeError):
        return OperationFailure("document.invalid", "Invalid relative PDF path")
    except (OSError, RuntimeError):
        return OperationFailure("document.read", "PDF could not be read")
    if isinstance(source, OperationFailure):
        return source
    file_path, data = source

    try:
        reader = PdfReader(
            BytesIO(data), strict=True, root_object_recovery_limit=1000,
            xref_stream_maximum_entries=4096, xref_rebuild_maximum_entries=4096,
        )
        if reader.is_encrypted:
            return OperationFailure("document.pdf_encrypted", "Encrypted PDF files are unsupported")
        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            return OperationFailure("document.too_large", f"PDF contains more than {MAX_PAGES} pages")
        if page > page_count:
            return OperationFailure("document.pdf_page", "PDF page is outside the document")
        text = reader.pages[page - 1].extract_text().strip()
        byte_count = len(text.encode("utf-8"))
    except (PyPdfError, ValueError, TypeError, IndexError, KeyError, OverflowError, RecursionError):
        return OperationFailure("document.pdf_invalid", "PDF could not be parsed")
    if not text or "\x00" in text:
        return OperationFailure("document.pdf_no_text", "PDF page has no usable text layer")
    if byte_count > MAX_TEXT_BYTES:
        return OperationFailure("document.too_large", f"PDF page text exceeds {MAX_TEXT_BYTES} UTF-8 bytes")
    digest = sha256(data).hexdigest()
    return {
        "input": {
            "input_type": "document", "acquisition": "ntk.document.pdf/1", "content": text,
            "source": f"{file_path.as_uri()}#page={page}&sha256={digest}",
        },
        "page": page, "page_count": page_count, "sha256": digest,
    }


def read_pdf_record(root, request):
    """Validate caller metadata and return one Memory-ready record or an input failure."""
    try:
        if type(request) is not dict or set(request) != _INGEST_FIELDS:
            raise ValueError("PDF ingest requires path, page, record_id, kind, source_kind and occurred_at")
        identifier(request["record_id"])
        if request["kind"] not in KINDS or request["source_kind"] not in SOURCES:
            raise ValueError("Unknown kind or source_kind")
        occurred = timestamp(request["occurred_at"])
    except (ValueError, TypeError, OverflowError) as error:
        return OperationFailure("document.invalid", str(error))
    extracted = read_page(root, request["path"], request["page"])
    if isinstance(extracted, OperationFailure):
        return extracted
    value = extracted["input"]
    try:
        record, _ = canonical({
            "record_id": request["record_id"], "kind": request["kind"], "source_kind": request["source_kind"],
            "occurred_at": occurred, "source": value["source"], "content": value["content"],
        })
        return record
    except RecordTooLarge:
        return OperationFailure("document.too_large", "Memory record exceeds 4096 JSON bytes; no record saved")
    except (ValueError, TypeError, OverflowError) as error:
        return OperationFailure("document.invalid", str(error))
