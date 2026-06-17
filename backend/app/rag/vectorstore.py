from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility

from app.core.config import settings

_connected = False


def _ensure_connected():
    global _connected
    if not _connected:
        connections.connect("default", host=settings.MILVUS_HOST, port=settings.MILVUS_PORT)
        _connected = True


def create_collection_if_not_exists(collection_name: str, dim: int = None):
    _ensure_connected()
    dim = dim or settings.EMBEDDING_DIM

    if utility.has_collection(collection_name):
        return Collection(collection_name)

    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=8192),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
        FieldSchema(name="doc_id", dtype=DataType.INT64),
        FieldSchema(name="chunk_index", dtype=DataType.INT64),
        FieldSchema(name="metadata", dtype=DataType.VARCHAR, max_length=4096),
    ]
    schema = CollectionSchema(fields=fields, enable_dynamic_field=False)
    col = Collection(name=collection_name, schema=schema)
    col.create_index(field_name="embedding", index_params={"metric_type": "COSINE", "index_type": "IVF_FLAT", "params": {"nlist": 128}})
    return col


def get_collection(collection_name: str) -> Collection:
    _ensure_connected()
    return Collection(collection_name)


def list_collections() -> list[str]:
    _ensure_connected()
    return utility.list_collections()


def delete_by_doc_id(collection_name: str, doc_id: int):
    _ensure_connected()
    if not utility.has_collection(collection_name):
        return
    col = Collection(collection_name)
    col.load()
    col.delete(f"doc_id == {doc_id}")


def drop_collection(collection_name: str):
    _ensure_connected()
    if utility.has_collection(collection_name):
        utility.drop_collection(collection_name)
