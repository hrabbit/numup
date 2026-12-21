#!/usr/bin/env python3
"""Generate printable A4 PDFs containing all 104 NumUp cards:
- 60 Number cards (6 copies each of 0-9)
- 44 Operation cards (14 '+', 14 '-', 10 '*', 6 '/')

Outputs two guillotine-ready A4 editions (exact 2:3 vertical card ratio, 0mm gutter):
1. Compact Test Deck   (reports/numup_cards_a4_compact.pdf):
   5 across x 6 down = 30 cards/page (4 A4 pages), 30mm x 45mm
2. Standard Card Size  (reports/numup_cards_a4_standard.pdf):
   3 across x 3 down = 9 cards/page (12 A4 pages), 60mm x 90mm (bridge/poker scale)
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


PAGE_W, PAGE_H = A4  # 210mm x 297mm

# Palette (clean, high-contrast, ink-friendly for home printing)
CUT_GRAY = HexColor("#94a3b8")
CROP_GRAY = HexColor("#475569")
NUM_BORDER = HexColor("#1e293b")
NUM_TEXT = HexColor("#0f172a")
NUM_BADGE_BG = HexColor("#f1f5f9")
NUM_MUTED = HexColor("#64748b")

OP_COLORS = {
    "+": (HexColor("#0284c7"), HexColor("#e0f2fe")),  # Sky blue (matches logo)
    "-": (HexColor("#059669"), HexColor("#d1fae5")),  # Emerald (matches logo)
    "*": (HexColor("#d97706"), HexColor("#fef3c7")),  # Amber (matches logo)
    "/": (HexColor("#7c3aed"), HexColor("#ede9fe")),  # Violet (matches logo)
}

WATERMARK_PATH = Path("reports/assets/numup_watermark.png")


@dataclass(frozen=True)
class DeckLayoutSpec:
    name: str
    output_path: str
    cols: int
    rows: int
    card_w_mm: float
    card_h_mm: float

    @property
    def card_w(self) -> float:
        return self.card_w_mm * mm

    @property
    def card_h(self) -> float:
        return self.card_h_mm * mm

    @property
    def scale(self) -> float:
        # Relative to 30mm x 45mm compact baseline
        return self.card_w_mm / 30.0


LAYOUTS = (
    DeckLayoutSpec(
        name="Compact Playtest Deck",
        output_path="reports/numup_cards_a4_compact.pdf",
        cols=5,
        rows=6,
        card_w_mm=30.0,
        card_h_mm=45.0,
    ),
    DeckLayoutSpec(
        name="Standard Playing Card Deck",
        output_path="reports/numup_cards_a4_standard.pdf",
        cols=3,
        rows=3,
        card_w_mm=60.0,
        card_h_mm=90.0,
    ),
)


def build_deck_list() -> List[Tuple[str, str]]:
    """Return all 104 cards as (card_type, value) tuples."""
    cards: List[Tuple[str, str]] = []
    # 60 Number cards: 6 copies each of 0-9
    for digit in range(10):
        for _ in range(6):
            cards.append(("N", str(digit)))

    # 44 Operation cards: 14 '+', 14 '-', 10 '*', 6 '/'
    for op, count in (("+", 14), ("-", 14), ("*", 10), ("/", 6)):
        for _ in range(count):
            cards.append(("OP", op))

    return cards


def draw_vector_op(c: canvas.Canvas, op: str, cx: float, cy: float, size: float, color: Color):
    """Draw razor-sharp centered mathematical operator symbols (+, -, x, /)."""
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    stroke_w = size * 0.20
    c.setLineWidth(stroke_w)
    c.setLineCap(1)  # Round cap
    r = size * 0.50

    if op == "+":
        c.line(cx - r, cy, cx + r, cy)
        c.line(cx, cy - r, cx, cy + r)
    elif op == "-":
        c.line(cx - r, cy, cx + r, cy)
    elif op == "*":
        d = r * 0.78
        c.line(cx - d, cy - d, cx + d, cy + d)
        c.line(cx - d, cy + d, cx + d, cy - d)
    elif op == "/":
        c.line(cx - r, cy, cx + r, cy)
        dot_r = stroke_w * 0.68
        dot_off = r * 0.72
        c.circle(cx, cy + dot_off, dot_r, stroke=0, fill=1)
        c.circle(cx, cy - dot_off, dot_r, stroke=0, fill=1)
    c.restoreState()


def draw_card(c: canvas.Canvas, x: float, y: float, card_type: str, value: str, spec: DeckLayoutSpec):
    """Draw a single NumUp card scaled cleanly to spec.card_w x spec.card_h."""
    s = spec.scale
    cw = spec.card_w
    ch = spec.card_h

    # 1. Shared thin cut border (edge-to-edge for single-pass guillotine cuts)
    c.saveState()
    c.setStrokeColor(CUT_GRAY)
    c.setLineWidth(0.35)
    c.rect(x, y, cw, ch, stroke=1, fill=0)
    c.restoreState()

    pad = 2.0 * s * mm
    ix = x + pad
    iy = y + pad
    iw = cw - 2 * pad
    ih = ch - 2 * pad
    cx = x + cw / 2.0
    cy = y + ch / 2.0

    if card_type == "N":
        c.saveState()
        c.setFillColor(HexColor("#ffffff"))
        c.setStrokeColor(NUM_BORDER)
        c.setLineWidth(1.0 * (0.7 + 0.3 * s))
        c.roundRect(ix, iy, iw, ih, 2.2 * s * mm, stroke=1, fill=1)

        # Center badge circle + logo watermark
        c.setFillColor(NUM_BADGE_BG)
        c.circle(cx, cy, 9.6 * s * mm, stroke=0, fill=1)
        if WATERMARK_PATH.exists():
            wm_w = 20.5 * s * mm
            wm_h = 21.0 * s * mm
            c.drawImage(
                str(WATERMARK_PATH),
                cx - wm_w / 2.0,
                cy - wm_h / 2.0,
                width=wm_w,
                height=wm_h,
                mask="auto",
                preserveAspectRatio=True,
            )

        # Top-left corner index
        c.setFillColor(NUM_TEXT)
        c.setFont("Helvetica-Bold", 11.5 * s)
        c.drawString(ix + 1.5 * s * mm, iy + ih - 4.4 * s * mm, value)
        if value in ("6", "9"):
            c.setStrokeColor(NUM_TEXT)
            c.setLineWidth(0.85 * s)
            c.line(
                ix + 1.5 * s * mm,
                iy + ih - 5.2 * s * mm,
                ix + 3.8 * s * mm,
                iy + ih - 5.2 * s * mm,
            )

        # Bottom-right corner index (rotated 180 deg)
        c.saveState()
        c.translate(ix + iw - 1.5 * s * mm, iy + 4.4 * s * mm)
        c.rotate(180)
        c.drawString(0, 0, value)
        if value in ("6", "9"):
            c.setStrokeColor(NUM_TEXT)
            c.setLineWidth(0.85 * s)
            c.line(0, -0.8 * s * mm, 2.3 * s * mm, -0.8 * s * mm)
        c.restoreState()

        # Large center digit
        c.setFillColor(NUM_TEXT)
        c.setFont("Helvetica-Bold", 48 * s)
        c.drawCentredString(cx, cy - 6.0 * s * mm, value)

        # Orientation underline on 6 and 9
        if value in ("6", "9"):
            c.setStrokeColor(NUM_TEXT)
            c.setLineWidth(1.8 * s)
            c.line(cx - 5.2 * s * mm, cy - 8.4 * s * mm, cx + 5.2 * s * mm, cy - 8.4 * s * mm)

        # Subtle bottom label
        c.setFillColor(NUM_MUTED)
        c.setFont("Helvetica-Bold", 4.8 * s)
        c.drawCentredString(cx, iy + 1.8 * s * mm, "NUMUP")
        c.restoreState()

    else:
        accent, tint = OP_COLORS[value]
        c.saveState()
        c.setFillColor(tint)
        c.setStrokeColor(accent)
        c.setLineWidth(1.2 * (0.7 + 0.3 * s))
        c.roundRect(ix, iy, iw, ih, 2.2 * s * mm, stroke=1, fill=1)

        # Crisp white center medallion + logo watermark
        c.setFillColor(HexColor("#ffffff"))
        c.setStrokeColor(accent)
        c.setLineWidth(0.7 * (0.7 + 0.3 * s))
        c.circle(cx, cy, 9.6 * s * mm, stroke=1, fill=1)
        if WATERMARK_PATH.exists():
            wm_w = 19.2 * s * mm
            wm_h = 19.6 * s * mm
            c.drawImage(
                str(WATERMARK_PATH),
                cx - wm_w / 2.0,
                cy - wm_h / 2.0,
                width=wm_w,
                height=wm_h,
                mask="auto",
                preserveAspectRatio=True,
            )

        # Top-left & bottom-right corner vector symbols
        draw_vector_op(c, value, ix + 2.9 * s * mm, iy + ih - 3.1 * s * mm, 2.6 * s * mm, accent)
        draw_vector_op(c, value, ix + iw - 2.9 * s * mm, iy + 3.1 * s * mm, 2.6 * s * mm, accent)

        # Large centered vector symbol
        draw_vector_op(c, value, cx, cy, 9.8 * s * mm, accent)

        # Distinct "OPERATOR" label
        c.setFillColor(accent)
        c.setFont("Helvetica-Bold", 4.8 * s)
        c.drawCentredString(cx, iy + 1.8 * s * mm, "OPERATOR")
        c.restoreState()


def draw_guillotine_crop_marks(
    c: canvas.Canvas,
    num_cards_on_page: int,
    spec: DeckLayoutSpec,
    margin_x: float,
    margin_y: float,
):
    """Draw crisp outer margin crop marks for every vertical and horizontal guillotine cut."""
    rows_used = min(spec.rows, (num_cards_on_page + spec.cols - 1) // spec.cols)
    cols_used = spec.cols if num_cards_on_page >= spec.cols else num_cards_on_page

    c.saveState()
    c.setStrokeColor(CROP_GRAY)
    c.setLineWidth(0.6)
    gap = 2.0 * mm
    mark_len = 5.5 * mm

    grid_top = PAGE_H - margin_y
    grid_bottom = grid_top - rows_used * spec.card_h
    grid_left = margin_x
    grid_right = grid_left + cols_used * spec.card_w

    for col in range(cols_used + 1):
        x = grid_left + col * spec.card_w
        c.line(x, grid_top + gap, x, grid_top + gap + mark_len)
        c.line(x, grid_bottom - gap, x, grid_bottom - gap - mark_len)

    for row in range(rows_used + 1):
        y = grid_top - row * spec.card_h
        c.line(grid_left - gap, y, grid_left - gap - mark_len, y)
        c.line(grid_right + gap, y, grid_right + gap + mark_len, y)

    c.restoreState()


def generate_pdf_for_spec(spec: DeckLayoutSpec):
    cards = build_deck_list()
    out = Path(spec.output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    grid_w = spec.cols * spec.card_w
    grid_h = spec.rows * spec.card_h
    margin_x = (PAGE_W - grid_w) / 2.0
    margin_y = (PAGE_H - grid_h) / 2.0

    c = canvas.Canvas(str(out), pagesize=A4)
    c.setTitle(f"NumUp {spec.name} (A4, {spec.card_w_mm:.0f}mm x {spec.card_h_mm:.0f}mm)")
    c.setAuthor("NumUp Game Project")

    per_page = spec.cols * spec.rows
    total_pages = (len(cards) + per_page - 1) // per_page

    for page_idx in range(total_pages):
        start = page_idx * per_page
        page_cards = cards[start : start + per_page]

        c.saveState()
        c.setFillColor(CUT_GRAY)
        c.setFont("Helvetica", 6.5)
        c.drawCentredString(
            PAGE_W / 2.0,
            3.5 * mm,
            (
                f"NumUp {spec.name} (104 Cards: 60 Numbers + 44 Operators)  |  "
                f"Card Size: {spec.card_w_mm:.0f}mm x {spec.card_h_mm:.0f}mm (2:3)  |  "
                f"0mm Gutter (Guillotine Ready)  |  Print at 100% Scale (A4)  |  "
                f"Page {page_idx + 1} of {total_pages}"
            ),
        )
        c.restoreState()

        for i, (ctype, val) in enumerate(page_cards):
            row = i // spec.cols
            col = i % spec.cols
            x = margin_x + col * spec.card_w
            y = PAGE_H - margin_y - (row + 1) * spec.card_h
            draw_card(c, x, y, ctype, val, spec)

        draw_guillotine_crop_marks(c, len(page_cards), spec, margin_x, margin_y)
        c.showPage()

    c.save()
    print(
        f"Generated {out.resolve()} ({len(cards)} cards across {total_pages} A4 pages, "
        f"{spec.cols}x{spec.rows}, {spec.card_w_mm:.0f}mm x {spec.card_h_mm:.0f}mm)"
    )


def generate_all():
    for spec in LAYOUTS:
        generate_pdf_for_spec(spec)


if __name__ == "__main__":
    generate_all()
