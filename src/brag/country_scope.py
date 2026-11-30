"""Conservative country/model scope filtering for generation prompts."""

import re
from collections import Counter, defaultdict

from .context_builder import footnote_lines, mark_footnotes

COUNTRIES = {
    "\ud55c\uad6d": "KR",
    "\ub300\ud55c\ubbfc\uad6d": "KR",
    "\uc778\ub3c4": "IN",
    "\ud544\ub9ac\ud540": "PH",
    "\ud638\uc8fc": "AU",
    "\ub274\uc9c8\ub79c\ub4dc": "NZ",
}

MODEL = r"(?:HL|DCP|MFC)-[A-Z0-9]+"
MODEL_LIST = MODEL + r"(?:\s*/\s*" + MODEL + r")*"

GROUP = re.compile(
    r"\(([^()]+)\)\s*(" + MODEL_LIST + r")"
)

EXCLUDE = "\uc81c\uc678"
INCLUDE = "\uc758 \uacbd\uc6b0"

MASK = (
    "[Value omitted: this row does not apply to the requested "
    "country/model. This is not evidence of unsupported functionality.]"
)


def parse_scope(cell):
    groups = []
    end = 0

    for match in GROUP.finditer(cell):
        if cell[end:match.start()].strip():
            return None

        condition = match.group(1).strip()

        if condition.endswith(EXCLUDE):
            mode = "exclude"
            names = condition[:-len(EXCLUDE)].strip()
        elif condition.endswith(INCLUDE):
            mode = "include"
            names = condition[:-len(INCLUDE)].strip()
        else:
            return None

        names = re.split(r"\s*(?:,|\ubc0f)\s*", names)

        if not names or any(n not in COUNTRIES for n in names):
            return None

        groups.append((
            mode,
            frozenset(COUNTRIES[n] for n in names),
            frozenset(re.findall(MODEL, match.group(2))),
        ))
        end = match.end()

    if not groups or cell[end:].strip():
        return None

    return groups


def applies(groups, country, model):
    return any(
        model in models and (
            (country in countries) if mode == "include"
            else (country not in countries)
        )
        for mode, countries, models in groups
    )


def question_country(question: str) -> str | None:
    """Return a country only for an explicit, unambiguous affirmative scope."""
    # Negation, hypothetical/alternative scope or import/export can reverse the
    # meaning of a country mention. Preserve the original evidence in doubt.
    if re.search(
        r"아니|아닌|않|못|제외|이외|외의|말고|대신|해외|국외|외국|수입|수출|"
        r"다른\s*(?:국가|나라)|가정|만약|(?:^|\s)안(?:\s|$)|"
        r"(?:구입|구매|판매)\s*(?:전|예정)",
        question,
    ):
        return None

    mentioned = {
        code for name, code in COUNTRIES.items()
        if name in question
    }

    if len(mentioned) != 1:
        return None

    if re.search(r"[?\uff1f]\s*\S", question):
        return None

    if any(term in question for term in (
        "\ube44\uad50",
        "\uac01\uac01",
        "\ub610\ub294",
        "\uadf8\ub9ac\uace0",
    )):
        return None

    for name, code in COUNTRIES.items():
        if re.search(
            r"(?<![가-힣A-Za-z0-9])" + re.escape(name) +
            r"\s*(?:에서\s*(?:구입|구매|판매)(?:한|했|된|되는|하는|(?=\s|$))"
            r"|용(?=\s|$)|의\s*경우(?=\s|$|[,?:]))",
            question,
        ):
            return code

    return None


def mask_country_rows(question, contexts, models):
    country = question_country(question)

    if country is None or len(models) != 1:
        return contexts

    model = models[0]
    output = []

    for context in contexts:
        lines = context["text"].splitlines()
        rows = {}
        scoped_labels = set()

        for i, line in enumerate(lines):
            parts = line.split(" | ")

            if len(parts) != 3:
                continue

            label, value, scope = parts
            groups = parse_scope(scope)

            if groups is not None:
                scoped_labels.add(label)
                rows[i] = (parts, groups)

            elif re.fullmatch(MODEL_LIST, scope):
                rows[i] = (parts, None)

        changed = False

        for i, (parts, groups) in rows.items():
            label, value, scope = parts

            if label not in scoped_labels:
                continue

            if groups is not None:
                valid = applies(groups, country, model)
            else:
                valid = model in re.findall(MODEL, scope)

            if not valid:
                lines[i] = " | ".join((label, MASK, scope))
                changed = True

        output.append(
            {**context, "text": "\n".join(lines)}
            if changed else context
        )

    return output


def masked_row_lines(before: dict, after: dict) -> list[str]:
    """Record the original lines whose values were actually masked."""
    original = before["text"].splitlines()
    modified = after["text"].splitlines()
    if len(original) != len(modified):
        return []
    return [
        old for old, new in zip(original, modified)
        if old != new and MASK in new
    ]


def _matched_rows(context: dict, lines: list[str], by_id: dict) -> dict:
    """Resolve complete rendered rows to unique source IDs; preserve ambiguous rows."""
    counts = Counter(context["text"].splitlines())
    sources = defaultdict(list)
    appearances = {}
    members = context.get("context_chunk_ids") or context.get("citation_chunk_ids") or [context["chunk_id"]]
    for cid in dict.fromkeys(members):
        row = by_id.get(cid)
        if not row or row.get("chunk_type") != "table_row":
            continue
        cells = list((row.get("cells") or {}).values())
        if len(cells) == 3 and all(isinstance(cell, str) and cell for cell in cells):
            variants = {" | ".join(cells)}
            # Use the existing renderer, not fuzzy matching or removal of digits.
            # Only row-owned footnotes are sufficient to authorize a variant.
            notes = _notes(row)
            if notes:
                numbers = set(footnote_lines({"text": "\n".join(sorted(notes))}))
                variants.add(" | ".join(mark_footnotes(cell, numbers) for cell in cells))
            appearances[cid] = sum(counts[variant] for variant in variants)
            for variant in variants:
                sources[variant].append((cid, row))
    matched = {}
    for line in dict.fromkeys(lines):
        if counts[line] == 1 and len(sources[line]) == 1:
            cid, row = sources[line][0]
            if appearances[cid] == 1:
                matched[cid] = row
    return matched


def masked_chunk_ids(context: dict, lines: list[str], by_id: dict) -> list[str]:
    """Resolved source IDs of masked rows, for diagnostic logs."""
    return sorted(_matched_rows(context, lines, by_id))


def _table_location(row: dict) -> tuple:
    return (row.get("document_id"), row.get("page_pdf"),
            row.get("subsection"), tuple(row.get("section_path") or ()))


def _notes(row: dict) -> set[str] | None:
    notes = row.get("footnotes", [])
    if not isinstance(notes, (list, tuple)) or not all(isinstance(note, str) for note in notes):
        return None
    return set(notes)


def masked_citation_ids(question, context, models, by_id, *, masked_lines=None):
    """Exclude uniquely identified masked rows only with applicable replacement evidence."""
    if context.get("prepared_answer"):
        return set()

    country = question_country(question)
    if country is None or len(models) != 1:
        return set()

    # Production passes the exact rows recorded at the generation call.
    # The optional fallback also supports standalone diagnostic tests.
    if masked_lines is None:
        filtered = mask_country_rows(question, [context], models)[0]
        masked_lines = masked_row_lines(context, filtered)
    if not masked_lines:
        return set()

    blocked = _matched_rows(context, masked_lines, by_id)
    valid_lines = []
    for line in context["text"].splitlines():
        if line in masked_lines:
            continue
        parts = line.split(" | ")
        if len(parts) != 3:
            continue
        groups = parse_scope(parts[2])
        if groups and applies(groups, country, models[0]):
            valid_lines.append(line)
    valid = _matched_rows(context, valid_lines, by_id)
    cited = set(context.get("citation_chunk_ids") or [context["chunk_id"]])
    remove = set()
    for cid, row in blocked.items():
        if cid not in cited:
            continue
        location = _table_location(row)
        # Without document/page identity it is unsafe to assume a shared table.
        if location[0] is None or location[1] is None:
            continue
        label, _, scope = row["cells"].values()
        groups = parse_scope(scope)
        if groups is not None:
            if applies(groups, country, models[0]):
                continue
        elif not re.fullmatch(MODEL_LIST, scope) or models[0] in re.findall(MODEL, scope):
            continue
        notes = _notes(row)
        if notes is None:
            continue
        replacements = [
            _notes(other) for other_id, other in valid.items()
            if other_id in cited
            and next(iter(other["cells"].values())) == label
            and _table_location(other) == location
        ]
        if not replacements or any(note is None for note in replacements):
            continue
        if notes.issubset(set().union(*replacements)):
            remove.add(cid)
    return remove
