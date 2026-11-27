"""Render the submission's 16:9 PDF slide deck from editable text."""

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

W, H = 960, 540
INK, WHITE, MUTED, MINT, TEAL = map(HexColor, ["#102d2b", "#ffffff", "#456762", "#8ef0d5", "#166b61"])
PAPER, LINE, SOFT = map(HexColor, ["#f1f8f5", "#d0e5de", "#def4eb"])


def wrapped(pdf, content, x, y, width, *, size=17, gap=25, color=MUTED, font="Helvetica"):
    pdf.setFillColor(color)
    pdf.setFont(font, size)
    line = ""
    for word in content.split():
        candidate = f"{line} {word}".strip()
        if line and stringWidth(candidate, font, size) > width:
            pdf.drawString(x, y, line)
            y -= gap
            line = word
        else:
            line = candidate
    if line:
        pdf.drawString(x, y, line)
    return y - gap


def line(pdf, text, x, y, size, color=INK):
    pdf.setFillColor(color)
    pdf.setFont("Helvetica-Bold", size)
    pdf.drawString(x, y, text)


def background(pdf, dark=False):
    pdf.setFillColor(INK if dark else PAPER)
    pdf.rect(0, 0, W, H, stroke=0, fill=1)


def header(pdf, section, title, subtitle):
    background(pdf)
    line(pdf, section.upper(), 55, 486, 13, TEAL)
    line(pdf, title, 55, 430, 39)
    wrapped(pdf, subtitle, 55, 393, 820, size=18)


def cards(pdf, details, y=102):
    width = 264
    for index, (title, text) in enumerate(details):
        x = 55 + index * 293
        pdf.setFillColor(WHITE)
        pdf.setStrokeColor(LINE)
        pdf.roundRect(x, y, width, 213, 14, stroke=1, fill=1)
        pdf.setFillColor(MINT)
        pdf.roundRect(x+20, y+170, 34, 6, 3, stroke=0, fill=1)
        line(pdf, title, x+20, y+132, 20)
        wrapped(pdf, text, x+20, y+96, width-40, size=16, gap=22)


def finish(pdf, page, dark=False):
    color = MINT if dark else MUTED
    line(pdf, "AWAZ-E-SEHAT  /  SEHATPULSE AI", 55, 36, 11, color)
    line(pdf, f"{page} / 6", 866, 36, 11, color)
    pdf.showPage()


def create(path):
    pdf = canvas.Canvas(str(path), pagesize=(W, H))
    pdf.setTitle("Awaz-e-Sehat | SehatPulse AI")
    background(pdf, dark=True)
    line(pdf, "HEALTH INFORMATION AND RECORDKEEPING", 60, 473, 14, MINT)
    line(pdf, "Awaz-e-Sehat", 58, 367, 69, WHITE)
    line(pdf, "SehatPulse AI", 61, 309, 35, MINT)
    wrapped(pdf, "From a symptom description to an organized record and a clear next step.", 63, 251, 530,
            size=24, gap=34, color=WHITE)
    pdf.setStrokeColor(MINT)
    pdf.setLineWidth(4)
    points = [(635, 247), (684, 247), (710, 286), (737, 196), (769, 323), (801, 246), (890, 246)]
    for first, second in zip(points, points[1:]):
        pdf.line(*first, *second)
    finish(pdf, 1, dark=True)

    header(pdf, "The problem", "Information gets lost between visits",
           "A patient may describe symptoms in different languages and leave a visit with instructions they need to remember.")
    cards(pdf, [("Fragmented intake", "A guided consultation lets people report symptoms and answer focused follow-up questions."),
                ("Hard-to-read records", "Document review turns recognized prescription details into a table the patient can confirm."),
                ("Ongoing follow-up", "A profile history brings together encounters, confirmed medication schedules and recovery notes.")])
    finish(pdf, 2)

    header(pdf, "What works", "One profile, several care workflows",
           "The live demo uses fictional data. Optional providers and the local fallback are identified in the interface.")
    cards(pdf, [("Consultation", "Emergency rules, structured intake, selected OTC guidance, doctor directory and saved encounters."),
                ("Prescription review", "PDF and image extraction, editable dose and timing, pharmacy lookup, and while-open reminders."),
                ("Wellness planning", "Meals, exercise readiness and timers, and optional Cycle Care with confirmed dates and estimates.")])
    finish(pdf, 3)

    header(pdf, "Architecture", "Safety rules before optional AI",
           "The original contribution is the integration through a single profile, with reviewed data and explicit safety boundaries.")
    cards(pdf, [("Browser", "React and TypeScript. Responsive screens, document upload, map, and session controls."),
                ("Application", "FastAPI. Ownership checks, deterministic urgency rules, curated records, and optional structured AI."),
                ("Data and services", "SQLAlchemy and SQLite. Configurable AI, map, pharmacy and sign-in services.")])
    finish(pdf, 4)

    header(pdf, "Responsible use", "Clear limits for an early prototype",
           "The app supports information and recordkeeping. It has not undergone clinical validation.")
    cards(pdf, [("Safety", "Review OCR fields with the written prescription. Clinical and medication coverage is limited."),
                ("Privacy", "Use synthetic data for the demo. The profile owns its records; optional AI receives selected inputs."),
                ("Disclosure", "The README lists libraries, upstream models and data. OpenAI Codex and ChatGPT assisted development.")])
    finish(pdf, 5)

    header(pdf, "Demonstration", "Show the complete care journey",
           "Open the demo profile, save a fictional consultation, and show a confirmed prescription in Health History.")
    cards(pdf, [("Explore", "Open Overview, then Explore patient demo to see the fictional patient workflow."),
                ("Follow through", "Show the exercise timer or Cycle Care calendar after demonstrating the prescription table."),
                ("Submission links", "Public repository, HTTPS deployment and the recorded walkthrough are pending at preparation time.")])
    finish(pdf, 6)
    pdf.save()


if __name__ == "__main__":
    create(Path(__file__).resolve().parents[1] / "docs" / "Awaz-e-Sehat.pdf")
