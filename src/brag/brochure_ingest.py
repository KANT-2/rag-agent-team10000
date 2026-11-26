"""Extract v3 brochure facts with model and source-page provenance."""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pymupdf

from .ingest import clean_cell, is_model_list, parse_model_list

FOOTNOTE_MARK = re.compile(r"\(([ivx]{1,4})\)|(?<=[가-힣)])([ivx]{1,4})(?!\w)|([#^+])")
FOOTNOTE_LABEL = re.compile(r"\(?([ivx]{1,4})\)?|[#^+]")
PAPER_SIZE_SUFFIX = re.compile(r"\b[AB]\d{1,2}\s*$")
TEXT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _overlap(left: tuple, right: tuple) -> float:
    return max(0, min(left[2], right[2]) - max(left[0], right[0]))


def _cell_values(cells: list[tuple | None], values: list[str | None],
                 columns: list[tuple[tuple, list[str]]], allowed: set[str]) -> dict[str, str]:
    """A merged value belongs to each model column substantially covered by its bbox."""
    mapped = {}
    for box, value in zip(cells, values):
        if box is None or not value:
            continue
        for column, models in columns:
            if _overlap(box, column) <= (column[2] - column[0]) / 2:
                continue
            for model in models:
                if model in allowed:
                    if model in mapped:
                        raise ValueError(f"Overlapping brochure cells for {model}")
                    mapped[model] = normalize(value)
    return mapped


def _footnote_keys(text: str) -> list[str]:
    return list(dict.fromkeys(next(group for group in match.groups() if group)
                              for match in FOOTNOTE_MARK.finditer(text)))


def _display_row_label(label: str) -> str:
    return re.sub(r"\s*(?:\(([ivx]{1,4})\)|(?<=[가-힣)])([ivx]{1,4}))$",
                  lambda mark: f" (각주 {mark[1] or mark[2]})", label)


def _spec_rows(table, allowed: set[str]) -> tuple[list[dict], set[str]]:
    rows = [(row.cells, [normalize(clean_cell(values[0])), *(normalize(value or "") for value in values[1:])])
            for row, values in zip(table.rows, table.extract())]
    for number, (boxes, values) in enumerate(rows):
        columns = [(box, parse_model_list(value)) for box, value in zip(boxes, values)
                   if box is not None and is_model_list(value)]
        if columns:
            break
    else:
        raise ValueError("Brochure table has no model header")
    models = {model for _, names in columns for model in names}
    if not (models & allowed):
        raise ValueError("Brochure table has no target model column")
    out, section = [], ""
    for boxes, values in rows[number + 1:]:
        label = values[0]
        if not label:
            continue
        if not any(box is not None for box in boxes[1:]):
            section = label
            continue
        mapped = _cell_values(boxes[1:], values[1:], columns, allowed)
        for model, value in mapped.items():
            # Some shared cells contain a parenthetical list of models for a narrower condition.
            for excluded in sorted(models - allowed):
                quoted = re.escape(excluded)
                value = re.sub(rf"[,/]\s*{quoted}(?![A-Z0-9-])|(?<![A-Z0-9-]){quoted}\s*[,/]", "", value)
                if excluded in value:
                    raise ValueError(f"Non-target model remains in product cell: {excluded}")
            mapped[model] = value
        if mapped:
            out.append({"subsection": section, "cells": {"항목": label, **mapped},
                        "applicable_models": list(mapped),
                        "footnote_keys": _footnote_keys(" ".join([label, *mapped.values()]))})
    return out, models


def _notes(page: pymupdf.Page, table_bottom: float, boundaries: list[float]) -> dict[str, str]:
    """Join superscript marker and note body by column and text baseline."""
    columns: dict[int, list[tuple[float, str, str]]] = defaultdict(list)
    for block in page.get_text("dict", flags=TEXT_FLAGS)["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            first = next((i for i, span in enumerate(spans) if span["text"].strip()), None)
            if first is not None:
                spans = spans[first:]
            else:
                spans = []
            if not spans or line["bbox"][1] < table_bottom:
                continue
            x, y = spans[0]["origin"]
            for column, (left, right) in enumerate(zip(boundaries, boundaries[1:])):
                if left <= x < right:
                    lead = normalize(spans[0]["text"])
                    marker = lead.strip("()") if FOOTNOTE_LABEL.fullmatch(lead) else ""
                    body = normalize("".join(span["text"] for span in (spans[1:] if marker else spans)))
                    columns[column].append((y, marker, body))
                    break
    notes: dict[str, list[str]] = {}
    for column in sorted(columns):
        lines = sorted(columns[column])
        markers = [(y, key) for y, key, _ in lines if key]
        for y, key, body in lines:
            if key:
                notes.setdefault(key, [])
            elif body:
                # Detached inkjet superscripts are at most two PDF points above the matching baseline.
                key = next((label for marker_y, label in reversed(markers) if marker_y <= y + 2), "")
            if key and body:
                notes.setdefault(key, []).append(body)
    return {key: normalize(re.sub(r"ISO/\s*IEC\s*(?=\d)", "ISO/IEC ", " ".join(lines)))
            for key, lines in notes.items() if lines}


def _overview(page: pymupdf.Page, areas: list, allowed: set[str]) -> list[tuple[str, list[str], str, list[str]]]:
    if not areas:
        return []
    layout = page.get_text("dict", flags=TEXT_FLAGS)["blocks"]
    positioned = []
    for block in layout:
        for line in block.get("lines", []):
            text = normalize("".join(span["text"] for span in line["spans"]))
            if not text or re.fullmatch(r"0?\d{1,2}", text):
                continue
            spans = line["spans"]
            x, y = spans[0]["origin"]
            max_size = max(span["size"] for span in spans)
            markers = []
            preceding = ""
            for span in spans:
                marker = span["text"].strip()
                if marker in {"#", "^", "+"} and span["size"] < max_size * 0.8:
                    if marker != "+" or not PAPER_SIZE_SUFFIX.search(preceding):
                        markers.append(marker)
                preceding += span["text"]
            positioned.append((x, y, text, markers))
    out = []
    for area in areas:
        left, top, right, bottom = area
        content = [(x, y, text, markers) for x, y, text, markers in positioned
                   if left <= x < right and top <= y < bottom]
        if len(areas) > 1:
            # Same-baseline pieces (bullets and body) belong on one line.
            content.sort(key=lambda line: (round(line[1]), line[0]))
        lines, markers = [], []
        prior_y = None
        for x, y, text, signs in content:
            if len(areas) > 1 and prior_y is not None and abs(prior_y - y) < 0.5:
                lines[-1] += " " + text
            else:
                lines.append(text)
            prior_y = y
            markers.extend(signs)
        body = "\n".join(lines)
        named = list(dict.fromkeys(parse_model_list(body)))
        if not body or set(named) - allowed:
            continue
        if len(named) == 1:
            out.append((body, named, "model_group", markers))
        else:
            out.append((body, sorted(allowed), "unresolved", markers))
    return out


def _cover_text(page: pymupdf.Page, lines: list) -> str:
    """Rejoin the visually separated caption and yield labels without joining adjacent columns."""
    spans = [line["spans"] for block in page.get_text("dict", flags=TEXT_FLAGS)["blocks"]
             for line in block.get("lines", [])]
    output = []
    for areas in lines:
        parts = []
        for left, top, right, bottom in areas:
            parts.extend(normalize("".join(span["text"] for span in row
                                           if left <= span["origin"][0] < right
                                           and top <= span["origin"][1] < bottom))
                         for row in spans)
        line = " ".join(filter(None, parts))
        if not line:
            raise ValueError("Brochure cover is missing configured text")
        output.append(line)
    return "\n".join(output)


def build_brochure_chunks(pdf_path: Path, doc: dict, version: str) -> list[dict]:
    chunks: list[dict] = []
    counters: dict[int, int] = defaultdict(int)
    targets = set(doc["target_models"])
    notes: dict[str, dict] = {}
    covered_models: set[str] = set()

    def emit(page: int, section: str, body: str, models: list[str], scope: str, **fields) -> dict:
        counters[page] += 1
        subsection = fields.get("subsection", "")
        path = ["브로슈어", section]
        headline = " > ".join([*path, *([subsection] if subsection else [])])
        chunk = {
            "chunk_id": f"{doc['document_id']}:p{page:04d}:{counters[page]:03d}",
            **{key: doc[key] for key in ("document_id", "official_document_id", "document_type",
                                        "title", "source_url", "collected_at")},
            "version": doc["expected_sha256"][:12], "chunker_version": version,
            "page_pdf": page, "page_pdf_end": page, "page_label": str(page),
            "section_path": path, "section_title": section, "subsection": "",
            "chunk_type": "text", "applicable_models": models, "models_source": scope,
            "mentioned_models": [model for model in dict.fromkeys(parse_model_list(body)) if model in targets],
            "text": f"{headline}\n{body}", **fields,
        }
        chunks.append(chunk)
        return chunk

    with pymupdf.open(pdf_path) as pdf:
        if len(pdf) != doc["expected_pages"]:
            raise ValueError(f"{pdf_path.name}: unexpected page count {len(pdf)}")
        for page in pdf:
            number = page.number + 1
            if number not in doc["table_pages"]:
                cover_lines = doc.get("cover_lines", {}).get(number)
                if cover_lines:
                    body = _cover_text(page, cover_lines)
                    models = list(dict.fromkeys(parse_model_list(body)))
                    if len(models) != 1 or models[0] not in targets:
                        raise ValueError(f"{pdf_path.name}: expected one target model pictured on the cover")
                    emit(number, "제품 소개", body, models, "model_group", footnote_keys=_footnote_keys(body))
                    continue
                for body, models, scope, keys in _overview(page, doc["overview_pages"].get(number, []), targets):
                    emit(number, "제품 소개", body, models, scope, footnote_keys=keys)
                continue
            tables = page.find_tables().tables
            if len(tables) != 1:
                raise ValueError(f"{pdf_path.name} page {number}: expected one specification table")
            table = tables[0]
            rows, models = _spec_rows(table, targets)
            covered_models.update(models & targets)
            for row in rows:
                label, *values = row["cells"].values()
                grouped: dict[str, list[str]] = defaultdict(list)
                for model, value in zip(row["applicable_models"], values):
                    grouped[value].append(model)
                body = _display_row_label(label) + " | " + " | ".join(
                    f"{' / '.join(group)}: {value}" for value, group in grouped.items()
                )
                emit(number, "사양표", body, row["applicable_models"], "table_cell_models",
                     chunk_type="table_row", subsection=row["subsection"], cells=row["cells"],
                     footnote_keys=row["footnote_keys"])
            boundaries = doc["footnote_columns"].get(number)
            if boundaries:
                for key, body in _notes(page, table.bbox[3], boundaries).items():
                    notes[key] = emit(number, "사양표", f"각주 {key}: {body}", sorted(targets), "unresolved",
                                      subsection="측정 조건 및 각주", footnote_key=key)

    if covered_models != targets:
        raise ValueError(f"{pdf_path.name}: specification tables omitted {sorted(targets - covered_models)}")
    excluded_notes = set(doc.get("excluded_footnotes", ()))
    if excluded_notes - notes.keys():
        raise ValueError(f"{pdf_path.name}: configured non-target footnote is missing from the source")
    note_models: dict[str, set[str]] = defaultdict(set)
    for chunk in chunks:
        keys = [key for key in dict.fromkeys(chunk.pop("footnote_keys", [])) if key in notes]
        if excluded_notes.intersection(keys):
            raise ValueError(f"{pdf_path.name}: non-target footnote referenced by {chunk['chunk_id']}")
        if keys:
            chunk["footnote_chunk_ids"] = [notes[key]["chunk_id"] for key in keys]
            cells = chunk.get("cells")
            models = chunk["applicable_models"] if cells is None else [
                model for model in chunk["applicable_models"] if cells[model] not in {"-", "―", "—", "–"}
            ]
            for key in keys:
                note_models[key].update(models)
    for key, models in note_models.items():
        notes[key]["applicable_models"] = sorted(models)
    return [chunk for chunk in chunks if chunk.get("footnote_key") not in excluded_notes]
