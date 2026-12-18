from typing import Optional
import cv2
import numpy as np

THINNING_METHODS = ("morphological", "zhang_suen")
DEFAULT_THINNING_METHOD = "morphological"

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


def extract_centerline(binary_img: np.ndarray, method: str, history: Optional[list] = None) -> np.ndarray:
    """2値化した領域から、指定した方式で中心線を取り出す (0: 背景, 255: 中心線)"""
    if normalize_thinning_method(method) == "zhang_suen":
        return zhang_suen_thinning(binary_img, history)
    return morphological_skeleton(binary_img, history)
