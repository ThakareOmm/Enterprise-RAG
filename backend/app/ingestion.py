from pathlib import PurePosixPath

import pymupdf
from fastapi import HTTPException

from .embeddings import embed, pg_vector

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 200
MAX_CHARS = 600_000
CHUNK_WORDS = 115
OVERLAP = 20
MAX_TOKEN_CHARACTERS = 80


def display_title(filename):
    return PurePosixPath(filename.replace(chr(92), "/")).name.strip()[:200]


def extract(data, filename):
    extension = PurePosixPath(filename).suffix.lower()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(400, "Upload a non-empty file of at most 10 MB.")
    if extension == ".txt":
        try:
            pages = [(None, data.decode("utf-8-sig"))]
        except UnicodeDecodeError:
            raise HTTPException(422, "Save text files as UTF-8 before uploading.") from None
    elif extension == ".pdf":
        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass or pdf.page_count > MAX_PAGES:
                    raise HTTPException(422, "Use an unencrypted PDF with at most 200 pages.")
                pages = []
                total = 0
                for page in pdf:
                    content = page.get_text(sort=True)
                    total += len(content)
                    if total > MAX_CHARS:
                        raise HTTPException(422, "Use a document with at most 600,000 text characters.")
                    pages.append((page.number + 1, content))
        except (RuntimeError, ValueError):
            raise HTTPException(422, "The PDF could not be read.") from None
    else:
        raise HTTPException(415, "Upload a PDF or UTF-8 TXT file.")
    if sum(len(text) for _, text in pages) > MAX_CHARS:
        raise HTTPException(422, "Use a document with at most 600,000 text characters.")
    return pages


def chunk_pages(pages):
    chunks = []
    for page, text in pages:
        raw_tokens = text.replace(chr(0), "").split()
        tokens = [
            token[start:start + MAX_TOKEN_CHARACTERS]
            for token in raw_tokens
            for start in range(0, len(token), MAX_TOKEN_CHARACTERS)
        ]
        for start in range(0, len(tokens), CHUNK_WORDS - OVERLAP):
            end = start + CHUNK_WORDS
            chunks.append((page, " ".join(tokens[start:end])))
            if end >= len(tokens):
                break
    if not chunks:
        raise HTTPException(422, "No searchable text was found. Scanned PDFs need OCR first.")
    return chunks


def prepare_document(mode, data, filename):
    return prepare_chunks(mode, chunk_pages(extract(data, filename)))


def prepare_chunks(mode, chunks):
    vectors = embed(mode, [content for _, content in chunks])
    return [(page, content, pg_vector(vector)) for (page, content), vector in zip(chunks, vectors, strict=True)]


def save_chunks(conn, document_id, rows, *, start_index=0):
    pages, contents, vectors = zip(*rows, strict=True)
    conn.execute(
        """INSERT INTO document_chunks (document_id, chunk_index, page, content, embedding)
           SELECT %s, chunk_number - 1 + %s, page, content, embedding::vector
           FROM unnest(%s::integer[], %s::text[], %s::text[])
           WITH ORDINALITY AS chunk(page, content, embedding, chunk_number)""",
        (document_id, start_index, list(pages), list(contents), list(vectors)),
    )
