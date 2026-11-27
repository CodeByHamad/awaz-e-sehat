"""Generate fictional documents for the hackathon demo."""

from pathlib import Path

from reportlab.pdfgen import canvas


def make_pdf(path, title, rows):
    document = canvas.Canvas(str(path))
    document.setTitle(title)
    document.setFont("Helvetica-Bold", 19)
    document.drawString(60, 760, title)
    document.setFont("Helvetica", 12)
    document.drawString(60, 730, "Synthetic training example. No real patient or prescription.")
    for index, row in enumerate(rows):
        document.drawString(60, 680 - 24 * index, row)
    document.save()


if __name__ == "__main__":
    output = Path(__file__).resolve().parents[1] / ".runtime" / "demo-documents"
    output.mkdir(parents=True, exist_ok=True)
    make_pdf(output / "synthetic-prescription.pdf", "Fictional prescription", [
        "Example medicine A | 1 tablet | every morning",
        "Example medicine B | 2 puffs | at 08:00",
    ])
    make_pdf(output / "synthetic-test-report.pdf", "Fictional test report", [
        "Example analyte: 12 mg/L 4-10",
        "Another analyte: 5 mg/L 3-8",
    ])
    print(f"Created synthetic examples in {output}")
