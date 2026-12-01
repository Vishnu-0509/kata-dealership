import asyncio
import json
import os
import edge_tts

VOICE = "en-US-AndrewNeural"  # Clear, natural academic male voice

SLIDES = [
    {
        "id": "slide1",
        "title": "Title & Overview",
        "text": (
            "Hello, and welcome to our presentation on An Explainable and Uncertainty-Aware "
            "Hierarchical Fuzzy Inference Framework for Robust Faculty Performance Evaluation, "
            "featuring a comparative analysis of Type-1 and Interval Type-2 fuzzy systems. "
            "This work is authored by Yerasi Krishna Narasimha Reddy, Anna Merine George, "
            "Mary Ann George, Susan G Varghese, and Ciji Pearl Kurian."
        ),
    },
    {
        "id": "slide2",
        "title": "Motivation & Research Gaps",
        "text": (
            "In academia, faculty performance evaluation drives high-stakes decisions such as "
            "promotion, tenure, and resource allocation across teaching, research, and administration. "
            "Traditional weighted-sum rubrics treat scores as exact numbers, making profiles near "
            "grade boundaries highly sensitive to measurement error and reviewer subjectivity. "
            "On the other hand, black-box machine learning models achieve high accuracy but lack "
            "inherent interpretability, and post-hoc tools only approximate their reasoning. "
            "To bridge this gap, we need a framework that is simultaneously noise-robust, "
            "monotonic, and explainable by design."
        ),
    },
    {
        "id": "slide3",
        "title": "Two-Stage Hierarchical Architecture",
        "text": (
            "A flat fuzzy system with five inputs and four linguistic terms each would require "
            "four to the power of five, or one thousand twenty-four rules, making it impractical "
            "to verify and interpret. Our framework solves this rule explosion using a two-stage "
            "hierarchical zero-order Sugeno architecture. "
            "Stage one evaluates Teaching Score from three equally weighted inputs: Academic "
            "Management, Student Exam Performance, and Continuous Learning, using sixty-four rules. "
            "Stage two combines that Teaching Score with Activity Coordination and Research "
            "Contribution, applying a research-focused weight of zero point five zero, also with "
            "sixty-four rules. Both Type-1 and Interval Type-2 variants share this exact "
            "one-hundred-twenty-eight-rule base, generated via weighted-average mapping with "
            "zero monotonicity violations across all four thousand ninety-six rule pairs per stage."
        ),
    },
    {
        "id": "slide4",
        "title": "Membership Functions & Footprint of Uncertainty",
        "text": (
            "Every input is partitioned into four smooth overlapping linguistic terms: Low, "
            "Moderate, High, and Very High. While a Type-1 fuzzy system assigns a single crisp "
            "membership degree, our Interval Type-2 configuration introduces a Footprint of Uncertainty "
            "bounded by an Upper and Lower Membership Function. "
            "Based on a diagnostic sweep across ten candidate widths, we selected delta equals six, "
            "producing an average Performance Grade uncertainty band of fourteen point four points. "
            "This captures evaluator ambiguity without making the output uninformative."
        ),
    },
    {
        "id": "slide5",
        "title": "Hybrid Defuzzification Strategy",
        "text": (
            "A core methodological contribution of this work is separating the crisp decision "
            "from the uncertainty interval. Standard Karnik-Mendel type-reduction can introduce "
            "small non-monotonic jumps at discrete switch points. Therefore, we compute the crisp "
            "grade using closed-form Nie-Tan averaging of the lower and upper firing strengths, "
            "preserving smooth monotonic behavior. Meanwhile, Karnik-Mendel type-reduction is "
            "retained exclusively to compute the left and right uncertainty bounds, y-L and y-R, "
            "giving decision-makers a calibrated confidence band."
        ),
    },
    {
        "id": "slide6",
        "title": "Validation Suite & Fidelity",
        "text": (
            "We evaluated both systems using a reproducible suite of six experiments on one "
            "thousand synthetic faculty profiles. Output distributions for Type-1 and Interval "
            "Type-2 remain nearly identical, with mean Performance Grades of eighty point zero two "
            "and seventy-nine point one five, proving no loss of rubric fidelity. "
            "Correlation and sensitivity analyses confirm that Research Contribution appropriately "
            "dominates the final grade, with a Pearson correlation above zero point eight five. "
            "Furthermore, across ten extreme edge-case profiles in face validation, the Interval "
            "Type-2 uncertainty band successfully captured the expected constant in nine out of ten cases."
        ),
    },
    {
        "id": "slide7",
        "title": "Monte Carlo Noise Robustness",
        "text": (
            "To measure robustness under realistic input noise, we performed a large-scale Monte "
            "Carlo study across four signal-to-noise ratios: forty, thirty, twenty, and ten decibels, "
            "running fifty noise realizations per profile, totaling two hundred thousand evaluations. "
            "Interval Type-2 outperformed Type-1 at every noise level. Under realistic twenty-decibel "
            "evaluation noise, Interval Type-2 reduced Root Mean Squared Error by eleven point six "
            "percent, and by twelve point zero percent at ten decibels, with statistical "
            "significance p less than zero point zero zero one."
        ),
    },
    {
        "id": "slide8",
        "title": "Built-in Explainability & Open-Source Deployment",
        "text": (
            "Beyond accuracy, our framework provides glass-box explainability with no post-hoc "
            "approximations. For any faculty profile, the inference engine reports input membership "
            "degrees, fired rules with firing strengths, the confidence interval, and a "
            "natural-language explanation. "
            "The validated MATLAB scripts and Python Flask web application are open-source and "
            "deployed online for live verification. Thank you for watching."
        ),
    },
]

async def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(out_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    metadata = []
    for slide in SLIDES:
        mp3_path = os.path.join(audio_dir, f"{slide['id']}.mp3")
        sub_path = os.path.join(audio_dir, f"{slide['id']}.json")
        communicate = edge_tts.Communicate(slide["text"], VOICE, rate="+0%")
        submaker = edge_tts.SubMaker()
        with open(mp3_path, "wb") as f:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                    submaker.feed(chunk)
        # Save SRT as well
        srt_path = os.path.join(audio_dir, f"{slide['id']}.srt")
        with open(srt_path, "w", encoding="utf-8") as sf:
            sf.write(submaker.get_srt())
        metadata.append({
            "id": slide["id"],
            "title": slide["title"],
            "text": slide["text"],
            "mp3": mp3_path,
            "srt": srt_path,
        })
        print(f"Generated {slide['id']} ({len(slide['text'].split())} words)")

    with open(os.path.join(audio_dir, "slides_meta.json"), "w", encoding="utf-8") as mf:
        json.dump(metadata, mf, indent=2)

if __name__ == "__main__":
    asyncio.run(main())
