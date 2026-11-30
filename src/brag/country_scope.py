"""Conservative country/model scope filtering for generation prompts."""

import re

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


def question_country(question):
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
            re.escape(name) +
            r"\s*(?:\uc5d0\uc11c\s*(?:\uad6c\uc785|\uad6c\ub9e4|\ud310\ub9e4)|\uc6a9|\uc758\s*\uacbd\uc6b0)",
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


def masked_citation_ids(question, context, models, by_id):
    """Exclude masked rows only when applicable evidence remains."""
    if context.get("prepared_answer"):
        return set()

    country = question_country(question)
    if country is None or len(models) != 1:
        return set()

    filtered = mask_country_rows(question, [context], models)[0]
    before = context["text"].splitlines()
    after = filtered["text"].splitlines()

    if before == after:
        return set()

    blocked = set()
    valid = set()

    for old, new in zip(before, after):
        parts = old.split(" | ")
        if len(parts) != 3:
            continue

        label, value, scope = parts
        groups = parse_scope(scope)

        if old != new and MASK in new:
            blocked.add((label, scope))
        elif groups and applies(groups, country, models[0]):
            valid.add((label, scope))

    if not blocked or not valid:
        return set()

    sources = []

    for cid in context.get("citation_chunk_ids") or [context["chunk_id"]]:
        row = by_id.get(cid)
        if not row or row.get("chunk_type") != "table_row":
            continue

        cells = list((row.get("cells") or {}).values())
        if len(cells) == 3:
            sources.append((cid, (cells[0], cells[2]), row))

    remove = set()

    for cid, key, row in sources:
        if key not in blocked:
            continue

        replacements = [
            other for _, other_key, other in sources
            if other_key in valid and other_key[0] == key[0]
        ]

        if not replacements:
            continue

        retained_notes = {
            note
            for other in replacements
            for note in other.get("footnotes", [])
        }

        if set(row.get("footnotes", [])).issubset(retained_notes):
            remove.add(cid)

    return remove
