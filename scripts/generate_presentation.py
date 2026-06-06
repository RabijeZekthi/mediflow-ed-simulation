"""
Generate the MediFlow project presentation as a .pptx file.

Run:
    python -m scripts.generate_presentation

Output: MediFlow_Presentation.pptx in the project root.

Every content slide includes detailed speaker notes (visible to the
presenter only). The deck is sized for the PDF brief's 5-10 minute slot
(13 slides, ~30-60s each).
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


OUTPUT_PATH = Path(__file__).resolve().parent.parent / "MediFlow_Presentation.pptx"

PRIMARY = RGBColor(0x12, 0x4E, 0x78)   # deep blue
ACCENT = RGBColor(0xE2, 0x49, 0x49)    # accent red
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x66, 0x66, 0x66)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def add_title_slide(prs: Presentation, title: str, subtitle: str, notes: str) -> None:
    layout = prs.slide_layouts[0]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    slide.placeholders[1].text = subtitle

    # Style
    for para in slide.shapes.title.text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(44)
            run.font.bold = True
            run.font.color.rgb = PRIMARY
    for para in slide.placeholders[1].text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(20)
            run.font.color.rgb = MUTED

    slide.notes_slide.notes_text_frame.text = notes


def add_section_divider(prs: Presentation, title: str, notes: str = "") -> None:
    layout = prs.slide_layouts[5]  # title only
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    for para in slide.shapes.title.text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(40)
            run.font.bold = True
            run.font.color.rgb = PRIMARY
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def add_bullet_slide(
    prs: Presentation,
    title: str,
    bullets: list,
    notes: str,
    subtitle: str = "",
) -> None:
    """bullets is a list of (text, level) tuples or strings (level 0)."""
    layout = prs.slide_layouts[1]   # title + content
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    for para in slide.shapes.title.text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(30)
            run.font.bold = True
            run.font.color.rgb = PRIMARY

    body = slide.placeholders[1].text_frame
    body.word_wrap = True
    # Optional subtitle (italicised first line)
    if subtitle:
        body.text = subtitle
        p = body.paragraphs[0]
        for run in p.runs:
            run.font.size = Pt(14)
            run.font.italic = True
            run.font.color.rgb = MUTED
        body.add_paragraph()

    first_done = bool(subtitle)
    for item in bullets:
        if isinstance(item, tuple):
            text, level = item
        else:
            text, level = item, 0
        if not first_done:
            p = body.paragraphs[0]
            first_done = True
        else:
            p = body.add_paragraph()
        p.text = text
        p.level = level
        for run in p.runs:
            run.font.size = Pt(20) if level == 0 else Pt(16)
            run.font.color.rgb = INK

    slide.notes_slide.notes_text_frame.text = notes


def add_two_column_slide(
    prs: Presentation,
    title: str,
    left_title: str,
    left_bullets: list,
    right_title: str,
    right_bullets: list,
    notes: str,
) -> None:
    layout = prs.slide_layouts[5]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    for para in slide.shapes.title.text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(28)
            run.font.bold = True
            run.font.color.rgb = PRIMARY

    def add_column(left: float, header: str, items: list):
        tx = slide.shapes.add_textbox(
            Inches(left), Inches(1.6), Inches(4.4), Inches(5.0)
        )
        tf = tx.text_frame
        tf.word_wrap = True
        tf.text = header
        for run in tf.paragraphs[0].runs:
            run.font.size = Pt(20)
            run.font.bold = True
            run.font.color.rgb = ACCENT
        for item in items:
            p = tf.add_paragraph()
            p.text = f"• {item}"
            for run in p.runs:
                run.font.size = Pt(16)
                run.font.color.rgb = INK

    add_column(0.5, left_title, left_bullets)
    add_column(5.2, right_title, right_bullets)

    slide.notes_slide.notes_text_frame.text = notes


def add_table_slide(
    prs: Presentation,
    title: str,
    headers: list,
    rows: list,
    notes: str,
    caption: str = "",
) -> None:
    layout = prs.slide_layouts[5]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = title
    for para in slide.shapes.title.text_frame.paragraphs:
        for run in para.runs:
            run.font.size = Pt(28)
            run.font.bold = True
            run.font.color.rgb = PRIMARY

    n_rows = len(rows) + 1
    n_cols = len(headers)
    left, top, width, height = Inches(0.5), Inches(1.6), Inches(9.0), Inches(0.4 * n_rows + 0.5)
    table = slide.shapes.add_table(n_rows, n_cols, left, top, width, height).table

    # Header
    for c, h in enumerate(headers):
        cell = table.cell(0, c)
        cell.text = h
        for para in cell.text_frame.paragraphs:
            for run in para.runs:
                run.font.size = Pt(14)
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PRIMARY

    for r, row in enumerate(rows, start=1):
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.text = str(val)
            for para in cell.text_frame.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(13)
                    run.font.color.rgb = INK

    if caption:
        tx = slide.shapes.add_textbox(
            Inches(0.5), Inches(1.6 + 0.4 * n_rows + 0.6), Inches(9.0), Inches(0.6)
        )
        tf = tx.text_frame
        tf.text = caption
        for run in tf.paragraphs[0].runs:
            run.font.size = Pt(13)
            run.font.italic = True
            run.font.color.rgb = MUTED

    slide.notes_slide.notes_text_frame.text = notes


# ----------------------------------------------------------------------
# Build the deck
# ----------------------------------------------------------------------
def build_presentation() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    # ----- 1. TITLE -----
    add_title_slide(
        prs,
        title="MediFlow",
        subtitle=(
            "Agent-Based Simulation of Emergency Department Patient Flow "
            "& Resource Allocation\n\nApplied AI  ·  Faculty of Computer "
            "Science & IT  ·  Universiteti Metropolitan Tirana"
        ),
        notes=(
            "OPENING (15 sec):\n"
            "Good morning. My project is MediFlow - an agent-based "
            "simulator of a hospital Emergency Department. It is built "
            "for Option 1 of the Applied AI brief, using Mesa for the "
            "ABM engine and Streamlit for the web interface. The goal "
            "is to let a hospital manager test staffing and policy "
            "decisions on a laptop before committing real budget."
        ),
    )

    # ----- 2. THE PROBLEM -----
    add_bullet_slide(
        prs,
        title="The Problem",
        subtitle="Why ED overcrowding is a real, expensive, and deadly problem",
        bullets=[
            "Emergency Departments are the most volatile unit of every hospital",
            "Overcrowding is linked to higher mortality, longer waits, "
            "patient abandonment (LWBS) and staff burnout",
            "Hospital managers must answer hard operational questions:",
            ("• \"If I add one more doctor, will it actually help?\"", 1),
            ("• \"Should I use ESI priority or first-come-first-served?\"", 1),
            ("• \"How much surge staffing do I need for a disaster?\"", 1),
            "These questions cannot be solved analytically - the system is "
            "a network of interacting, non-stationary priority queues with "
            "feedback loops",
        ],
        notes=(
            "PROBLEM (45 sec):\n"
            "ED overcrowding is a global problem. Published studies link "
            "it directly to increased mortality, longer length of stay, "
            "patients leaving without being seen, and staff burnout. "
            "Hospital directors face very practical questions: should I "
            "hire one more doctor, change my triage policy, what staffing "
            "do I need for a surge. These are impossible to answer with "
            "math alone, because the system has random arrivals, priority "
            "queues, and feedback loops - a deteriorating patient changes "
            "their own priority while they wait. That is exactly the kind "
            "of problem agent-based modelling was invented for."
        ),
    )

    # ----- 3. PROJECT CHOICE & GOALS -----
    add_bullet_slide(
        prs,
        title="Project Choice & Goals",
        subtitle="Option 1 from the brief: ABM with a recommended simulation tool",
        bullets=[
            "Approach: Agent-Based Modeling using Mesa (Python)",
            "Interface: Streamlit web dashboard (no terminal use during demo)",
            "Four research questions:",
            ("1.  How do wait time and LWBS scale with arrival rate?", 1),
            ("2.  What is the marginal value of one extra doctor / bed?", 1),
            ("3.  Does ESI priority beat naive FIFO under load?", 1),
            ("4.  What buffer is needed to absorb a surge / mass-casualty event?", 1),
            "Plus a fifth: how much does inpatient boarding cost the ED?",
        ],
        notes=(
            "PROJECT GOALS (30 sec):\n"
            "I chose Option 1 from the brief - agent-based modelling - "
            "using Mesa, one of the four tools the brief explicitly "
            "recommends. The interface is a Streamlit web app so the "
            "demo never touches a terminal. The simulator is designed "
            "to answer four operational research questions plus one "
            "extension on inpatient boarding."
        ),
    )

    # ----- 4. SECTION DIVIDER: SYSTEM DESIGN -----
    add_section_divider(
        prs,
        "System Design",
        notes=(
            "TRANSITION (3 sec):\n"
            "Now I will explain how the system is designed - the agents, "
            "the environment, and how they interact."
        ),
    )

    # ----- 5. AGENTS -----
    add_table_slide(
        prs,
        title="Agents",
        headers=["Agent", "Role", "Key state"],
        rows=[
            ["Patient", "Autonomous; moves through states; may deteriorate, board, or leave",
             "ESI 1-5, wait & treatment timers, requires_admission"],
            ["TriageNurse", "Assesses arriving patients and assigns ESI level",
             "IDLE / BUSY, current patient"],
            ["Doctor", "Treats one patient at a time in a bed; releases as soon as treatment ends",
             "IDLE / BUSY, current patient"],
            ["Bed", "Passive consumable resource held by the patient through both treatment and boarding",
             "occupant reference"],
        ],
        notes=(
            "AGENTS (60 sec):\n"
            "There are four agent types. The Patient is the only fully "
            "autonomous one - it has its own state machine, decides when "
            "to deteriorate, decides when to abandon the queue. Triage "
            "nurses and doctors follow a simple BDI-flavoured loop: read "
            "the queue, pick the next patient, commit to a service time. "
            "Beds are passive resources held by the patient, not by the "
            "doctor - this matters for the boarding extension I will "
            "show in a minute."
        ),
        caption="All four agent types live inside a single Mesa Model that schedules them every simulated minute.",
    )

    # ----- 6. PATIENT LIFECYCLE -----
    add_bullet_slide(
        prs,
        title="Patient Lifecycle (state machine)",
        bullets=[
            "ARRIVING  →  WAITING_TRIAGE  →  IN_TRIAGE  →  WAITING_BED",
            "WAITING_BED  →  IN_TREATMENT  →  (if admitted) BOARDING  →  DISCHARGED",
            "",
            "Two stochastic clinical risks fire while waiting:",
            ("• Deterioration - acuity worsens by one ESI level (feedback loop into priority)", 1),
            ("• LWBS - low-acuity patients abandon the queue after a grace period", 1),
            "",
            "After treatment, ~20% of patients are admitted to the hospital",
            ("• They retain the ED bed during BOARDING - the doctor is free, the bed is not", 1),
            ("• This reproduces the dominant cause of real-world ED overcrowding", 1),
        ],
        notes=(
            "PATIENT LIFECYCLE (60 sec):\n"
            "The patient flows through these states. Two important things "
            "are stochastic: while waiting, a patient may deteriorate - "
            "meaning their condition gets worse and they jump up the "
            "priority queue, which is a real feedback loop. And lower-"
            "acuity patients may leave without being seen if waits get "
            "too long. After treatment, about 20% of patients are "
            "admitted to the hospital - they continue to occupy the ED "
            "bed during what is called BOARDING. The doctor is free, "
            "but the bed is blocked. This is the dominant cause of ED "
            "overcrowding according to Pines et al. 2011 and is the "
            "single most important extension I added."
        ),
    )

    # ----- 7. STACK -----
    add_two_column_slide(
        prs,
        title="Implementation Stack",
        left_title="Technology",
        left_bullets=[
            "Mesa 2.3 - ABM engine (recommended in brief)",
            "Streamlit 1.38 - web dashboard",
            "Plotly 5.24 - interactive charts",
            "Pandas / NumPy - KPIs and Poisson / lognormal sampling",
        ],
        right_title="Code organisation",
        right_bullets=[
            "src/agents/ - Patient, TriageNurse, Doctor",
            "src/model/ - Hospital ED Mesa model",
            "src/config/ - all tunable parameters in one file",
            "src/utils/ - KPIs and validation",
            "app.py - Streamlit dashboard",
            "experiments/ - batch parameter sweeps",
        ],
        notes=(
            "STACK (30 sec):\n"
            "Implementation is in Python. Mesa is the ABM engine - it is "
            "one of the four tools the brief lists. Streamlit gives me "
            "a browser UI without writing any JavaScript. Plotly does "
            "the interactive charts. The code is split into agents, "
            "model, config, utils and a Streamlit entry point - so "
            "changing the triage policy, the ESI distribution, or the "
            "treatment-time model is a one-file edit."
        ),
    )

    # ----- 8. SECTION DIVIDER: DEMO -----
    add_section_divider(
        prs,
        "Live Demo",
        notes=(
            "TRANSITION (3 sec):\n"
            "I will now switch to the actual web app and walk through "
            "a typical workflow."
        ),
    )

    # ----- 9. DEMO SCRIPT -----
    add_bullet_slide(
        prs,
        title="Demo Script",
        subtitle="(switch to the browser - streamlit run app.py)",
        bullets=[
            "1.  Run a healthy baseline (defaults: 8 arrivals/h, 4 doctors, 12 beds, ESI on)",
            "2.  Click  💾 Save current as A",
            "3.  Crisis scenario: drop doctors 4 → 2, enable surge",
            "4.  Click Reset → Play → 💾 Save current as B",
            "5.  Scroll to the Scenario Comparison panel - instant before/after",
            "6.  Scroll to the Validation panel - shows the crisis is realistically out of range",
            "7.  Scroll to the Bed Map - point out 🟪 boarding-blocked beds",
        ],
        notes=(
            "LIVE DEMO (90 sec):\n"
            "[Switch to the browser tab.]\n"
            "Here is the dashboard. I press Play on the defaults - notice "
            "the KPI tiles update in real time. Now I save this run as "
            "Scenario A.\n"
            "I drop doctors from 4 to 2 in the sidebar and enable the "
            "surge event. Reset, Play. Save as B.\n"
            "Scroll to the comparison panel - you can see avg wait goes "
            "up dramatically, LWBS rate triples, deteriorations explode. "
            "All numbers are colour-coded.\n"
            "Scroll to the validation panel - in the crisis scenario the "
            "model output is correctly flagged as out of range against "
            "published benchmarks - which is exactly what we expect.\n"
            "Finally, the bed map shows beds blocked by boarders in "
            "purple - the doctor is free but the bed is not."
        ),
    )

    # ----- 10. SECTION DIVIDER: RESULTS -----
    add_section_divider(
        prs,
        "Experimental Results",
        notes=(
            "TRANSITION (3 sec):\n"
            "Beyond the demo, I ran five batch parameter sweeps. Each "
            "result I will show is averaged over three replications."
        ),
    )

    # ----- 11. RESULT: BOTTLENECK -----
    add_table_slide(
        prs,
        title="Result 1  -  The hidden bottleneck",
        headers=["Configuration", "Bed util", "Doctor util", "LWBS rate", "Deteriorations"],
        rows=[
            ["3 doctors / 12 beds (3:1)", "25 %",  "98 %", "43 %", "290"],
            ["7 doctors / 12 beds (1.7:1)", "62 %", "70 %", "  3 %", "  18"],
        ],
        caption="Same demand (9 arrivals/h, 40 sim-hours). Adding doctors - not beds - removes the bottleneck.",
        notes=(
            "RESULT 1 - BOTTLENECK (45 sec):\n"
            "First headline result. In the under-doctored scenario, "
            "bed utilisation looks fine at 25 percent - a manager might "
            "conclude 'we have plenty of capacity.' But doctors are "
            "pinned at 98 percent. The bed map shows only 3 of 12 beds "
            "in use - because only 3 doctors can use beds. 43 percent "
            "of patients leave without being seen. Add four more doctors "
            "and the picture flips: bed utilisation rises into the "
            "healthy 60-65 percent band, doctor utilisation drops to a "
            "sustainable 70 percent, LWBS drops to 3 percent, "
            "deteriorations almost disappear. The simulator made the "
            "bottleneck visible without any instrumentation."
        ),
    )

    # ----- 12. RESULT: ESI vs FIFO -----
    add_table_slide(
        prs,
        title="Result 2  -  ESI priority vs naive FIFO",
        headers=["Arrival rate", "Policy", "Avg wait (min)", "Deteriorations"],
        rows=[
            ["6 / hour", "ESI",  " 66", " 58"],
            ["6 / hour", "FIFO", "149", " 80"],
            ["10 / hour", "ESI",  " 82", "165"],
            ["10 / hour", "FIFO", "270", "172"],
            ["14 / hour", "ESI",  "138", "250"],
            ["14 / hour", "FIFO", "351", "224"],
        ],
        caption="ESI priority cuts average wait by 2–3× across load levels; matches published triage literature.",
        notes=(
            "RESULT 2 - POLICY (45 sec):\n"
            "Second headline result, from the policy sweep. I compared "
            "ESI priority to first-come-first-served. At every load "
            "level, ESI priority is 2 to 3 times faster on average wait. "
            "Even at the highest arrival rate I tested, ESI gives 138 "
            "minutes average wait vs FIFO's 351. This is the kind of "
            "trade-off a hospital director can put on a slide and "
            "defend to her board. Worth noting: FIFO actually has fewer "
            "deteriorations at very high load because all patients wait "
            "less individually - but the sickest patients wait too long "
            "and that is what mortality studies measure."
        ),
    )

    # ----- 13. RESULT: BOARDING -----
    add_table_slide(
        prs,
        title="Result 3  -  Inpatient boarding sensitivity",
        headers=["Mean boarding delay", "Bed utilisation", "Avg wait (min)"],
        rows=[
            ["0  (no boarding)", "32 %",  " 79"],
            ["60 min",            "41 %",  "106"],
            ["120 min",           "49 %",  "107"],
            ["240 min",           "60 %",  "105"],
        ],
        caption="Same staffing & demand. Bed util climbs purely because admitted patients hold beds longer.",
        notes=(
            "RESULT 3 - BOARDING (45 sec):\n"
            "Third headline result, from the boarding sweep, which I "
            "added to address the limitation called out by the published "
            "literature. With staffing and demand held constant, I "
            "varied the mean inpatient boarding delay from zero to "
            "four hours. Bed utilisation almost doubles - from 32 to "
            "60 percent - and wait time jumps 35 percent. This "
            "empirically reproduces the headline finding of the ED "
            "crowding literature: the bottleneck is rarely the ED "
            "itself, it is the downstream inpatient flow."
        ),
    )

    # ----- 14. VALIDATION -----
    add_bullet_slide(
        prs,
        title="Model validation against published benchmarks",
        bullets=[
            "Built-in panel compares six headline KPIs to published ranges:",
            ("Median LOS (discharged): 120 – 200 min (CDC NHAMCS 2019)", 1),
            ("Median LOS (admitted): 240 – 360 min (CDC NHAMCS 2019)", 1),
            ("Median door-to-doctor wait: 15 – 45 min (ACEP / CMS ED-1)", 1),
            ("LWBS rate: 1 – 3 % healthy (ACEP)", 1),
            ("Bed and doctor utilisation: healthy operating bands", 1),
            "",
            "Healthy scenarios sit inside or below the bands; crisis scenarios are "
            "correctly flagged out of range",
            "Follows Sargent (2013) face-validity protocol for ABM",
        ],
        notes=(
            "VALIDATION (30 sec):\n"
            "Because this is a simulation, the natural question is: how "
            "do I know it is realistic. The dashboard has a built-in "
            "validation panel that compares six headline KPIs against "
            "published ranges from CDC, ACEP, and CMS. A well-staffed "
            "scenario produces KPIs inside the healthy bands. A crisis "
            "scenario pushes them out of range - which is exactly what "
            "would happen at a real overcrowded ED. This is the standard "
            "face-validity check that Sargent's 2013 ABM-validation "
            "protocol recommends."
        ),
    )

    # ----- 15. CRITICAL ANALYSIS -----
    add_two_column_slide(
        prs,
        title="Critical Analysis",
        left_title="What the model does well",
        left_bullets=[
            "Reproduces non-linear queue collapse",
            "Captures deterioration feedback loop missed by analytic queueing models",
            "Quantifies trade-offs between policies",
            "Validation panel proves face-validity vs published data",
            "Reproducible: same seed = same run, byte-for-byte",
        ],
        right_title="Honest limitations",
        right_bullets=[
            "No spatial layout (walking time, cleaning, bed types abstracted)",
            "Homogeneous staff (no specialists / shifts / fatigue)",
            "Inpatient ward modelled with unbounded capacity",
            "Stationary distributions (no diurnal pattern)",
            "Only 3 replications per sweep - journal work would need 30+",
        ],
        notes=(
            "CRITICAL ANALYSIS (45 sec):\n"
            "I want to be honest about what the model does well and where "
            "it is limited. Strengths: it reproduces the non-linear queue "
            "collapse real EDs show, it captures feedback loops that "
            "static models miss, it lets a manager quantify policy "
            "trade-offs, and it validates against published benchmarks. "
            "Limitations: I do not model the physical layout, staff are "
            "homogeneous, the inpatient ward is treated as infinite "
            "capacity, distributions are stationary so there is no day-"
            "night cycle, and I ran three replications per scenario - "
            "journal-grade work would need thirty plus confidence "
            "intervals. All of these are documented in section 5 of the "
            "rationale."
        ),
    )

    # ----- 16. CONCLUSION -----
    add_bullet_slide(
        prs,
        title="Conclusion",
        bullets=[
            "Built and validated an agent-based ED simulator entirely from the brief's Option 1",
            "Multiple agent types, finite-state lifecycle, priority queues, stochastic clinical risks, "
            "and the dominant inpatient-boarding dynamic from the literature",
            "Delivered as a browser-based app with live dashboard, validation panel, "
            "and side-by-side scenario comparison",
            "Backed by five batch parameter sweeps over 39+ scenarios",
            "",
            "Deliverables: Source code · Rationale.md · README · this presentation · live demo",
            "",
            "Thank you. Questions?",
        ],
        notes=(
            "CONCLUSION (30 sec):\n"
            "To wrap up: I built and validated an agent-based ED simulator "
            "from the brief's Option 1, with four agent types, a finite-"
            "state patient lifecycle, ESI priority queues, two stochastic "
            "clinical risks, and the boarding dynamic. It runs as a "
            "browser app with live KPIs, model validation, and a "
            "scenario-comparison panel. I ran five batch sweeps over "
            "thirty-nine scenarios for the critical-analysis section. "
            "Source code, rationale, README and this presentation are "
            "all in the repository. Thank you - I am happy to take "
            "questions."
        ),
    )

    # ----- 17. BACKUP: Q&A PREP -----
    add_bullet_slide(
        prs,
        title="Backup  -  likely Q&A questions",
        subtitle="(notes only - hidden during presentation if time is tight)",
        bullets=[
            "Q: Why ABM and not closed-form M/M/c queueing?",
            ("A: Non-stationary arrivals, priority changes mid-queue (deterioration), "
             "stochastic abandonment - none of these reduce cleanly to M/M/c.", 1),
            "Q: How do you know your parameters are realistic?",
            ("A: ESI mix from CDC NHAMCS 2019; treatment times from Rossetti 2015 lognormal fits; "
             "boarding from Singer 2011. Validation panel confirms face validity.", 1),
            "Q: Why Mesa over NetLogo / AnyLogic?",
            ("A: Mesa is Pythonic, integrates directly with Streamlit for a web UI, "
             "and is one of the four tools the brief explicitly recommends.", 1),
            "Q: Where does the BDI element come from? You said Option 1, not Option 2.",
            ("A: Option 1 (ABM) is the chosen approach. The staff agents follow a BDI-flavoured "
             "loop (belief = queue state, desire = high utilisation respecting priority, "
             "intent = pick next patient) for clarity, not a full Jason engine.", 1),
        ],
        notes=(
            "Q&A PREP (BACKUP - not part of the timed presentation):\n"
            "Hide this slide if time is tight. These are the four most "
            "likely examiner questions and pre-drafted answers based on "
            "the rationale.\n\n"
            "Also be ready for:\n"
            "- 'How would you extend this?' -> couple ED to a finite-"
            "capacity inpatient ward (already in Rationale 5.4).\n"
            "- 'Did you consider reinforcement learning?' -> yes, listed "
            "as suggested future work; the framework would make a clean "
            "RL environment.\n"
            "- 'Why no JaCaMo?' -> ABM Option 1 was the cleaner fit for "
            "a system-level emergent-behaviour study; JaCaMo would be "
            "appropriate for Option 2's BDI-coordination angle."
        ),
    )

    return prs


def main() -> None:
    prs = build_presentation()
    prs.save(OUTPUT_PATH)
    print(f"Wrote {OUTPUT_PATH} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
