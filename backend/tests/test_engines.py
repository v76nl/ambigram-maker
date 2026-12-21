import numpy as np

from generators import skeleton_engine
from generators.skeleton_engine import SkeletonAmbigramEngine
from generators.morphology_engine import MorphologyAmbigramEngine
from generators.vector_engine import VectorAmbigramEngine
from generators.bitmap_engine import BitmapAmbigramEngine

def test_skeleton_engine_generation():
    """手法B: 骨格平均化エンジンの生成パイプラインを検証"""
    engine = SkeletonAmbigramEngine()
    result = engine.generate("日の目")

    assert result["engine"] == "skeleton"
    assert result["data"].startswith("data:image/png;base64,")
    assert "steps" in result
    assert len(result["steps"]) >= 4
    assert "details" in result
    assert result["details"]["length"] == 3

def test_morphology_engine_generation():
    """手法A: 論理積＋モルフォロジー膨張エンジンの生成パイプラインを検証"""
    engine = MorphologyAmbigramEngine()
    result = engine.generate("日の目")

    assert result["engine"] == "morphology"
    assert result["data"].startswith("data:image/png;base64,")
    assert "steps" in result
    assert len(result["steps"]) >= 4

def test_vector_engine_generation():
    """原案: ベクター幾何合成エンジンの生成パイプラインを検証"""
    engine = VectorAmbigramEngine()
    result = engine.generate("日の目")

    assert result["engine"] == "vector"
    assert result["data"].startswith("<svg") or result["data"].startswith("data:image/")
    assert "steps" in result

def test_bitmap_engine_generation():
    """手法2: ビットマップ最適化エンジンの生成パイプラインを検証"""
    engine = BitmapAmbigramEngine()
    result = engine.generate("日の目")

    assert result["engine"] == "bitmap"
    assert result["data"].startswith("data:image/png;base64,")


def test_skeleton_centerline_threshold():
    """中心線の閾値を省略すると既定値と同じ結果になり、上げると残る線が減る"""
    from generators.skeleton_engine import CENTERLINE_THRESHOLD_DIFF

    engine = SkeletonAmbigramEngine()
    default = engine.generate_slot("長", "寿", size=256, enable_snap=False)
    explicit = engine.generate_slot("長", "寿", size=256, enable_snap=False,
                                    centerline_threshold=CENTERLINE_THRESHOLD_DIFF)
    high = engine.generate_slot("長", "寿", size=256, enable_snap=False, centerline_threshold=0.45)

    assert np.array_equal(default, explicit)
    assert np.count_nonzero(high) < np.count_nonzero(default)


def test_remove_specks_judges_by_centerline_length():
    """太くても中心線が短い点は消し、細くても長い線は残す。すべて短いときは最大の成分を残す"""
    from generators.base import remove_specks

    img = np.zeros((100, 100), dtype=np.uint8)
    line = np.zeros_like(img)
    img[10:13, 10:90] = 255
    line[11, 10:90] = 255
    img[50:64, 50:64] = 255
    line[57, 57] = 255

    cleaned = remove_specks(img, line, 10)
    assert np.count_nonzero(cleaned[:20]) == 240
    assert np.count_nonzero(cleaned[20:]) == 0
    assert np.array_equal(remove_specks(img, line, 0), img)
    assert np.count_nonzero(remove_specks(img, line, 1000)) == 240


def test_skeleton_speck_removal():
    """点の除去は既定で無効。有効にすると点が減り、180度回転対称は保たれる"""
    import cv2
    engine = SkeletonAmbigramEngine()

    def components(img):
        return cv2.connectedComponents((img > 0).astype(np.uint8), connectivity=8)[0] - 1

    default = engine.generate_slot("長", "寿")
    cleaned = engine.generate_slot("長", "寿", speck_size=0.7)
    assert np.array_equal(default, engine.generate_slot("長", "寿", speck_size=0.0))
    assert components(cleaned) < components(default)
    assert not np.any((cleaned > 0) & (default == 0))

    same = engine.generate_slot("曜", "曜", speck_size=0.7)
    assert np.array_equal(same, cv2.rotate(same, cv2.ROTATE_180))


def test_skeleton_reuses_field_without_changing_output():
    """細線化の方式や線幅だけを変えたとき、使い回した距離場からも同じ絵ができる"""
    options = {"warp_method": "tps", "thinning_method": "separated", "stroke_thickness": 17}
    shared = SkeletonAmbigramEngine()
    shared.generate_slot("長", "寿", size=256, return_intermediates=True, warp_method="tps")
    assert len(shared._field_cache) == 1
    reused, steps = shared.generate_slot("長", "寿", size=256, return_intermediates=True, **options)
    assert len(shared._field_cache) == 1
    fresh, fresh_steps = SkeletonAmbigramEngine().generate_slot(
        "長", "寿", size=256, return_intermediates=True, **options
    )
    assert np.array_equal(reused, fresh)
    assert all(np.array_equal(steps[key], fresh_steps[key]) for key in fresh_steps)


def test_brush_angle_tilts_the_brush():
    """135度では筆の長軸が右下がりになり、省略すると以前の右上がりになる"""
    def slope(**options):
        # 中心線を1点だけにして、筆の形そのものを描かせる
        engine = SkeletonAmbigramEngine()
        dot = np.zeros((256, 256), np.uint8)
        dot[128, 128] = 255
        original = skeleton_engine.extract_centerline
        skeleton_engine.extract_centerline = lambda *args, **kwargs: dot.copy()
        try:
            ys, xs = np.nonzero(engine.generate_slot("長", "寿", size=256, stroke_thickness=31, **options))
        finally:
            skeleton_engine.extract_centerline = original
        return np.corrcoef(xs, ys)[0, 1]

    assert slope(brush_angle=135) > 0.3
    assert slope() < -0.3
    assert slope(brush_angle=45) == slope()
