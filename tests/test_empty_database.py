"""Empty-database states must not crash (regression: 'empty vocabulary' on first deploy)."""
from database.schemas import StartupProfileSchema
from intelligence import hybrid_retriever
from intelligence.embedding_engine import EmbeddingEngine


def test_engine_handles_empty_corpus():
    e = EmbeddingEngine()
    e.fit([])
    assert e.encode(["poultry disease detection"]).shape[0] == 1


def test_recommend_with_empty_database(monkeypatch):
    from intelligence import recommender
    monkeypatch.setattr(hybrid_retriever, "list_opportunities", lambda **kw: [])
    monkeypatch.setattr(hybrid_retriever.HybridRetriever, "_build_chunks", lambda self: None)
    r = hybrid_retriever.get_retriever(rebuild=True)
    assert r.search("poultry") == {} and r.retrieve_chunks("dpiit") == []
    monkeypatch.setattr(recommender, "get_retriever", lambda: r)
    secs = recommender.recommend(StartupProfileSchema(startup_idea="AI poultry disease detection"))
    assert all(v == [] for v in secs.values())
    hybrid_retriever._retriever = None  # let other tests rebuild from the real DB
