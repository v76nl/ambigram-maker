import cv2
import numpy as np
import pytest

from generators.skeleton_engine import SkeletonAmbigramEngine
from generators.thinning import extract_centerline, normalize_thinning_method, separate_strokes


def _parts(img):
    return cv2.connectedComponents((img > 0).astype(np.uint8), connectivity=8)[0] - 1


def _ends(skeleton):
    kernel = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], dtype=np.uint8)
    binary = (skeleton > 0).astype(np.uint8)
    neighbors = cv2.filter2D(binary, -1, kernel, borderType=cv2.BORDER_CONSTANT)
    return int(((neighbors <= 1) & (binary > 0)).sum())


def test_zhang_suen_does_not_branch_at_bar_ends():
    """四角い棒は、従来方式では両端がY字に分かれ、Zhang-Suen では1本の線になる"""
    bar = np.zeros((60, 200), dtype=np.uint8)
    bar[20:40, 20:180] = 255

    assert _ends(extract_centerline(bar, "morphological")) == 4
    thin = extract_centerline(bar, "zhang_suen")
    assert _ends(thin) == 2
    assert _parts(thin) == 1
    assert np.all(bar[thin > 0] > 0)


def test_zhang_suen_keeps_connectivity():
    """交差する線と、画像の端に接する線でも、つながりの数が変わらない"""
    img = np.zeros((120, 120), dtype=np.uint8)
    img[:, 50:65] = 255
    img[40:52, :] = 255
    img[100:110, 80:110] = 255

    assert _parts(extract_centerline(img, "zhang_suen")) == _parts(img) == 2


def test_history_ends_with_the_centerline():
    img = np.zeros((40, 80), dtype=np.uint8)
    img[10:30, 10:70] = 255
    for method in ("morphological", "zhang_suen"):
        history = []
        result = extract_centerline(img, method, history)
        assert np.array_equal(history[0][0], img)
        assert np.array_equal(history[-1][1], result)
        assert not history[-1][0].any()


def test_thinning_method_defaults_to_previous_behavior():
    assert normalize_thinning_method(None) == "morphological"
    with pytest.raises(ValueError):
        normalize_thinning_method("unknown")

    engine = SkeletonAmbigramEngine()
    default = engine.generate_slot("長", "寿")
    assert np.array_equal(default, engine.generate_slot("長", "寿", thinning_method="morphological"))
    assert _parts(engine.generate_slot("長", "寿", thinning_method="zhang_suen")) < _parts(default)


def test_steps_show_binarized_region_before_centerline():
    result = SkeletonAmbigramEngine().generate("長寿", thinning_method="zhang_suen")
    steps = result["steps"]
    assert [s["step"] for s in steps] == list(range(1, 9))
    assert steps[5]["title"] == "2値化"
    assert "Zhang-Suen" in steps[6]["title"]
    assert result["details"]["thinning_method"] == "zhang_suen"


def test_separated_method_detaches_weak_bar_and_keeps_it():
    """太い縦線につながる細い横線は、消えずに縦線から離れる"""
    img = np.zeros((200, 200), np.uint8)
    img[20:180, 40:64] = 255
    img[95:105, 60:170] = 255
    field = cv2.distanceTransform(img, cv2.DIST_L2, 5)

    assert _parts(extract_centerline(img, "zhang_suen")) == 1
    separated = extract_centerline(img, "separated", field=field)
    assert _parts(separated) == 2
    assert (separated[:, 110:160] > 0).any()
    # 離す量が 0 なら切らない
    assert _parts(extract_centerline(img, "separated", field=field, stroke_gap=0.0)) == 1


def test_separate_strokes_keeps_dots_that_were_already_apart():
    skel = np.zeros((200, 200), np.uint8)
    skel[20:180, 50] = 255
    skel[100, 50:170] = 255
    skel[30:34, 150] = 255
    field = np.full(skel.shape, 1.0, np.float32)
    field[:, 50] = 10.0
    assert (separate_strokes(skel, field, gap=22)[30:34, 150] > 0).all()


def test_separated_method_is_symmetric_and_adjustable():
    engine = SkeletonAmbigramEngine()
    same = engine.generate_slot("曜", "曜", thinning_method="separated")
    assert np.array_equal(same, cv2.rotate(same, cv2.ROTATE_180))
    none = engine.generate_slot("長", "寿", thinning_method="separated", stroke_gap=0.0)
    wide = engine.generate_slot("長", "寿", thinning_method="separated", stroke_gap=1.5)
    assert _parts(wide) > _parts(none)


def test_generate_records_stroke_gap():
    details = SkeletonAmbigramEngine().generate("長寿", thinning_method="separated", stroke_gap=0.8)["details"]
    assert (details["thinning_method"], details["stroke_gap"]) == ("separated", 0.8)
