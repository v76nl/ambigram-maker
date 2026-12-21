"""アンビグラムの生成過程 (手法B: 骨格平均化) をアニメーションの MP4 にする。

各段階を、エンジンと同じ処理を途中の値 t (0→1) で止めながら描く。
output/ に保存した制作時のパラメータを使う。ffmpeg が必要。
usage (リポジトリ直下で):
    uv run --project backend python scripts/make_process_video.py 日曜日 video/nichiyobi-process.mp4
"""
import base64
import io
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

repo = Path(__file__).resolve().parent.parent
WORD = sys.argv[1]
out_path = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(repo / "backend"))

from generators.base import remove_specks  # noqa: E402
from generators.font_manager import font_manager  # noqa: E402
from generators.skeleton_engine import (  # noqa: E402
    LEGACY_BRUSH_ANGLE,
    CENTERLINE_THRESHOLD_DIFF,
    CENTERLINE_THRESHOLD_SAME,
    SkeletonAmbigramEngine,
)
from generators.snap_warper import snap_warper  # noqa: E402
from generators.stroke_taper import draw_tapered_strokes  # noqa: E402
from generators.thinning import DEFAULT_STROKE_GAP, extract_centerline, normalize_thinning_method  # noqa: E402

W, H, FPS = 1920, 1080, 30
BG = (250, 250, 249)
INK = (24, 24, 27)
SUB = (113, 113, 122)
ACCENT = (37, 99, 235)
LINE = (228, 228, 231)
UI_FONT = str(repo / "backend/fonts/BIZUDPGothic-Bold.ttf")
SIZE = 512
PAD = int(SIZE * 0.15)

# ---------------------------------------------------------------- 制作時のパラメータ
saved = json.loads((repo / f"output/ambigram_{WORD}_skeleton_parameters.json").read_text(encoding="utf-8"))["reproducibility"]
sp = saved["parameters"]
FONT_ID = saved["font"]["id"]
FONT_NAME = saved["font"]["name"]
OFFSETS = [tuple(o) for o in saved["alignment"]["offsets"]]
STROKE = sp["stroke_thickness"]
DIFF_BLEND = sp["diff_blend"]
PRE_BOLD = sp["pre_bold"]
BRUSH_STYLE = sp["brush_style"]
BRUSH_ANGLE = sp.get("brush_angle") or LEGACY_BRUSH_ANGLE
STROKE_TAPER = sp.get("stroke_taper", 0.0)
SNAP = sp.get("snap_strength", 0.75) if sp.get("enable_snap", True) else 0.0
SPECK_SIZE = sp.get("speck_size", 0.0)
THINNING_METHOD = normalize_thinning_method(sp.get("thinning_method"))
STROKE_GAP = sp.get("stroke_gap", DEFAULT_STROKE_GAP)
font_path = font_manager.get_font_path(FONT_ID)
engine = SkeletonAmbigramEngine()
N = len(WORD)
HALF = (N + 1) // 2


def glyph(c):
    return engine.render_glyph_bitmap(c, size=SIZE, font_path=font_path)


def translate(img, dx, dy):
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, M, (SIZE, SIZE))


# ---------------------------------------------------------------- スロットごとの下ごしらえ
class Slot:
    def __init__(self, i):
        self.c1, self.c2 = WORD[i], WORD[N - 1 - i]
        self.a0 = glyph(self.c1)
        self.b0 = cv2.rotate(glyph(self.c2), cv2.ROTATE_180)
        dx, dy = OFFSETS[i] if i < len(OFFSETS) else (0, 0)
        self.sx, self.sy = dx * SIZE / 128.0, dy * SIZE / 128.0
        self.a1 = self.shifted(1.0)[0]
        self.b1 = self.shifted(1.0)[1]
        kw = PRE_BOLD * 2 + 1
        kh = max(3, (PRE_BOLD * 2 + 1) // 2 * 2 + 1)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kw, kh))
        self.a2, self.b2 = cv2.dilate(self.a1, k), cv2.dilate(self.b1, k)
        # 太らせを連続的に見せるため、文字からの距離を持っておく
        self.dist_a = cv2.distanceTransform((self.a1 <= 30).astype(np.uint8), cv2.DIST_L2, 5)
        self.dist_b = cv2.distanceTransform((self.b1 <= 30).astype(np.uint8), cv2.DIST_L2, 5)
        # 薄板スプラインの変位は引き寄せの強さに比例するので、強さ 1 倍の変位を t 倍して途中を描く
        if SNAP > 0:
            self.fields = snap_warper.compute_tps_displacement_fields(
                self.a1, self.b1, max_distance=40, snap_strength=SNAP
            )
        else:
            self.fields = None
        self.a3, self.b3 = self.warped(1.0)
        d1 = cv2.distanceTransform((self.a3 > 0).astype(np.uint8), cv2.DIST_L2, 5)
        d2 = cv2.distanceTransform((self.b3 > 0).astype(np.uint8), cv2.DIST_L2, 5)
        harmonic = (2.0 * d1 * d2) / (d1 + d2 + 1e-5)
        if self.c1 == self.c2:
            comb, ratio = harmonic, CENTERLINE_THRESHOLD_SAME
        else:
            comb, ratio = harmonic + float(DIFF_BLEND) * np.maximum(d1, d2), CENTERLINE_THRESHOLD_DIFF
        mx = comb.max()
        self.field = np.clip(comb / mx * 255, 0, 255).astype(np.uint8) if mx > 0 else np.zeros_like(self.a0)
        _, self.region = cv2.threshold(self.field, int(255 * ratio), 255, cv2.THRESH_BINARY)
        # 細線化の途中経過 (削られていく領域と、たまっていく中心線)
        self.thin_steps = []
        skel = extract_centerline(
            self.region, THINNING_METHOD, history=self.thin_steps, field=self.field,
            stroke_thickness=STROKE, stroke_gap=STROKE_GAP, symmetric=(self.c1 == self.c2),
        )
        self.skel = skel
        common = cv2.bitwise_and(self.a1, self.b1)
        dc = cv2.distanceTransform(common, cv2.DIST_L2, 5)
        self.max_dc = dc.max()
        self.dc = dc / self.max_dc if self.max_dc > 0 else dc
        nbr = cv2.filter2D((skel > 0).astype(np.uint8), -1, np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.uint8))
        self.pts = [(y, x, self.brush_r(y, x, nbr)) for y, x in np.argwhere(skel > 0)]

    def shifted(self, t):
        a = translate(self.a0, -self.sx / 2 * t, -self.sy / 2 * t) if t else self.a0
        b = translate(self.b0, self.sx / 2 * t, self.sy / 2 * t) if t else self.b0
        return a, b

    def bold(self, t):
        if t >= 1:
            return self.a2, self.b2
        r = PRE_BOLD * t
        a = np.where(self.dist_a <= r, 255, 0).astype(np.uint8)
        b = np.where(self.dist_b <= r, 255, 0).astype(np.uint8)
        return np.maximum(a, self.a1), np.maximum(b, self.b1)

    def warped(self, t):
        if self.fields is None or self.fields[4] == 0 or t <= 0:
            return self.a2, self.b2
        dx1, dy1, dx2, dy2, _ = self.fields
        gy, gx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
        a = cv2.remap(self.a2, gx + dx1 * t, gy + dy1 * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        b = cv2.remap(self.b2, gx + dx2 * t, gy + dy2 * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        return a, b

    def brush_r(self, y, x, nbr):
        base = max(2, STROKE // 2)
        m = float(self.dc[y, x]) if self.max_dc > 0 else 0.5
        r = base * (0.65 + 0.70 * m)
        if nbr[y, x] <= 1:
            r *= 0.75
        return max(2, int(round(r)))

    def brushed(self, t):
        canvas = np.zeros((SIZE, SIZE), np.uint8)
        if STROKE_TAPER > 0:
            common = self.dc if self.max_dc > 0 else 0.5
            radius = max(2, STROKE // 2) * (0.65 + 0.70 * common) * np.ones((SIZE, SIZE))
            canvas = draw_tapered_strokes(self.skel, radius * t, STROKE, STROKE_TAPER, BRUSH_STYLE, BRUSH_ANGLE)
        for y, x, r in [] if STROKE_TAPER > 0 else self.pts:
            if BRUSH_STYLE != "calligraphic":
                cv2.circle(canvas, (int(x), int(y)), r if t >= 1 else max(1, int(round(r * t))), 255, -1)
                continue
            if t >= 1:
                ax = (max(3, int(round(r * 1.5))), max(2, int(round(r * 0.65))))
            else:
                ax = (max(1, int(round(r * 1.5 * t))), max(1, int(round(r * 0.65 * t))))
            cv2.ellipse(canvas, (int(x), int(y)), ax, -BRUSH_ANGLE, 0, 360, 255, -1)
        _, res = cv2.threshold(cv2.GaussianBlur(canvas, (5, 5), 0), 110, 255, cv2.THRESH_BINARY)
        if t < 1:
            res = np.maximum(res, self.skel)
        if self.c1 == self.c2:
            res = cv2.bitwise_or(res, cv2.rotate(res, cv2.ROTATE_180))
        if t >= 1:
            line = self.skel
            if self.c1 == self.c2:
                line = cv2.bitwise_or(line, cv2.rotate(line, cv2.ROTATE_180))
            res = remove_specks(res, line, SPECK_SIZE * STROKE)
        return res


slots = [Slot(i) for i in range(HALF)]

# ---------------------------------------------------------------- 色付け
WHITE = np.array([255, 255, 255], np.uint8)


def bicolor(a, b):
    out = np.full((SIZE, SIZE, 3), 255, np.uint8)
    p1, p2 = a > 30, b > 30
    out[p1 & p2] = (24, 24, 27)
    out[p1 & ~p2] = (37, 99, 235)
    out[~p1 & p2] = (225, 59, 25)
    return out


def ink(mask, color=(17, 17, 17)):
    out = np.full(mask.shape + (3,), 255, np.uint8)
    out[mask > 0] = color
    return out


def heat(u8):
    return cv2.cvtColor(cv2.applyColorMap(u8, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)


def row_pairs(fn):
    """fn(slot) -> (青, 赤) の組。後半のスロットは前半を180度回し、青と赤を入れ替えて描く"""
    tiles = [None] * N
    for i, s in enumerate(slots):
        a, b = fn(s)
        tiles[i] = bicolor(a, b)
        if i != N - 1 - i:
            tiles[N - 1 - i] = bicolor(cv2.rotate(b, cv2.ROTATE_180), cv2.rotate(a, cv2.ROTATE_180))
    return pad_row(np.hstack(tiles))


def row_single(fn):
    """fn(slot) -> RGB タイル。後半は前半の180度回転"""
    tiles = [None] * N
    for i, s in enumerate(slots):
        tile = fn(s)
        tiles[i] = tile
        if i != N - 1 - i:
            tiles[N - 1 - i] = cv2.rotate(tile, cv2.ROTATE_180)
    return pad_row(np.hstack(tiles))


def pad_row(rgb):
    return cv2.copyMakeBorder(rgb, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=(255, 255, 255))


ROW_W, ROW_H = N * SIZE + 2 * PAD, SIZE + 2 * PAD


# ---------------------------------------------------------------- 各段階の絵 (t: 0→1)
def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def scene_word(t):
    return pad_row(np.hstack([ink(glyph(c)) for c in WORD]))


UPRIGHT = [glyph(c) for c in WORD]
BIG = int(SIZE * 1.5)


def scene_flip(t):
    """単語の写し(赤)の各文字が、180度回りながら反対側のスロットへ移る"""
    e = ease(t)
    blue = np.zeros((ROW_H, ROW_W), np.uint8)
    red = np.zeros((ROW_H, ROW_W), np.uint8)
    off = (BIG - SIZE) // 2
    for j, g in enumerate(UPRIGHT):
        blue[PAD:PAD + SIZE, PAD + j * SIZE:PAD + (j + 1) * SIZE] = g
        big = np.zeros((BIG, BIG), np.uint8)
        big[off:off + SIZE, off:off + SIZE] = g
        M = cv2.getRotationMatrix2D((BIG / 2 - 0.5, BIG / 2 - 0.5), -180 * e, 1.0)
        rot = cv2.warpAffine(big, M, (BIG, BIG))
        cx = PAD + SIZE * (j + (N - 1 - 2 * j) * e) + SIZE / 2
        x0, y0 = int(round(cx - BIG / 2)), PAD + SIZE // 2 - BIG // 2
        # 行の外へはみ出す部分は切り落とす
        sx0, sy0 = max(0, -x0), max(0, -y0)
        dx0, dy0 = max(0, x0), max(0, y0)
        w = min(BIG - sx0, ROW_W - dx0)
        h = min(BIG - sy0, ROW_H - dy0)
        red[dy0:dy0 + h, dx0:dx0 + w] = np.maximum(red[dy0:dy0 + h, dx0:dx0 + w], rot[sy0:sy0 + h, sx0:sx0 + w])
    if t >= 1:
        return row_pairs(lambda s: (s.a0, s.b0))
    out = np.full((ROW_H, ROW_W, 3), 255, np.uint8)
    p1, p2 = blue > 30, red > 30
    out[p1 & p2] = (24, 24, 27)
    out[p1 & ~p2] = (37, 99, 235)
    out[~p1 & p2] = (225, 59, 25)
    return out


def scene_shift(t):
    return row_pairs(lambda s: s.shifted(ease(t)))


def scene_bold(t):
    return row_pairs(lambda s: s.bold(ease(t)))


def scene_warp(t):
    return row_pairs(lambda s: s.warped(ease(t)))


def scene_field(t):
    """距離場の値が高い (両方の線の中心に近い) 画素から順に光らせる"""
    e = ease(t)

    def tile(s):
        base = bicolor(s.a3, s.b3).astype(np.float32)
        dark = heat(np.zeros_like(s.field)).astype(np.float32)
        under = base * (1 - e) + dark * e
        lit = s.field >= 255 * (1 - e) - 1
        out = under.copy()
        out[lit] = heat(s.field)[lit]
        return out.astype(np.uint8)

    return row_single(tile)


def scene_thin(t):
    """前半: 閾値より暗いところを消す。後半: 外側から1画素ずつ削り、中心線を残す"""
    def tile(s):
        if t < 0.3:
            e = ease(t / 0.3)
            h = heat(s.field).astype(np.float32)
            target = ink(s.region, (190, 190, 196)).astype(np.float32)
            return (h * (1 - e) + target * e).astype(np.uint8)
        e = (t - 0.3) / 0.7
        k = min(len(s.thin_steps) - 1, int(round(e * (len(s.thin_steps) - 1))))
        temp, skel = s.thin_steps[k]
        out = ink(temp, (190, 190, 196))
        out[skel > 0] = (17, 17, 17)
        return out

    return row_single(tile)


def scene_brush(t):
    return row_single(lambda s: ink(s.brushed(ease(t))))


# ---------------------------------------------------------------- 画面の組み立て
def font(size):
    return ImageFont.truetype(UI_FONT, size)


STEPS = [
    ("元の単語", f"「{WORD}」を、そのまま並べる", scene_word, 0),
    ("正反配置", "単語を180度回した写し(赤)を、元の単語(青)に重ねる。黒は両方が重なる部分", scene_flip, 1),
    ("最適シフト", "重なりが最も大きくなるよう、青と赤を逆向きに少しずらす", scene_shift, 2),
    ("事前太らせ", "線を太らせて、近くにある線どうしの隙間を縮める", scene_bold, 3),
    ("近い線の引き寄せ", "近くにある線どうしを、薄板スプライン変形で互いの方へ引き寄せる", scene_warp, 4),
    ("調和平均距離場", "両方の文字の線の中心に同時に近い画素ほど明るくなる", scene_field, 5),
    ("中心線の抽出", "明るい領域だけを残し、外側から削って、真ん中を通る線を取り出す", scene_thin, 6),
    ("筆文字で再描画", "中心線を、筆のような太さの変化をつけて描き直す", scene_brush, 7),
]
TOTAL = 7

IMG_BOX = (W - 240, H - 360)
IMG_SCALE = min(IMG_BOX[0] / ROW_W, IMG_BOX[1] / ROW_H)
DISP = (round(ROW_W * IMG_SCALE), round(ROW_H * IMG_SCALE))
IMG_C = (W // 2, 310 + (H - 350) // 2)


def header(f, label, title, desc, n):
    d = ImageDraw.Draw(f)
    bar_w = (W - 240) / TOTAL
    for i in range(TOTAL):
        x0 = 120 + i * bar_w
        d.rectangle([x0 + 4, 60, x0 + bar_w - 4, 66], fill=ACCENT if i < n else LINE)
    d.text((120, 90), label, font=font(34), fill=ACCENT)
    d.text((120, 140), title, font=font(64), fill=INK)
    d.text((120, 232), desc, font=font(34), fill=SUB)


def footer(f):
    ImageDraw.Draw(f).text((W - 120, H - 50), f"「{WORD}」 / {FONT_NAME}", font=font(26), fill=SUB, anchor="rs")


def compose(step_idx, row_rgb):
    title, desc, _, n = STEPS[step_idx]
    label = "準備" if n == 0 else f"STEP {n} / {TOTAL}"
    f = Image.new("RGB", (W, H), BG)
    header(f, label, title, desc, n)
    pic = Image.fromarray(row_rgb).resize(DISP, Image.LANCZOS)
    x, y = IMG_C[0] - DISP[0] // 2, IMG_C[1] - DISP[1] // 2
    f.paste(pic, (x, y))
    ImageDraw.Draw(f).rectangle([x - 1, y - 1, x + DISP[0], y + DISP[1]], outline=LINE, width=2)
    footer(f)
    return f


def title_frame():
    f = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(f)
    d.text((W // 2, 380), f"「{WORD}」", font=font(180), fill=INK, anchor="mm")
    d.text((W // 2, 600), "180度回しても読めるアンビグラムの生成過程", font=font(52), fill=INK, anchor="mm")
    d.text((W // 2, 690), f"手法B: 骨格平均化 / フォント: {FONT_NAME}", font=font(34), fill=SUB, anchor="mm")
    return f


# ---------------------------------------------------------------- 完成と回転
final_row = scene_brush(1.0)
FINAL_PIC = Image.fromarray(final_row).resize(DISP, Image.LANCZOS)
# 回転中は見出しを消し、画面全体に収まる一定の倍率で回す (角度ごとに倍率を変えない)
ROT_BOX = (W - 160, H - 160)
ROT_SCALE = min(1.0, min(ROT_BOX) / math.hypot(*DISP))


def final_frame(angle, z, header_alpha):
    """z: 0=通常の配置, 1=回転用 (縮小して画面中央)"""
    f = Image.new("RGB", (W, H), BG)
    if header_alpha > 0:
        layer = Image.new("RGB", (W, H), BG)
        header(layer, "完成", f"180度回しても「{WORD}」", "", TOTAL + 1)
        footer(layer)
        f = Image.blend(f, layer, header_alpha)
    s = 1 + (ROT_SCALE - 1) * z
    cx = IMG_C[0]
    cy = IMG_C[1] + (H // 2 - IMG_C[1]) * z
    pic = FINAL_PIC.resize((round(DISP[0] * s), round(DISP[1] * s)), Image.LANCZOS).convert("RGBA")
    rot = pic.rotate(-angle, resample=Image.BICUBIC, expand=True, fillcolor=(0, 0, 0, 0))
    base = f.convert("RGBA")
    base.alpha_composite(rot, (round(cx - rot.width / 2), round(cy - rot.height / 2)))
    return base.convert("RGB")


# ---------------------------------------------------------------- 書き出し
proc = subprocess.Popen(
    [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart",
        str(out_path),
    ],
    stdin=subprocess.PIPE,
)


def put(img):
    proc.stdin.write(np.asarray(img, dtype=np.uint8).tobytes())


def hold(img, sec):
    for _ in range(round(sec * FPS)):
        put(img)


def fade(a, b, sec=0.4):
    k = round(sec * FPS)
    for i in range(1, k + 1):
        put(Image.blend(a, b, ease(i / k)))


def animate(fn, sec):
    k = round(sec * FPS)
    for i in range(k + 1):
        yield fn(i / k)


ANIM_SEC = {0: 0, 1: 2.4, 2: 1.6, 3: 1.8, 4: 2.2, 5: 2.4, 6: 3.2, 7: 2.2}

prev = title_frame()
hold(prev, 2.0)
for idx, (_, _, fn, n) in enumerate(STEPS):
    start = compose(idx, fn(0.0))
    fade(prev, start, 0.5)
    if ANIM_SEC[n]:
        hold(start, 0.5)
        last = None
        for row in animate(fn, ANIM_SEC[n]):
            last = compose(idx, row)
            put(last)
    else:
        last = start
    hold(last, 1.3)
    prev = last
    print("step", n, "done", flush=True)

# 完成: 見出しを差し替え → 縮めて中央へ → 180度回す → 戻す、を2回
f0 = final_frame(0, 0, 1)
fade(prev, f0, 0.5)
hold(f0, 1.2)
for target in (180, 360):
    start_angle = target - 180
    for i in range(1, 16):
        e = ease(i / 15)
        put(final_frame(start_angle, e, 1 - e))
    k = round(2.4 * FPS)
    for i in range(1, k + 1):
        put(final_frame(start_angle + 180 * ease(i / k), 1, 0))
    for i in range(1, 16):
        e = ease(i / 15)
        put(final_frame(target, 1 - e, e))
    hold(final_frame(target, 0, 1), 1.8)

proc.stdin.close()
proc.wait()

# 検算: 最後の絵がエンジンの出力と一致するか
res = engine.generate(
    WORD, font_id=FONT_ID, custom_offsets=[list(o) for o in OFFSETS], stroke_thickness=STROKE,
    diff_blend=DIFF_BLEND, pre_bold=PRE_BOLD, brush_style=BRUSH_STYLE, brush_angle=BRUSH_ANGLE, stroke_taper=STROKE_TAPER,
    stroke_modulation=sp["stroke_modulation"], snap_strength=SNAP, warp_method="tps", centerline_threshold=None,
    speck_size=SPECK_SIZE, thinning_method=THINNING_METHOD, stroke_gap=STROKE_GAP,
)
eng = np.array(Image.open(io.BytesIO(base64.b64decode(res["data"].split(",", 1)[1]))).convert("L")) < 128
mine = final_row[:, :, 0] < 128
print("shape", eng.shape, mine.shape, "mismatch px", int((eng != mine).sum()) if eng.shape == mine.shape else "n/a")
print("rot scale", round(ROT_SCALE, 3), "->", out_path)
