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
TRANS_DUR = 0.45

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
    path = os.path.join(FONT_DIR, name)
    return ImageFont.truetype(path, size)

F_TITLE_HERO = load_font("segoeuib.ttf", 42)
F_SUB_HERO = load_font("segoeui.ttf", 24)
F_HDR = load_font("segoeuib.ttf", 34)
F_HDR_SMALL = load_font("segoeuib.ttf", 20)
F_CARD_TITLE = load_font("segoeuib.ttf", 26)
F_BODY = load_font("segoeui.ttf", 22)
F_BODY_B = load_font("segoeuib.ttf", 22)
F_SMALL = load_font("segoeui.ttf", 19)
F_SMALL_B = load_font("segoeuib.ttf", 19)
F_TINY = load_font("segoeui.ttf", 16)
F_MONO = load_font("consolab.ttf", 20)
F_MONO_SM = load_font("consola.ttf", 17)
F_BIG_STAT = load_font("segoeuib.ttf", 46)


def draw_rounded_rect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    cur = []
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
    lines = wrap_text(draw, text, font, max_width)
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        bbox = draw.textbbox((0, 0), "Ag", font=font)
        y += (bbox[3] - bbox[1]) + line_spacing
    return y


def make_chrome_base(slide_num, total_slides, slide_title):
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)

    # Top Navy Header Bar
    d.rectangle([0, 0, W, 104], fill=NAVY + (255,))
    d.rectangle([0, 98, W, 104], fill=BLUE + (255,))

    # IEEE Access Tag
    draw_rounded_rect(d, [48, 22, 235, 80], radius=8, fill=BLUE + (255,))
    d.text((66, 36), "IEEE ACCESS", font=F_HDR_SMALL, fill=WHITE + (255,))

    # Slide Title
    d.text((260, 31), slide_title, font=F_HDR, fill=WHITE + (255,))

    # Slide Counter Pill
    pill_text = f"Slide {slide_num} / {total_slides}"
    draw_rounded_rect(d, [W - 210, 28, W - 48, 76], radius=22, fill=NAVY_DARK + (255,), outline=(70, 130, 190, 255), width=2)
    bbox = d.textbbox((0, 0), pill_text, font=F_HDR_SMALL)
    tw = bbox[2] - bbox[0]
    d.text((W - 129 - tw // 2, 39), pill_text, font=F_HDR_SMALL, fill=WHITE + (255,))

    # Footer Bar
    d.rectangle([0, H - 52, W, H], fill=(238, 242, 248, 255))
    d.line([0, H - 52, W, H - 52], fill=BORDER + (255,), width=1)
    d.text((48, H - 38), "Reddy et al.  |  Explainable & Uncertainty-Aware Hierarchical Fuzzy Inference Framework (T1 vs. IT2)", font=F_TINY, fill=TEXT_MUTED + (255,))
    d.text((W - 385, H - 38), "github.com/krishnayerasi/faculty-it2-fis", font=F_TINY, fill=NAVY + (255,))
    return img


def make_layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


# ============================================================
# MATPLOTLIB FIGURE GENERATORS
# ============================================================
def render_mf_plot(out_path, fou_alpha=1.0):
    fig, ax = plt.subplots(figsize=(10.2, 6.4), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FAFCFF")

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

    x = np.linspace(0, 100, 1001)
    delta = 6.0 * fou_alpha

    terms = [
        ("Low",        lambda z: trap(z, 0, 0, 25, 45),   lambda z: trap(z, 0, 0, 25 + delta, 45 + delta), lambda z: trap(z, 0, 0, 25 - delta, 45 - delta), "#0072CE"),
        ("Moderate",   lambda z: tri(z, 25, 45, 65),      lambda z: trap(z, 25 - delta, 45 - delta*0.4, 45 + delta*0.4, 65 + delta), lambda z: tri(z, 25 + delta, 45, 65 - delta), "#0D9488"),
        ("High",       lambda z: tri(z, 45, 65, 85),      lambda z: trap(z, 45 - delta, 65 - delta*0.4, 65 + delta*0.4, 85 + delta), lambda z: tri(z, 45 + delta, 65, 85 - delta), "#D9531E"),
        ("Very High",  lambda z: trap(z, 65, 85, 100, 100), lambda z: trap(z, 65 - delta, 85 - delta, 100, 100), lambda z: trap(z, 65 + delta, 85 + delta, 100, 100), "#7C3AED"),
    ]

    for name, fn_t1, fn_u, fn_l, col in terms:
        y_t1 = fn_t1(x)
        ax.plot(x, y_t1, "--", color=col, lw=2.0, alpha=0.85, label=f"{name} (T1)")
        if fou_alpha > 0.01:
            y_u = fn_u(x)
            y_l = np.minimum(fn_l(x), y_u)
            ax.fill_between(x, y_l, y_u, color=col, alpha=0.16 * fou_alpha)
            ax.plot(x, y_u, "-", color=col, lw=2.2, label=f"{name} UMF" if name == "Low" else None)
            ax.plot(x, y_l, ":", color=col, lw=2.0, label=f"{name} LMF" if name == "Low" else None)

    ax.set_xlim(0, 100)
    ax.set_ylim(-0.03, 1.06)
    ax.set_xticks([0, 25, 45, 65, 85, 100])
    ax.set_xlabel("Input KPI Score (0–100)", fontsize=13, fontweight="bold", color="#1E293B")
    ax.set_ylabel("Membership Degree μ(x)", fontsize=13, fontweight="bold", color="#1E293B")
    title = "Type-1 Membership Functions (Dashed)" if fou_alpha < 0.05 else f"T1 (Dashed) vs. IT2 UMF/LMF with FOU (δ = {delta:.1f})"
    ax.set_title(title, fontsize=15, fontweight="bold", color="#003B71", pad=12)
    ax.grid(True, linestyle=":", alpha=0.45, color="#94A3B8")
    ax.legend(loc="upper right", fontsize=9.5, ncol=2, framealpha=0.92)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def render_corr_plot(out_path, progress=1.0):
    fig, ax = plt.subplots(figsize=(9.5, 5.8), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FAFCFF")

    kpis = ["SEP\n(Exam Perf.)", "CL\n(Cont. Learn)", "AM\n(Acad. Mgmt)", "AC\n(Activity Coord.)", "RC\n(Research)"]
    t1_r = [0.050, 0.126, 0.139, 0.371, 0.851]
    it2_r = [0.025, 0.111, 0.147, 0.359, 0.858]
    y = np.arange(len(kpis))
    h = 0.34

    t1_vals = [v * progress for v in t1_r]
    it2_vals = [v * progress for v in it2_r]

    b1 = ax.barh(y + h/2, t1_vals, height=h, color="#D9531E", alpha=0.88, label="Type-1 (T1)")
    b2 = ax.barh(y - h/2, it2_vals, height=h, color="#0072CE", alpha=0.92, label="Interval Type-2 (IT2)")

    if progress > 0.85:
        for bar, val in zip(b1, t1_r):
            ax.text(bar.get_width() + 0.015, bar.get_y() + bar.get_height()/2, f"{val:.3f}", va="center", fontsize=11, color="#9A3412", fontweight="bold")
        for bar, val in zip(b2, it2_r):
            ax.text(bar.get_width() + 0.015, bar.get_y() + bar.get_height()/2, f"{val:.3f}", va="center", fontsize=11, color="#003B71", fontweight="bold")

    ax.set_yticks(y)
    ax.set_yticklabels(kpis, fontsize=12, fontweight="bold", color="#1E293B")
    ax.set_xlim(0, 1.02)
    ax.set_xlabel("Pearson Correlation (r) with Final Performance Grade", fontsize=13, fontweight="bold", color="#1E293B")
    ax.set_title("KPI Correlation with Final Grade (N = 1,000 Profiles)", fontsize=15, fontweight="bold", color="#003B71", pad=12)
    ax.grid(True, axis="x", linestyle=":", alpha=0.5)
    ax.legend(loc="lower right", fontsize=12, framealpha=0.95)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def render_noise_plot(out_path, progress=1.0):
    fig, ax = plt.subplots(figsize=(10.2, 6.2), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FAFCFF")

    snrs = ["40 dB\n(Very Low)", "30 dB\n(Low)", "20 dB\n(Realistic)", "10 dB\n(High Noise)"]
    t1_rmse = [0.0991, 0.3136, 1.0008, 3.1480]
    it2_rmse = [0.0925, 0.2930, 0.8846, 2.7699]
    imps = ["6.7% ↓", "6.6% ↓", "11.6% ↓", "12.0% ↓"]

    x = np.arange(len(snrs))
    w = 0.35

    t1_v = [v * progress for v in t1_rmse]
    it2_v = [v * progress for v in it2_rmse]

    b1 = ax.bar(x - w/2, t1_v, width=w, color="#D9531E", alpha=0.88, label="Type-1 Baseline (T1)")
    b2 = ax.bar(x + w/2, it2_v, width=w, color="#0072CE", alpha=0.92, label="Interval Type-2 (IT2)")

    if progress > 0.9:
        for i in range(len(snrs)):
            ax.text(x[i] - w/2, t1_rmse[i] + 0.06, f"{t1_rmse[i]:.3f}", ha="center", fontsize=10, color="#9A3412", fontweight="bold")
            ax.text(x[i] + w/2, it2_rmse[i] + 0.06, f"{it2_rmse[i]:.3f}", ha="center", fontsize=10, color="#003B71", fontweight="bold")
            top_y = max(t1_rmse[i], it2_rmse[i]) + 0.28
            ax.text(x[i], top_y, imps[i], ha="center", fontsize=11.5, fontweight="bold",
                    color="#FFFFFF", bbox=dict(boxstyle="round,pad=0.28", fc="#0D9488", ec="none"))

    # Highlight 20 dB realistic box
    ax.axvspan(1.55, 2.45, color="#E0F2FE", alpha=0.55, zorder=0)

    ax.set_xticks(x)
    ax.set_xticklabels(snrs, fontsize=12, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, 3.85)
    ax.set_ylabel("Mean RMSE (Performance Grade Points)", fontsize=13, fontweight="bold", color="#1E293B")
    ax.set_title("Monte Carlo Noise Robustness (200,000 Evaluations, p < 0.001)", fontsize=15, fontweight="bold", color="#003B71", pad=12)
    ax.grid(True, axis="y", linestyle=":", alpha=0.5)
    ax.legend(loc="upper left", fontsize=12, framealpha=0.95)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


# ============================================================
# SLIDE BUILDERS (Return base + list of (start_frac, end_frac, layer_fn))
# ============================================================
def build_slide1_layers(assets_dir):
    # Hero Title Slide
    base = Image.new("RGBA", (W, H), NAVY_DARK + (255,))
    d = ImageDraw.Draw(base)
    # Subtle geometric accent circles/stripes
    d.rectangle([0, 0, W, 16], fill=BLUE + (255,))
    d.rectangle([0, H - 52, W, H], fill=(0, 28, 60, 255))
    d.text((48, H - 38), "IEEE Access Presentation  |  3.6-Minute Technical Overview", font=F_TINY, fill=(180, 205, 235, 255))

    # Main white card
    draw_rounded_rect(d, [80, 70, W - 80, H - 90], radius=22, fill=WHITE + (255,))
    d.rectangle([80, 70, 98, H - 90], fill=BLUE + (255,))

    # IEEE Access badge
    draw_rounded_rect(d, [140, 110, 480, 158], radius=10, fill=NAVY + (255,))
    d.text((164, 122), "IEEE ACCESS  •  REGULAR PAPER", font=F_HDR_SMALL, fill=WHITE + (255,))

    draw_rounded_rect(d, [505, 110, 880, 158], radius=10, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    d.text((528, 122), "EXPLAINABLE FUZZY SYSTEMS", font=F_HDR_SMALL, fill=TEAL + (255,))

    # Layer 1: Title
    l1 = make_layer()
    d1 = ImageDraw.Draw(l1)
    title = (
        "An Explainable and Uncertainty-Aware Hierarchical Fuzzy Inference "
        "Framework for Robust Faculty Performance Evaluation: "
        "A Comparative Analysis of Type-1 and Interval Type-2 Fuzzy Systems"
    )
    draw_wrapped_text(d1, (140, 195), title, F_TITLE_HERO, NAVY_DARK + (255,), W - 280, line_spacing=12)

    # Layer 2: Authors
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    d2.line([140, 445, W - 140, 445], fill=BORDER + (255,), width=2)
    d2.text((140, 465), "AUTHORS & AFFILIATIONS", font=F_SMALL_B, fill=BLUE + (255,))

    authors = [
        ("Yerasi Krishna Narasimha Reddy", "Manipal Institute of Technology, MAHE, Manipal"),
        ("Dr. Anna Merine George", "BMS Institute of Technology & Management, Bengaluru"),
        ("Dr. Mary Ann George", "Independent Researcher, Manipal, India"),
        ("Dr. Susan G Varghese (Corresponding)", "Manipal Institute of Technology, MAHE, Manipal"),
        ("Dr. Ciji Pearl Kurian", "Mar Baselios Christian College of Engg. & Tech., Peermade"),
    ]
    positions = [(140, 510), (700, 510), (1260, 510), (140, 625), (700, 625)]
    for (name, aff), (ax, ay) in zip(authors, positions):
        draw_rounded_rect(d2, [ax, ay, ax + 530, ay + 95], radius=12, fill=BG + (255,), outline=BORDER + (255,), width=1)
        d2.text((ax + 18, ay + 14), name, font=F_BODY_B, fill=NAVY + (255,))
        draw_wrapped_text(d2, (ax + 18, ay + 46), aff, F_TINY, TEXT_BODY + (255,), 495, line_spacing=4)

    # Layer 3: Key Badges
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    badges = [
        ("128 Rules", "2-Stage Monotonic FIS", BLUE),
        ("Nie–Tan + KM", "Hybrid Defuzzification", TEAL),
        ("200,000 Runs", "Monte Carlo Validated", AMBER),
        ("Glass-Box XAI", "Open-Source + Live Demo", NAVY),
    ]
    bx = 140
    for big, sub, col in badges:
        draw_rounded_rect(d3, [bx, 765, bx + 385, 925], radius=14, fill=col + (255,))
        d3.text((bx + 24, 788), big, font=F_HDR, fill=WHITE + (255,))
        d3.text((bx + 24, 845), sub, font=F_BODY, fill=(230, 240, 255, 255))
        bx += 410

    return base, [
        (0.02, 0.14, l1),
        (0.28, 0.42, l2),
        (0.55, 0.70, l3),
    ]


def build_slide2_layers(assets_dir):
    base = make_chrome_base(2, 8, "Motivation & Research Gaps")
    d = ImageDraw.Draw(base)
    d.text((64, 132), "Why High-Stakes Faculty Appraisal Needs Both Uncertainty Modeling & Interpretability", font=F_CARD_TITLE, fill=NAVY + (255,))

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

    layers = []
    cx = 64
    for i, (ctitle, col, bg_col, bullets) in enumerate(cards):
        ly = make_layer()
        dl = ImageDraw.Draw(ly)
        draw_rounded_rect(dl, [cx, 190, cx + 572, 825], radius=18, fill=WHITE + (255,), outline=col + (255,), width=3)
        draw_rounded_rect(dl, [cx, 190, cx + 572, 268], radius=18, fill=col + (255,))
        dl.rectangle([cx, 245, cx + 572, 268], fill=col + (255,))
        dl.text((cx + 24, 214), ctitle, font=F_CARD_TITLE, fill=WHITE + (255,))

        by = 305
        for b in bullets:
            draw_rounded_rect(dl, [cx + 24, by, cx + 548, by + 105], radius=10, fill=bg_col + (255,))
            dl.ellipse([cx + 42, by + 22, cx + 54, by + 34], fill=col + (255,))
            draw_wrapped_text(dl, (cx + 70, by + 15), b, F_BODY, TEXT_DARK + (255,), 460, line_spacing=6)
            by += 124
        layers.append((0.06 + i * 0.24, 0.18 + i * 0.24, ly))
        cx += 610

    # Bottom takeaway banner
    l4 = make_layer()
    d4 = ImageDraw.Draw(l4)
    draw_rounded_rect(d4, [64, 860, W - 64, 985], radius=14, fill=NAVY + (255,))
    d4.text((96, 886), "DESIGN OBJECTIVE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    d4.text((315, 886), "Fairly compare Type-1 (T1) and Interval Type-2 (IT2) on an identical monotonic 128-rule base,", font=F_BODY, fill=WHITE + (255,))
    d4.text((315, 926), "verifying noise robustness, uncertainty calibration, and full open-source reproducibility.", font=F_BODY, fill=WHITE + (255,))
    layers.append((0.76, 0.88, l4))

    return base, layers


def build_slide3_layers(assets_dir):
    base = make_chrome_base(3, 8, "Two-Stage Hierarchical Sugeno Architecture")
    d = ImageDraw.Draw(base)

    # Top comparison banner
    draw_rounded_rect(d, [64, 130, W - 64, 206], radius=12, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    d.text((92, 152), "Taming Rule Explosion:", font=F_BODY_B, fill=NAVY + (255,))
    d.text((365, 152), "Flat 5-Input System = 4⁵ = 1,024 rules", font=F_BODY, fill=AMBER + (255,))
    d.text((795, 152), "→", font=F_HDR, fill=TEXT_MUTED + (255,))
    d.text((855, 152), "2-Stage Cascaded Hierarchy = 4³ + 4³ = 128 rules (87.5% Reduction)", font=F_BODY_B, fill=TEAL + (255,))

    # Layer 1: Stage 1 Diagram (left)
    l1 = make_layer()
    d1 = ImageDraw.Draw(l1)
    draw_rounded_rect(d1, [64, 232, 920, 740], radius=18, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d1.text((96, 255), "STAGE 1: Teaching Effectiveness", font=F_CARD_TITLE, fill=BLUE + (255,))

    inputs1 = [("AM", "Academic\nManagement"), ("SEP", "Student Exam\nPerformance"), ("CL", "Continuous\nLearning")]
    ix = 96
    for code, desc in inputs1:
        draw_rounded_rect(d1, [ix, 315, ix + 245, 425], radius=12, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
        d1.text((ix + 20, 328), code, font=F_CARD_TITLE, fill=NAVY + (255,))
        d1.text((ix + 20, 362), desc, font=F_TINY, fill=TEXT_BODY + (255,))
        d1.line([ix + 122, 425, ix + 122, 490], fill=BLUE + (255,), width=3)
        d1.polygon([(ix + 114, 480), (ix + 130, 480), (ix + 122, 495)], fill=BLUE + (255,))
        ix += 275

    draw_rounded_rect(d1, [130, 498, 855, 622], radius=14, fill=NAVY + (255,))
    d1.text((160, 518), "Stage 1 Sugeno FIS  •  64 Rules (4³)", font=F_CARD_TITLE, fill=WHITE + (255,))
    d1.text((160, 560), "Equal Rule Weights: w = [1/3, 1/3, 1/3]  |  Consequents: [20, 45, 65, 85]", font=F_SMALL, fill=(190, 225, 255, 255))

    d1.line([492, 622, 492, 660], fill=NAVY + (255,), width=3)
    draw_rounded_rect(d1, [205, 660, 780, 720], radius=12, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    d1.text((235, 676), "Intermediate Output: Teaching Score (0–100)", font=F_BODY_B, fill=TEAL + (255,))

    # Layer 2: Stage 2 Diagram (right)
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [960, 232, W - 64, 740], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d2.text((992, 255), "STAGE 2: Overall Performance Grade", font=F_CARD_TITLE, fill=TEAL + (255,))

    inputs2 = [("TS", "Teaching Score\n(from Stage 1)"), ("AC", "Activity\nCoordination"), ("RC", "Research\nContribution (2×)")]
    ix = 992
    for idx, (code, desc) in enumerate(inputs2):
        fill_c = AMBER_LIGHT if idx == 2 else TEAL_LIGHT
        out_c = AMBER if idx == 2 else TEAL
        draw_rounded_rect(d2, [ix, 315, ix + 255, 425], radius=12, fill=fill_c + (255,), outline=out_c + (255,), width=2)
        d2.text((ix + 18, 328), code, font=F_CARD_TITLE, fill=NAVY_DARK + (255,))
        d2.text((ix + 18, 362), desc, font=F_TINY, fill=TEXT_BODY + (255,))
        d2.line([ix + 127, 425, ix + 127, 490], fill=out_c + (255,), width=3)
        d2.polygon([(ix + 119, 480), (ix + 135, 480), (ix + 127, 495)], fill=out_c + (255,))
        ix += 285

    draw_rounded_rect(d2, [1015, 498, W - 115, 622], radius=14, fill=NAVY_DARK + (255,))
    d2.text((1045, 518), "Stage 2 Sugeno FIS  •  64 Rules (4³)", font=F_CARD_TITLE, fill=WHITE + (255,))
    d2.text((1045, 560), "Research-Weighted: w = [0.25, 0.25, 0.50]  |  Levels: [25, 50, 67, 83, 95]", font=F_SMALL, fill=(190, 225, 255, 255))

    d2.line([1410, 622, 1410, 660], fill=NAVY_DARK + (255,), width=3)
    draw_rounded_rect(d2, [1075, 660, W - 175, 720], radius=12, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
    d2.text((1115, 676), "Final Performance Grade: Poor → Excellent (0–100)", font=F_BODY_B, fill=NAVY + (255,))

    # Arrow connecting Stage 1 to Stage 2
    d2.line([780, 690, 945, 690, 945, 370, 988, 370], fill=TEAL + (255,), width=4)
    d2.polygon([(978, 362), (978, 378), (994, 370)], fill=TEAL + (255,))

    # Layer 3: Monotonic Rule Base Verification
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [64, 765, W - 64, 985], radius=16, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    stats = [
        ("Identical Rule Base", "T1 and IT2 share the exact same 128 zero-order Sugeno rules for a fair comparison.", BLUE),
        ("Monotonic by Construction", "outIdx = round(Σ wⱼ · iⱼ): improving any input KPI never lowers the rule consequent.", TEAL),
        ("Exhaustively Verified", "0 / 4,096 pairwise rule violations per stage; 128 / 128 rules confirmed reachable.", NAVY),
    ]
    sx = 96
    for stitle, sdesc, scol in stats:
        draw_rounded_rect(d3, [sx, 788, sx + 550, 962], radius=12, fill=BG + (255,), outline=BORDER + (255,), width=1)
        d3.rectangle([sx, 788, sx + 550, 798], fill=scol + (255,))
        d3.text((sx + 20, 815), stitle, font=F_CARD_TITLE, fill=scol + (255,))
        draw_wrapped_text(d3, (sx + 20, 858), sdesc, F_SMALL, TEXT_BODY + (255,), 510, line_spacing=6)
        sx += 588

    return base, [
        (0.08, 0.20, l1),
        (0.36, 0.48, l2),
        (0.68, 0.80, l3),
    ]


def build_slide4_layers(assets_dir):
    base = make_chrome_base(4, 8, "Membership Functions & Footprint of Uncertainty (FOU)")
    p1 = os.path.join(assets_dir, "mf_t1.png")
    p2 = os.path.join(assets_dir, "mf_it2.png")
    render_mf_plot(p1, fou_alpha=0.0)
    render_mf_plot(p2, fou_alpha=1.0)

    img1 = Image.open(p1).convert("RGBA").resize((1110, 700), Image.Resampling.LANCZOS)
    img2 = Image.open(p2).convert("RGBA").resize((1110, 700), Image.Resampling.LANCZOS)

    d = ImageDraw.Draw(base)
    draw_rounded_rect(d, [56, 138, 1188, 865], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base.alpha_composite(img1, (66, 150))

    # Layer 1: IT2 FOU Overlay on chart
    l1 = make_layer()
    l1.alpha_composite(img2, (66, 150))

    # Layer 2: Right Cards (Linguistic Partition + Breakpoints)
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [1220, 138, W - 56, 485], radius=16, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d2.text((1250, 162), "4 Overlapping Linguistic Terms", font=F_CARD_TITLE, fill=NAVY + (255,))
    bps = [
        ("Low", "[0, 0, 25, 45]", BLUE),
        ("Moderate", "[25, 45, 65]", TEAL),
        ("High", "[45, 65, 85]", AMBER),
        ("Very High", "[65, 85, 100, 100]", (124, 58, 237)),
    ]
    by = 215
    for name, rng, col in bps:
        draw_rounded_rect(d2, [1250, by, W - 86, by + 50], radius=8, fill=BG + (255,))
        d2.ellipse([1268, by + 16, 1284, by + 32], fill=col + (255,))
        d2.text((1300, by + 11), name, font=F_BODY_B, fill=TEXT_DARK + (255,))
        d2.text((1490, by + 12), rng, font=F_MONO, fill=col + (255,))
        by += 60
    d2.text((1250, 452), "20-pt adjacent overlap → gap-free [0, 100] coverage", font=F_TINY, fill=TEXT_MUTED + (255,))

    # Layer 3: Optimal delta=6 card + bottom note
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [1220, 510, W - 56, 865], radius=16, fill=NAVY + (255,))
    d3.text((1250, 536), "Diagnostic Sweep for FOU Width δ", font=F_CARD_TITLE, fill=(125, 211, 252, 255))
    d3.text((1250, 582), "Candidates: δ in {2, 3, 4, 5, 6, 7, 8, 10, 12, 15}", font=F_SMALL, fill=WHITE + (255,))
    draw_rounded_rect(d3, [1250, 628, W - 86, 760], radius=12, fill=BLUE + (255,))
    d3.text((1275, 644), "Selected Optimal:  δ = 6", font=F_HDR, fill=WHITE + (255,))
    d3.text((1275, 700), "Mean Uncertainty Band Width: 14.38 pts", font=F_BODY_B, fill=(224, 242, 254, 255))
    draw_wrapped_text(d3, (1250, 780), "Wide enough to signal borderline profiles, narrow enough to remain actionable.", F_SMALL, (203, 213, 225, 255), 580, line_spacing=6)

    draw_rounded_rect(d3, [56, 890, W - 56, 985], radius=12, fill=TEAL_LIGHT + (255,), outline=TEAL + (255,), width=2)
    d3.text((88, 922), "KEY INSIGHT:  T1 outputs a single scalar membership; IT2 bounds imprecision between Upper (UMF) and Lower (LMF) curves.", font=F_BODY_B, fill=TEAL + (255,))

    return base, [
        (0.25, 0.42, l1),
        (0.05, 0.18, l2),
        (0.55, 0.72, l3),
    ]


def build_slide5_layers(assets_dir):
    base = make_chrome_base(5, 8, "Hybrid Defuzzification Strategy: Nie–Tan + Karnik–Mendel")
    d = ImageDraw.Draw(base)

    # Top problem motivation bar
    draw_rounded_rect(d, [64, 132, W - 64, 220], radius=14, fill=AMBER_LIGHT + (255,), outline=AMBER + (255,), width=2)
    d.text((96, 152), "WHY HYBRID?", font=F_BODY_B, fill=AMBER + (255,))
    d.text((285, 152), "Standard Karnik–Mendel (KM) type-reduction uses discrete switch points that can introduce", font=F_BODY, fill=TEXT_DARK + (255,))
    d.text((285, 182), "small non-monotonic jumps in the crisp score. We decouple the crisp grade from the uncertainty band.", font=F_BODY, fill=TEXT_DARK + (255,))

    # Layer 1: Left Card (Nie-Tan)
    l1 = make_layer()
    d1 = ImageDraw.Draw(l1)
    draw_rounded_rect(d1, [64, 248, 932, 770], radius=18, fill=WHITE + (255,), outline=BLUE + (255,), width=3)
    draw_rounded_rect(d1, [64, 248, 932, 326], radius=18, fill=BLUE + (255,))
    d1.rectangle([64, 302, 932, 326], fill=BLUE + (255,))
    d1.text((96, 272), "1. Nie–Tan (NT) Averaging  →  Crisp Grade", font=F_CARD_TITLE, fill=WHITE + (255,))

    draw_rounded_rect(d1, [96, 354, 900, 445], radius=12, fill=BLUE_LIGHT + (255,))
    d1.text((120, 384), "f_NT(r) = [ f_L(r) + f_U(r) ] / 2", font=load_font("consolab.ttf", 26), fill=NAVY + (255,))
    draw_rounded_rect(d1, [96, 465, 900, 560], radius=12, fill=BLUE_LIGHT + (255,))
    d1.text((120, 496), "y_crisp = Σ [ f_NT(r) · y(r) ] / Σ f_NT(r)", font=load_font("consolab.ttf", 26), fill=NAVY + (255,))

    nt_pts = [
        "Closed-form arithmetic mean of lower & upper firing strengths.",
        "Completely eliminates discrete KM switch-point artifacts.",
        "Preserves smooth, monotone crisp decisions across criteria.",
    ]
    py = 590
    for p in nt_pts:
        d1.ellipse([106, py + 10, 120, py + 24], fill=BLUE + (255,))
        d1.text((138, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
        py += 50

    # Layer 2: Right Card (Karnik-Mendel)
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [988, 248, W - 64, 770], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=3)
    draw_rounded_rect(d2, [988, 248, W - 64, 326], radius=18, fill=TEAL + (255,))
    d2.rectangle([988, 302, W - 64, 326], fill=TEAL + (255,))
    d2.text((1020, 272), "2. Karnik–Mendel (KM)  →  Uncertainty Band", font=F_CARD_TITLE, fill=WHITE + (255,))

    draw_rounded_rect(d2, [1020, 354, W - 96, 445], radius=12, fill=TEAL_LIGHT + (255,))
    d2.text((1044, 384), "Interval = [ y_L , y_R ]    |    Width  w = y_R − y_L", font=load_font("consolab.ttf", 25), fill=TEAL + (255,))
    draw_rounded_rect(d2, [1020, 465, W - 96, 560], radius=12, fill=TEAL_LIGHT + (255,))
    d2.text((1044, 496), "y_L = min centroid    ,    y_R = max centroid", font=load_font("consolab.ttf", 25), fill=TEAL + (255,))

    km_pts = [
        "Retained exclusively to compute calibrated interval bounds.",
        "Never alters the Nie–Tan crisp evaluation grade.",
        "Narrow w = clear decision; Wide w = borderline profile flag.",
    ]
    py = 590
    for p in km_pts:
        d2.ellipse([1030, py + 10, 1044, py + 24], fill=TEAL + (255,))
        d2.text((1062, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
        py += 50

    # Layer 3: Bottom visual interval illustration
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [64, 798, W - 64, 985], radius=16, fill=NAVY_DARK + (255,))
    d3.text((100, 822), "DECISION OUTPUT EXAMPLE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    d3.text((100, 862), "Crisp Grade (NT) + Confidence Band (KM)", font=F_SMALL, fill=(203, 213, 225, 255))

    # Scale bar from 0 to 100
    bx0, bx1, by0 = 620, W - 120, 888
    d3.rounded_rectangle([bx0, by0, bx1, by0 + 18], radius=9, fill=(51, 65, 85, 255))
    # Interval [69.3, 85.3]
    px_l = int(bx0 + 0.693 * (bx1 - bx0))
    px_r = int(bx0 + 0.853 * (bx1 - bx0))
    px_c = int(bx0 + 0.773 * (bx1 - bx0))
    d3.rounded_rectangle([px_l, by0 - 4, px_r, by0 + 22], radius=10, fill=TEAL + (255,))
    d3.ellipse([px_c - 12, by0 - 3, px_c + 12, by0 + 21], fill=WHITE + (255,), outline=BLUE + (255,), width=4)
    d3.text((px_l - 35, by0 - 44), "y_L = 69.3", font=F_MONO_SM, fill=(153, 246, 228, 255))
    d3.text((px_r - 45, by0 - 44), "y_R = 85.3", font=F_MONO_SM, fill=(153, 246, 228, 255))
    d3.text((px_c - 75, by0 + 34), "y_crisp = 77.3", font=F_MONO, fill=WHITE + (255,))

    return base, [
        (0.15, 0.30, l1),
        (0.50, 0.65, l2),
        (0.74, 0.88, l3),
    ]


def build_slide6_layers(assets_dir):
    base = make_chrome_base(6, 8, "Validation Suite & Rubric Fidelity (N = 1,000 Profiles)")
    p1 = os.path.join(assets_dir, "corr_50.png")
    p2 = os.path.join(assets_dir, "corr_100.png")
    render_corr_plot(p1, progress=0.55)
    render_corr_plot(p2, progress=1.0)

    img1 = Image.open(p1).convert("RGBA").resize((1010, 620), Image.Resampling.LANCZOS)
    img2 = Image.open(p2).convert("RGBA").resize((1010, 620), Image.Resampling.LANCZOS)

    d = ImageDraw.Draw(base)
    draw_rounded_rect(d, [56, 136, 1086, 780], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base.alpha_composite(img1, (66, 148))

    l1 = make_layer()
    l1.alpha_composite(img2, (66, 148))

    # Layer 2: Right Top Card - Output Distribution Fidelity
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [1116, 136, W - 56, 445], radius=16, fill=WHITE + (255,), outline=BLUE + (255,), width=2)
    d2.text((1146, 158), "1. Output Distribution Fidelity", font=F_CARD_TITLE, fill=NAVY + (255,))
    draw_rounded_rect(d2, [1146, 212, 1480, 345], radius=12, fill=AMBER_LIGHT + (255,))
    d2.text((1168, 226), "T1 Mean Grade", font=F_SMALL_B, fill=AMBER + (255,))
    d2.text((1168, 260), "80.02", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d2.text((1168, 314), "SD: 10.92 | Range: [44.4, 95]", font=F_TINY, fill=TEXT_MUTED + (255,))

    draw_rounded_rect(d2, [1504, 212, W - 86, 345], radius=12, fill=BLUE_LIGHT + (255,))
    d2.text((1526, 226), "IT2 Mean Grade", font=F_SMALL_B, fill=BLUE + (255,))
    d2.text((1526, 260), "79.15", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d2.text((1526, 314), "SD: 10.56 | Band: 14.38 pts", font=F_TINY, fill=TEXT_MUTED + (255,))

    d2.text((1146, 372), "Near-identical distributions confirm FOU preserves", font=F_SMALL, fill=TEXT_BODY + (255,))
    d2.text((1146, 400), "rubric structure without distorting KPI weighting.", font=F_SMALL, fill=TEXT_BODY + (255,))

    # Layer 3: Right Bottom Card - Face Validation & Sensitivity
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [1116, 470, W - 56, 780], radius=16, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d3.text((1146, 492), "2. Face Validation (10 Extreme Cases)", font=F_CARD_TITLE, fill=TEAL + (255,))

    fv_rows = [
        ("Stage-1 Exact Label Match", "9 / 10 (Both T1 & IT2)"),
        ("Stage-2 Exact Label Match", "8 / 10 (Boundary overlaps)"),
        ("IT2 Interval Coverage", "9 / 10 Expected Constants"),
        ("RC Sensitivity Sweep Range", "32.82 pts (Dominant KPI)"),
    ]
    fy = 552
    for label, val in fv_rows:
        draw_rounded_rect(d3, [1146, fy, W - 86, fy + 44], radius=8, fill=BG + (255,))
        d3.text((1164, fy + 10), label, font=F_SMALL, fill=TEXT_BODY + (255,))
        d3.text((1505, fy + 10), val, font=F_SMALL_B, fill=NAVY + (255,))
        fy += 54

    # Bottom summary strip
    draw_rounded_rect(d3, [56, 810, W - 56, 985], radius=14, fill=NAVY + (255,))
    d3.text((92, 838), "SURFACE & MONOTONICITY VERIFICATION:", font=F_BODY_B, fill=(125, 211, 252, 255))
    d3.text((92, 882), "• All 3D response surfaces are smooth with zero ridges or holes.", font=F_BODY, fill=WHITE + (255,))
    d3.text((92, 922), "• T1 sweeps: 100% strictly monotonic; IT2 sweeps: monotone within < 1.4% local artifact on RC at very low scores.", font=F_BODY, fill=WHITE + (255,))

    return base, [
        (0.08, 0.22, l2),
        (0.38, 0.55, l1),
        (0.65, 0.80, l3),
    ]


def build_slide7_layers(assets_dir):
    base = make_chrome_base(7, 8, "Monte Carlo Noise Robustness (200,000 Evaluations)")
    p1 = os.path.join(assets_dir, "noise_50.png")
    p2 = os.path.join(assets_dir, "noise_100.png")
    render_noise_plot(p1, progress=0.55)
    render_noise_plot(p2, progress=1.0)

    img1 = Image.open(p1).convert("RGBA").resize((1090, 660), Image.Resampling.LANCZOS)
    img2 = Image.open(p2).convert("RGBA").resize((1090, 660), Image.Resampling.LANCZOS)

    d = ImageDraw.Draw(base)
    draw_rounded_rect(d, [56, 136, 1166, 820], radius=16, fill=WHITE + (255,), outline=BORDER + (255,), width=2)
    base.alpha_composite(img1, (66, 148))

    l1 = make_layer()
    l1.alpha_composite(img2, (66, 148))

    # Layer 2: Experiment Protocol Card
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [1196, 136, W - 56, 405], radius=16, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    d2.text((1226, 158), "Experimental Design", font=F_CARD_TITLE, fill=NAVY + (255,))
    proto = [
        "1,000 synthetic faculty profiles (seed = 42)",
        "50 independent Gaussian noise runs / profile",
        "4 SNR levels: 40, 30, 20 (realistic), 10 dB",
        "2 systems (T1 vs IT2) = 200,000 evaluations",
    ]
    py = 212
    for p in proto:
        d2.ellipse([1234, py + 10, 1246, py + 22], fill=BLUE + (255,))
        d2.text((1262, py + 2), p, font=F_SMALL, fill=TEXT_BODY + (255,))
        py += 44

    # Layer 3: Key Reduction Highlights
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [1196, 430, W - 56, 610], radius=16, fill=BLUE + (255,))
    d3.text((1228, 452), "11.6% RMSE Reduction", font=F_HDR, fill=WHITE + (255,))
    d3.text((1228, 505), "At 20 dB SNR (Realistic Evaluation Noise)", font=F_BODY_B, fill=(219, 234, 254, 255))
    d3.text((1228, 545), "T1 RMSE: 1.0008   →   IT2 RMSE: 0.8846", font=F_MONO, fill=WHITE + (255,))

    draw_rounded_rect(d3, [1196, 632, W - 56, 820], radius=16, fill=TEAL + (255,))
    d3.text((1228, 654), "12.0% RMSE Reduction", font=F_HDR, fill=WHITE + (255,))
    d3.text((1228, 707), "At 10 dB SNR (High Input Uncertainty)", font=F_BODY_B, fill=(204, 251, 241, 255))
    d3.text((1228, 747), "Paired t-test & Wilcoxon:  p < 0.001 (All SNRs)", font=F_MONO, fill=WHITE + (255,))

    # Bottom takeaway
    draw_rounded_rect(d3, [56, 845, W - 56, 985], radius=14, fill=NAVY_DARK + (255,))
    d3.text((92, 875), "WHY IT2 WINS UNDER NOISE:", font=F_BODY_B, fill=(125, 211, 252, 255))
    d3.text((92, 916), "The Footprint of Uncertainty (FOU) absorbs small random perturbations in KPI scores,", font=F_BODY, fill=WHITE + (255,))
    d3.text((92, 948), "reducing per-profile output standard deviation (Mean Std) across repeated evaluations.", font=F_BODY, fill=WHITE + (255,))

    return base, [
        (0.05, 0.18, l2),
        (0.30, 0.50, l1),
        (0.55, 0.72, l3),
    ]


def build_slide8_layers(assets_dir):
    base = make_chrome_base(8, 8, "Built-In Glass-Box Explainability & Open-Source Deployment")
    d = ImageDraw.Draw(base)

    # Layer 1: Left Glass-Box XAI Card (Fig. 3 Live Demo example)
    l1 = make_layer()
    d1 = ImageDraw.Draw(l1)
    draw_rounded_rect(d1, [56, 136, 1090, 820], radius=18, fill=WHITE + (255,), outline=NAVY + (255,), width=2)
    d1.text((88, 160), "Live Demo Sample Profile  (Glass-Box Audit Trail)", font=F_CARD_TITLE, fill=NAVY + (255,))
    draw_rounded_rect(d1, [88, 210, 1058, 266], radius=10, fill=BG + (255,), outline=BORDER + (255,), width=1)
    d1.text((112, 224), "Inputs:  AM = 82   |   SEP = 45   |   CL = 81   |   AC = 55   |   RC = 74", font=F_MONO, fill=TEXT_DARK + (255,))

    # Side-by-side T1 vs IT2 result cards
    draw_rounded_rect(d1, [88, 290, 558, 520], radius=14, fill=AMBER_LIGHT + (255,), outline=AMBER + (255,), width=2)
    d1.text((112, 310), "Type-1 Baseline (T1)", font=F_BODY_B, fill=AMBER + (255,))
    d1.text((112, 348), "78.6", font=F_BIG_STAT, fill=TEXT_DARK + (255,))
    d1.text((242, 366), "Very Good", font=F_CARD_TITLE, fill=AMBER + (255,))
    d1.text((112, 415), "Teaching Score: 65.0 (High)", font=F_SMALL, fill=TEXT_BODY + (255,))
    d1.text((112, 448), "Interval: Not Available", font=F_SMALL_B, fill=TEXT_MUTED + (255,))
    d1.text((112, 478), "Confidence: Uncalibrated", font=F_SMALL, fill=TEXT_MUTED + (255,))

    draw_rounded_rect(d1, [586, 290, 1058, 520], radius=14, fill=BLUE_LIGHT + (255,), outline=BLUE + (255,), width=2)
    d1.text((610, 310), "Proposed Interval Type-2 (IT2)", font=F_BODY_B, fill=BLUE + (255,))
    d1.text((610, 348), "77.3", font=F_BIG_STAT, fill=NAVY_DARK + (255,))
    d1.text((740, 366), "Very Good", font=F_CARD_TITLE, fill=BLUE + (255,))
    d1.text((610, 415), "Teaching Score: 66.2 (High)", font=F_SMALL, fill=TEXT_BODY + (255,))
    d1.text((610, 448), "Interval: [69.3, 85.3] (w = 16.0)", font=F_SMALL_B, fill=TEAL + (255,))
    d1.text((610, 478), "Confidence: Moderate (Signals Mixed KPIs)", font=F_SMALL, fill=TEAL + (255,))

    # Fired rules & NL explanation box
    draw_rounded_rect(d1, [88, 545, 1058, 792], radius=12, fill=NAVY_DARK + (255,))
    d1.text((114, 565), "BUILT-IN XAI OUTPUTS (No Post-Hoc Approximation):", font=F_SMALL_B, fill=(125, 211, 252, 255))
    xai_lines = [
        "1. Input membership degrees across Low / Moderate / High / Very High",
        "2. Top fired IF–THEN rules with [f_L, f_U, f_NT] firing strengths",
        "3. Calibrated confidence level derived from KM interval width",
        "4. Auto-generated natural-language explanation for faculty audit",
    ]
    xy = 610
    for xl in xai_lines:
        d1.text((120, xy), xl, font=F_SMALL, fill=WHITE + (255,))
        xy += 42

    # Layer 2: Right Deployment & Reproducibility Card
    l2 = make_layer()
    d2 = ImageDraw.Draw(l2)
    draw_rounded_rect(d2, [1120, 136, W - 56, 520], radius=18, fill=WHITE + (255,), outline=TEAL + (255,), width=2)
    d2.text((1150, 160), "Reproducible Deployment Stack", font=F_CARD_TITLE, fill=TEAL + (255,))
    stack = [
        ("MATLAB Validation", "T1_System.m, IT2_System.m, Noise_Robustness.m"),
        ("Python 3.11 + NumPy", "Mirrors MATLAB (< 0.01 pt max difference)"),
        ("Flask REST API", "POST /api/evaluate JSON inference endpoint"),
        ("Interactive Web UI", "HTML5 / Chart.js / GSAP / Three.js live sliders"),
    ]
    sy = 216
    for st, sd in stack:
        draw_rounded_rect(d2, [1150, sy, W - 86, sy + 62], radius=10, fill=BG + (255,))
        d2.text((1170, sy + 8), st, font=F_SMALL_B, fill=NAVY + (255,))
        d2.text((1170, sy + 34), sd, font=F_TINY, fill=TEXT_BODY + (255,))
        sy += 74

    # Layer 3: Public Links & Thank You
    l3 = make_layer()
    d3 = ImageDraw.Draw(l3)
    draw_rounded_rect(d3, [1120, 544, W - 56, 820], radius=18, fill=NAVY + (255,))
    d3.text((1152, 568), "Open-Source Artifacts", font=F_CARD_TITLE, fill=(125, 211, 252, 255))
    d3.text((1152, 620), "Source Code Repository:", font=F_SMALL_B, fill=WHITE + (255,))
    d3.text((1152, 650), "github.com/krishnayerasi/faculty-it2-fis", font=F_MONO, fill=(153, 246, 228, 255))
    d3.text((1152, 706), "Live Web Demonstration:", font=F_SMALL_B, fill=WHITE + (255,))
    d3.text((1152, 736), "faculty-it2-fis.onrender.com", font=F_MONO, fill=(153, 246, 228, 255))

    draw_rounded_rect(d3, [56, 845, W - 56, 985], radius=14, fill=TEAL + (255,))
    d3.text((92, 875), "CONCLUSION:", font=F_CARD_TITLE, fill=WHITE + (255,))
    d3.text((290, 878), "IT2 delivers 11.6–12% better noise robustness (p < 0.001) and calibrated confidence", font=F_BODY_B, fill=WHITE + (255,))
    d3.text((290, 918), "intervals while preserving full monotonicity and glass-box explainability. Thank you!", font=F_BODY_B, fill=WHITE + (255,))

    return base, [
        (0.05, 0.20, l1),
        (0.38, 0.55, l2),
        (0.66, 0.82, l3),
    ]


SLIDE_BUILDERS = [
    build_slide1_layers,
    build_slide2_layers,
    build_slide3_layers,
    build_slide4_layers,
    build_slide5_layers,
    build_slide6_layers,
    build_slide7_layers,
    build_slide8_layers,
]


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def blend_rgba_onto_rgb(bg_arr, fg_arr, alpha_scale):
    if alpha_scale <= 0.001:
        return bg_arr
    a = (fg_arr[:, :, 3:4].astype(np.float32) / 255.0) * alpha_scale
    out = bg_arr.astype(np.float32) * (1.0 - a) + fg_arr[:, :, :3].astype(np.float32) * a
    return out.astype(np.uint8)


def parse_srt_and_offset(srt_path, offset_sec, start_idx):
    with open(srt_path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    if not raw:
        return [], start_idx
    blocks = re.split(r"\n\s*\n", raw)
    out = []
    idx = start_idx
    def fmt_ts(sec):
        ms = int(round(sec * 1000))
        h = ms // 3600000
        ms %= 3600000
        m = ms // 60000
        ms %= 60000
        s = ms // 1000
        ms %= 1000
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    def parse_ts(s):
        h, m, rest = s.strip().split(":")
        sec, ms = rest.replace(".", ",").split(",")
        return int(h)*3600 + int(m)*60 + int(sec) + int(ms)/1000.0

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            t0, t1 = [parse_ts(x) for x in lines[1].split("-->")]
            txt = " ".join(lines[2:])
            out.append(f"{idx}\n{fmt_ts(t0 + offset_sec)} --> {fmt_ts(t1 + offset_sec)}\n{txt}\n")
            idx += 1
    return out, idx


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(base_dir, "audio")
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    with open(os.path.join(audio_dir, "slides_meta.json"), "r", encoding="utf-8") as f:
        meta = json.load(f)

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    # 1. Build synchronized full audio + full SRT
    print("Building synchronized audio track and SRT subtitles...", flush=True)
    seg_durations = []
    slide_starts = []
    cur_t = 0.0
    srt_blocks = []
    srt_idx = 1

    padded_wavs = []
    for i, item in enumerate(meta):
        dur = item["duration"]
        seg_dur = PRE_PAD + dur + POST_PAD
        seg_durations.append(seg_dur)
        slide_starts.append(cur_t)

        new_blocks, srt_idx = parse_srt_and_offset(item["srt"], cur_t + PRE_PAD, srt_idx)
        srt_blocks.extend(new_blocks)

        wav_path = os.path.join(assets_dir, f"seg_{i+1}.wav")
        # Pad audio with exact PRE_PAD silence before and POST_PAD silence after
        subprocess.run([
            ffmpeg_exe, "-y",
            "-f", "lavfi", "-t", f"{PRE_PAD:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
            "-i", item["mp3"],
            "-f", "lavfi", "-t", f"{POST_PAD:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
            "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1[aout]",
            "-map", "[aout]", "-ar", "44100", "-ac", "2", wav_path
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        padded_wavs.append(wav_path)
        cur_t += seg_dur

    total_video_dur = cur_t
    print(f"Total target video duration: {total_video_dur:.2f}s ({total_video_dur/60:.2f} min)", flush=True)

    srt_out = os.path.join(base_dir, "IEEE_Faculty_IT2_FIS_Presentation.srt")
    with open(srt_out, "w", encoding="utf-8") as sf:
        sf.write("\n".join(srt_blocks))

    concat_list = os.path.join(assets_dir, "audio_concat.txt")
    with open(concat_list, "w", encoding="utf-8") as cf:
        for wp in padded_wavs:
            cf.write(f"file '{wp.replace(chr(92), '/')}'\n")

    full_audio = os.path.join(assets_dir, "full_narration.wav")
    subprocess.run([
        ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
        "-c", "copy", full_audio
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 2. Pre-build cumulative RGB keyframe states for fast cv2 blending
    print("Rendering slide graphics and charts...", flush=True)
    slides_data = []
    for i, builder in enumerate(SLIDE_BUILDERS):
        base_img, layers = builder(assets_dir)
        # Sort layers chronologically so each reveal transitions smoothly state_k -> state_{k+1}
        layers_sorted = sorted(layers, key=lambda item: item[0])
        cur_rgba = base_img.convert("RGBA")
        states_rgb = [np.array(cur_rgba.convert("RGB"), dtype=np.uint8)]
        intervals = []
        for (s_f, e_f, ly) in layers_sorted:
            cur_rgba = Image.alpha_composite(cur_rgba, ly)
            states_rgb.append(np.array(cur_rgba.convert("RGB"), dtype=np.uint8))
            intervals.append((s_f, e_f))
        slides_data.append((states_rgb, intervals))
        print(f"  Prepared Slide {i+1}/8", flush=True)

    # 3. Stream raw RGB frames into ffmpeg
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
    print("Encoding 1080p MP4 video stream...", flush=True)
    ffmpeg_log_path = os.path.join(assets_dir, "ffmpeg.log")
    ffmpeg_log_file = open(ffmpeg_log_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=ffmpeg_log_file)

    total_frames = int(round(total_video_dur * FPS))
    prev_end_frame = None
    global_frame_idx = 0

    for s_idx, seg_dur in enumerate(seg_durations):
        n_frames = int(round(seg_dur * FPS))
        trans_frames = int(round(TRANS_DUR * FPS)) if s_idx > 0 else 0
        states_rgb, intervals = slides_data[s_idx]

        for f_i in range(n_frames):
            frac = (f_i / FPS) / seg_dur

            # Determine active state or transition between state k and k+1
            frame = None
            for k, (s_f, e_f) in enumerate(intervals):
                if frac < s_f:
                    frame = states_rgb[k].copy()
                    break
                elif frac < e_f:
                    alpha = ease_out((frac - s_f) / max(1e-4, e_f - s_f))
                    frame = cv2.addWeighted(states_rgb[k], 1.0 - alpha, states_rgb[k + 1], alpha, 0)
                    break
            if frame is None:
                frame = states_rgb[-1].copy()

            # Cross-dissolve transition from previous slide
            if s_idx > 0 and f_i < trans_frames and prev_end_frame is not None:
                alpha = ease_out(f_i / max(1, trans_frames))
                frame = cv2.addWeighted(prev_end_frame, 1.0 - alpha, frame, alpha, 0)

            if f_i == n_frames - 1:
                prev_end_frame = frame.copy()

            # Draw sleek global progress bar at bottom (y = H-6..H)
            prog_w = int(W * min(1.0, (global_frame_idx + 1) / total_frames))
            frame[H - 6:H, 0:prog_w] = [0, 114, 206]

            proc.stdin.write(frame.tobytes())
            global_frame_idx += 1

        print(f"  Streamed Slide {s_idx+1}/8 ({n_frames} frames)", flush=True)

    proc.stdin.close()
    ret = proc.wait()
    ffmpeg_log_file.close()
    if ret != 0:
        with open(ffmpeg_log_path, "r", encoding="utf-8", errors="ignore") as lf:
            print("FFMPEG ERROR:", lf.read()[-2000:], file=sys.stderr)
        sys.exit(ret)

    print(f"SUCCESS: Created {out_mp4}", flush=True)
    print(f"Subtitles: {srt_out}", flush=True)


if __name__ == "__main__":
    main()
