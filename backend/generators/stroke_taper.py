"""中心線を画ごとにたどり、両端へ向けて細くしながら描く"""
from collections import deque

import cv2
import numpy as np

from .thinning import split_at_junctions, zhang_suen_thinning

# 交点をまたいで1本の画とみなす、進む向きのずれの上限 (cos)。約40度まで
STRAIGHT_COS = -0.77
# 端の向きを測るときにたどる画素数
TANGENT_LENGTH = 14
# 強さが最大のときの、端と中央の太さの倍率
END_WIDTH = 0.22
MIDDLE_WIDTH = 1.22
# 細くしていく区間の長さの上限 (線幅に対する倍率)
TAPER_LENGTH = 5
# これより短い画は、痩せて形が崩れないよう、短さに応じて細くする量を抑える (線幅に対する倍率)
FULL_EFFECT_LENGTH = 8
# 交点の中で、たどった道からこれより離れた画素は、別の枝とみなす (px)
BRANCH_GAP = 2
# 細線化でできた1画素単位の揺れをならす幅 (px)
PATH_SMOOTHING = 4.0
WIDTH_SMOOTHING = 12.0


# 隣の画素への移動。上下左右を先に見て、斜めに飛び越えて画素を残すことを減らす
_STEPS = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _route(pixels: set[tuple[int, int]], start: tuple[int, int], goal: tuple[int, int] | None) -> np.ndarray:
    """
    交点の画素を通って start から goal まで進む最短の道 (start は含まない)。道がなければ goal へ直接進む
    goal が None なら、いちばん遠い画素まで進む
    """
    previous = {start: start}
    queue = deque([start])
    while queue and goal not in previous:
        y, x = queue.popleft()
        for dy, dx in _STEPS:
            following = (y + dy, x + dx)
            if following not in previous and (following in pixels or following == goal):
                previous[following] = (y, x)
                queue.append(following)
    if goal is None:
        goal = next(reversed(previous))
    route = [goal]
    while goal in previous and previous[route[-1]] != start and route[-1] != start:
        route.append(previous[route[-1]])
    return np.array(route[::-1], dtype=np.float64)


def _walk(pixels: list[tuple[int, int]]) -> list[np.ndarray]:
    """交点を含まない区間の画素を、端から順に並べる。並べきれない画素が残ったら、別の点列にする"""
    rest = set(pixels)

    def neighbors(p: tuple[int, int]) -> list[tuple[int, int]]:
        return [q for dy, dx in _STEPS if (q := (p[0] + dy, p[1] + dx)) in rest]

    paths = []
    while rest:
        current = min(rest, key=lambda p: (len(neighbors(p)), p))
        path = []
        while True:
            path.append(current)
            rest.discard(current)
            following = neighbors(current)
            if not following:
                break
            current = following[0]
        paths.append(np.array(path, dtype=np.float64))
    return paths


def trace_strokes(centerline: np.ndarray) -> list[np.ndarray]:
    """
    中心線を画ごとの点列 (y, x) に分ける。交点では、まっすぐ続く線どうしを1本の画につなぐ
    """
    line = zhang_suen_thinning(centerline)
    segments, _, junctions, touching = split_at_junctions(line)
    ys, xs = np.nonzero(segments)
    order = np.argsort(segments[ys, xs], kind="stable")
    ys, xs = ys[order], xs[order]
    ids, starts = np.unique(segments[ys, xs], return_index=True)
    paths: dict[int, np.ndarray] = {}
    leftovers: list[np.ndarray] = []
    for segment_id, y, x in zip(ids.tolist(), np.split(ys, starts[1:]), np.split(xs, starts[1:])):
        walked = sorted(_walk(list(zip(y.tolist(), x.tolist()))), key=len, reverse=True)
        paths[segment_id] = walked[0]
        leftovers += walked[1:]

    # 端は (区間の番号, 0: 始点 / 1: 終点) で表す
    # routes: 端から交点の中を進む道。つながる線があればその端まで、なければ交点の中心まで。
    # 接する端が1つだけなら、交点は線の先端なので、いちばん奥まで進む
    routes: dict[tuple[int, int], np.ndarray] = {}
    links: dict[tuple[int, int], tuple[int, int]] = {}
    for junction_id, connected in touching.items():
        pixels = np.argwhere((junctions == junction_id) & (line > 0))
        if not connected:
            leftovers += _walk([tuple(p) for p in pixels.tolist()])
            continue
        center = pixels.mean(axis=0)
        middle = tuple(pixels[np.hypot(*(pixels - center).T).argmin()].tolist())
        inside = {tuple(p) for p in pixels.tolist()}
        ends = []
        for segment_id in sorted(connected):
            path = paths[segment_id]
            near = [
                (float(gap), side)
                for side, tip in enumerate((path[0], path[-1]))
                if (segment_id, side) not in routes and (gap := np.hypot(*(pixels - tip).T).min()) < 1.5
            ]
            # ごく短い区間は両端とも交点に近いので、反対側の交点のために片方の端を残す
            for _, side in sorted(near)[: 1 if len(path) <= 3 else 2]:
                ordered = path if side == 0 else path[::-1]
                direction = ordered[min(TANGENT_LENGTH, len(ordered) - 1)] - center
                ends.append(((segment_id, side), direction / (np.hypot(*direction) + 1e-9)))
        pairs = sorted(
            (float(u @ v), a, b) for i, (a, u) in enumerate(ends) for b, v in ends[i + 1:] if a[0] != b[0]
        )
        for cos, a, b in pairs:
            if cos < STRAIGHT_COS and a not in links and b not in links:
                links[a], links[b] = b, a
        tips = {end: tuple(int(v) for v in paths[end[0]][-end[1]]) for end, _ in ends}
        for end, tip in tips.items():
            routes[end] = _route(inside, tip, tips.get(links.get(end), None if len(tips) == 1 else middle))
        # どの道からも離れた画素は、交点から出た短い枝なので、別の点列として残す
        covered = np.concatenate([routes[end] for end in tips] + [np.array(list(tips.values()))]) if tips else center[None]
        gaps = np.abs(pixels[:, None] - covered[None]).max(axis=2).min(axis=1)
        leftovers += _walk([tuple(p) for p in pixels[gaps > BRANCH_GAP].tolist()])

    strokes = []
    visited: set[int] = set()
    # 片側がどこにもつながらない区間から始めると、画の端から端までを1回でたどれる
    for segment_id in sorted(paths, key=lambda i: ((i, 0) in links) + ((i, 1) in links)):
        if segment_id in visited:
            continue
        end = (segment_id, 1 if (segment_id, 0) in links and (segment_id, 1) not in links else 0)
        parts = [routes[end][::-1]] if end in routes else []
        while True:
            visited.add(end[0])
            parts.append(paths[end[0]] if end[1] == 0 else paths[end[0]][::-1])
            far = (end[0], 1 - end[1])
            if far in routes:
                parts.append(routes[far])
            following = links.get(far)
            if following is None or following[0] in visited:
                break
            end = following
        stroke = np.concatenate(parts)
        repeated = np.concatenate([[False], (np.diff(stroke, axis=0) == 0).all(axis=1)])
        strokes.append(stroke[~repeated])
    return strokes + leftovers


def _smooth(values: np.ndarray, sigma: float) -> np.ndarray:
    """両端の値を保ったまま、点列に沿ってならす"""
    n = min(int(3 * sigma), len(values) - 1)
    if n < 1:
        return values
    kernel = np.exp(-0.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.concatenate([2 * values[0] - values[n:0:-1], values, 2 * values[-1] - values[-2:-n - 2:-1]])
    return np.stack([np.convolve(column, kernel, "valid") for column in padded.T], axis=1)


def _ease(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def draw_tapered_strokes(
    centerline: np.ndarray,
    radius_map: np.ndarray,
    stroke_thickness: float,
    taper: float,
    brush_style: str,
    brush_angle: float,
) -> np.ndarray:
    """
    中心線を画ごとになめらかにたどり、両端を細くして描く (0: 背景, 255: 文字)
    - radius_map: 画素ごとの、筆の基準の半径 (px)
    - taper: 両端を細くする強さ (0〜1)
    - brush_style, brush_angle: SkeletonAmbigramEngine.generate_slot と同じ
    """
    canvas = np.zeros(centerline.shape, dtype=np.uint8)
    height, width = canvas.shape
    fixed = 16  # cv2 の描画関数に渡す、1画素の16分の1単位の座標
    for stroke in trace_strokes(centerline):
        path = _smooth(stroke, PATH_SMOOTHING)
        distance = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
        length = distance[-1]
        t = np.linspace(0.0, length, max(1, int(length * 2)))
        y, x = np.interp(t, distance, path[:, 0]), np.interp(t, distance, path[:, 1])
        rows = np.clip(np.rint(y).astype(int), 0, height - 1)
        columns = np.clip(np.rint(x).astype(int), 0, width - 1)
        radius = _smooth(radius_map[rows, columns].astype(np.float64)[:, None], WIDTH_SMOOTHING)[:, 0]

        reach = max(1e-6, min(length * 0.42, TAPER_LENGTH * stroke_thickness))
        profile = END_WIDTH + (MIDDLE_WIDTH - END_WIDTH) * np.minimum(_ease(t / reach), _ease((length - t) / reach))
        strength = taper * min(1.0, length / (FULL_EFFECT_LENGTH * stroke_thickness))
        radius = np.maximum(1.2, radius * (1 + strength * (profile - 1)))
        for cx, cy, r in zip(np.rint(x * fixed).astype(int), np.rint(y * fixed).astype(int), radius):
            if brush_style == "calligraphic":
                axes = (round(r * 1.5 * fixed), round(max(1.0, r * 0.65) * fixed))
                cv2.ellipse(canvas, (int(cx), int(cy)), axes, -brush_angle, 0, 360, 255, -1, shift=4)
            else:
                cv2.circle(canvas, (int(cx), int(cy)), round(r * fixed), 255, -1, shift=4)
    return canvas
