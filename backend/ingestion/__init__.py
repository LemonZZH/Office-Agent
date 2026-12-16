"""Unified multi-format file ingestion and local RAG indexing for Office-Agent Studio."""

from backend.ingestion.file_reader import (
    SUPPORTED_EXTENSIONS,
    format_file_for_prompt,
    ingest_file,
    ingest_uploaded_bytes,
    load_ingested_file,
    sanitize_filename,
)
from backend.ingestion.rag_index import (
    build_chunks_from_ingested,
    chunk_text,
    get_rag_stats,
    index_workspace_file,
    search_workspace_docs,
)

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "build_chunks_from_ingested",
    "chunk_text",
    "format_file_for_prompt",
    "get_rag_stats",
    "index_workspace_file",
    "ingest_file",
    "ingest_uploaded_bytes",
    "load_ingested_file",
    "sanitize_filename",
    "search_workspace_docs",
]
