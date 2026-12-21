import base64
import json
import logging
import sys
import threading
import time
from typing import Any, Literal, Optional
import cv2
import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

# コンソールロギング設定 (時刻・プレフィックス付き)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("ambigram")

from search.finder import AmbigramFinder
from generators.vector_engine import VectorAmbigramEngine
from generators.bitmap_engine import BitmapAmbigramEngine
from generators.gemini_engine import GeminiAmbigramEngine
from generators.morphology_engine import MorphologyAmbigramEngine
from generators.skeleton_engine import BRUSH_ANGLES, LEGACY_BRUSH_ANGLE, SkeletonAmbigramEngine
from generators.font_manager import font_manager
from generators.snap_warper import normalize_warp_method
from generators.thinning import DEFAULT_STROKE_GAP, normalize_thinning_method
from evaluation.recognizer import char_recognizer
from cancellation import gen_manager

app = FastAPI(
    title="Ambigram Maker API",
    description="ひらがな自己対称型180度回転アンビグラム自動生成API",
    version="1.0.0",
)

# CORS設定 (Viteローカルサーバー等からのアクセス許可)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 各種エンジンのシングルトン初期化
finder = AmbigramFinder()
vector_engine = VectorAmbigramEngine()
bitmap_engine = BitmapAmbigramEngine()
gemini_engine = GeminiAmbigramEngine()
morphology_engine = MorphologyAmbigramEngine()
skeleton_engine = SkeletonAmbigramEngine()

class EvaluateRequest(BaseModel):
    word: str

class EvalOffsetsRequest(BaseModel):
    word: str
    font: Optional[str] = "zen_maru"
    offsets: list[list[int]]

class GenerateRequest(BaseModel):
    word: str
    engine: str = "all"  # "vector", "morphology", "skeleton", "bitmap", "gemini", "all"
    font: Optional[str] = "auto"  # "auto", "zen_maru", "dela", "mplus", "klee", "shippori"
    custom_offsets: Optional[list[list[int]]] = None  # 手動XYシフトオフセット [[dx, dy], ...]
    # ベクター用パラメータ
    blend_ratio: Optional[float] = 0.5
    stroke_width: Optional[float] = 0.0
    highlight_mode: Optional[bool] = False
    # 手法A (論理積モルフォロジー) 用パラメータ
    dilation_size: Optional[int] = 11
    # 手法B (スケルトン平均化) 用パラメータ
    stroke_thickness: Optional[int] = 15
    brush_style: Optional[str] = "calligraphic"  # "calligraphic" (毛筆楕円ブラシ) または "uniform" (均一円形)
    # 毛筆楕円ブラシの筆先の角度。135: 右下がり、45: 右上がり。未指定は互換性のため 45
    brush_angle: Optional[Literal[BRUSH_ANGLES]] = None
    # 画の両端を細くする強さ。未指定は 0 (細くしない)
    stroke_taper: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    stroke_modulation: Optional[bool] = True  # 井上・高橋(2020)§5に基づくストローク太さ変調
    # 取り除く点の、中心線の長さの上限 (線幅に対する倍率)。未指定は互換性のため 0 (取り除かない)
    speck_size: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    # 細線化の方式: "morphological" (従来)、"zhang_suen"、"separated" (画を離す)。未指定は互換性のため "morphological"
    thinning_method: Optional[str] = None
    # separated 方式で、交点から弱い線の端を離す長さ (線幅に対する倍率)
    stroke_gap: Optional[float] = Field(default=None, ge=0.0, le=4.0)
    # 手法A/B 共通パラメータ
    diff_blend: Optional[float] = 0.35
    pre_bold: Optional[int] = 4  # 事前太らせ量 (近接縦棒の結合力強化)
    enable_snap: Optional[bool] = True  # 近接ストローク吸引・局所非剛体変形 (後方互換性用)
    snap_strength: Optional[float] = 0.75  # 近接ストローク吸引強度 (0.0〜1.0)
    # 変形方式: "gaussian" (従来の平滑化方式) または "tps" (薄板スプライン)。未指定は互換性のため "gaussian"
    warp_method: Optional[str] = None
    # ビットマップ用パラメータ
    blend_weight: Optional[float] = 0.65
    smoothness: Optional[int] = 7
    threshold_val: Optional[int] = 110
    # Gemini API用パラメータ
    api_key: Optional[str] = None
    style_prompt: Optional[str] = "minimalist black calligraphy on pure white background, sharp vector aesthetic"


class ThinningVariant(BaseModel):
    thinning_method: str
    speck_size: float = Field(default=0.0, ge=0.0, le=5.0)
    stroke_gap: Optional[float] = Field(default=None, ge=0.0, le=4.0)


class CompareThinningRequest(GenerateRequest):
    variants: list[ThinningVariant] = Field(min_length=1, max_length=3)


class ReadabilityRequest(GenerateRequest):
    """生成と同じ設定を受け取り、その完成品を評価する"""
    engine: str = "skeleton"  # "skeleton" または "morphology"

@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "Ambigram Maker API is running"}

@app.get("/api/fonts")
def get_available_fonts():
    """利用可能なフォント一覧とメタデータを返却"""
    fonts = font_manager.get_available_fonts()
    logger.info(f"フォント一覧取得: {len(fonts)}件の日本語フォントを提供")
    return {"fonts": fonts}

@app.get("/api/words/fonts-eval")
def evaluate_word_fonts(word: str = Query(...)):
    """指定単語に対する各フォントの幾何スコアと最適フォントを評価"""
    if not word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    t0 = time.time()
    logger.info(f"フォント評価開始: 単語='{word}'")
    eval_res = finder.evaluate_word(word)
    target_word = eval_res.get("target_text") or word
    font_eval = font_manager.evaluate_word_fonts(target_word)
    elapsed = time.time() - t0
    logger.info(
        f"フォント評価完了: 単語='{word}' (対象表記='{target_word}') -> "
        f"最適フォント='{font_eval['best_font_name']}' "
        f"(所要時間: {elapsed:.3f}s)"
    )
    return {
        "word": word,
        "target_text": target_word,
        "reading": eval_res.get("reading", word),
        "best_font_id": font_eval["best_font_id"],
        "best_font_name": font_eval["best_font_name"],
        "font_scores": font_eval["font_scores"],
    }

@app.get("/api/words/stream")
def stream_words(
    min_length: int = Query(2, ge=1, le=10),
    max_length: int = Query(6, ge=1, le=10),
    common_only: bool = Query(True),
    min_score: float = Query(0.75, ge=0.0, le=1.0),
    limit: int = Query(1000, ge=1, le=2000),
    query: str = Query(""),
    include_kanji: bool = Query(True),
    include_katakana: bool = Query(True),
    include_hiragana: bool = Query(True),
    include_phrase: bool = Query(True),
):
    """
    自己対称アンビグラム適性単語をリアルタイムにSSEストリーミング配信
    探索完了を待たずに、見つかった単語から即座にクライアントへ1件ずつプッシュ配信する。
    """
    t0 = time.time()
    logger.info(
        f"単語ストリーミング開始: query='{query}', 長さ={min_length}~{max_length}, 最小スコア={min_score}, 件数上限={limit}, "
        f"常用語={common_only}, 漢字={include_kanji}, カタカナ={include_katakana}, ひらがな={include_hiragana}, フレーズ={include_phrase}"
    )

    # 探索は重いため、通常のジェネレータにして別スレッドで進める。async にすると、探索中にほかのAPIが応答しなくなる
    def event_generator():
        count = 0
        try:
            for word_item in finder.stream_search(
                min_length=min_length,
                max_length=max_length,
                common_only=common_only,
                min_score=min_score,
                limit=limit,
                query=query,
                include_kanji=include_kanji,
                include_katakana=include_katakana,
                include_hiragana=include_hiragana,
                include_phrase=include_phrase,
                before_scoring=gen_manager.wait_until_idle,
            ):
                count += 1
                yield f"data: {json.dumps(word_item, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
        finally:
            elapsed = time.time() - t0
            logger.info(f"単語ストリーミング終了: 送信数={count}件 (所要時間: {elapsed:.3f}s)")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )

@app.get("/api/words/search")
def search_words(
    min_length: int = Query(2, ge=1, le=10),
    max_length: int = Query(6, ge=1, le=10),
    common_only: bool = Query(True),
    min_score: float = Query(0.75, ge=0.0, le=1.0),
    limit: int = Query(1000, ge=1, le=2000),
    query: str = Query(""),
    include_kanji: bool = Query(True),
    include_katakana: bool = Query(True),
    include_hiragana: bool = Query(True),
):
    """自己対称アンビグラム適性単語を検索・ランキング"""
    t0 = time.time()
    logger.info(
        f"単語検索開始: query='{query}', 長さ={min_length}~{max_length}, "
        f"常用語={common_only}, 漢字={include_kanji}, カタカナ={include_katakana}, ひらがな={include_hiragana}"
    )
    results = finder.search(
        min_length=min_length,
        max_length=max_length,
        common_only=common_only,
        min_score=min_score,
        limit=limit,
        query=query,
        include_kanji=include_kanji,
        include_katakana=include_katakana,
        include_hiragana=include_hiragana,
    )
    elapsed = time.time() - t0
    top_word = results[0]["target_text"] if results else "該当なし"
    logger.info(
        f"単語検索完了: {len(results)}件マッチ (トップ: '{top_word}', 所要時間: {elapsed:.3f}s)"
    )
    return {"count": len(results), "words": results}

@app.post("/api/words/evaluate")
def evaluate_word(req: EvaluateRequest):
    """指定された単語の適性を本来の表記で評価"""
    if not req.word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    logger.info(f"単語評価リクエスト: '{req.word}'")
    result = finder.evaluate_word(req.word)
    logger.info(f"単語評価結果: '{req.word}' (スコア: {result.get('score', 0):.2f})")
    return result

@app.post("/api/words/eval-offsets")
def eval_offsets(req: EvalOffsetsRequest):
    """指定された単語・フォント・手動XYシフトにおける一致率スコアを即座に再計算"""
    if not req.word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    eval_res = finder.evaluate_word(req.word)
    target_word = eval_res.get("target_text") or req.word
    custom_offsets = [tuple(o) for o in req.offsets]
    res = font_manager.evaluate_word_with_custom_offsets(
        target_word, req.font or "zen_maru", custom_offsets
    )
    return {
        "word": req.word,
        "target_text": target_word,
        "font_id": res["font_id"],
        "score": res["score"],
        "geometric_mean": res["geometric_mean"],
        "min_pair_score": res["min_pair_score"],
        "pair_scores": res["pair_scores"],
        "offsets": res["offsets"],
    }

def _generate_skeleton(
    req: GenerateRequest, target_word: str, cancel_event: threading.Event, include_steps: bool = True
) -> dict[str, Any]:
    """リクエストの設定で骨格平均化を実行する。省略された項目は互換性のための既定値で補う"""
    snap_val = req.snap_strength if req.snap_strength is not None else 0.75
    if req.enable_snap is False:
        snap_val = 0.0

    return skeleton_engine.generate(
        target_word,
        stroke_thickness=req.stroke_thickness or 15,
        diff_blend=req.diff_blend if req.diff_blend is not None else 0.35,
        pre_bold=req.pre_bold if req.pre_bold is not None else 4,
        enable_snap=(snap_val > 0.0),
        snap_strength=snap_val,
        warp_method=normalize_warp_method(req.warp_method),
        font_id=req.font or "auto",
        brush_style=req.brush_style or "calligraphic",
        brush_angle=req.brush_angle or LEGACY_BRUSH_ANGLE,
        stroke_taper=req.stroke_taper or 0.0,
        stroke_modulation=req.stroke_modulation if req.stroke_modulation is not None else True,
        speck_size=req.speck_size or 0.0,
        thinning_method=normalize_thinning_method(req.thinning_method),
        stroke_gap=req.stroke_gap if req.stroke_gap is not None else DEFAULT_STROKE_GAP,
        custom_offsets=req.custom_offsets,
        cancel_event=cancel_event,
        include_steps=include_steps,
    )


def _generate_morphology(req: GenerateRequest, target_word: str, cancel_event: threading.Event) -> dict[str, Any]:
    """リクエストの設定で論理積＋膨張を実行する。省略された項目は互換性のための既定値で補う"""
    snap_val = req.snap_strength if req.snap_strength is not None else 0.75
    if req.enable_snap is False:
        snap_val = 0.0

    return morphology_engine.generate(
        target_word,
        dilation_size=req.dilation_size or 11,
        smoothness=req.smoothness or 7,
        diff_blend=req.diff_blend if req.diff_blend is not None else 0.35,
        pre_bold=req.pre_bold if req.pre_bold is not None else 4,
        enable_snap=(snap_val > 0.0),
        snap_strength=snap_val,
        warp_method=normalize_warp_method(req.warp_method),
        font_id=req.font or "auto",
        custom_offsets=req.custom_offsets,
        cancel_event=cancel_event,
    )


def _split_slots(data_uri: str, count: int) -> list[np.ndarray]:
    """完成品のPNGから、先頭の count 文字分の枠を切り出す (0: 背景, 255: 文字)"""
    png = np.frombuffer(base64.b64decode(data_uri.split(",", 1)[1]), dtype=np.uint8)
    ink = cv2.bitwise_not(cv2.imdecode(png, cv2.IMREAD_GRAYSCALE))
    # 枠は正方形で、周囲に1辺の15%の余白が付いている
    size = next(s for s in range(ink.shape[0], 0, -1) if s + 2 * int(s * 0.15) == ink.shape[0])
    pad = int(size * 0.15)
    return [ink[pad:pad + size, pad + size * i:pad + size * (i + 1)] for i in range(count)]


@app.post("/api/evaluate-readability")
def evaluate_readability(req: ReadabilityRequest):
    """
    指定した設定の完成品を文字認識モデルに読ませ、正反両方向の認識確率と順位を返す (魏・山口 2023 §2.2)
    モデルはアンビグラムのような字形を学習していないため、読みやすさの根拠ではなく参考値として扱う
    """
    word = req.word.strip()
    if not word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    if req.engine not in ("skeleton", "morphology"):
        raise HTTPException(status_code=400, detail=f"評価できない手法です: {req.engine}")
    try:
        normalize_warp_method(req.warp_method)
        normalize_thinning_method(req.thinning_method)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    cancel_event = gen_manager.start_readability()
    target_word = finder.evaluate_word(word).get("target_text") or word
    n = len(target_word)
    half_len = (n + 1) // 2
    if req.engine == "skeleton":
        result = _generate_skeleton(req, target_word, cancel_event, include_steps=False)
    else:
        result = _generate_morphology(req, target_word, cancel_event)
    cancelled = {"word": word, "overall_readability": None, "slots": [], "cancelled": True}
    if result.get("cancelled"):
        return cancelled

    slot_evaluations = []
    for i, slot_img in enumerate(_split_slots(result["data"], half_len)):
        if cancel_event.is_set():
            return cancelled
        evaluation = char_recognizer.evaluate_ambigram_slot(slot_img, target_word[i], target_word[n - 1 - i])
        evaluation["slot_index"] = i
        slot_evaluations.append(evaluation)

    harmonic_scores = [e["harmonic_readability"] for e in slot_evaluations if e["harmonic_readability"] is not None]
    return {
        "word": word,
        "target_text": target_word,
        "font_id": result["details"]["selected_font_id"],
        "overall_readability": round(float(np.mean(harmonic_scores)), 4) if harmonic_scores else None,
        "slots": slot_evaluations,
        "model_type": char_recognizer.model_type,
    }


def _mark_generating():
    with gen_manager.generating():
        yield


@app.post("/api/compare-thinning", dependencies=[Depends(_mark_generating)])
def compare_thinning(req: CompareThinningRequest):
    """細線化の方式だけを変えた骨格平均化の完成品を、まとめて生成する"""
    if not req.word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    try:
        normalize_warp_method(req.warp_method)
        for variant in req.variants:
            normalize_thinning_method(variant.thinning_method)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    cancel_event = gen_manager.start_comparison()
    t0 = time.time()
    target_word = finder.evaluate_word(req.word).get("target_text") or req.word
    items = []
    for variant in req.variants:
        result = _generate_skeleton(
            req.model_copy(update=variant.model_dump()), target_word, cancel_event, include_steps=False
        )
        if cancel_event.is_set():
            return {"word": req.word, "cancelled": True, "items": []}
        items.append({"thinning_method": variant.thinning_method, "data": result["data"]})
    logger.info(f"細線化の方式の比較完了: 単語='{req.word}' {len(items)}件 ({time.time() - t0:.3f}s)")
    return {"word": req.word, "cancelled": False, "items": items}


@app.post("/api/generate", dependencies=[Depends(_mark_generating)])
def generate_ambigram(req: GenerateRequest):
    """指定した単語のアンビグラムを本来の表記（漢字・カタカナ・ひらがな）で生成"""
    if not req.word:
        raise HTTPException(status_code=400, detail="単語を指定してください")
    try:
        warp_method = normalize_warp_method(req.warp_method)
        normalize_thinning_method(req.thinning_method)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    cancel_event = gen_manager.start_generation()
    t0 = time.time()
    eval_res = finder.evaluate_word(req.word)
    # 本来の表記（漢字やカタカナ）そのものをアンビグラムの対象とする
    target_word = eval_res.get("target_text") or req.word
    font_id = req.font or "auto"

    logger.info(
        f"アンビグラム生成開始: 単語='{req.word}' (対象表記='{target_word}', 手法='{req.engine}', フォント='{font_id}', シフト={req.custom_offsets})"
    )

    results: dict[str, Any] = {}

    if req.engine in ("vector", "all"):
        if cancel_event.is_set():
            logger.info("  >> 新規割り込みのためベクター合成をスキップ")
            return {"word": req.word, "cancelled": True, "results": {}}
        te = time.time()
        logger.info(f"  [原案: ベクター合成] 実行中 (比率={req.blend_ratio}, ハイライト={req.highlight_mode})...")
        results["vector"] = vector_engine.generate(
            target_word,
            blend_ratio=req.blend_ratio or 0.5,
            stroke_width=req.stroke_width or 0.0,
            highlight_mode=req.highlight_mode or False,
            font_id=font_id,
            custom_offsets=req.custom_offsets,
        )
        logger.info(f"  [原案: ベクター合成] 完了 ({time.time() - te:.3f}s)")

    if req.engine in ("morphology", "all"):
        if cancel_event.is_set():
            logger.info("  >> 新規割り込みのため論理積＋膨張をスキップ")
            return {"word": req.word, "cancelled": True, "results": {}}
        te = time.time()
        logger.info(
            f"  [手法A: 論理積＋膨張] 実行中 (膨張={req.dilation_size}px, 平滑={req.smoothness}px, "
            f"異文字保持={req.diff_blend}, 事前太らせ={req.pre_bold}px, シフト={req.custom_offsets})..."
        )
        results["morphology"] = _generate_morphology(req, target_word, cancel_event)
        logger.info(f"  [手法A: 論理積＋膨張] 完了 ({time.time() - te:.3f}s)")

    if req.engine in ("skeleton", "all"):
        if cancel_event.is_set():
            logger.info("  >> 新規割り込みのため骨格平均化をスキップ")
            return {"word": req.word, "cancelled": True, "results": {}}
        te = time.time()
        logger.info(
            f"  [手法B: 骨格平均化] 実行中 (線幅={req.stroke_thickness}px, "
            f"異文字保持={req.diff_blend}, 事前太らせ={req.pre_bold}px, シフト={req.custom_offsets})..."
        )
        results["skeleton"] = _generate_skeleton(req, target_word, cancel_event)
        logger.info(f"  [手法B: 骨格平均化] 完了 ({time.time() - te:.3f}s)")

    if req.engine in ("bitmap", "all"):
        if cancel_event.is_set():
            return {"word": req.word, "cancelled": True, "results": {}}
        te = time.time()
        logger.info(f"  [手法2: ビットマップ] 実行中 (重み={req.blend_weight}, 閾値={req.threshold_val})...")
        results["bitmap"] = bitmap_engine.generate(
            target_word,
            blend_weight=req.blend_weight or 0.65,
            smoothness=req.smoothness or 7,
            threshold_val=req.threshold_val or 110,
        )
        logger.info(f"  [手法2: ビットマップ] 完了 ({time.time() - te:.3f}s)")

    if req.engine in ("gemini", "all"):
        if cancel_event.is_set():
            return {"word": req.word, "cancelled": True, "results": {}}
        te = time.time()
        logger.info(f"  [手法3: Gemini AI] 実行中...")
        results["gemini"] = gemini_engine.generate(
            target_word,
            api_key=req.api_key,
            style_prompt=req.style_prompt or "minimalist black calligraphy on pure white background, sharp vector aesthetic",
        )
        logger.info(f"  [手法3: Gemini AI] 完了 ({time.time() - te:.3f}s)")

    if cancel_event.is_set():
        return {"word": req.word, "cancelled": True, "results": {}}

    total_elapsed = time.time() - t0
    logger.info(
        f"アンビグラム生成完了: 単語='{req.word}' 生成手法数={len(results)} (総所要時間: {total_elapsed:.3f}s)"
    )

    return {
        "word": req.word,
        "resolved_reading": target_word,
        "selected_font": font_id,
        "results": results
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
