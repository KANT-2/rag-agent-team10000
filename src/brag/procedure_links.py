"""Link error remedies to model-specific numbered procedures."""

import unicodedata

ACTION = "\uc870\uce58:"
ERROR = "\uc624\ub958 \uba54\uc2dc\uc9c0:"

ENDINGS = (
    "\ud558\uc2ed\uc2dc\uc624",
    "\ud558\uc138\uc694",
    "\ud569\ub2c8\ub2e4",
    "\ud574 \uc8fc\uc138\uc694",
)


def norm(text):
    return "".join(
        unicodedata.normalize("NFKC", text).split()
    ).casefold()


def field(text, label):
    text = unicodedata.normalize("NFKC", text)
    return text.partition(label)[2].split("|")[0].strip()


def heading(chunk):
    lines = chunk.get("text", "").splitlines()
    if not lines:
        return ""
    return lines[0].split(">")[0].split("[")[0].strip()


def page(chunk):
    return chunk["document_id"], chunk["page_pdf"]


def applies(chunk, models):
    return (
        chunk.get("models_source") != "unresolved"
        and models.issubset(chunk.get("applicable_models") or [])
    )


def numbered_steps(chunk):
    lines = chunk["text"].splitlines()
    return all(
        any(line.strip().startswith(n) for line in lines)
        for n in ("1.", "2.")
    )


def matches_action(title, action):
    words = title.split()
    if len(words) < 2:
        return False

    text = norm(action).rstrip(".!?")
    cursor = 0

    for word in words:
        word = norm(word)
        pos = text.find(word, cursor)
        if pos < 0:
            return False
        cursor = pos + len(word)

    return any(
        text.endswith(norm(words[-1] + ending))
        for ending in ENDINGS
    )


def find_procedure_link(question, models, final, fused, by_id, index):
    models = set(models)
    if len(models) != 1 or len(final) < 4:
        return None

    messages = [
        part.split("]", 1)[0]
        for part in question.split("[")[1:]
        if "]" in part
    ]

    if not messages:
        return None

    existing = {
        page(by_id[h["chunk_id"]]) for h in final
    }
    best = None

    for hit in final[:3]:
        source = by_id[hit["chunk_id"]]
        if not applies(source, models):
            continue

        action = field(source["text"], ACTION)
        error = field(source["text"], ERROR)

        if not action or not error:
            continue

        if not any(norm(m) in norm(error) for m in messages):
            continue

        for rank, candidate in enumerate(fused[:50], 1):
            c = by_id[candidate["chunk_id"]]
            key = page(c)

            if key in existing:
                continue
            if key[0] != source["document_id"]:
                continue

            title = heading(c)
            if not matches_action(title, action):
                continue

            procedures = [
                member for member in index.pages[key]
                if applies(member, models)
                and heading(member) == title
                and numbered_steps(member)
            ]

            if not procedures:
                continue

            score = (len(title.split()), -rank)

            if best is None or score > best[0]:
                best = (
                    score,
                    dict(candidate),
                    source["chunk_id"],
                    [p["chunk_id"] for p in procedures],
                )

    if best is None:
        return None

    _, candidate, source_id, procedure_ids = best

    return {
        "candidate": candidate,
        "source_id": source_id,
        "procedure_ids": procedure_ids,
    }
