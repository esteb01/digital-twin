import rag


def test_retrieve_off_without_bucket(monkeypatch):
    monkeypatch.setattr(rag, "S3_VECTOR_BUCKET", "")
    assert rag.retrieve("anything") == []


def test_retrieve_maps_vectors(monkeypatch):
    monkeypatch.setattr(rag, "RAG_ENABLED", True)
    monkeypatch.setattr(rag, "S3_VECTOR_BUCKET", "bucket")
    monkeypatch.setattr(rag, "embed_text", lambda text: [0.0])
    seen = {}

    def query_vectors(**kwargs):
        seen.update(kwargs)
        return {
            "vectors": [
                {"metadata": {"text": "chunk", "source": "tfm/README.md", "title": "TFM", "source_type": "tfm"}, "distance": 0.1},
                {"metadata": {"text": ""}},
            ]
        }

    monkeypatch.setattr(rag._s3vectors, "query_vectors", query_vectors)
    chunks = rag.retrieve("thesis", top_k=3, source_type="tfm")
    assert seen["topK"] == 3
    assert seen["filter"] == {"source_type": {"$eq": "tfm"}}
    assert [c["title"] for c in chunks] == ["TFM"]


def test_format_context_empty_says_so():
    assert "No retrieved documents" in rag.format_context([])


def test_sources_payload_dedupes():
    chunk = {"title": "CV", "source": "career/cv_es.md", "source_type": "experience", "text": "x"}
    assert rag.sources_payload([chunk, dict(chunk)]) == [
        {"title": "CV", "source": "career/cv_es.md", "source_type": "experience"}
    ]
