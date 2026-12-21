from fastapi.testclient import TestClient
from app import app

client = TestClient(app)

def test_api_fonts():
    """GET /api/fonts で全9フォントが取得できるか検証"""
    res = client.get("/api/fonts")
    assert res.status_code == 200
    data = res.json()
    assert "fonts" in data
    assert len(data["fonts"]) == 9
    font_ids = [f["id"] for f in data["fonts"]]
    assert "marumonica" in font_ids
    assert "highway_gothic" not in font_ids

def test_api_search():
    """GET /api/words/search で単語検索およびランキング結果が取得できるか検証"""
    res = client.get("/api/words/search", params={"query": "日", "limit": 5})
    assert res.status_code == 200
    data = res.json()
    assert "words" in data
    assert len(data["words"]) > 0
    first = data["words"][0]
    assert "word" in first
    assert "score" in first

def test_api_generate():
    """POST /api/generate で全手法のアンビグラム画像が生成できるか検証"""
    payload = {
        "word": "日の目",
        "engine": "all",
        "font": "zen_maru",
    }
    res = client.post("/api/generate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "results" in data
    results = data["results"]
    assert isinstance(results, dict)
    assert "skeleton" in results
    assert "morphology" in results
    assert "vector" in results
    assert "bitmap" in results

def test_api_evaluate_readability():
    """POST /api/evaluate-readability で魏・山口(2023)に基づく客観的可読性・順位が取得できるか検証"""
    payload = {
        "word": "日の目",
        "font": "zen_maru",
        "custom_offsets": [[0, 0], [0, 0]],
    }
    res = client.post("/api/evaluate-readability", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "overall_readability" in data
    assert "slots" in data
    assert "model_type" in data
    assert len(data["slots"]) > 0

    first_slot = data["slots"][0]
    assert "char1" in first_slot
    assert "char2" in first_slot
    assert "prob1" in first_slot
    assert "rank1" in first_slot
    assert "is_supported1" in first_slot
    assert "status" in first_slot
    assert first_slot["status"] in ("perfect", "partial", "poor", "unsupported")


def test_api_evaluate_readability_reads_the_finished_image(monkeypatch):
    """モデルに渡す絵は、同じ設定で生成した完成品そのものになる"""
    import app as app_module

    seen = []
    monkeypatch.setattr(
        app_module.char_recognizer, "evaluate_ambigram_slot",
        lambda img, c1, c2: seen.append((img, c1, c2)) or {"harmonic_readability": None},
    )
    common = {"word": "日曜日", "font": "shippori", "warp_method": "tps"}
    for settings in ({"stroke_thickness": 9}, {"stroke_thickness": 25, "thinning_method": "zhang_suen"}):
        assert client.post("/api/evaluate-readability", json={**common, **settings}).status_code == 200
    thin, thick = seen[:2], seen[2:]
    assert [pair for _, *pair in thin] == [["日", "日"], ["曜", "曜"]]
    expected = app_module.skeleton_engine.generate(
        "日曜日", font_id="shippori", warp_method="tps", stroke_thickness=9, include_steps=False
    )
    offsets = expected["details"]["selected_offsets"]
    slot = app_module.skeleton_engine.generate_slot(
        "曜", "曜", font_path=app_module.font_manager.get_font_path("shippori"), shift=tuple(offsets[1]),
        warp_method="tps", stroke_thickness=9,
    )
    assert ((thin[1][0] > 0) == (slot > 0)).all()
    assert (thick[1][0] > 0).sum() > (thin[1][0] > 0).sum()


def test_api_evaluate_readability_rejects_other_engines():
    res = client.post("/api/evaluate-readability", json={"word": "長寿", "engine": "vector"})
    assert res.status_code == 400


def test_api_compare_thinning_matches_generate():
    """並べて見せる絵は、その方式を選んで生成した完成品と同じになる"""
    common = {"word": "長寿", "font": "zen_maru", "warp_method": "tps"}
    variants = [
        {"thinning_method": "morphological", "speck_size": 0.7},
        {"thinning_method": "zhang_suen", "speck_size": 0},
        {"thinning_method": "separated", "speck_size": 0, "stroke_gap": 0.8},
    ]
    res = client.post("/api/compare-thinning", json={**common, "variants": variants})
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["thinning_method"] for i in items] == ["morphological", "zhang_suen", "separated"]
    for variant, item in zip(variants, items):
        single = client.post("/api/generate", json={**common, **variant, "engine": "skeleton"}).json()
        assert single["results"]["skeleton"]["data"] == item["data"]


def test_api_compare_thinning_rejects_unknown_method():
    res = client.post("/api/compare-thinning", json={"word": "長寿", "variants": [{"thinning_method": "unknown"}]})
    assert res.status_code == 400


def test_generation_takes_priority_over_comparison():
    from cancellation import GenerationManager

    manager = GenerationManager()
    generation = manager.start_generation()
    comparison = manager.start_comparison()
    assert not generation.is_set()
    manager.start_generation()
    assert comparison.is_set()


def test_word_search_waits_for_generation():
    from cancellation import GenerationManager

    manager = GenerationManager()
    manager.wait_until_idle(timeout=0)
    with manager.generating():
        with manager.generating():
            pass
        assert not manager._idle.is_set()
    assert manager._idle.is_set()


def test_api_generate_accepts_stroke_taper():
    body = {"word": "長寿", "font": "zen_maru", "engine": "skeleton", "thinning_method": "separated"}
    plain, zero, tapered = (
        client.post("/api/generate", json={**body, **extra}).json()["results"]["skeleton"]
        for extra in ({}, {"stroke_taper": 0}, {"stroke_taper": 0.7})
    )
    assert plain["data"] == zero["data"] != tapered["data"]
    assert (plain["details"]["stroke_taper"], tapered["details"]["stroke_taper"]) == (0.0, 0.7)
    assert client.post("/api/generate", json={**body, "stroke_taper": 1.5}).status_code == 422
