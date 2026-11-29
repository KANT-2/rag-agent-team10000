"""Short official answer contexts for unambiguous facts in the ranked manual pages."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .models import detect_models, document_for, strip_models
from .support_scope import explicit_feature_scope


VALUE_QUESTION = r"(?:얼마(?:예요|인가요|입니까|야)?|몇\s*(?:kg|mb|gb)(?:인가요|입니까|예요|야)?|(?:알려\s*주(?:세요|실래요)|궁금(?:해요|합니다))|(?:무엇|뭐)(?:인가요|입니까|예요|야)?)"
YES_NO = r"(?:하나요|합니까|해요|하나|해|됩니까|되나요|되나|되요|돼요|있나요|있습니까|있어요|있나)"
LAN_NAME = r"(?:유선\s*lan(?:\s*\(이더넷\))?|이더넷(?:\s*\(유선\s*lan\))?|랜선(?:\s*\(유선\s*lan\))?)"
FAX_RECEIVE = re.compile(
    r"팩스(?:를)?\s*(?:(?:받을|수신할)\s*수\s*" + YES_NO
    + r"|수신(?:이)?\s*가능(?:한가요|합니까|해요))"
    r"(?:[?？]\s*(?:제품의\s*)?수신\s*모드(?:는|를)?\s*(?:어디서|어디에서)\s*"
    r"(?:설정|변경|바꾸)(?:하나요|합니까|해요|나요|세요))?"
)
NO_DCP_FAX = re.compile(r"DCP\s*모델(?:은|에는)\s*팩스\s*기능(?:을|이)\s*지원(?:하지|되지)\s*않")
ADDRESS_BOOK_QUESTION = re.compile(
    r"송신\s*호출(?:\s*(?:기록|내역)(?:의|에서)?)?\s*번호(?:를|을)?\s*"
    r"(?:터치스크린에서\s*)?주소록에\s*(?:추가(?:할 때|하려면)|저장(?:할 때|하려면)|넣을 때)\s*"
    r"(?:번호(?:를)?\s*(?:선택하고|선택한 뒤|고른 뒤)\s*)?(?:어떤|어느)\s*메뉴(?:를)?\s*"
    r"누르(?:나요|면 되나요|니까)"
)
MENU_CHAIN = re.compile(r"^\s*\d+\.\s*(\[[^\]\r\n]+\](?:\s*>\s*\[[^\]\r\n]+\]){2,})", re.MULTILINE)
MODEL_VALUE_GROUP = re.compile(r"\s*\(([A-Z0-9/ -]+)\)\s*(.+)")
DISPLAY_IN_KOREA = re.compile(r"\(한국의 경우\)\s*(.+?)(?:\s*\(한국 제외\)|$)")
TRAY_CAPACITY_QUESTION = re.compile(
    r"(?:다용도\s*용지함을\s*제외한\s*)?(?P<tray>기본|표준|다용도)\s*용지함(?:에는|에|은|는)?\s*"
    r"(?:(?P<weight>\d+)\s*(?:gsm|g\s*/\s*m[²2])\s*)?(?:일반\s*용지(?:를)?\s*)?"
    r"(?:최대\s*)?몇\s*(?:장|매)(?:까지)?\s*"
    r"(?:넣나요|넣을\s*수\s*있(?:나요|습니까)|들어가나요|인가요|입니까)"
)
TRAY_CAPACITY_CELL = re.compile(r"최대\s*(\d+)\s*매,\s*(\d+)\s*gsm\s*일반\s*용지")
PRINT_RESOLUTION_QUESTION = re.compile(
    r"(?:최대\s*)?인쇄\s*해상도(?:는|가|를)?\s*(?:최대\s*)?"
    r"(?:얼마|몇\s*dpi)(?:까지)?\s*(?:지원해|지원하나요|지원합니까|인가요|입니까|야|예요)?"
)
SLEEP_POWER_QUESTION = re.compile(
    r"절전\s*모드(?:일\s*때|에서|의)?\s*(?:평균\s*)?소비\s*전력(?:은|이)?\s*" + VALUE_QUESTION
)
RESOLUTION_CELL = re.compile(r"(\d+)\s*[x×]\s*(\d+)\s*dpi(?:\s*이하)?", re.IGNORECASE)
POWER_CELL = re.compile(r"(?:약\s*)?\d+(?:\.\d+)?\s*W")
PATTERNS = (
    ("printer_type", re.compile(r"(?:어떤\s*방식의\s*프린터(?:인가요|입니까|예요|야)|프린터\s*(?:유형|종류)(?:은|는|이|가)?\s*" + VALUE_QUESTION + ")")),
    ("print_method", re.compile(r"인쇄\s*(?:방식|방법|기술)(?:은|는|이|가|을|를)?\s*" + VALUE_QUESTION)),
    ("weight", re.compile(r"(?:비품(?:을)?\s*포함한\s*)?(?:(?:본체|제품)\s*)?(?:무게|중량)"
                          r"(?:\s*\(비품\s*포함\))?(?:은|는|이|가|을|를|도)?\s*" + VALUE_QUESTION)),
    ("memory", re.compile(r"(?:(?:기본|표준)\s*)?메모리(?:\s*용량)?(?:은|는|이|가|을|를)?\s*" + VALUE_QUESTION)),
    ("wired_lan", re.compile(LAN_NAME + r"(?:은|는|이|가|을|를|으로|로)?\s*(?:(?:공유기|라우터)에\s*)?(?:지원\s*" + YES_NO + r"|연결\s*(?:할\s*수\s*)?" + YES_NO + r"|(?:포트\s*)?" + YES_NO + ")")),
)
COMPARISONS = (
    ("wired_lan", re.compile(
        r"(?:중\s*)?" + LAN_NAME + r"(?:을|를)?\s*지원하는\s*모델(?:은|이)?\s*" + VALUE_QUESTION
    )),
    ("weight", re.compile(
        r"(?:(?:본체|제품)\s*)?(?:무게|중량)(?:\s*\(비품\s*포함\))?(?:은|는|이|가)?\s*"
        r"각각\s*" + VALUE_QUESTION
    )),
    ("memory", re.compile(
        r"(?:비교하면\s*)?(?:표준\s*)?메모리(?:\s*용량)?(?:은|는|이|가)?\s*"
        r"각각\s*" + VALUE_QUESTION
    )),
    ("display_kr", re.compile(
        r"한국\s*(?:사양|기준)(?:에서|으로|의)?\s*(?:lcd|액정 디스플레이)\s*"
        r"(?:형식|종류)(?:을|를)?\s*비교(?:해\s*주세요|해\s*줘|해\s*주실래요)"
    )),
)
ROW_LABELS = {
    "printer_type": {"프린터 유형"},
    "print_method": {"인쇄 방법"},
    "weight": {"무게", "중량(비품 포함)"},
    "memory": {"메모리 용량"},
    "display_kr": {"액정 디스플레이(LCD)"},
}
NUMBER_CELL = {
    "weight": re.compile(r"(\d+(?:\.\d+)?)\s*(kg)", re.IGNORECASE),
    "memory": re.compile(r"(\d+(?:\.\d+)?)\s*(MB|GB)", re.IGNORECASE),
}


@dataclass(frozen=True)
class ManualFact:
    chunk: dict
    value: str
    answer: str


def _number_from_cell(value: str, model: str, field: str) -> str | None:
    pattern = NUMBER_CELL[field]
    plain = pattern.fullmatch(value)
    if plain:
        groups = [plain]
    else:
        groups = []
        for group in value.split("•"):
            if model not in detect_models(group)["targets"]:
                continue
            match = pattern.search(group)
            if match is None or group[match.end():].strip():
                return None
            groups.append(match)
    values = {(match[1], match[2].upper() if field == "memory" else "kg") for match in groups}
    if len(values) != 1:
        return None
    number, unit = next(iter(values))
    return f"{number} {unit}"


def _korean_display_from_cell(value: str, model: str) -> str | None:
    values = set()
    for group in value.split("•"):
        match = MODEL_VALUE_GROUP.fullmatch(group.strip())
        if match is None or model not in {name.strip() for name in match[1].split("/")}:
            continue
        display = match[2]
        if "한국" in display:
            localized = DISPLAY_IN_KOREA.match(display)
            if localized is None:
                return None
            display = localized[1]
        values.add(re.sub(r"(?<=LCD)\s+\d+$", "", display.strip()))
    return next(iter(values)) if len(values) == 1 else None


def _fact(field: str, model: str, question: str, chunk: dict) -> ManualFact | None:
    cells = [" ".join(cell.split()) for cell in (chunk.get("cells") or {}).values() if cell and cell.strip()]
    if chunk.get("chunk_type") != "table_row" or len(cells) < 2:
        return None
    label, raw = cells[0], cells[-1]
    if field == "wired_lan":
        if chunk.get("subsection") != "인터페이스 사양" or not re.fullmatch(r"LAN(?:\s*\([^)]*\))?", label):
            return None
        scope = explicit_feature_scope(chunk)
        if not scope:
            return None
        supported = model in scope
        value = "지원" if supported else "미지원"
        verb = "지원합니다" if supported else "지원하지 않습니다"
        return ManualFact(chunk, value, f"{model} 모델은 유선 LAN(이더넷)을 {verb}.")

    if chunk.get("subsection") != "일반 사양" or label not in ROW_LABELS[field]:
        return None
    if model not in (chunk.get("applicable_models") or ()):
        return None
    if field == "weight" and "비품" in question and "비품" not in label:
        return None
    if field in {"memory", "display_kr"} and cells[1:-1] != ["표준"]:
        return None
    if field == "display_kr":
        value = _korean_display_from_cell(raw, model)
        if value is None:
            return None
    elif field in NUMBER_CELL:
        value = _number_from_cell(raw, model, field)
        if value is None:
            return None
        required_unit = re.search(r"몇\s*(mb|gb)", question)
        if required_unit and not value.casefold().endswith(required_unit[1]):
            return None
    else:
        if chunk.get("models_source") != "document_default" or not re.fullmatch(r"[가-힣 ]{2,48}", raw):
            return None
        value = raw
    subject = {"weight": "본체 무게는", "memory": "표준 메모리는",
               "printer_type": "프린터 유형은", "print_method": "인쇄 방식은",
               "display_kr": "한국 사양 LCD는"}[field]
    condition = " (비품 포함)" if field == "weight" and "비품" in label else ""
    return ManualFact(chunk, value, f"{model}의 {subject} {value}입니다.{condition}")


def _address_book_fact(model: str, document: str, chunks: Iterable[dict]) -> ManualFact | None:
    matches: dict[str, ManualFact] = {}
    for chunk in chunks:
        if (chunk.get("document_id") != document or chunk.get("section_title") != "주소록에 송신 호출 번호 저장"
                or model not in (explicit_feature_scope(chunk) or ())):
            continue
        for chain in MENU_CHAIN.findall(chunk["text"]):
            if "[주소록에 추가]" in chain and "[이름]" in chain:
                path = " ".join(chain.split())
                matches.setdefault(path, ManualFact(chunk, path, f"번호를 선택한 뒤 {path}을 차례로 누르세요."))
    return next(iter(matches.values())) if len(matches) == 1 else None


def _tray_capacity_fact(request: re.Match[str], model: str, document: str, chunks: Iterable[dict]) -> ManualFact | None:
    multipurpose = request["tray"] == "다용도"
    tray_label = "다용도 용지함" if multipurpose else "용지함"
    display_label = tray_label if multipurpose else "기본 용지함"
    chunks = tuple(chunks)
    matches: dict[tuple[str, str, str], ManualFact] = {}
    for chunk in chunks:
        if (chunk.get("document_id") != document or chunk.get("chunk_type") != "table_row"
                or chunk.get("subsection") != "인쇄 용지 사양" or model not in (chunk.get("applicable_models") or ())):
            continue
        cells = list((chunk.get("cells") or {}).values())
        if len(cells) != 4 or cells[0] != "용지 입력":
            continue
        row_tray = re.sub(r"\s*\([^)]*\)\s*$", "", cells[1])
        row_tray = re.sub(r"\s+\d+$", "", row_tray)
        if row_tray != tray_label or not re.fullmatch(r"최대 용지용량(?:\s+\d+)?", cells[2]):
            continue
        limit = TRAY_CAPACITY_CELL.fullmatch(" ".join(cells[3].split()))
        if limit is None or request["weight"] not in {None, limit[2]}:
            continue
        count, weight = limit.groups()
        answer = f"{model}의 {display_label}에는 {weight} g/m² 일반 용지를 최대 {count}매 넣을 수 있습니다."
        reference = re.search(r"\s(\d+)$", cells[2])
        qualifier = ""
        evidence = chunk
        if reference:
            prefix = re.compile(rf"^주\s*{reference[1]}\s*\)\s*")
            notes = {prefix.sub("", note).strip() for note in chunk.get("footnotes", ())
                     if prefix.match(note) and prefix.sub("", note).strip()}
            if len(notes) != 1:
                return None
            qualifier = next(iter(notes))
            sources = [source for source in chunks
                       if source.get("document_id") == document
                       and source.get("section_path") == chunk.get("section_path")
                       and source.get("subsection") == chunk.get("subsection")
                       and source.get("chunk_type") == "text"
                       and source.get("page_pdf") in {chunk["page_pdf"], chunk["page_pdf"] + 1}
                       and any(prefix.match(line) and prefix.sub("", line).strip() == qualifier
                               for line in source["text"].splitlines())]
            if not sources:
                return None
            source_ids = [chunk["chunk_id"], *(source["chunk_id"] for source in sources)]
            evidence = {**chunk, "citation_chunk_ids": source_ids, "context_chunk_ids": source_ids}
            answer += f" 단, {qualifier}"
        matches.setdefault((count, weight, qualifier), ManualFact(evidence, f"{count}매", answer))
    return next(iter(matches.values())) if len(matches) == 1 else None


def _specification_value(question: str, model: str, document: str, chunks: Iterable[dict]) -> ManualFact | None:
    resolution = PRINT_RESOLUTION_QUESTION.fullmatch(question)
    if not resolution and not SLEEP_POWER_QUESTION.fullmatch(question):
        return None
    matches: dict[str, ManualFact] = {}
    for chunk in chunks:
        if (chunk.get("document_id") != document or chunk.get("chunk_type") != "table_row"
                or model not in (chunk.get("applicable_models") or ())
                or chunk.get("models_source") == "unresolved"):
            continue
        cells = [" ".join(value.split()) for value in (chunk.get("cells") or {}).values()]
        if len(cells) != 3:
            continue
        label, qualifier, raw = cells
        if resolution and chunk.get("subsection") == "프린터 사양" and label in {"해상도", "Resolution(해상도)"}:
            match = RESOLUTION_CELL.fullmatch(raw)
            if match and not qualifier:
                value = f"{match[1]} × {match[2]} dpi"
                matches.setdefault(value, ManualFact(chunk, value, f"최대 {value}입니다."))
        elif (not resolution and chunk.get("subsection") == "일반 사양" and label == "소비 전력 (평균)"
              and re.fullmatch(r"절전(?:\s+\d+)?", qualifier) and POWER_CELL.fullmatch(raw)):
            notes = " ".join(line.split(")", 1)[-1].strip() for line in chunk["text"].splitlines() if line.startswith("주"))
            answer = f"절전 모드의 평균 소비 전력은 {raw}입니다."
            if notes:
                answer += f" {notes}"
            matches.setdefault(raw, ManualFact(chunk, raw, answer))
    return next(iter(matches.values())) if len(matches) == 1 else None


def find_manual_fact(question: str, model: str, chunks: Iterable[dict]) -> ManualFact | None:
    """질문 전체가 단일 항목에 해당하고 같은 문서의 지원되는 표 값이 일치할 때만 답변한다."""
    text = re.sub(r"^brother\s+", "", strip_models(question).casefold()).rstrip(" ?？.。!")
    document = document_for(model)
    if document and (fact := _specification_value(text, model, document, chunks)):
        return fact
    tray_request = TRAY_CAPACITY_QUESTION.fullmatch(text)
    if document and tray_request:
        return _tray_capacity_fact(tray_request, model, document, chunks)
    if document and ADDRESS_BOOK_QUESTION.fullmatch(text):
        return _address_book_fact(model, document, chunks)
    if model.startswith("DCP-") and FAX_RECEIVE.fullmatch(text):
        rows = [chunk for chunk in chunks if chunk.get("document_id") == document]
        scopes = [(chunk, explicit_feature_scope(chunk)) for chunk in rows
                  if chunk.get("section_title") == "팩스 수신"]
        if (len(scopes) == 1 and scopes[0][1] and model not in scopes[0][1]
                and any(NO_DCP_FAX.search(chunk["text"]) for chunk in rows)):
            chunk, scope = scopes[0]
            context = {**chunk, "text": f"{chunk['text']}\n원문 관련 모델: {', '.join(sorted(scope))}"}
            answer = f"{model} 모델은 팩스 수신을 지원하지 않습니다."
            if "수신 모드" in text:
                answer += " 따라서 팩스 수신 모드도 설정할 수 없습니다."
            return ManualFact(context, "미지원", answer)
        return None

    field = next((name for name, pattern in PATTERNS if pattern.fullmatch(text)), None)
    if field is None:
        return None
    matches: dict[str, ManualFact] = {}
    for chunk in chunks:
        if chunk.get("document_id") != document:
            continue
        fact = _fact(field, model, text, chunk)
        if fact is not None:
            matches.setdefault(fact.value, fact)
    return next(iter(matches.values())) if len(matches) == 1 else None


def find_manual_comparison(question: str, models: list[str], chunks: Iterable[dict]) -> ManualFact | None:
    """두 기종의 같은 항목을 원문 표의 한 행에서 각각 확인할 수 있을 때만 비교한다."""
    text = strip_models(question).casefold().rstrip(" ?？.。!")
    field = next((name for name, pattern in COMPARISONS if pattern.fullmatch(text)), None)
    documents = {document_for(model) for model in models}
    if field is None or len(models) != 2 or None in documents or len(documents) != 1:
        return None
    matches: dict[tuple[str, ...], ManualFact] = {}
    for chunk in chunks:
        if chunk.get("document_id") not in documents:
            continue
        facts = [fact for model in models if (fact := _fact(field, model, text, chunk)) is not None]
        if len(facts) == len(models):
            key = tuple(fact.value for fact in facts)
            answer = " ".join(fact.answer for fact in facts)
            matches.setdefault(key, ManualFact(chunk, " / ".join(key), answer))
    return next(iter(matches.values())) if len(matches) == 1 else None
