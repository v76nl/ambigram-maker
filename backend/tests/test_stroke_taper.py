import cv2
import numpy as np
import pytest

from generators.skeleton_engine import SkeletonAmbigramEngine
from generators.stroke_taper import draw_tapered_strokes, trace_strokes


def _draw(line, taper):
    return draw_tapered_strokes(line, np.full(line.shape, 7.0), 15, taper, "uniform", 45)


def _width(img, x):
    return np.count_nonzero(img[:, x])


def test_long_stroke_tapers_at_both_ends():
    line = np.zeros((100, 300), np.uint8)
    line[50, 30:270] = 255
    img = _draw(line, 1.0)
    assert _width(img, 33) < 0.5 * _width(img, 150)
    assert _width(img, 267) < 0.5 * _width(img, 150)
    plain = _draw(line, 0.0)
    assert abs(_width(plain, 33) - _width(plain, 150)) <= 1


def test_short_stroke_keeps_its_width():
    line = np.zeros((100, 100), np.uint8)
    line[50, 40:60] = 255
    assert np.count_nonzero(_draw(line, 1.0)) > 0.75 * np.count_nonzero(_draw(line, 0.0))


def test_crossing_lines_are_traced_as_two_strokes():
    line = np.zeros((200, 200), np.uint8)
    line[100, 20:180] = 255
    line[20:180, 100] = 255
    strokes = trace_strokes(line)
    assert len(strokes) == 2
    assert all(np.hypot(*(s[-1] - s[0])) > 150 for s in strokes)


@pytest.mark.parametrize("word", ["概論", "気の毒"])
@pytest.mark.parametrize("method", ["morphological", "zhang_suen", "separated"])
def test_tracing_covers_the_whole_centerline(word, method):
    """中心線のどの部分も、描かれずに抜け落ちない"""
    engine = SkeletonAmbigramEngine()
    result, steps = engine.generate_slot(
        word[0], word[-1], thinning_method=method, stroke_taper=1.0, return_intermediates=True
    )
    near = cv2.dilate(result, np.ones((13, 13), np.uint8))
    line = steps["step6"] > 0
    assert (near[line] > 0).mean() > 0.995


@pytest.mark.parametrize("word", ["概論", "気毒", "長寿", "最悪"])
def test_traced_points_reach_every_centerline_pixel(word):
    """太さに隠れない、点列そのものの抜け。短い区間や行き止まりの交点で起きやすい"""
    _, steps = SkeletonAmbigramEngine().generate_slot(
        word[0], word[1], thinning_method="separated", return_intermediates=True
    )
    line = steps["step6"]
    traced = np.zeros_like(line)
    ys, xs = np.concatenate(trace_strokes(line)).astype(int).T
    traced[ys, xs] = 255
    assert not np.any((line > 0) & (cv2.dilate(traced, np.ones((5, 5), np.uint8)) == 0))


def test_self_paired_character_stays_symmetric():
    img = SkeletonAmbigramEngine().generate_slot("曜", "曜", thinning_method="separated", stroke_taper=0.7)
    assert np.array_equal(img, cv2.rotate(img, cv2.ROTATE_180))
