"""Document import declaration; payload semantics are specified by ADR 0028."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

DOCUMENT_KEY = ContractKey("ntk.document.import", "1")
DOCUMENT_CONTRACT = ContractSpec(DOCUMENT_KEY, (OperationSpec("ingest", OperationMode.ASYNC),))

DOCUMENT_PDF_KEY = ContractKey("ntk.document.pdf", "1")
DOCUMENT_PDF_CONTRACT = ContractSpec(DOCUMENT_PDF_KEY, (
    OperationSpec("read_page", OperationMode.ASYNC), OperationSpec("ingest_page", OperationMode.ASYNC),
))

__all__ = ["DOCUMENT_KEY", "DOCUMENT_CONTRACT", "DOCUMENT_PDF_KEY", "DOCUMENT_PDF_CONTRACT"]
