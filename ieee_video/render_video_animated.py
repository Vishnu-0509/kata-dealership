import json
import math
import os
import re
import subprocess
import sys
import cv2
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

W, H = 1920, 1080
FPS = 30
PRE_PAD = 0.35
POST_PAD = 0.55
TRANS_DUR = 0.50

# IEEE Color Palette
NAVY = (0, 59, 113)
NAVY_DARK = (0, 38, 77)
BLUE = (0, 114, 206)
BLUE_LIGHT = (232, 243, 253)
TEAL = (13, 148, 136)
TEAL_LIGHT = (230, 247, 245)
AMBER = (217, 83, 30)
AMBER_LIGHT = (254, 242, 236)
RED_CORAL = (190, 49, 68)
RED_LIGHT = (253, 237, 239)
BG = (246, 248, 252)
WHITE = (255, 255, 255)
BORDER = (203, 213, 225)
TEXT_DARK = (15, 23, 42)
TEXT_BODY = (51, 65, 85)
TEXT_MUTED = (100, 116, 139)

FONT_DIR = r"C:\Windows\Fonts"
def load_font(name, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)

F_TITLE_HERO = load_font("segoeuib.ttf", 42)
F_HDR = load_font("segoeuib.ttf", 34)
F_HDR_SMALL = load_font("segoeuib.ttf", 20)
F_CARD_TITLE = load_font("segoeuib.ttf", 26)
F_BODY = load_font("segoeui.ttf", 22)
F_BODY_B = load_font("segoeuib.ttf", 22)
F_SMALL = load_font("segoeui.ttf", 19)
F_SMALL_B = load_font("segoeuib.ttf", 19)
F_TINY = load_font("segoeui.ttf", 16)
F_MONO = load_font("consolab.ttf", 20)
F_MONO_LG = load_font("consolab.ttf", 25)
F_MONO_SM = load_font("consola.ttf", 17)
F_BIG_STAT = load_font("segoeuib.ttf", 46)


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return 3 * t * t - 2 * t * t * t


def draw_rounded_rect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def draw_wrapped_text(draw, xy, text, font, fill, max_width, line_spacing=8):
    x, y = xy
    for line in wrap_text(draw, text, font, max_width):
        draw.text((x, y), line, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), "Ag", font=font)
        y += (bbox[3] - bbox[1]) + line_spacing
    return y


def make_chrome_base(slide_num, total_slides, slide_title):
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 104], fill=NAVY + (255,))
    d.rectangle([0, 98, W, 104], fill=BLUE + (255,))
    draw_rounded_rect(d, [48, 22, 235, 80], radius=8, fill=BLUE + (255,))
    d.text((66, 36), "IEEE ACCESS", font=F_HDR_SMALL, fill=WHITE + (255,))
    d.text((260, 31), slide_title, font=F_HDR, fill=WHITE + (255,))

    pill_text = f"Slide {slide_num} / {total_slides}"
    draw_rounded_rect(d, [W - 210, 28, W - 48, 76], radius=22, fill=NAVY_DARK + (255,), outline=(70, 130, 190, 255), width=2)
    bbox = d.textbbox((0, 0), pill_text, font=F_HDR_SMALL)
    tw = bbox[2] - bbox[0]
    d.text((W - 129 - tw // 2, 39), pill_text, font=F_HDR_SMALL, fill=WHITE + (255,))

    d.rectangle([0, H - 52, W, H], fill=(238, 242, 248, 255))
    d.line([0, H - 52, W, H - 52], fill=BORDER + (255,), width=1)
    d.text((48, H - 38), "Reddy et al.  |  Explainable & Uncertainty-Aware Hierarchical Fuzzy Inference Framework (T1 vs. IT2)", font=F_TINY, fill=TEXT_MUTED + (255,))
    d.text((W - 385, H - 38), "github.com/krishnayerasi/faculty-it2-fis", font=F_TINY, fill=NAVY + (255,))
    return np.array(img.convert("RGB"), dtype=np.uint8)


class Patch:
    """Cropped RGBA patch for ultra-fast animated slide/fade placement."""
    def __init__(self, pil_rgba, x, y):
        arr = np.array(pil_rgba, dtype=np.uint8)
        self.rgb = arr[:, :, :3].copy()
        self.alpha = (arr[:, :, 3:4].astype(np.float32) / 255.0)
        self.x = int(x)
        self.y = int(y)
        self.h, self.w = self.rgb.shape[:2]

    def composite(self, dst, dx=0, dy=0, opacity=1.0):
        if opacity <= 0.005:
            return
        px = int(round(self.x + dx))
        py = int(round(self.y + dy))
        x0 = max(0, px)
        y0 = max(0, py)
        x1 = min(W, px + self.w)
        y1 = min(H, py + self.h)
        if x0 >= x1 or y0 >= y1:
            return
        sx0, sy0 = x0 - px, y0 - py
        sx1, sy1 = sx0 + (x1 - x0), sy0 + (y1 - y0)
        a = self.alpha[sy0:sy1, sx0:sx1] * opacity
        roi = dst[y0:y1, x0:x1].astype(np.float32)
        src = self.rgb[sy0:sy1, sx0:sx1].astype(np.float32)
        dst[y0:y1, x0:x1] = (roi * (1.0 - a) + src * a).astype(np.uint8)


def reveal_patch(dst, patch, frac, s_f, e_f, dy_start=32, dx_start=0):
    if frac <= s_f:
        return
    if frac >= e_f:
        patch.composite(dst, 0, 0, 1.0)
    else:
        t = ease_out((frac - s_f) / max(1e-4, e_f - s_f))
        patch.composite(dst, dx=dx_start * (1.0 - t), dy=dy_start * (1.0 - t), opacity=t)


def render_cached_patches(base_rgb, cache, items, frac, chart_key=None):
    """Fast-path: cache fully settled/hidden patch combinations; animate only active transitions."""
    state = []
    animating = False
    for i, (patch, s_f, e_f, dx, dy) in enumerate(items):
        if frac <= s_f:
            state.append(0)
        elif frac >= e_f:
            state.append(1)
        else:
            animating = True
            state.append(round((frac - s_f) / max(1e-4, e_f - s_f), 3))
    key = (chart_key, tuple(state))
    if not animating and key in cache:
        return cache[key].copy()
    frame = base_rgb.copy()
    for st, (patch, s_f, e_f, dx, dy) in zip(state, items):
        if st == 1:
            patch.composite(frame, 0, 0, 1.0)
        elif st != 0:
            t = ease_out(st)
            patch.composite(frame, dx=dx * (1.0 - t), dy=dy * (1.0 - t), opacity=t)
    if not animating:
        if len(cache) > 40:
            cache.clear()
        cache[key] = frame.copy()
    return frame


def draw_pulse_along_path(dst, points, progress, color_rgb=(0, 180, 216), radius=9):
    """Draw a glowing data-flow pulse traveling along a polyline."""
    if len(points) < 2:
        return
    seg_lens = [math.hypot(points[i+1][0]-points[i][0], points[i+1][1]-points[i][1]) for i in range(len(points)-1)]
    total = sum(seg_lens)
    if total <= 0:
        return
    target = (progress % 1.0) * total
    acc = 0.0
    cx, cy = points[0]
    for i, sl in enumerate(seg_lens):
        if acc + sl >= target:
            u = (target - acc) / max(1e-6, sl)
            cx = int(round(points[i][0] + u * (points[i+1][0] - points[i][0])))
            cy = int(round(points[i][1] + u * (points[i+1][1] - points[i][1])))
            break
        acc += sl
    cv2.circle(dst, (cx, cy), radius + 6, color_rgb, -1, lineType=cv2.LINE_AA)
    cv2.circle(dst, (cx, cy), radius, (255, 255, 255), -1, lineType=cv2.LINE_AA)
    cv2.circle(dst, (cx, cy), radius - 3, color_rgb, -1, lineType=cv2.LINE_AA)


# ============================================================
# ANIMATED MATPLOTLIB FRAME SEQUENCES
# ============================================================
def render_mf_sequence(assets_dir, n_steps=28):
    seq_dir = os.path.join(assets_dir, "mf_seq")
    os.makedirs(seq_dir, exist_ok=True)
    frames = []

    def trap(x, a, b, c, d):
        y = np.zeros_like(x, dtype=float)
        if b > a:
            m = (x >= a) & (x < b)
            y[m] = (x[m] - a) / (b - a)
        m = (x >= b) & (x <= c)
        y[m] = 1.0
        if d > c:
            m = (x > c) & (x <= d)
            y[m] = (d - x[m]) / (d - c)
        return np.clip(y, 0.0, 1.0)

    def tri(x, a, b, c):
        return trap(x, a, b, b, c)

    x = np.linspace(0, 100, 601)
    for k in range(n_steps):
        u = k / max(1, n_steps - 1)
        p = os.path.join(seq_dir, f"mf_{k:02d}.png")
        if not os.path.exists(p):
            fig, ax = plt.subplots(figsize=(10.2, 6.4), dpi=110)
            fig.patch.set_facecolor("#FFFFFF")
            ax.set_facecolor("#FAFCFF")
            delta = 6.0 * ease_out(u)
            terms = [
                ("Low",        lambda z: trap(z, 0, 0, 25, 45),   lambda z: trap(z, 0, 0, 25 + delta, 45 + delta), lambda z: trap(z, 0, 0, 25 - delta, 45 - delta), "#0072CE"),
                ("Moderate",   lambda z: tri(z, 25, 45, 65),      lambda z: trap(z, 25 - delta, 45 - delta*0.4, 45 + delta*0.4, 65 + delta), lambda z: tri(z, 25 + delta, 45, 65 - delta), "#0D9488"),
                ("High",       lambda z: tri(z, 45, 65, 85),      lambda z: trap(z, 45 - delta, 65 - delta*0.4, 65 + delta*0.4, 85 + delta), lambda z: tri(z, 45 + delta, 65, 85 - delta), "#D9531E"),
                ("Very High",  lambda z: trap(z, 65, 85, 100, 100), lambda z: trap(z, 65 - delta, 85 - delta, 100, 100), lambda z: trap(z, 65 + delta, 85 + delta, 100, 100), "#7C3AED"),
            ]
            for name, fn_t1, fn_u, fn_l, col in terms:
                ax.plot(x, fn_t1(x), "--", color=col, lw=2.0, alpha=0.85, label=f"{name} (T1)")
                if delta > 0.05:
                    yu = fn_u(x)
                    yl = np.minimum(fn_l(x), yu)
                    ax.fill_between(x, yl, yu, color=col, alpha=0.18)
                    ax.plot(x, yu, "-", color=col, lw=2.1, label="UMF" if name == "Low" else None)
                    ax.plot(x, yl, ":", color=col, lw=2.0, label="LMF" if name == "Low" else None)

            ax.set_xlim(0, 100)
            ax.set_ylim(-0.03, 1.06)
            ax.set_xticks([0, 25, 45, 65, 85, 100])
            ax.set_xlabel("Input KPI Score (0–100)", fontsize=12, fontweight="bold", color="#1E293B")
            ax.set_ylabel("Membership Degree μ(x)", fontsize=12, fontweight="bold", color="#1E293B")
            ttl = "Type-1 MFs (Dashed)" if delta < 0.1 else f"Expanding Footprint of Uncertainty: δ = {delta:.1f}"
            ax.set_title(ttl, fontsize=14, fontweight="bold", color="#003B71", pad=10)
            ax.grid(True, linestyle=":", alpha=0.45, color="#94A3B8")
            ax.legend(loc="upper right", fontsize=9, ncol=2, framealpha=0.92)
            plt.tight_layout()
            fig.savefig(p, dpi=110)
            plt.close(fig)
        im = Image.open(p).convert("RGB").resize((1110, 700), Image.Resampling.LANCZOS)
        frames.append(np.array(im, dtype=np.uint8))
    return frames


def render_corr_sequence(assets_dir, n_steps=28):
    seq_dir = os.path.join(assets_dir, "corr_seq")
    os.makedirs(seq_dir, exist_ok=True)
    frames = []
    kpis = ["SEP\n(Exam Perf.)", "CL\n(Cont. Learn)", "AM\n(Acad. Mgmt)", "AC\n(Activity Coord.)", "RC\n(Research)"]
    t1_r = [0.050, 0.126, 0.139, 0.371, 0.851]
    it2_r = [0.025, 0.111, 0.147, 0.359, 0.858]
    y = np.arange(len(kpis))
    h = 0.34

    for k in range(n_steps):
        u = ease_out(k / max(1, n_steps - 1))
        p = os.path.join(seq_dir, f"corr_{k:02d}.png")
        if not os.path.exists(p):
            fig, ax = plt.subplots(figsize=(9.5, 5.8), dpi=110)
            fig.patch.set_facecolor("#FFFFFF")
            ax.set_facecolor("#FAFCFF")
            t1_v = [v * u for v in t1_r]
            it2_v = [v * u for v in it2_r]
            b1 = ax.barh(y + h/2, t1_v, height=h, color="#D9531E", alpha=0.88, label="Type-1 (T1)")
            b2 = ax.barh(y - h/2, it2_v, height=h, color="#0072CE", alpha=0.92, label="Interval Type-2 (IT2)")
            if u > 0.15:
                for bar, val in zip(b1, t1_v):
                    ax.text(bar.get_width() + 0.015, bar.get_y() + bar.get_height()/2, f"{val:.3f}", va="center", fontsize=10.5, color="#9A3412", fontweight="bold")
                for bar, val in zip(b2, it2_v):
                    ax.text(bar.get_width() + 0.015, bar.get_y() + bar.get_height()/2, f"{val:.3f}", va="center", fontsize=10.5, color="#003B71", fontweight="bold")
            ax.set_yticks(y)
            ax.set_yticklabels(kpis, fontsize=11.5, fontweight="bold", color="#1E293B")
            ax.set_xlim(0, 1.02)
            ax.set_xlabel("Pearson Correlation (r) with Final Performance Grade", fontsize=12, fontweight="bold", color="#1E293B")
            ax.set_title("KPI Correlation with Final Grade (N = 1,000 Profiles)", fontsize=14, fontweight="bold", color="#003B71", pad=10)
            ax.grid(True, axis="x", linestyle=":", alpha=0.5)
            ax.legend(loc="lower right", fontsize=11, framealpha=0.95)
            plt.tight_layout()
            fig.savefig(p, dpi=110)
            plt.close(fig)
        im = Image.open(p).convert("RGB").resize((1010, 620), Image.Resampling.LANCZOS)
        frames.append(np.array(im, dtype=np.uint8))
    return frames


def render_noise_sequence(assets_dir, n_steps=28):
    seq_dir = os.path.join(assets_dir, "noise_seq")
    os.makedirs(seq_dir, exist_ok=True)
    frames = []
    snrs = ["40 dB\n(Very Low)", "30 dB\n(Low)", "20 dB\n(Realistic)", "10 dB\n(High Noise)"]
    t1_rmse = [0.0991, 0.3136, 1.0008, 3.1480]
    it2_rmse = [0.0925, 0.2930, 0.8846, 2.7699]
    imps = ["6.7% ↓", "6.6% ↓", "11.6% ↓", "12.0% ↓"]
    x = np.arange(len(snrs))
    w = 0.35

    for k in range(n_steps):
        u = ease_out(k / max(1, n_steps - 1))
        p = os.path.join(seq_dir, f"noise_{k:02d}.png")
        if not os.path.exists(p):
            fig, ax = plt.subplots(figsize=(10.2, 6.2), dpi=110)
            fig.patch.set_facecolor("#FFFFFF")
            ax.set_facecolor("#FAFCFF")
            t1_v = [v * u for v in t1_rmse]
            it2_v = [v * u for v in it2_rmse]
            ax.bar(x - w/2, t1_v, width=w, color="#D9531E", alpha=0.88, label="Type-1 Baseline (T1)")
            ax.bar(x + w/2, it2_v, width=w, color="#0072CE", alpha=0.92, label="Interval Type-2 (IT2)")
            ax.axvspan(1.55, 2.45, color="#E0F2FE", alpha=0.55, zorder=0)
            if u > 0.2:
                for i in range(len(snrs)):
                    ax.text(x[i] - w/2, t1_v[i] + 0.06, f"{t1_v[i]:.3f}", ha="center", fontsize=9.5, color="#9A3412", fontweight="bold")
                    ax.text(x[i] + w/2, it2_v[i] + 0.06, f"{it2_v[i]:.3f}", ha="center", fontsize=9.5, color="#003B71", fontweight="bold")
            if u > 0.88:
                badge_a = min(1.0, (u - 0.88) / 0.12)
                for i in range(len(snrs)):
                    top_y = max(t1_rmse[i], it2_rmse[i]) + 0.28
                    ax.text(x[i], top_y, imps[i], ha="center", fontsize=11, fontweight="bold",
                            color="#FFFFFF", alpha=badge_a,
                            bbox=dict(boxstyle="round,pad=0.28", fc="#0D9488", ec="none", alpha=badge_a))
            ax.set_xticks(x)
            ax.set_xticklabels(snrs, fontsize=11.5, fontweight="bold", color="#1E293B")
            ax.set_ylim(0, 3.85)
            ax.set_ylabel("Mean RMSE (Performance Grade Points)", fontsize=12, fontweight="bold", color="#1E293B")
            ax.set_title("Monte Carlo Noise Robustness (200,000 Evaluations, p < 0.001)", fontsize=14, fontweight="bold", color="#003B71", pad=10)
            ax.grid(True, axis="y", linestyle=":", alpha=0.5)
            ax.legend(loc="upper left", fontsize=11, framealpha=0.95)
            plt.tight_layout()
            fig.savefig(p, dpi=110)
            plt.close(fig)
        im = Image.open(p).convert("RGB").resize((1090, 660), Image.Resampling.LANCZOS)
        frames.append(np.array(im, dtype=np.uint8))
    return frames


# ============================================================
# ANIMATED SLIDE RENDERERS (Per-frame functional renderers)
# ============================================================
def make_slide1_renderer(assets_dir):
    base = Image.new("RGBA", (W, H), NAVY_DARK + (255,))
    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 16], fill=BLUE + (255,))
    d.rectangle([0, H - 52, W, H], fill=(0, 28, 60, 255))
    d.text((48, H - 38), "IEEE Access Presentation  |  Animated Research Overview", font=F_TINY, fill=(180, 205, 235, 255))
    draw_rounded_rect(d, [80, 70, W - 80, H - 90], radius=22, fill=WHITE + (255,))
    d.rectangle([80, 70, 98, H - 90], fill=BLUE + (255,))
    draw_rounded_rect(d, [140, 110, 480, 158], radius=10, fill=NAVY + (255,))
    d.text((164, 122), "IEEE ACCESS  •  REGULAR PAPER", font=F_HDR_SMALL, fill=WHITE + (255,))
    draw_rounded_rect(d, [505, 110, 880, 158], radius=10, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    d.text((528, 122), "EXPLAINABLE FUZZY SYSTEMS", font=F_HDR_SMALL, fill=TEAL + (255,))
    base_rgb = np.array(base.convert("RGB"), dtype=np.uint8)

    # Title patch
    t_img = Image.new("RGBA", (W - 260, 240), (0, 0, 0, 0))
    dt = ImageDraw.Draw(t_img)
    title = (
        "An Explainable and Uncertainty-Aware Hierarchical Fuzzy Inference "
        "Framework for Robust Faculty Performance Evaluation: "
        "A Comparative Analysis of Type-1 and Interval Type-2 Fuzzy Systems"
    )
    draw_wrapped_text(dt, (0, 0), title, F_TITLE_HERO, NAVY_DARK + (255,), W - 280, line_spacing=12)
    p_title = Patch(t_img, 140, 195)

    # Authors header + 5 individual author card patches
    ah_img = Image.new("RGBA", (W - 280, 45), (0, 0, 0, 0))
    dah = ImageDraw.Draw(ah_img)
    dah.line([0, 4, W - 280, 4], fill=BORDER + (255,), width=2)
    dah.text((0, 18), "AUTHORS & AFFILIATIONS", font=F_SMALL_B, fill=BLUE + (255,))
    p_auth_hdr = Patch(ah_img, 140, 443)

    authors = [
        ("Yerasi Krishna Narasimha Reddy", "Manipal Institute of Technology, MAHE, Manipal"),
        ("Dr. Anna Merine George", "BMS Institute of Technology & Management, Bengaluru"),
        ("Dr. Mary Ann George", "Independent Researcher, Manipal, India"),
        ("Dr. Susan G Varghese (Corresponding)", "Manipal Institute of Technology, MAHE, Manipal"),
        ("Dr. Ciji Pearl Kurian", "Mar Baselios Christian College of Engg. & Tech., Peermade"),
    ]
    positions = [(140, 510), (700, 510), (1260, 510), (140, 625), (700, 625)]
    auth_patches = []
    for (name, aff), (ax, ay) in zip(authors, positions):
        im = Image.new("RGBA", (534, 98), (0, 0, 0, 0))
        da = ImageDraw.Draw(im)
        draw_rounded_rect(da, [0, 0, 530, 95], radius=12, fill=BG + (255,), outline=BORDER + (255,), width=1)
        da.text((18, 14), name, font=F_BODY_B, fill=NAVY + (255,))
        draw_wrapped_text(da, (18, 46), aff, F_TINY, TEXT_BODY + (255,), 495, line_spacing=4)
        auth_patches.append(Patch(im, ax, ay))

    badges = [
        ("128 Rules", "2-Stage Monotonic FIS", BLUE),
        ("Nie–Tan + KM", "Hybrid Defuzzification", TEAL),
        ("200,000 Runs", "Monte Carlo Validated", AMBER),
        ("Glass-Box XAI", "Open-Source + Live Demo", NAVY),
    ]
    badge_patches = []
    bx = 140
    for big, sub, col in badges:
        im = Image.new("RGBA", (390, 165), (0, 0, 0, 0))
        db = ImageDraw.Draw(im)
        draw_rounded_rect(db, [0, 0, 385, 160], radius=14, fill=col + (255,))
        db.text((24, 23), big, font=F_HDR, fill=WHITE + (255,))
        db.text((24, 80), sub, font=F_BODY, fill=(230, 240, 255, 255))
        badge_patches.append(Patch(im, bx, 765))
        bx += 410

    s1_cache = {}
    s1_items = (
        [(p_title, 0.02, 0.14, 0, 28), (p_auth_hdr, 0.22, 0.32, 0, 18)]
        + [(ap, 0.28 + i * 0.06, 0.38 + i * 0.06, 0, 24) for i, ap in enumerate(auth_patches)]
        + [(bp, 0.62 + i * 0.05, 0.74 + i * 0.05, 0, 34) for i, bp in enumerate(badge_patches)]
    )

    def render(frac, local_t):
        sweep_w = int((W - 280) * ease_out(min(1.0, frac / 0.25)))
        frame = render_cached_patches(base_rgb, s1_cache, s1_items, frac, chart_key=sweep_w)
        if sweep_w > 0:
            cv2.line(frame, (140, 174), (140 + sweep_w, 174), (0, 114, 206), 3)
        return frame

    return render


def make_slide2_renderer(assets_dir):
    base_rgb = make_chrome_base(2, 8, "Motivation & Research Gaps")
    im_sub = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_sub)
    d.text((64, 132), "Why High-Stakes Faculty Appraisal Needs Both Uncertainty Modeling & Interpretability", font=F_CARD_TITLE, fill=NAVY + (255,))
    base_rgb = np.array(im_sub, dtype=np.uint8)

    cards = [
        ("1. Static Weighted-Sum Rubrics", AMBER, AMBER_LIGHT, [
            "Assigns fixed constant weights across all profiles.",
            "Treats noisy and subjective scores as exact values.",
            "Small score variations near boundaries flip grades.",
            "Cannot express confidence or evaluator ambiguity.",
        ]),
        ("2. Black-Box Machine Learning", RED_CORAL, RED_LIGHT, [
            "Deep neural nets & ensembles learn complex mappings.",
            "Lack inherent transparency for career-impacting decisions.",
            "Post-hoc explainers (SHAP, LIME) only approximate behavior.",
            "Cannot guarantee monotonicity across input KPIs.",
        ]),
        ("3. Proposed Hierarchical IT2-FIS", BLUE, BLUE_LIGHT, [
            "Tames rule explosion via 2-stage Sugeno hierarchy.",
            "Footprint of Uncertainty (FOU) absorbs input noise.",
            "Hybrid Nie–Tan + KM gives crisp grade + confidence band.",
            "Built-in glass-box rules & natural-language audit trail.",
        ]),
    ]

    card_patches = []
    bullet_patches = []
    cx = 64
    for ctitle, col, bg_col, bullets in cards:
        cim = Image.new("RGBA", (576, 640), (0, 0, 0, 0))
        dc = ImageDraw.Draw(cim)
        draw_rounded_rect(dc, [0, 0, 572, 635], radius=18, fill=WHITE + (255,), outline=col + (255,), width=3)
        draw_rounded_rect(dc, [0, 0, 572, 78], radius=18, fill=col + (255,))
        dc.rectangle([0, 55, 572, 78], fill=col + (255,))
        dc.text((24, 24), ctitle, font=F_CARD_TITLE, fill=WHITE + (255,))
        card_patches.append(Patch(cim, cx, 190))

        by = 305
        b_list = []
        for b in bullets:
            bim = Image.new("RGBA", (530, 110), (0, 0, 0, 0))
            db = ImageDraw.Draw(bim)
            draw_rounded_rect(db, [0, 0, 524, 105], radius=10, fill=bg_col + (255,))
            db.ellipse([18, 22, 30, 34], fill=col + (255,))
            draw_wrapped_text(db, (46, 15), b, F_BODY, TEXT_DARK + (255,), 460, line_spacing=6)
            b_list.append(Patch(bim, cx + 24, by))
            by += 124
        bullet_patches.append(b_list)
        cx += 610

    bot_im = Image.new("RGBA", (W - 124, 130), (0, 0, 0, 0))
    dbot = ImageDraw.Draw(bot_im)
    draw_rounded_rect(dbot, [0, 0, W - 128, 125], radius=14, fill=NAVY + (255,))
    dbot.text((32, 26), "DESIGN OBJECTIVE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    dbot.text((251, 26), "Fairly compare Type-1 (T1) and Interval Type-2 (IT2) on an identical monotonic 128-rule base,", font=F_BODY, fill=WHITE + (255,))
    dbot.text((251, 66), "verifying noise robustness, uncertainty calibration, and full open-source reproducibility.", font=F_BODY, fill=WHITE + (255,))
    p_bot = Patch(bot_im, 64, 860)

    s2_cache = {}
    s2_items = []
    for ci, st in enumerate([0.04, 0.28, 0.52]):
        s2_items.append((card_patches[ci], st, st + 0.10, 0, 36))
        for bi, bp in enumerate(bullet_patches[ci]):
            s2_items.append((bp, st + 0.04 + bi * 0.04, st + 0.12 + bi * 0.04, 0, 20))
    s2_items.append((p_bot, 0.76, 0.88, 0, 30))

    def render(frac, local_t):
        return render_cached_patches(base_rgb, s2_cache, s2_items, frac)

    return render


def make_slide3_renderer(assets_dir):
    base_rgb = make_chrome_base(3, 8, "Two-Stage Hierarchical Sugeno Architecture")
    im_b = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_b)
    draw_rounded_rect(d, [64, 130, W - 64, 206], radius=12, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    d.text((92, 152), "Taming Rule Explosion:", font=F_BODY_B, fill=NAVY + (255,))
    d.text((365, 152), "Flat 5-Input System = 4⁵ = 1,024 rules", font=F_BODY, fill=AMBER + (255,))
    d.text((795, 152), "→", font=F_HDR, fill=TEXT_MUTED + (255,))
    d.text((855, 152), "2-Stage Cascaded Hierarchy = 4³ + 4³ = 128 rules (87.5% Reduction)", font=F_BODY_B, fill=TEAL + (255,))
    base_rgb = np.array(im_b, dtype=np.uint8)

    # Stage 1 Patch
    s1 = Image.new("RGBA", (862, 514), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(s1)
    draw_rounded_rect(d1, [0, 0, 856, 508], radius=18, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d1.text((32, 23), "STAGE 1: Teaching Effectiveness", font=F_CARD_TITLE, fill=BLUE + (255,))
    inputs1 = [("AM", "Academic\nManagement"), ("SEP", "Student Exam\nPerformance"), ("CL", "Continuous\nLearning")]
    ix = 32
    for code, desc in inputs1:
        draw_rounded_rect(d1, [ix, 83, ix + 245, 193], radius=12, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
        d1.text((ix + 20, 96), code, font=F_CARD_TITLE, fill=NAVY + (255,))
        d1.text((ix + 20, 130), desc, font=F_TINY, fill=TEXT_BODY + (255,))
        d1.line([ix + 122, 193, ix + 122, 258], fill=BLUE + (255,), width=3)
        d1.polygon([(ix + 114, 248), (ix + 130, 248), (ix + 122, 263)], fill=BLUE + (255,))
        ix += 275
    draw_rounded_rect(d1, [66, 266, 791, 390], radius=14, fill=NAVY + (255,))
    d1.text((96, 286), "Stage 1 Sugeno FIS  •  64 Rules (4³)", font=F_CARD_TITLE, fill=WHITE + (255,))
    d1.text((96, 328), "Equal Rule Weights: w = [1/3, 1/3, 1/3]  |  Consequents: [20, 45, 65, 85]", font=F_SMALL, fill=(190, 225, 255, 255))
    d1.line([428, 390, 428, 428], fill=NAVY + (255,), width=3)
    draw_rounded_rect(d1, [141, 428, 716, 488], radius=12, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    d1.text((171, 444), "Intermediate Output: Teaching Score (0–100)", font=F_BODY_B, fill=TEAL + (255,))
    p_s1 = Patch(s1, 64, 232)

    # Stage 2 Patch (plus connector arrow)
    s2 = Image.new("RGBA", (1180, 514), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(s2)
    ox = 220  # offset inside patch so elbow arrow fits cleanly
    draw_rounded_rect(d2, [ox, 0, ox + 896, 508], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d2.text((ox + 32, 23), "STAGE 2: Overall Performance Grade", font=F_CARD_TITLE, fill=TEAL + (255,))
    inputs2 = [("TS", "Teaching Score\n(from Stage 1)"), ("AC", "Activity\nCoordination"), ("RC", "Research\nContribution (2×)")]
    ix = ox + 32
    for idx, (code, desc) in enumerate(inputs2):
        fill_c = AMBER_LIGHT if idx == 2 else TEAL_LIGHT
        out_c = AMBER if idx == 2 else TEAL
        draw_rounded_rect(d2, [ix, 83, ix + 255, 193], radius=12, fill=fill_c + (255,), outline=out_c + (255,), width=2)
        d2.text((ix + 18, 96), code, font=F_CARD_TITLE, fill=NAVY_DARK + (255,))
        d2.text((ix + 18, 130), desc, font=F_TINY, fill=TEXT_BODY + (255,))
        d2.line([ix + 127, 193, ix + 127, 258], fill=out_c + (255,), width=3)
        d2.polygon([(ix + 119, 248), (ix + 135, 248), (ix + 127, 263)], fill=out_c + (255,))
        ix += 285
    draw_rounded_rect(d2, [ox + 55, 266, ox + 845, 390], radius=14, fill=NAVY_DARK + (255,))
    d2.text((ox + 85, 286), "Stage 2 Sugeno FIS  •  64 Rules (4³)", font=F_CARD_TITLE, fill=WHITE + (255,))
    d2.text((ox + 85, 328), "Research-Weighted: w = [0.25, 0.25, 0.50]  |  Levels: [25, 50, 67, 83, 95]", font=F_SMALL, fill=(190, 225, 255, 255))
    d2.line([ox + 450, 390, ox + 450, 428], fill=NAVY_DARK + (255,), width=3)
    draw_rounded_rect(d2, [ox + 115, 428, ox + 785, 488], radius=12, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
    d2.text((ox + 155, 444), "Final Performance Grade: Poor → Excellent (0–100)", font=F_BODY_B, fill=NAVY + (255,))
    # Elbow arrow from x=780 (globally -> 40 inside s2) to x=988 (248 inside s2)
    d2.line([40, 458, 205, 458, 205, 138, 248, 138], fill=TEAL + (255,), width=4)
    d2.polygon([(238, 130), (238, 146), (254, 138)], fill=TEAL + (255,))
    p_s2 = Patch(s2, 740, 232)

    # Bottom monotonic verification cards
    bot = Image.new("RGBA", (W - 124, 225), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(bot)
    draw_rounded_rect(d3, [0, 0, W - 128, 220], radius=16, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    stats = [
        ("Identical Rule Base", "T1 and IT2 share the exact same 128 zero-order Sugeno rules for a fair comparison.", BLUE),
        ("Monotonic by Construction", "outIdx = round(Σ wⱼ · iⱼ): improving any input KPI never lowers the rule consequent.", TEAL),
        ("Exhaustively Verified", "0 / 4,096 pairwise rule violations per stage; 128 / 128 rules confirmed reachable.", NAVY),
    ]
    sx = 32
    for stitle, sdesc, scol in stats:
        draw_rounded_rect(d3, [sx, 23, sx + 550, 197], radius=12, fill=BG + (255,), outline=BORDER + (255,), width=1)
        d3.rectangle([sx, 23, sx + 550, 33], fill=scol + (255,))
        d3.text((sx + 20, 50), stitle, font=F_CARD_TITLE, fill=scol + (255,))
        draw_wrapped_text(d3, (sx + 20, 93), sdesc, F_SMALL, TEXT_BODY + (255,), 510, line_spacing=6)
        sx += 588
    p_bot = Patch(bot, 64, 765)

    s3_cache = {}
    s3_items = [
        (p_s1, 0.14, 0.25, -40, 0),
        (p_s2, 0.40, 0.52, 40, 0),
        (p_bot, 0.72, 0.84, 0, 30),
    ]

    def render(frac, local_t):
        frame = render_cached_patches(base_rgb, s3_cache, s3_items, frac)

        # Animated traveling signal pulses along arrows!
        if frac > 0.25:
            p = (local_t * 0.65) % 1.0
            for ix in (218, 493, 768):
                draw_pulse_along_path(frame, [(ix, 425), (ix, 495)], p, color_rgb=(0, 114, 206), radius=7)
        if frac > 0.52:
            p2 = (local_t * 0.50) % 1.0
            draw_pulse_along_path(frame, [(780, 690), (945, 690), (945, 370), (988, 370)], p2, color_rgb=(13, 148, 136), radius=8)
            for ix, col in [(1119, (13, 148, 136)), (1404, (13, 148, 136)), (1689, (217, 83, 30))]:
                draw_pulse_along_path(frame, [(ix, 425), (ix, 495)], (local_t * 0.65 + 0.3) % 1.0, color_rgb=col, radius=7)
        return frame

    return render


def make_slide4_renderer(assets_dir):
    base_rgb = make_chrome_base(4, 8, "Membership Functions & Footprint of Uncertainty (FOU)")
    im_b = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_b)
    draw_rounded_rect(d, [56, 138, 1188, 865], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base_rgb = np.array(im_b, dtype=np.uint8)

    mf_frames = render_mf_sequence(assets_dir, n_steps=28)

    # Right top card
    c1 = Image.new("RGBA", (650, 352), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(c1)
    draw_rounded_rect(d2, [0, 0, 644, 347], radius=16, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d2.text((30, 24), "4 Overlapping Linguistic Terms", font=F_CARD_TITLE, fill=NAVY + (255,))
    bps = [
        ("Low", "[0, 0, 25, 45]", BLUE),
        ("Moderate", "[25, 45, 65]", TEAL),
        ("High", "[45, 65, 85]", AMBER),
        ("Very High", "[65, 85, 100, 100]", (124, 58, 237)),
    ]
    by = 77
    for name, rng, col in bps:
        draw_rounded_rect(d2, [30, by, 614, by + 50], radius=8, fill=BG + (255,))
        d2.ellipse([48, by + 16, 64, by + 32], fill=col + (255,))
        d2.text((80, by + 11), name, font=F_BODY_B, fill=TEXT_DARK + (255,))
        d2.text((270, by + 12), rng, font=F_MONO, fill=col + (255,))
        by += 60
    d2.text((30, 314), "20-pt adjacent overlap → gap-free [0, 100] coverage", font=F_TINY, fill=TEXT_MUTED + (255,))
    p_c1 = Patch(c1, 1220, 138)

    # Right bottom card
    c2 = Image.new("RGBA", (650, 360), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(c2)
    draw_rounded_rect(d3, [0, 0, 644, 355], radius=16, fill=NAVY + (255,))
    d3.text((30, 26), "Diagnostic Sweep for FOU Width δ", font=F_CARD_TITLE, fill=(125, 211, 252, 255))
    d3.text((30, 72), "Candidates: δ in {2, 3, 4, 5, 6, 7, 8, 10, 12, 15}", font=F_SMALL, fill=WHITE + (255,))
    draw_rounded_rect(d3, [30, 118, 614, 250], radius=12, fill=BLUE + (255,))
    d3.text((55, 134), "Selected Optimal:  δ = 6", font=F_HDR, fill=WHITE + (255,))
    d3.text((55, 190), "Mean Uncertainty Band Width: 14.38 pts", font=F_BODY_B, fill=(224, 242, 254, 255))
    draw_wrapped_text(d3, (30, 270), "Wide enough to signal borderline profiles, narrow enough to remain actionable.", F_SMALL, (203, 213, 225, 255), 580, line_spacing=6)
    p_c2 = Patch(c2, 1220, 510)

    bot = Image.new("RGBA", (W - 108, 100), (0, 0, 0, 0))
    db = ImageDraw.Draw(bot)
    draw_rounded_rect(db, [0, 0, W - 112, 95], radius=12, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    db.text((32, 32), "KEY INSIGHT:  T1 outputs a single scalar membership; IT2 bounds imprecision between Upper (UMF) and Lower (LMF) curves.", font=F_BODY_B, fill=TEAL + (255,))
    p_bot = Patch(bot, 56, 890)

    s4_cache = {}
    s4_items = [
        (p_c1, 0.04, 0.16, 35, 0),
        (p_c2, 0.56, 0.72, 0, 30),
        (p_bot, 0.72, 0.85, 0, 24),
    ]

    def render(frac, local_t):
        if frac < 0.25:
            idx = 0
        elif frac >= 0.65:
            idx = len(mf_frames) - 1
        else:
            u = (frac - 0.25) / 0.40
            idx = int(round(u * (len(mf_frames) - 1)))
        frame = render_cached_patches(base_rgb, s4_cache, s4_items, frac, chart_key=idx)
        frame[150:850, 66:1176] = mf_frames[idx]
        return frame

    return render


def make_slide5_renderer(assets_dir):
    base_rgb = make_chrome_base(5, 8, "Hybrid Defuzzification Strategy: Nie–Tan + Karnik–Mendel")
    im_b = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_b)
    draw_rounded_rect(d, [64, 132, W - 64, 220], radius=14, fill=AMBER_LIGHT + (255,), outline=AMBER + (255,), width=2)
    d.text((96, 152), "WHY HYBRID?", font=F_BODY_B, fill=AMBER + (255,))
    d.text((285, 152), "Standard Karnik–Mendel (KM) type-reduction uses discrete switch points that can introduce", font=F_BODY, fill=TEXT_DARK + (255,))
    d.text((285, 182), "small non-monotonic jumps in the crisp score. We decouple the crisp grade from the uncertainty band.", font=F_BODY, fill=TEXT_DARK + (255,))
    base_rgb = np.array(im_b, dtype=np.uint8)

    # Left card: Nie-Tan
    c1 = Image.new("RGBA", (872, 526), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(c1)
    draw_rounded_rect(d1, [0, 0, 868, 522], radius=18, fill=WHITE + (255,), outline=BLUE + (255,), width=3)
    draw_rounded_rect(d1, [0, 0, 868, 78], radius=18, fill=BLUE + (255,))
    d1.rectangle([0, 54, 868, 78], fill=BLUE + (255,))
    d1.text((32, 24), "1. Nie–Tan (NT) Averaging  →  Crisp Grade", font=F_CARD_TITLE, fill=WHITE + (255,))
    draw_rounded_rect(d1, [32, 106, 836, 197], radius=12, fill=BLUE_LIGHT + (255,))
    d1.text((56, 136), "f_NT(r) = [ f_L(r) + f_U(r) ] / 2", font=load_font("consolab.ttf", 26), fill=NAVY + (255,))
    draw_rounded_rect(d1, [32, 217, 836, 312], radius=12, fill=BLUE_LIGHT + (255,))
    d1.text((56, 248), "y_crisp = Σ [ f_NT(r) · y(r) ] / Σ f_NT(r)", font=load_font("consolab.ttf", 26), fill=NAVY + (255,))
    for idx, p in enumerate([
        "Closed-form arithmetic mean of lower & upper firing strengths.",
        "Completely eliminates discrete KM switch-point artifacts.",
        "Preserves smooth, monotone crisp decisions across criteria.",
    ]):
        py = 342 + idx * 50
        d1.ellipse([42, py + 10, 56, py + 24], fill=BLUE + (255,))
        d1.text((74, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
    p_c1 = Patch(c1, 64, 248)

    # Right card: KM
    c2 = Image.new("RGBA", (872, 526), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(c2)
    draw_rounded_rect(d2, [0, 0, 868, 522], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=3)
    draw_rounded_rect(d2, [0, 0, 868, 78], radius=18, fill=TEAL + (255,))
    d2.rectangle([0, 54, 868, 78], fill=TEAL + (255,))
    d2.text((32, 24), "2. Karnik–Mendel (KM)  →  Uncertainty Band", font=F_CARD_TITLE, fill=WHITE + (255,))
    draw_rounded_rect(d2, [32, 106, 836, 197], radius=12, fill=TEAL_LIGHT + (255,))
    d2.text((56, 136), "Interval = [ y_L , y_R ]    |    Width  w = y_R − y_L", font=F_MONO_LG, fill=TEAL + (255,))
    draw_rounded_rect(d2, [32, 217, 836, 312], radius=12, fill=TEAL_LIGHT + (255,))
    d2.text((56, 248), "y_L = min centroid    ,    y_R = max centroid", font=F_MONO_LG, fill=TEAL + (255,))
    for idx, p in enumerate([
        "Retained exclusively to compute calibrated interval bounds.",
        "Never alters the Nie–Tan crisp evaluation grade.",
        "Narrow w = clear decision; Wide w = borderline profile flag.",
    ]):
        py = 342 + idx * 50
        d2.ellipse([42, py + 10, 56, py + 24], fill=TEAL + (255,))
        d2.text((74, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
    p_c2 = Patch(c2, 988, 248)

    # Bottom animated gauge box base
    bot = Image.new("RGBA", (W - 124, 192), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(bot)
    draw_rounded_rect(d3, [0, 0, W - 128, 187], radius=16, fill=NAVY_DARK + (255,))
    d3.text((36, 24), "DECISION OUTPUT EXAMPLE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    d3.text((36, 64), "Crisp Grade (NT) + Confidence Band (KM)", font=F_SMALL, fill=(203, 213, 225, 255))
    d3.rounded_rectangle([556, 90, W - 184, 108], radius=9, fill=(51, 65, 85, 255))
    p_bot = Patch(bot, 64, 798)

    # Labels patch for gauge
    lbl = Image.new("RGBA", (600, 120), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lbl)
    dl.text((10, 4), "y_L = 69.3", font=F_MONO_SM, fill=(153, 246, 228, 255))
    dl.text((195, 4), "y_R = 85.3", font=F_MONO_SM, fill=(153, 246, 228, 255))
    dl.text((62, 82), "y_crisp = 77.3", font=F_MONO, fill=WHITE + (255,))
    p_lbl = Patch(lbl, 1390, 840)

    s5_cache = {}
    s5_items = [
        (p_c1, 0.22, 0.36, -40, 0),
        (p_c2, 0.56, 0.70, 40, 0),
        (p_bot, 0.70, 0.80, 0, 26),
        (p_lbl, 0.84, 0.94, 0, 10),
    ]

    def render(frac, local_t):
        frame = render_cached_patches(base_rgb, s5_cache, s5_items, frac)
        if frac > 0.75:
            u = ease_out(min(1.0, (frac - 0.75) / 0.16))
            bx0, bx1, by0 = 620, W - 120, 888
            px_c = int(bx0 + 0.773 * (bx1 - bx0))
            half_w = int(0.080 * (bx1 - bx0) * u)
            if half_w > 2:
                cv2.rectangle(frame, (px_c - half_w, by0 - 3), (px_c + half_w, by0 + 21), (13, 148, 136), -1)
            cv2.circle(frame, (px_c, by0 + 9), 13, (0, 114, 206), -1, lineType=cv2.LINE_AA)
            cv2.circle(frame, (px_c, by0 + 9), 9, (255, 255, 255), -1, lineType=cv2.LINE_AA)
        return frame

    return render


def make_slide6_renderer(assets_dir):
    base_rgb = make_chrome_base(6, 8, "Validation Suite & Rubric Fidelity (N = 1,000 Profiles)")
    im_b = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_b)
    draw_rounded_rect(d, [56, 136, 1086, 780], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base_rgb = np.array(im_b, dtype=np.uint8)

    corr_frames = render_corr_sequence(assets_dir, n_steps=28)

    # Right Top Card
    c1 = Image.new("RGBA", (752, 314), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(c1)
    draw_rounded_rect(d2, [0, 0, 748, 309], radius=16, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d2.text((30, 22), "1. Output Distribution Fidelity", font=F_CARD_TITLE, fill=NAVY + (255,))
    draw_rounded_rect(d2, [30, 76, 364, 209], radius=12, fill=AMBER_LIGHT + (255,))
    d2.text((52, 90), "T1 Mean Grade", font=F_SMALL_B, fill=AMBER + (255,))
    d2.text((52, 124), "80.02", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d2.text((52, 178), "SD: 10.92 | Range: [44.4, 95]", font=F_TINY, fill=TEXT_MUTED + (255,))
    draw_rounded_rect(d2, [388, 76, 718, 209], radius=12, fill=BLUE_LIGHT + (255,))
    d2.text((410, 90), "IT2 Mean Grade", font=F_SMALL_B, fill=BLUE + (255,))
    d2.text((410, 124), "79.15", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d2.text((410, 178), "SD: 10.56 | Band: 14.38 pts", font=F_TINY, fill=TEXT_MUTED + (255,))
    d2.text((30, 236), "Near-identical distributions confirm FOU preserves", font=F_SMALL, fill=TEXT_BODY + (255,))
    d2.text((30, 264), "rubric structure without distorting KPI weighting.", font=F_SMALL, fill=TEXT_BODY + (255,))
    p_c1 = Patch(c1, 1116, 136)

    # Right Bottom Card
    c2 = Image.new("RGBA", (752, 314), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(c2)
    draw_rounded_rect(d3, [0, 0, 748, 310], radius=16, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d3.text((30, 22), "2. Face Validation (10 Extreme Cases)", font=F_CARD_TITLE, fill=TEAL + (255,))
    fv_rows = [
        ("Stage-1 Exact Label Match", "9 / 10 (Both T1 & IT2)"),
        ("Stage-2 Exact Label Match", "8 / 10 (Boundary overlaps)"),
        ("IT2 Interval Coverage", "9 / 10 Expected Constants"),
        ("RC Sensitivity Sweep Range", "32.82 pts (Dominant KPI)"),
    ]
    fy = 82
    for label, val in fv_rows:
        draw_rounded_rect(d3, [30, fy, 718, fy + 44], radius=8, fill=BG + (255,))
        d3.text((48, fy + 10), label, font=F_SMALL, fill=TEXT_BODY + (255,))
        d3.text((389, fy + 10), val, font=F_SMALL_B, fill=NAVY + (255,))
        fy += 54
    p_c2 = Patch(c2, 1116, 470)

    bot = Image.new("RGBA", (W - 108, 180), (0, 0, 0, 0))
    db = ImageDraw.Draw(bot)
    draw_rounded_rect(db, [0, 0, W - 112, 175], radius=14, fill=NAVY + (255,))
    db.text((36, 28), "SURFACE & MONOTONICITY VERIFICATION:", font=F_BODY_B, fill=(125, 211, 252, 255))
    db.text((36, 72), "• All 3D response surfaces are smooth with zero ridges or holes.", font=F_BODY, fill=WHITE + (255,))
    db.text((36, 112), "• T1 sweeps: 100% strictly monotonic; IT2 sweeps: monotone within < 1.4% local artifact on RC at very low scores.", font=F_BODY, fill=WHITE + (255,))
    p_bot = Patch(bot, 56, 810)

    s6_cache = {}
    s6_items = [
        (p_c1, 0.14, 0.28, 36, 0),
        (p_c2, 0.68, 0.80, 36, 0),
        (p_bot, 0.82, 0.92, 0, 26),
    ]

    def render(frac, local_t):
        if frac < 0.35:
            idx = 0
        elif frac >= 0.65:
            idx = len(corr_frames) - 1
        else:
            u = (frac - 0.35) / 0.30
            idx = int(round(u * (len(corr_frames) - 1)))
        frame = render_cached_patches(base_rgb, s6_cache, s6_items, frac, chart_key=idx)
        frame[148:768, 66:1076] = corr_frames[idx]
        return frame

    return render


def make_slide7_renderer(assets_dir):
    base_rgb = make_chrome_base(7, 8, "Monte Carlo Noise Robustness (200,000 Evaluations)")
    im_b = Image.fromarray(base_rgb)
    d = ImageDraw.Draw(im_b)
    draw_rounded_rect(d, [56, 136, 1166, 820], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base_rgb = np.array(im_b, dtype=np.uint8)

    noise_frames = render_noise_sequence(assets_dir, n_steps=28)

    # Top Right Card
    c1 = Image.new("RGBA", (672, 274), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(c1)
    draw_rounded_rect(d2, [0, 0, 668, 269], radius=16, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    d2.text((30, 22), "Experimental Design", font=F_CARD_TITLE, fill=NAVY + (255,))
    proto = [
        "1,000 synthetic faculty profiles (seed = 42)",
        "50 independent Gaussian noise runs / profile",
        "4 SNR levels: 40, 30, 20 (realistic), 10 dB",
        "2 systems (T1 vs IT2) = 200,000 evaluations",
    ]
    for i, p in enumerate(proto):
        py = 76 + i * 44
        d2.ellipse([38, py + 10, 50, py + 22], fill=BLUE + (255,))
        d2.text((66, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
    p_c1 = Patch(c1, 1196, 136)

    # Mid Right Highlight Card (20 dB)
    c2 = Image.new("RGBA", (672, 185), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(c2)
    draw_rounded_rect(d3, [0, 0, 668, 180], radius=16, fill=BLUE + (255,))
    d3.text((32, 22), "11.6% RMSE Reduction", font=F_HDR, fill=WHITE + (255,))
    d3.text((32, 75), "At 20 dB SNR (Realistic Evaluation Noise)", font=F_BODY_B, fill=(219, 234, 254, 255))
    d3.text((32, 115), "T1 RMSE: 1.0008   →   IT2 RMSE: 0.8846", font=F_MONO, fill=WHITE + (255,))
    p_c2 = Patch(c2, 1196, 430)

    # Bottom Right Highlight Card (10 dB)
    c3 = Image.new("RGBA", (672, 192), (0, 0, 0, 0))
    d4 = ImageDraw.Draw(c3)
    draw_rounded_rect(d4, [0, 0, 668, 188], radius=16, fill=TEAL + (255,))
    d4.text((32, 22), "12.0% RMSE Reduction", font=F_HDR, fill=WHITE + (255,))
    d4.text((32, 75), "At 10 dB SNR (High Input Uncertainty)", font=F_BODY_B, fill=(204, 251, 241, 255))
    d4.text((32, 115), "Paired t-test & Wilcoxon:  p < 0.001 (All SNRs)", font=F_MONO, fill=WHITE + (255,))
    p_c3 = Patch(c3, 1196, 632)

    bot = Image.new("RGBA", (W - 108, 145), (0, 0, 0, 0))
    db = ImageDraw.Draw(bot)
    draw_rounded_rect(db, [0, 0, W - 112, 140], radius=14, fill=NAVY_DARK + (255,))
    db.text((36, 30), "WHY IT2 WINS UNDER NOISE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    db.text((36, 71), "The Footprint of Uncertainty (FOU) absorbs small random perturbations in KPI scores,", font=F_BODY, fill=WHITE + (255,))
    db.text((36, 103), "reducing per-profile output standard deviation (Mean Std) across repeated evaluations.", font=F_BODY, fill=WHITE + (255,))
    p_bot = Patch(bot, 56, 845)

    s7_cache = {}
    s7_items = [
        (p_c1, 0.05, 0.18, 36, 0),
        (p_c2, 0.52, 0.66, 36, 0),
        (p_c3, 0.68, 0.80, 36, 0),
        (p_bot, 0.80, 0.90, 0, 26),
    ]

    def render(frac, local_t):
        if frac < 0.20:
            idx = 0
        elif frac >= 0.56:
            idx = len(noise_frames) - 1
        else:
            u = (frac - 0.20) / 0.36
            idx = int(round(u * (len(noise_frames) - 1)))
        frame = render_cached_patches(base_rgb, s7_cache, s7_items, frac, chart_key=idx)
        frame[148:808, 66:1156] = noise_frames[idx]
        return frame

    return render


def make_slide8_renderer(assets_dir):
    base_rgb = make_chrome_base(8, 8, "Built-In Glass-Box Explainability & Open-Source Deployment")

    # Left UI Panel
    c1 = Image.new("RGBA", (1040, 690), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(c1)
    draw_rounded_rect(d1, [0, 0, 1034, 684], radius=18, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    d1.text((32, 24), "Live Demo Sample Profile  (Glass-Box Audit Trail)", font=F_CARD_TITLE, fill=NAVY + (255,))
    draw_rounded_rect(d1, [32, 74, 1002, 130], radius=10, fill=BG + (255,), outline=BORDER + (255,), width=1)
    d1.text((56, 88), "Inputs:  AM = 82   |   SEP = 45   |   CL = 81   |   AC = 55   |   RC = 74", font=F_MONO, fill=TEXT_DARK + (255,))

    draw_rounded_rect(d1, [32, 154, 502, 384], radius=14, fill=AMBER_LIGHT + (255,), outline=AMBER + (255,), width=2)
    d1.text((56, 174), "Type-1 Baseline (T1)", font=F_BODY_B, fill=AMBER + (255,))
    d1.text((56, 212), "78.6", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d1.text((186, 230), "Very Good", font=F_CARD_TITLE, fill=AMBER + (255,))
    d1.text((56, 279), "Teaching Score: 65.0 (High)", font=F_SMALL, fill=TEXT_BODY + (255,))
    d1.text((56, 312), "Interval: Not Available", font=F_SMALL_B, fill=TEXT_MUTED + (255,))
    d1.text((56, 342), "Confidence: Uncalibrated", font=F_SMALL, fill=TEXT_MUTED + (255,))

    draw_rounded_rect(d1, [530, 154, 1002, 384], radius=14, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
    d1.text((554, 174), "Proposed Interval Type-2 (IT2)", font=F_BODY_B, fill=BLUE + (255,))
    d1.text((554, 212), "77.3", font=F_BIG_STAT, fill=NAVY_DARK + (255,))
    d1.text((684, 230), "Very Good", font=F_CARD_TITLE, fill=BLUE + (255,))
    d1.text((554, 279), "Teaching Score: 66.2 (High)", font=F_SMALL, fill=TEXT_BODY + (255,))
    d1.text((554, 312), "Interval: [69.3, 85.3] (w = 16.0)", font=F_SMALL_B, fill=TEAL + (255,))
    d1.text((554, 342), "Confidence: Moderate (Signals Mixed KPIs)", font=F_SMALL, fill=TEAL + (255,))

    draw_rounded_rect(d1, [32, 409, 1002, 656], radius=12, fill=NAVY_DARK + (255,))
    d1.text((58, 429), "BUILT-IN XAI OUTPUTS (No Post-Hoc Approximation):", font=F_SMALL_B, fill=(125, 211, 252, 255))
    p_c1 = Patch(c1, 56, 136)

    xai_lines = [
        "1. Input membership degrees across Low / Moderate / High / Very High",
        "2. Top fired IF–THEN rules with [f_L, f_U, f_NT] firing strengths",
        "3. Calibrated confidence level derived from KM interval width",
        "4. Auto-generated natural-language explanation for faculty audit",
    ]
    xai_patches = []
    for i, xl in enumerate(xai_lines):
        im = Image.new("RGBA", (900, 38), (0, 0, 0, 0))
        dx = ImageDraw.Draw(im)
        dx.text((0, 0), xl, font=F_SMALL, fill=WHITE + (255,))
        xai_patches.append(Patch(im, 120, 610 + i * 42))

    # Right Top Stack Card
    c2 = Image.new("RGBA", (750, 388), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(c2)
    draw_rounded_rect(d2, [0, 0, 744, 384], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d2.text((30, 24), "Reproducible Deployment Stack", font=F_CARD_TITLE, fill=TEAL + (255,))
    stack = [
        ("MATLAB Validation", "T1_System.m, IT2_System.m, Noise_Robustness.m"),
        ("Python 3.11 + NumPy", "Mirrors MATLAB (< 0.01 pt max difference)"),
        ("Flask REST API", "POST /api/evaluate JSON inference endpoint"),
        ("Interactive Web UI", "HTML5 / Chart.js / GSAP / Three.js live sliders"),
    ]
    for i, (st, sd) in enumerate(stack):
        sy = 80 + i * 74
        draw_rounded_rect(d2, [30, sy, 714, sy + 62], radius=10, fill=BG + (255,))
        d2.text((50, sy + 8), st, font=F_SMALL_B, fill=NAVY + (255,))
        d2.text((50, sy + 34), sd, font=F_TINY, fill=TEXT_BODY + (255,))
    p_c2 = Patch(c2, 1120, 136)

    # Right Bottom Links Card
    c3 = Image.new("RGBA", (750, 280), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(c3)
    draw_rounded_rect(d3, [0, 0, 744, 276], radius=18, fill=NAVY + (255,))
    d3.text((32, 24), "Open-Source Artifacts", font=F_CARD_TITLE, fill=(125, 211, 252, 255))
    d3.text((32, 76), "Source Code Repository:", font=F_SMALL_B, fill=WHITE + (255,))
    d3.text((32, 106), "github.com/krishnayerasi/faculty-it2-fis", font=F_MONO, fill=(153, 246, 228, 255))
    d3.text((32, 162), "Live Web Demonstration:", font=F_SMALL_B, fill=WHITE + (255,))
    d3.text((32, 192), "faculty-it2-fis.onrender.com", font=F_MONO, fill=(153, 246, 228, 255))
    p_c3 = Patch(c3, 1120, 544)

    bot = Image.new("RGBA", (W - 108, 145), (0, 0, 0, 0))
    db = ImageDraw.Draw(bot)
    draw_rounded_rect(db, [0, 0, W - 112, 140], radius=14, fill=TEAL + (255,))
    db.text((36, 30), "CONCLUSION:", font=F_CARD_TITLE, fill=WHITE + (255,))
    db.text((234, 33), "IT2 delivers 11.6–12% better noise robustness (p < 0.001) and calibrated confidence", font=F_BODY_B, fill=WHITE + (255,))
    db.text((234, 73), "intervals while preserving full monotonicity and glass-box explainability. Thank you!", font=F_BODY_B, fill=WHITE + (255,))
    p_bot = Patch(bot, 56, 845)

    s8_cache = {}
    s8_items = (
        [(p_c1, 0.04, 0.18, -36, 0)]
        + [(xp, 0.22 + i * 0.06, 0.30 + i * 0.06, 20, 0) for i, xp in enumerate(xai_patches)]
        + [(p_c2, 0.48, 0.60, 36, 0), (p_c3, 0.62, 0.74, 36, 0), (p_bot, 0.76, 0.88, 0, 26)]
    )

    def render(frac, local_t):
        return render_cached_patches(base_rgb, s8_cache, s8_items, frac)

    return render


SLIDE_FACTORIES = [
    make_slide1_renderer,
    make_slide2_renderer,
    make_slide3_renderer,
    make_slide4_renderer,
    make_slide5_renderer,
    make_slide6_renderer,
    make_slide7_renderer,
    make_slide8_renderer,
]


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(base_dir, "audio")
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    with open(os.path.join(audio_dir, "slides_meta.json"), "r", encoding="utf-8") as f:
        meta = json.load(f)

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    full_audio = os.path.join(assets_dir, "full_narration.wav")
    if not os.path.exists(full_audio):
        raise FileNotFoundError("Missing full_narration.wav; run generate_audio.py/render_video.py first.")

    seg_durations = [PRE_PAD + item["duration"] + POST_PAD for item in meta]
    total_video_dur = sum(seg_durations)
    print(f"Preparing animated renderers ({total_video_dur:.2f}s @ {FPS}fps)...", flush=True)

    renderers = []
    for i, factory in enumerate(SLIDE_FACTORIES):
        renderers.append(factory(assets_dir))
        print(f"  Initialized Slide {i+1}/8", flush=True)

    out_mp4 = os.path.join(base_dir, "IEEE_Faculty_IT2_FIS_Presentation.mp4")
    cmd = [
        ffmpeg_exe, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-i", full_audio,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        out_mp4,
    ]
    ffmpeg_log_path = os.path.join(assets_dir, "ffmpeg_anim.log")
    ffmpeg_log_file = open(ffmpeg_log_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=ffmpeg_log_file)

    total_frames = int(round(total_video_dur * FPS))
    prev_end_frame = None
    global_frame_idx = 0

    for s_idx, seg_dur in enumerate(seg_durations):
        n_frames = int(round(seg_dur * FPS))
        trans_frames = int(round(TRANS_DUR * FPS)) if s_idx > 0 else 0
        render_fn = renderers[s_idx]

        for f_i in range(n_frames):
            local_t = f_i / FPS
            frac = local_t / seg_dur
            frame = render_fn(frac, local_t)

            # Smooth slide-wipe + cross-dissolve transition from previous slide
            if s_idx > 0 and f_i < trans_frames and prev_end_frame is not None:
                alpha = ease_in_out(f_i / max(1, trans_frames))
                # Gentle horizontal push transition (prev exits left slightly, new enters right)
                shift_in = int((1.0 - alpha) * 90)
                if shift_in > 0:
                    shifted = np.empty_like(frame)
                    shifted[:, shift_in:] = frame[:, :W - shift_in]
                    shifted[:, :shift_in] = frame[:, :1]
                    frame = cv2.addWeighted(prev_end_frame, 1.0 - alpha, shifted, alpha, 0)
                else:
                    frame = cv2.addWeighted(prev_end_frame, 1.0 - alpha, frame, alpha, 0)

            if f_i == n_frames - 1:
                prev_end_frame = frame.copy()

            prog_w = int(W * min(1.0, (global_frame_idx + 1) / total_frames))
            frame[H - 6:H, 0:prog_w] = [0, 114, 206]

            proc.stdin.write(frame.tobytes())
            global_frame_idx += 1

        print(f"  Streamed animated Slide {s_idx+1}/8 ({n_frames} frames)", flush=True)

    proc.stdin.close()
    ret = proc.wait()
    ffmpeg_log_file.close()
    if ret != 0:
        with open(ffmpeg_log_path, "r", encoding="utf-8", errors="ignore") as lf:
            print("FFMPEG ERROR:", lf.read()[-2000:], file=sys.stderr)
        sys.exit(ret)

    print(f"SUCCESS: Created animated {out_mp4}", flush=True)


if __name__ == "__main__":
    main()
