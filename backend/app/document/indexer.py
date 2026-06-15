import json
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.rag.vectorstore import create_collection_if_not_exists, get_collection
from app.rag.embeddings import get_embeddings
from app.core.config import settings


def load_file(file_path: str) -> list[dict[str, Any]]:
    path = Path(file_path)
    suffix = path.suffix.lower()
    pages = []

    if suffix == ".txt":
        text = path.read_text(encoding="utf-8")
        pages.append({"content": text, "metadata": {"source_file": path.name}})

    elif suffix == ".md":
        text = path.read_text(encoding="utf-8")
        pages.append({"content": text, "metadata": {"source_file": path.name}})

    elif suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text:
                pages.append({"content": text, "metadata": {"source_file": path.name, "page": i + 1}})

    elif suffix == ".docx":
        from docx import Document as DocxDocument
        doc = DocxDocument(str(path))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        pages.append({"content": text, "metadata": {"source_file": path.name}})

    else:
        text = path.read_text(encoding="utf-8", errors="ignore")
        pages.append({"content": text, "metadata": {"source_file": path.name}})

    return pages


def split_documents(pages: list[dict], chunk_size: int = None, chunk_overlap: int = None) -> list[dict]:
    chunk_size = chunk_size or settings.CHUNK_SIZE
    chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", "。", "！", "？", ".", "!", "?", " "],
    )

    chunks = []
    for page in pages:
        texts = splitter.split_text(page["content"])
        for i, text in enumerate(texts):
            chunks.append({
                "content": text,
                "metadata": {**page["metadata"], "chunk_index": i},
            })
    return chunks


def index_document(doc_id: int, file_path: str, kb_id: int, chunk_size: int = None):
    collection_name = f"kb_{kb_id}"
    create_collection_if_not_exists(collection_name)
    col = get_collection(collection_name)

    pages = load_file(file_path)
    chunks = split_documents(pages, chunk_size)

    embeddings_model = get_embeddings()
    texts = [c["content"] for c in chunks]
    vectors = embeddings_model.embed_documents(texts)

    contents = []
    metadatas = []
    doc_ids = []
    chunk_indices = []

    for c in chunks:
        contents.append(c["content"])
        metadatas.append(json.dumps(c["metadata"], ensure_ascii=False))
        doc_ids.append(doc_id)
        chunk_indices.append(c["metadata"].get("chunk_index", 0))

    col.insert([contents, vectors, doc_ids, chunk_indices, metadatas])
    return len(chunks)
