"""Resolve narrowly scoped feature questions from authoritative model lists."""

import re

FEATURE_SCOPE_SOURCES = {"table_cell_models", "subsection_scope", "adf_usage_section", "section_related_models"}
MENU_TABLE = re.compile(r"^(?:설정|기능)\s*(?:표|테이블)")
CODE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*")
UPPER_PREFIX = re.compile(r"^[A-Z]{2,}-")
AVAILABILITY = re.compile(r"지원|가능|할\s*수\s*있|쓰나요|있나요|있습니까|되나요|됩니까")
OTHER_INTENT = re.compile(r"어떻게|어디|방법|절차|각각|비교|설정값|몇\s*장|얼마")
OPERATIONS = ("인쇄", "스캔", "복사", "인증")


def explicit_feature_scope(context: dict) -> set[str] | None:
    source = context.get("anchor_models_source", context.get("models_source"))
    if source not in FEATURE_SCOPE_SOURCES or MENU_TABLE.match(context.get("section_title") or ""):
        return None
    models = context.get("anchor_applicable_models", context.get("applicable_models"))
    return set(models or ())


def _acronyms(text: str) -> set[str]:
    return {code.casefold() for code in CODE.findall(text)
            if len(code) >= 3 and (code.isupper() or UPPER_PREFIX.match(code))}


def _same_operation(codes: set[str], section: str, operations: set[str]) -> bool:
    return any(term in section for term in operations) or (
        any(term.startswith("팩스") for term in operations)
        and any(code.endswith("-fax") for code in codes)
    )


def _operation_intents(text: str) -> set[str]:
    """Group words that describe one operation, such as ``팩스 송신``."""
    operations = {term for term in OPERATIONS if term in text}
    if "팩스" in text:
        directions = {term for term in ("송신", "수신") if term in text}
        operations.update(f"팩스 {term}" for term in directions)
        if not directions:
            operations.add("팩스")
    else:
        operations.update(term for term in ("송신", "수신") if term in text)
    return operations


FEATURE_QUALIFIERS = {
    "medium": {
        "storage": r"플래시\s*드라이브|메모리|저장\s*장치|저장\s*매체",
        "cable": r"케이블",
    },
    "connection": {
        "wired": r"유선",
        "wireless": r"무선|Wi-Fi|WiFi",
    },
    "content": {
        "photo": r"사진|이미지",
        "document": r"문서",
    },
    "platform": {
        "windows": r"Windows|윈도우",
        "mac": r"macOS|Mac|맥",
    },
}

AMBIGUOUS_INTENT = re.compile(
    r"모두|둘\s*다|두\s*가지|각각|및|없이|말고|제외|아닌"
)


def _feature_qualifiers_match(question: str, section: str) -> bool:
    """Require explicit feature qualifiers before forcing an exclusion."""
    for dimension, patterns in FEATURE_QUALIFIERS.items():
        expected = {
            key for key, pattern in patterns.items()
            if re.search(pattern, section, re.IGNORECASE)
        }
        requested = {
            key for key, pattern in patterns.items()
            if re.search(pattern, question, re.IGNORECASE)
        }

        if requested and not expected:
            return False
        if not expected:
            continue

        if dimension == "platform" and not requested:
            continue

        if expected != requested:
            return False

    return True


def supported_scope_exclusion(question: str, model: str, contexts: list[dict]) -> tuple[int, str] | None:
    """Return the context number and label when an exact scope excludes the model."""
    if not AVAILABILITY.search(question) or OTHER_INTENT.search(question) or re.search(r"[?？]\s*\S", question):
        return None
    if AMBIGUOUS_INTENT.search(question):
        return None
    codes = _acronyms(question) - _acronyms(model)
    if not codes:
        return None
    if len(codes) > 1:
        return None
    operations = _operation_intents(question)
    if len(operations) > 1:
        return None
    evidence = None
    for number, context in enumerate(contexts, 1):
        scope = explicit_feature_scope(context)
        if not scope:
            continue
        cells = context.get("cells") or {}
        row_label = next(iter(cells.values()), "") or ""
        section = context.get("section_title") or ""
        shared = codes & _acronyms(section)
        if row_label and row_label.strip().casefold() in codes:
            if not _feature_qualifiers_match(
                question, f"{section} {row_label}"
            ):
                continue
            label = row_label
        elif (
            shared
            and _same_operation(shared, section, operations)
            and _feature_qualifiers_match(question, section)
        ):
            label = section
        else:
            continue
        if model in scope:
            return None
        if evidence is None:
            evidence = (number, label)
    return evidence


NAMED_FEATURE = re.compile(r"^[A-Za-z][A-Za-z-]+(?:\s+[A-Za-z][A-Za-z-]+){1,4}(?:\s+\d+(?:\.\d+)*)?")


def named_procedure_scope(question: str, model: str, contexts: list[dict]) -> tuple[int, str, set[str]] | None:
    """Use an explicit model list for a precisely named procedure that cannot be answered."""
    if not re.search(r"설정|구성|방법|어떻게|하려면", question):
        return None
    folded = question.casefold()
    candidate = None
    for index, context in enumerate(contexts, 1):
        scope = explicit_feature_scope(context)
        title = context.get("section_title") or ""
        match = NAMED_FEATURE.match(title)
        if not scope or not match:
            continue
        name = match[0]
        if not re.search(r"(?<!\w)" + re.escape(name.casefold()) + r"(?![a-z0-9.])", folded):
            continue
        if model in scope:
            return None
        if candidate is None and context.get("anchor_models_source", context.get("models_source")) == "section_related_models":
            candidate = index, name, scope
    return candidate
