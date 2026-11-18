"""export_document tool: study plan / SRS cards / review schedule -> docx or pdf.

Files are stored as ``<base_dir>/<learner_dir>/<file_id>.<ext>`` where ``file_id``
is a UUID, so no database table is needed.  ``resolve`` only accepts a valid UUID
and looks inside the learner's own directory, which prevents path traversal and
cross-learner downloads.  (The learner_id still comes from the caller: put real
authentication in front of the download route.)
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote
from xml.sax.saxutils import escape

logger = logging.getLogger(__name__)

KINDS = ("study_plan", "srs_cards", "review_schedule")
FORMATS = ("docx", "pdf")
MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
_DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


# ---------------------------------------------------------------------------
# Neutral document model
# ---------------------------------------------------------------------------

@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]


@dataclass
class Section:
    heading: str
    paragraphs: list[str] = field(default_factory=list)
    table: Table | None = None


@dataclass
class DocumentSpec:
    title: str
    subtitle: str | None = None
    sections: list[Section] = field(default_factory=list)
    landscape: bool = False


def _clean(value: Any) -> str:
    return _CONTROL_CHARS.sub("", "" if value is None else str(value))


# ---------------------------------------------------------------------------
# Builders: domain objects -> DocumentSpec
# ---------------------------------------------------------------------------

def study_plan_spec(plan: Any, entries_by_id: dict[str, Any]) -> DocumentSpec:
    total_min = sum(i.duration_min for i in plan.items)
    overview = Section(
        "Overview",
        [
            f"Version {plan.version} · status: {plan.status.value} · "
            f"generated {plan.generated_at:%Y-%m-%d %H:%M}",
            f"{len(plan.items)} activities, {total_min} minutes in total.",
        ],
    )
    if plan.rationale:
        overview.paragraphs.append(plan.rationale)
    sections = [overview]

    weeks = sorted({i.week for i in plan.items})
    for week in weeks:
        items = sorted((i for i in plan.items if i.week == week), key=lambda i: i.day)
        rows = []
        for it in items:
            keys = ", ".join(
                entries_by_id[t.entry_id].weakness_key
                for t in it.targets if t.entry_id in entries_by_id
            )
            rows.append([
                _DAY_NAMES[it.day - 1], it.skill or "", it.activity, str(it.duration_min), keys,
            ])
        week_min = sum(i.duration_min for i in items)
        sections.append(
            Section(
                f"Week {week} ({week_min} min)",
                table=Table(["Day", "Skill", "Activity", "Min", "Targets"], rows),
            )
        )
    return DocumentSpec("IELTS Study Plan", f"Learner: {plan.learner_id}", sections, landscape=True)


def cards_spec(learner_id: str, cards: list[Any]) -> DocumentSpec:
    rows = [[c.word, c.meaning, c.collocation, c.example, str(c.due_date)] for c in cards]
    return DocumentSpec(
        "Vocabulary Cards", f"Learner: {learner_id} · {len(cards)} card(s)",
        [Section("Cards", table=Table(["Word", "Meaning", "Collocation", "Example", "Due"], rows))],
        landscape=True,
    )


def schedule_spec(learner_id: str, infos: list[Any]) -> DocumentSpec:
    rows = [[i.word, str(i.next_due), str(i.interval_days)] for i in infos]
    return DocumentSpec(
        "Review Schedule", f"Learner: {learner_id} · {len(infos)} card(s)",
        [Section("Upcoming reviews", table=Table(["Word", "Next due", "Interval (days)"], rows))],
    )


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------

def render_docx(spec: DocumentSpec, path: Path) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Mm

    doc = Document()
    if spec.landscape:
        section = doc.sections[0]
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
        section.left_margin = section.right_margin = Mm(15)
    doc.add_heading(_clean(spec.title), level=0)
    if spec.subtitle:
        doc.add_paragraph(_clean(spec.subtitle))
    for sec in spec.sections:
        doc.add_heading(_clean(sec.heading), level=1)
        for para in sec.paragraphs:
            doc.add_paragraph(_clean(para))
        if sec.table is not None:
            table = doc.add_table(rows=1, cols=len(sec.table.headers))
            table.style = "Light Grid Accent 1"
            for cell, text in zip(table.rows[0].cells, sec.table.headers):
                cell.text = _clean(text)
            for row in sec.table.rows:
                for cell, text in zip(table.add_row().cells, row):
                    cell.text = _clean(text)
    doc.save(str(path))


def _pdf_font() -> str:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        "C:/Windows/Fonts/arial.ttf",
    )
    for candidate in candidates:  # a Unicode font keeps Vietnamese diacritics readable
        if Path(candidate).exists():
            try:
                pdfmetrics.registerFont(TTFont("ExportFont", candidate))
                return "ExportFont"
            except Exception:  # noqa: BLE001
                logger.warning("Could not register font %s", candidate)
    return "Helvetica"


def render_pdf(spec: DocumentSpec, path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table as RLTable, TableStyle

    font = _pdf_font()
    base = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=base["Title"], fontName=font)
    h1 = ParagraphStyle("h", parent=base["Heading2"], fontName=font)
    body = ParagraphStyle("b", parent=base["BodyText"], fontName=font, fontSize=10)
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=10.5)
    head = ParagraphStyle("hc", parent=cell, textColor=colors.white)

    page = landscape(A4) if spec.landscape else A4
    doc = SimpleDocTemplate(str(path), pagesize=page, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title=_clean(spec.title))
    width = page[0] - 30 * mm
    story: list[Any] = [Paragraph(escape(_clean(spec.title)), title)]
    if spec.subtitle:
        story.append(Paragraph(escape(_clean(spec.subtitle)), body))
    for sec in spec.sections:
        story += [Spacer(1, 5 * mm), Paragraph(escape(_clean(sec.heading)), h1)]
        for para in sec.paragraphs:
            story.append(Paragraph(escape(_clean(para)), body))
        if sec.table is not None:
            data = [[Paragraph(escape(_clean(h)), head) for h in sec.table.headers]]
            data += [[Paragraph(escape(_clean(c)), cell) for c in row] for row in sec.table.rows]
            tbl = RLTable(data, repeatRows=1, colWidths=[width / len(sec.table.headers)] * len(sec.table.headers))
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2F5597")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")]),
            ]))
            story.append(tbl)
    doc.build(story)


# ---------------------------------------------------------------------------
# Service (the tool)
# ---------------------------------------------------------------------------

class DocumentExportService:
    """``export_document(kind, format)`` for UC-05 (plans) and UC-06 (cards, schedule)."""

    def __init__(self, base_dir: str | os.PathLike[str] = "exports", *,
                 planner_repository: Any = None, srs_store: Any = None) -> None:
        self._base = Path(base_dir)
        self._planner = planner_repository
        self._srs = srs_store

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _learner_dir_name(learner_id: str) -> str:
        if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", learner_id):
            return learner_id
        return "h_" + hashlib.sha256(learner_id.encode("utf-8")).hexdigest()[:24]

    def _learner_dir(self, learner_id: str) -> Path:
        return self._base / self._learner_dir_name(learner_id)

    def _build_spec(self, learner_id: str, kind: str) -> DocumentSpec | str:
        if kind == "study_plan":
            if self._planner is None:
                return "Study planner repository is not configured."
            plan = self._planner.load_current_plan(learner_id)
            if plan is None:
                return "This learner has no study plan to export."
            entries = {e.id: e for e in self._planner.memory.iter_all(learner_id)}
            return study_plan_spec(plan, entries)
        if self._srs is None:
            return "SRS card store is not configured."
        if kind == "srs_cards":
            cards = self._srs.get_all_cards(learner_id)
            return cards_spec(learner_id, cards) if cards else "This learner has no vocabulary cards."
        infos = self._srs.get_next_reviews(learner_id)
        return schedule_spec(learner_id, infos) if infos else "This learner has no scheduled reviews."

    # -- public API -----------------------------------------------------
    def export_document(self, learner_id: str, kind: str, fmt: str) -> dict[str, Any]:
        kind, fmt = str(kind).strip().lower(), str(fmt).strip().lower()
        if kind not in KINDS:
            return {"status": "error", "message": f"kind must be one of {list(KINDS)}, got {kind!r}"}
        if fmt not in FORMATS:
            return {"status": "error", "message": f"format must be one of {list(FORMATS)}, got {fmt!r}"}
        if not learner_id or not learner_id.strip():
            return {"status": "error", "message": "learner_id is required"}

        spec = self._build_spec(learner_id, kind)
        if isinstance(spec, str):
            return {"status": "error", "message": spec}

        directory = self._learner_dir(learner_id)
        directory.mkdir(parents=True, exist_ok=True)
        file_id = str(uuid.uuid4())
        final_path = directory / f"{file_id}.{fmt}"
        tmp_path = directory / f".{file_id}.{fmt}.tmp"
        try:
            (render_docx if fmt == "docx" else render_pdf)(spec, tmp_path)
            tmp_path.replace(final_path)
        except Exception as exc:  # noqa: BLE001
            logger.exception("export_document failed")
            tmp_path.unlink(missing_ok=True)
            return {"status": "error", "message": f"Could not render {fmt}: {exc}"}

        return {
            "status": "ok",
            "data": {
                "file_id": file_id, "path": str(final_path), "filename": final_path.name,
                "kind": kind, "format": fmt, "size_bytes": final_path.stat().st_size,
                "download_url": f"/exports/{file_id}?learner_id={quote(learner_id, safe='')}",
            },
        }

    def resolve(self, file_id: str, learner_id: str) -> Path | None:
        """Return the file for *learner_id*, or ``None`` (bad id / not theirs / missing)."""
        try:
            canonical = str(uuid.UUID(file_id))
        except (ValueError, AttributeError, TypeError):
            return None
        directory = self._learner_dir(learner_id)
        for fmt in FORMATS:
            candidate = directory / f"{canonical}.{fmt}"
            if candidate.is_file():
                return candidate
        return None

    def purge_older_than(self, max_age_seconds: float) -> int:
        """Delete exported files older than *max_age_seconds*; returns how many were removed."""
        removed, cutoff = 0, time.time() - max_age_seconds
        if not self._base.exists():
            return 0
        for path in self._base.glob("*/*"):
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        return removed