import asyncio
import json
import os
import re
import subprocess
import edge_tts
import imageio_ffmpeg

VOICE = "en-US-AndrewNeural"

SLIDES = [
    {
        "id": "slide1",
        "title": "Title & Overview",
        "text": (
            "Welcome to our presentation on An Explainable and Uncertainty-Aware "
            "Hierarchical Fuzzy Inference Framework for Robust Faculty Performance Evaluation, "
            "comparing Type-1 and Interval Type-2 fuzzy systems. "
            "This research is authored by Yerasi Krishna Narasimha Reddy, Anna Merine George, "
            "Mary Ann George, Susan G Varghese, and Ciji Pearl Kurian."
        ),
    },
    {
        "id": "slide2",
        "title": "Motivation & Research Gaps",
        "text": (
            "Faculty performance evaluation informs high-stakes decisions like promotion, tenure, "
            "and resource allocation. Static weighted-sum rubrics treat scores as exact, making "
            "borderline profiles sensitive to measurement error and reviewer subjectivity. "
            "Conversely, black-box machine learning models lack interpretability, and post-hoc "
            "explanations only approximate their reasoning. We need an evaluation framework that "
            "is noise-robust, monotonic, and explainable by design."
        ),
    },
    {
        "id": "slide3",
        "title": "Two-Stage Hierarchical Architecture",
        "text": (
            "A flat five-input fuzzy system with four terms each requires one thousand twenty-four "
            "rules, creating rule explosion. Our two-stage hierarchical Sugeno architecture solves "
            "this with one hundred twenty-eight rules total. "
            "Stage one maps Academic Management, Student Exam Performance, and Continuous Learning "
            "with equal weights into a Teaching Score using sixty-four rules. "
            "Stage two combines Teaching Score with Activity Coordination and Research Contribution, "
            "giving research a weight of zero point five zero, using another sixty-four rules. "
            "Both Type-1 and Interval Type-2 share this identical rule base, verified to have zero "
            "monotonicity violations across all four thousand ninety-six rule pairs per stage."
        ),
    },
    {
        "id": "slide4",
        "title": "Membership Functions & Footprint of Uncertainty",
        "text": (
            "Each input is divided into four overlapping linguistic terms: Low, Moderate, High, "
            "and Very High. Unlike Type-1 single-value memberships, Interval Type-2 introduces a "
            "Footprint of Uncertainty between Upper and Lower Membership Functions. "
            "From a diagnostic sweep over ten widths, delta equals six gave the optimal balance, "
            "yielding a mean Performance Grade interval width of fourteen point four points."
        ),
    },
    {
        "id": "slide5",
        "title": "Hybrid Defuzzification Strategy",
        "text": (
            "A key contribution of this work is decoupling the crisp decision from the uncertainty "
            "interval. Pure Karnik-Mendel type-reduction can produce non-monotonic dips at discrete "
            "switch points. Therefore, we compute the crisp grade using closed-form Nie-Tan averaging "
            "of the lower and upper firing strengths, while retaining Karnik-Mendel exclusively to "
            "compute the confidence interval y-L to y-R."
        ),
    },
    {
        "id": "slide6",
        "title": "Validation Suite & Fidelity",
        "text": (
            "We validated both systems across six experiments on one thousand synthetic faculty "
            "profiles. Type-1 and Interval Type-2 achieved nearly identical mean grades, eighty point "
            "zero two versus seventy-nine point one five, confirming rubric fidelity. "
            "Research Contribution strongly leads output correlation at r equals zero point eight five "
            "eight. Across ten extreme edge cases, the Interval Type-2 confidence band captured the "
            "expected output in nine out of ten cases."
        ),
    },
    {
        "id": "slide7",
        "title": "Monte Carlo Noise Robustness",
        "text": (
            "To test noise robustness, we ran a Monte Carlo study across forty, thirty, twenty, and "
            "ten decibel signal-to-noise ratios with fifty realizations per profile, totaling two "
            "hundred thousand evaluations. Interval Type-2 beat Type-1 at every noise level, "
            "reducing Root Mean Squared Error by eleven point six percent under realistic twenty "
            "decibel noise and twelve point zero percent at ten decibels, with p less than zero "
            "point zero zero one."
        ),
    },
    {
        "id": "slide8",
        "title": "Built-in Explainability & Deployment",
        "text": (
            "Finally, our framework offers glass-box explainability without post-hoc tools, "
            "reporting membership degrees, fired rules, uncertainty bounds, and natural-language "
            "justifications. Both MATLAB validation scripts and the live Python Flask web "
            "application are open-source and publicly deployed for reproducibility. Thank you."
        ),
    },
]

def get_duration(ffmpeg_exe, path):
    proc = subprocess.run(
        [ffmpeg_exe, "-i", path],
        capture_output=True,
        text=True,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not m:
        return 0.0
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mn * 60 + s

async def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(out_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    metadata = []
    total_dur = 0.0
    for slide in SLIDES:
        mp3_path = os.path.join(audio_dir, f"{slide['id']}.mp3")
        communicate = edge_tts.Communicate(slide["text"], VOICE, rate="+0%")
        submaker = edge_tts.SubMaker()
        with open(mp3_path, "wb") as f:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                    submaker.feed(chunk)
        srt_path = os.path.join(audio_dir, f"{slide['id']}.srt")
        with open(srt_path, "w", encoding="utf-8") as sf:
            sf.write(submaker.get_srt())
        dur = get_duration(ffmpeg_exe, mp3_path)
        total_dur += dur
        metadata.append({
            "id": slide["id"],
            "title": slide["title"],
            "text": slide["text"],
            "mp3": mp3_path,
            "srt": srt_path,
            "duration": round(dur, 3),
        })
        print(f"Generated {slide['id']}: {len(slide['text'].split())} words, {dur:.2f}s", flush=True)

    print(f"Total narration audio: {total_dur:.2f}s ({total_dur/60:.2f} min)", flush=True)
    with open(os.path.join(audio_dir, "slides_meta.json"), "w", encoding="utf-8") as mf:
        json.dump(metadata, mf, indent=2)

if __name__ == "__main__":
    asyncio.run(main())
