from typing import Optional
import cv2
import numpy as np

THINNING_METHODS = ("morphological", "zhang_suen", "separated")
DEFAULT_THINNING_METHOD = "morphological"

# separated 方式で、弱い線の端を交点から離す長さ (線幅に対する倍率)
DEFAULT_STROKE_GAP = 1.5
# 交点に集まる最も強い線に対し、この比率に満たない線を「弱い線」とする
WEAK_STROKE_RATIO = 0.65
# 交点から出てすぐ行き止まりになる線を除く長さ (線幅に対する倍率)
SPUR_LENGTH = 1.2
# 離したことで生まれた破片を除く長さ (離す長さに対する倍率)
FRAGMENT_LENGTH = 1.1

# 生成工程の表示に使う、細線化の方式ごとの説明
THINNING_STEP_TEXT = {
    "morphological": {
        "title": "中心線の抽出 (モルフォロジー骨格)",
        "description": "領域を外側から1画素ずつ縮めながら、各段階で残る角や出っ張りを集めて中心線にします。線のつながりは保たれないため、交差部が切れたり、線の先が枝分かれしたりします。",
    },
    "zhang_suen": {
        "title": "中心線の抽出 (Zhang-Suen 細線化)",
        "description": "線のつながりを保てる画素だけを外側から順に削り、幅がほぼ1画素の中心線を残します。",
    },
    "separated": {
        "title": "中心線の抽出 (画を離す細線化)",
        "description": "Zhang-Suen 細線化で中心線を取り出したあと、交わる線の強さを距離場の値で比べ、弱いほうの線の端を交点から離します。なめらかな線のまま、画の区切りが見えるようにします。",
    },
}


def normalize_thinning_method(method: Optional[str]) -> str:
    """細線化の方式名を検証する。未指定の場合は従来のモルフォロジー骨格とする"""
    if method is None:
        return DEFAULT_THINNING_METHOD
    if method not in THINNING_METHODS:
        raise ValueError(f"未対応の細線化の方式です: {method}")
    return method


def morphological_skeleton(binary_img: np.ndarray, history: Optional[list] = None) -> np.ndarray:
    """
    モルフォロジー骨格による中心線の抽出
    - history: リストを渡すと、途中経過 (残っている領域, 集まった中心線) を順に追加する
    """
    element = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    temp = binary_img.copy()
    skel = np.zeros(binary_img.shape, np.uint8)
    if history is not None:
        history.append((temp, skel))
    while True:
        eroded = cv2.erode(temp, element)
        opened = cv2.morphologyEx(eroded, cv2.MORPH_OPEN, element)
        skel = cv2.bitwise_or(skel, cv2.subtract(eroded, opened))
        temp = eroded
        if history is not None:
            history.append((temp, skel))
        if cv2.countNonZero(temp) == 0:
            return skel


# 8近傍の重み。上から時計回りに P2, P3, ..., P9 を 1, 2, ..., 128 とする
_NEIGHBOR_WEIGHTS = np.array([[128, 1, 2], [64, 0, 4], [32, 16, 8]], dtype=np.float32)


def _build_deletion_tables() -> list[np.ndarray]:
    """8近傍の並び (0〜255) ごとに、削除できる画素かどうかの表を、2つの副反復について作る"""
    tables = [np.zeros(256, dtype=bool) for _ in range(2)]
    for code in range(256):
        p = [(code >> i) & 1 for i in range(8)]
        transitions = sum(p[i] == 0 and p[(i + 1) % 8] == 1 for i in range(8))
        if not (2 <= sum(p) <= 6 and transitions == 1):
            continue
        p2, p4, p6, p8 = p[0], p[2], p[4], p[6]
        tables[0][code] = p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0
        tables[1][code] = p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0
    return tables


_DELETION_TABLES = _build_deletion_tables()


def zhang_suen_thinning(binary_img: np.ndarray, history: Optional[list] = None) -> np.ndarray:
    """
    Zhang, Suen (1984) の細線化による中心線の抽出
    - history: リストを渡すと、途中経過 (残っている領域, 空の中心線) を順に追加し、最後に完成した中心線を加える
    """
    # 画像の端に接する画素も8近傍を持てるよう、1画素の余白を付けて処理する
    img = np.pad((binary_img > 0).astype(np.uint8), 1)
    blank = np.zeros(binary_img.shape, np.uint8)
    if history is not None:
        history.append((img[1:-1, 1:-1] * 255, blank))
    while True:
        changed = False
        for table in _DELETION_TABLES:
            codes = cv2.filter2D(img, cv2.CV_32F, _NEIGHBOR_WEIGHTS, borderType=cv2.BORDER_CONSTANT)
            removable = table[np.rint(codes).astype(np.uint8)] & (img > 0)
            if removable.any():
                img[removable] = 0
                changed = True
        if not changed:
            break
        if history is not None:
            history.append((img[1:-1, 1:-1] * 255, blank))
    skel = img[1:-1, 1:-1] * 255
    if history is not None:
        history.append((blank, skel))
    return skel


_BLOCK3 = np.ones((3, 3), np.uint8)


def _split_at_junctions(skel: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[int, set[int]]]:
    """
    中心線を交点で区切る
    返り値: (区間の番号, 区間ごとの画素数, 交点の番号, 交点ごとに接する区間の番号)
    """
    line = (skel > 0).astype(np.uint8)
    neighbors = _count_neighbors(line)
    junction = cv2.dilate(((line > 0) & (neighbors >= 3)).astype(np.uint8), _BLOCK3)
    n_junctions, junctions = cv2.connectedComponents(junction, connectivity=8)
    _, segments, stats, _ = cv2.connectedComponentsWithStats(
        ((line > 0) & (junction == 0)).astype(np.uint8), connectivity=8
    )
    touching: dict[int, set[int]] = {i: set() for i in range(1, n_junctions)}
    # 隣り合う画素の組を8方向で調べ、交点と区間の接触を集める
    padded = np.pad(segments, 1)
    ys, xs = np.nonzero(junctions)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            hit = padded[ys + 1 + dy, xs + 1 + dx]
            for junction_id, segment_id in set(zip(junctions[ys, xs][hit > 0].tolist(), hit[hit > 0].tolist())):
                touching[junction_id].add(segment_id)
    return segments, stats[:, cv2.CC_STAT_AREA], junctions, touching


def _count_neighbors(line: np.ndarray) -> np.ndarray:
    kernel = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], dtype=np.uint8)
    return cv2.filter2D(line, -1, kernel, borderType=cv2.BORDER_CONSTANT)


def _remove_spurs(skel: np.ndarray, max_length: float) -> np.ndarray:
    """交点から出て先が行き止まりの短い線を除く。線そのものが消えないよう、交点ごとに2本は残す"""
    segments, sizes, _, touching = _split_at_junctions(skel)
    ends = set(np.unique(segments[(skel > 0) & (_count_neighbors((skel > 0).astype(np.uint8)) <= 1)]).tolist())
    degree: dict[int, int] = {}
    for connected in touching.values():
        for segment_id in connected:
            degree[segment_id] = degree.get(segment_id, 0) + 1
    removed = np.zeros(len(sizes), dtype=bool)
    for connected in touching.values():
        spurs = sorted(
            (i for i in connected if i in ends and degree[i] == 1 and sizes[i] < max_length),
            key=lambda i: (sizes[i], i),
        )
        removed[spurs[: max(0, len(connected) - 2)]] = True
    result = skel.copy()
    result[removed[segments]] = 0
    return zhang_suen_thinning(result)


def separate_strokes(skel: np.ndarray, field: np.ndarray, gap: float, symmetric: bool = False) -> np.ndarray:
    """
    交点に集まる線のうち、弱い線の端を離して画の区切りを作る
    - field: 線の強さとして使う距離場
    - gap: 交点から離す長さ (px)
    - symmetric: 180度回転で重なる文字の組なら True。切る位置を回転対称にする
    """
    if gap <= 0:
        return skel
    segments, sizes, junctions, touching = _split_at_junctions(skel)
    strength = {i: float(np.median(field[segments == i])) for i in range(1, len(sizes))}
    cut = np.zeros(skel.shape, dtype=bool)
    for junction_id, connected in touching.items():
        if not connected:
            continue
        strongest = max(strength[i] for i in connected)
        weak = [i for i in connected if strength[i] < WEAK_STROKE_RATIO * strongest]
        if weak:
            distance = cv2.distanceTransform((junctions != junction_id).astype(np.uint8), cv2.DIST_L2, 5)
            cut |= np.isin(segments, weak) & (distance < gap)
    if symmetric:
        # 細線化の結果は1画素ほど非対称になるため、幅を持たせて回転した位置も切る
        cut |= cv2.rotate(cv2.dilate(cut.astype(np.uint8), np.ones((5, 5), np.uint8)), cv2.ROTATE_180) > 0
        cut &= skel > 0

    result = skel.copy()
    result[cut] = 0
    # 除くのは切り口に接する破片だけにし、もとから離れている点は残す
    _, parts, stats, _ = cv2.connectedComponentsWithStats(result, connectivity=8)
    length = np.hypot(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    fragment = np.zeros(len(stats), dtype=bool)
    fragment[np.unique(parts[cv2.dilate(cut.astype(np.uint8), _BLOCK3) > 0])] = True
    fragment &= length < FRAGMENT_LENGTH * gap
    fragment[0] = False
    result[fragment[parts]] = 0
    return result


def extract_centerline(
    binary_img: np.ndarray,
    method: str,
    history: Optional[list] = None,
    field: Optional[np.ndarray] = None,
    stroke_thickness: float = 15,
    stroke_gap: float = DEFAULT_STROKE_GAP,
    symmetric: bool = False,
) -> np.ndarray:
    """
    2値化した領域から、指定した方式で中心線を取り出す (0: 背景, 255: 中心線)
    - field, stroke_thickness, stroke_gap, symmetric: separated 方式だけが使う
    """
    method = normalize_thinning_method(method)
    if method == "zhang_suen":
        return zhang_suen_thinning(binary_img, history)
    if method == "separated":
        if field is None:
            raise ValueError("separated 方式には距離場が必要です")
        skel = _remove_spurs(zhang_suen_thinning(binary_img, history), SPUR_LENGTH * stroke_thickness)
        skel = separate_strokes(skel, field, stroke_gap * stroke_thickness, symmetric)
        if history is not None:
            history.append((np.zeros_like(skel), skel))
        return skel
    return morphological_skeleton(binary_img, history)
