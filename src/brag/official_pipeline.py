"""RAG League 공식 평가용 파이프라인.

기존 BGE/Claude 실험 경로를 바꾸지 않고, 공식 모델인 gpt-6-luna와
text-embedding-3-small만 사용하는 별도 진입점을 제공한다.
"""
from __future__ import annotations

from .country_scope import masked_chunk_ids, masked_citation_ids

import hashlib
import json
import logging
import os
import re
import time
from collections import defaultdict
from functools import lru_cache, partial
from pathlib import Path

import yaml

from .brochures import (BROCHURE_TYPE, brochure_family, brochure_official_ids, brochures_for, is_brochure,
                        mentions_brochure, search_settings)
from .context_builder import (BROCHURE_TAG_HEAD, DEFAULT_RENDER, MATCH_TIEBREAKS, TABLE_CELLS, TAG_RUNS, PageIndex,
                              RenderOptions,
                              alternative_table_rows, attach_brochure_notes, build_page_contexts, continuing_row,
                              diversify_pages, keep_asked_model_cells,
                              group_tail_chunks,
                              matching_page_chunks, named_table_rows, page_hits, page_of, parallel_table_rows,
                              prune_page_context, render_page_context, rewrites_rows, scoped_table_rows,
                              table_row_text_with_sources, trim_page_context, under_settings_table)
from .generate import EXPLICIT_MODEL_SOURCES
from .grounding import check_answer as check_grounding
from .manual_facts import find_manual_comparison, find_manual_fact
from .models import (catalog, companion_documents, detect_models, document_for, documents_for, official_document_ids,
                     primary_document, strip_models)
from .openai_models import BUDGET_PROMPT_OPTIONS, OpenAIEmbedder, OpenAIResponseGenerator
from .query_embedding_cache import QueryEmbeddingCache
from .context_evidence import (add_context_chunks, build_page_contexts_with_brochure_hits,
                               supplement_same_page_procedure)
from .retrieval import BM25Retriever, VectorRetriever, load_chunks, rrf_fuse
from .support_scope import apply_family_scope_notes, apply_feature_note_scope, supported_scope_exclusion
from .textproc import hangul_words, query_tokens, query_words, quoted_terms, tokenize
from .tracing import RateLimitedError, RetrievalError, RetryableError, Trace

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))
# 실험용: 파일을 고치지 않고 검색 설정을 바꾼다. 예) BRAG_OFFICIAL_RETRIEVAL='{"context_mode": "chunk"}'
# 바뀐 값은 CONFIG 에 들어가므로 run_eval.py 가 남기는 설정 해시(run_meta.json)에도 반영된다.
RETRIEVAL_OVERRIDE = json.loads(os.environ.get("BRAG_OFFICIAL_RETRIEVAL") or "{}")
if not isinstance(RETRIEVAL_OVERRIDE, dict):
    raise ValueError("BRAG_OFFICIAL_RETRIEVAL 은 JSON 객체여야 합니다.")
if set(RETRIEVAL_OVERRIDE) - set(CONFIG["retrieval"]):  # 오타 난 키가 조용히 무시되지 않게
    raise ValueError(f"BRAG_OFFICIAL_RETRIEVAL 에 없는 retrieval 키: {sorted(set(RETRIEVAL_OVERRIDE) - set(CONFIG['retrieval']))}")
CONFIG["retrieval"].update(RETRIEVAL_OVERRIDE)
# 실험용: 생성 설정(reasoning_effort, max_output_tokens, service_tier)을 바꾼다. 운영 서버에서는 비운다.
GENERATION_OVERRIDE = json.loads(os.environ.get("BRAG_OFFICIAL_GENERATION") or "{}")
if not isinstance(GENERATION_OVERRIDE, dict) or set(GENERATION_OVERRIDE) - {"reasoning_effort", "max_output_tokens", "service_tier", "temperature", "budget_prompt"}:
    raise ValueError("BRAG_OFFICIAL_GENERATION 은 reasoning_effort·max_output_tokens·service_tier·temperature·budget_prompt 만 가진 JSON 객체여야 합니다.")
# budget_prompt 는 통째로 바꾸지 않고 주어진 키만 덮어쓴다(실험용).
CONFIG["generation"].update({k: v for k, v in GENERATION_OVERRIDE.items() if k != "budget_prompt"})
if "budget_prompt" in GENERATION_OVERRIDE:
    CONFIG["generation"]["budget_prompt"] = {**(CONFIG["generation"].get("budget_prompt") or {}), **GENERATION_OVERRIDE["budget_prompt"]}


def _validate_retrieval_config(cfg: dict) -> None:
    """실험 설정의 타입 혼동과 무효 범위를 운영 시작 전에 차단한다."""
    for key in {
        "per_retriever_k", "rrf_k", "final_k", "context_k", "context_page_chars",
        "context_hits_per_page", "context_hit_depth",
    }:
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"retrieval.{key} 는 1 이상의 정수여야 합니다: {value!r}")
    for key in {"max_chunks_per_page", "related_procedure_k"}:
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"retrieval.{key} 는 0 이상의 정수여야 합니다: {value!r}")
    if cfg["context_k"] > cfg["final_k"]:
        raise ValueError(
            f"retrieval.context_k 는 final_k({cfg['final_k']}) 이하여야 합니다: {cfg['context_k']}"
        )
    if cfg["context_mode"] not in {"page", "chunk"}:
        raise ValueError(f"retrieval.context_mode 는 page 또는 chunk 여야 합니다: {cfg['context_mode']!r}")
    for key in {
        "context_carry_scope_notes", "structured_spec_context", "context_keep_hit_groups",
        "route_by_document", "strip_models", "spec_rows_only", "bm25_query_normalize", "evidence_first_ranking",
    }:
        if not isinstance(cfg[key], bool):
            raise ValueError(f"retrieval.{key} 는 boolean 이어야 합니다: {cfg[key]!r}")
    if not isinstance(cfg.get("include_companion_documents", False), bool):
        raise ValueError(
            f"retrieval.include_companion_documents 는 boolean 이어야 합니다: {cfg['include_companion_documents']!r}")
    if not isinstance(cfg.get("include_brochure_documents", False), bool):
        raise ValueError(
            f"retrieval.include_brochure_documents 는 boolean 이어야 합니다: {cfg['include_brochure_documents']!r}")
    extra = cfg.get("brochure_context_extra", 2)
    if type(extra) is not int or not 0 <= extra <= 2:
        raise ValueError(f"retrieval.brochure_context_extra 는 0~2 정수여야 합니다: {extra!r}")
    if not isinstance(cfg.get("context_scope_source_names", True), bool):
        raise ValueError(
            f"retrieval.context_scope_source_names 는 boolean 이어야 합니다: {cfg['context_scope_source_names']!r}")
    if not isinstance(cfg.get("context_match_literals", False), bool):
        raise ValueError(f"retrieval.context_match_literals 는 boolean 이어야 합니다: {cfg['context_match_literals']!r}")
    if cfg.get("context_tag_runs", "off") not in TAG_RUNS:   # YAML 에서 따옴표 없는 off 는 false 로 읽힌다
        raise ValueError(
            f"retrieval.context_tag_runs 는 따옴표로 쓴 \"off\" 또는 \"neutral\" 이어야 합니다: {cfg['context_tag_runs']!r}")
    if cfg.get("context_table_cells", "text") not in TABLE_CELLS:
        raise ValueError(
            f"retrieval.context_table_cells 는 {', '.join(TABLE_CELLS)} 중 하나여야 합니다: {cfg['context_table_cells']!r}")
    if not isinstance(cfg.get("context_row_continuation", False), bool):
        raise ValueError(
            f"retrieval.context_row_continuation 는 boolean 이어야 합니다: {cfg['context_row_continuation']!r}")
    if not isinstance(cfg.get("context_footnote_marks", False), bool):
        raise ValueError(f"retrieval.context_footnote_marks 는 boolean 이어야 합니다: {cfg['context_footnote_marks']!r}")
    value = cfg.get("context_footnote_chars", 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"retrieval.context_footnote_chars 는 0 이상의 정수여야 합니다: {value!r}")
    # 2026-11-26 정확도 스위치 7개(기본값 = 지금과 같은 글자)
    for key in ("context_follow_refs", "context_model_sections", "context_parallel_rows",
                "context_feature_note_scope", "context_prereq_step", "query_embedding_cache"):
        if not isinstance(cfg.get(key, False), bool):
            raise ValueError(f"retrieval.{key} 는 boolean 이어야 합니다: {cfg[key]!r}")
    value = cfg.get("context_group_tail_chars", 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"retrieval.context_group_tail_chars 는 0 이상의 정수여야 합니다: {value!r}")
    # 2026-11-27 인용한 메시지 행의 쪽 자리(기본 false = 지금과 같은 요청)
    if not isinstance(cfg.get("context_qsg_fourth_slot", False), bool):
        raise ValueError("retrieval.context_qsg_fourth_slot must be boolean")
    if not isinstance(cfg.get("context_message_row_slot", False), bool):
        raise ValueError(
            f"retrieval.context_message_row_slot 는 boolean 이어야 합니다: {cfg['context_message_row_slot']!r}")
    # 2026-11-26 근거 수 늘리기(context_budget_extra·_min_words·_chars, 기본값 0 = 지금과 같은 글자)
    for key in ("context_budget_extra", "context_budget_extra_min_words", "context_budget_extra_chars",
                "context_brochure_min_hits", "context_same_page_procedure_chars"):
        value = cfg.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"retrieval.{key} 는 0 이상의 정수여야 합니다: {value!r}")
    if cfg.get("context_budget_extra_scope", "any") not in ("any", "all"):
        raise ValueError(f"retrieval.context_budget_extra_scope 는 any 또는 all 이어야 합니다: {cfg['context_budget_extra_scope']!r}")
    if cfg.get("context_match_tiebreak", "position") not in MATCH_TIEBREAKS:
        raise ValueError(f"retrieval.context_match_tiebreak 는 {', '.join(MATCH_TIEBREAKS)} 중 하나여야 합니다: "
                         f"{cfg['context_match_tiebreak']!r}")
    for key in {
        "bm25_k1", "spec_label_weight", "spec_label_default_weight", "spec_label_procedure_weight",
        "spec_label_row_match_weight", "procedure_step_boost", "compound_part_weight", "query_expansion_weight",
        "section_title_weight", "question_index_weight",
    }:
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"retrieval.{key} 는 0 이상의 숫자여야 합니다: {value!r}")
    value = cfg["bm25_b"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"retrieval.bm25_b 는 0~1 숫자여야 합니다: {value!r}")
    for key in {"spec_section_markers", "spec_procedure_patterns", "spec_intent_terms"}:
        value = cfg[key]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"retrieval.{key} 는 문자열 배열이어야 합니다: {value!r}")


def _validate_budget_prompt(cfg: dict) -> None:
    """generation.budget_prompt(토큰 절약 A안)의 키 오타와 타입 혼동을 운영 시작 전에 차단한다."""
    options = cfg.get("budget_prompt") or {}
    if (not isinstance(options, dict) or set(options) - set(BUDGET_PROMPT_OPTIONS)
            or not all(isinstance(value, bool) for value in options.values())):
        raise ValueError(
            f"generation.budget_prompt 는 {', '.join(BUDGET_PROMPT_OPTIONS)} 의 boolean 만 가질 수 있습니다: {options!r}")


def _validate_embedding_config(cfg: dict) -> None:
    """embedding.query_retries(질의 임베딩 다시 부르기, 2026-11-27)의 타입 혼동과 범위를 운영 시작 전에 차단한다."""
    value = cfg.get("query_retries", 0)
    if type(value) is not int or not 0 <= value <= 1:
        raise ValueError(f"embedding.query_retries 는 0 또는 1 이어야 합니다: {value!r}")
    value = cfg.get("query_retry_delay_s", 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"embedding.query_retry_delay_s 는 0~1 숫자여야 합니다: {value!r}")


_validate_retrieval_config(CONFIG["retrieval"])
_validate_budget_prompt(CONFIG["generation"])
_validate_embedding_config(CONFIG["embedding"])
if CONFIG["generation"].get("context_profile", "standard") not in {"standard", "adaptive", "budget"}:
    raise ValueError("generation.context_profile은 standard, adaptive, budget 중 하나여야 합니다.")
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
# 빠른 설정 가이드 청크(scripts/build_chunks.py 가 설명서와 따로 저장). include_companion_documents 가 켜졌을 때만 읽는다.
COMPANION_CHUNKS_PATH = ROOT / "data" / "processed" / "companion_chunks.jsonl"
# 제품 브로슈어 청크(scripts/build_brochure_chunks.py 가 따로 저장). include_brochure_documents 가 켜졌을 때만 읽는다.
BROCHURE_CHUNKS_PATH = ROOT / "data" / "processed" / "brochure_chunks.jsonl"
# 내부 document_id → 공식 평가 document_id. configs/sources.yaml 의 official_document_id 에서 읽는다
# (사용자 설명서 2종 + 빠른 설정 가이드 2종, RAG League 공지 #714·#720). 브로슈어 2종(공지 #735)은
# include_brochure_documents 를 켰을 때 _brochure_chunks() 가 configs/brochures.yaml 에서 더한다(끄면 그 파일을 열지 않는다).
OFFICIAL_DOCUMENT_IDS = dict(official_document_ids())
MENU_LABEL = re.compile(r"\[([^\[\]\r\n]+)\]")
NUMBERED_STEP = re.compile(r"^[ \t]*\d{1,2}\.[ \t]+(.+)$", re.MULTILINE)
MENU_PATH_REQUEST = re.compile(r"메뉴\s*(?:경로|순서)")
MENU_PATH_STEP = re.compile(r"\[[^\]\r\n]+\](?:\s*>\s*\[[^\]\r\n]+\]){2,}")
MENU_TITLE_COMMON = {"메뉴", "방법", "설정", "순서", "단계", "사용", "제품", "기능", "프린터"}
EXACT_MANUAL_VALUE = re.compile(r"(?<![\w.])(?:\d+(?:\.\d+){2,}|[A-Z]{2,5}-[A-Z]?\d{2,6})(?![A-Za-z0-9.])")
ROUTER_PASSWORD = re.compile(r"(?:공유기|라우터).*?(?:비밀번호|비번|암호|네트워크\s*키)", re.IGNORECASE)
PASSWORD_GUIDANCE = re.compile(r"기본|초기|어디|찾는|변경|재설정|설정\s*(?:법|방법)|바꾸|어떻게\s*확인")
LIVE_SETTING = re.compile(r"현재|지금|실제|(?:할당|배정)\s*(?:된|받은|한)")
COMPOUND_CONTEXT_HINT = re.compile(r"각각|비교|한편|그리고|또한|말고|외에|두\s*가지|반면|현재|실제|지금")
IP_VALUE_REQUEST = re.compile(
    r"(?<![A-Za-z0-9])(?:ip(?:v[46])?|아이피)(?![A-Za-z0-9])\s*(?:주소)?\s*(?:값)?\s*"
    r"(?:은|는|이|가|을|를)?\s*(?:혹시\s*)?(?:숫자만\s*)?"
    r"(?:무엇(?:인가요|입니까|이죠)?|뭐(?:예요|죠|야|인가요)?|"
    r"몇\s*번(?:이에요|인가요|입니까|이죠)?|얼마(?:예요|인가요|입니까)?|"
    r"알려\s*주(?:세요|실래요)|알려\s*줘|궁금(?:해요|합니다)|어떻게\s*되(?:나요|죠))"
    r"[?？.!。\s]*$",
    re.IGNORECASE,
)
IP_MANUAL_REQUEST = re.compile(
    r"기본|초기|공장|예시|예제|설명서(?:에|의)|매뉴얼(?:에|의)|어디|방법|절차|순서|경로|변경|"
    r"재설정|바꾸|어떻게\s*확인|[?？]\s*\S|(?:그리고|또한|및|각각|함께)\s"
)


def _use_companions() -> bool:
    return bool(CONFIG["retrieval"].get("include_companion_documents", False))


def _use_brochures() -> bool:
    return bool(CONFIG["retrieval"].get("include_brochure_documents", False))


def brochure_search_identity() -> dict:
    """configs/brochures.yaml 의 search 값(search_settings, 확인을 마친 값)에서 question_terms 를 뺀 dict(JSON 으로 쓸 수 있다,
    2026-11-27). 브로슈어를 켠 서버의 warmup 기록(brochure_search)과 scripts/run_eval.py 의 data_identity.brochures.search 에
    남겨, merge·tail_mode·tail_k·tail_contexts·tail_min_words·asked_model_cells 를 바꾸면 실행 설정 해시가 바뀌게 한다.
    브로슈어를 켰을 때만 부른다(끄면 configs/brochures.yaml 을 열지 않는다)."""
    return {key: value for key, value in search_settings().items() if key != "question_terms"}


@lru_cache(maxsize=1)
def _main_chunks() -> list[dict]:
    # 'MFC 모델에서 사용할 수 있습니다' 같은 묶음 범위 안내를 읽어 들일 때 반영한다(조각 파일·임베딩 저장본은 그대로).
    targets: dict[str, list[str]] = {}
    for model, document in catalog()["targets"].items():
        targets.setdefault(document, []).append(model)
    chunks = apply_family_scope_notes(load_chunks(CHUNKS_PATH), targets)
    if CONFIG["retrieval"].get("context_feature_note_scope"):
        # 행 이름 칸의 각주가 '<기능> 모델(에)만 해당'인 표 행을 그 기능 절들의 관련 모델로 좁힌다(2026-11-26).
        chunks = apply_feature_note_scope(chunks)
    return chunks


@lru_cache(maxsize=1)
def _companion_chunks() -> list[dict]:
    """빠른 설정 가이드 청크. retrieval.include_companion_documents 가 꺼져 있으면 파일을 읽지 않는다.

    설명서 청크 파일(chunks.jsonl)과 따로 두는 이유: 설명서 파일과 그 임베딩 저장본(파일 해시로 찾음)을
    한 글자도 바꾸지 않아 '끔 = 가이드 추가 전과 같은 동작'을 보장하고, 가이드 몇십 조각만 새로 임베딩한다.
    """
    if not _use_companions():
        return []
    try:
        chunks = load_chunks(COMPANION_CHUNKS_PATH)
    except FileNotFoundError as exc:
        # 켠 상태에서 파일이 없으면 조용히 설명서만 쓰지 않는다(공식 서버가 가이드 없이 도는 것을 막는다).
        raise FileNotFoundError(
            f"{COMPANION_CHUNKS_PATH} 가 없습니다. 빠른 설정 가이드 조각을 먼저 만드세요: "
            "python scripts/fetch_sources.py --only inkjet_qsg_ko laser_qsg_ko 다음에 "
            "python scripts/build_chunks.py --companions-only. 가이드 없이 실행하려면 "
            "configs/official.yaml 의 retrieval.include_companion_documents 를 false 로 둡니다.") from exc
    allowed = {doc for extra in companion_documents().values() for doc in extra}
    wrong = sorted({c["document_id"] for c in chunks} - allowed)
    if wrong:
        raise ValueError(f"{COMPANION_CHUNKS_PATH.name} 에 보조 문서가 아닌 document_id 가 있습니다: {wrong}")
    main_ids = {c["chunk_id"] for c in _main_chunks()}
    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)) or main_ids.intersection(ids):
        raise ValueError(f"{COMPANION_CHUNKS_PATH.name} 의 chunk_id 가 중복됩니다.")
    return chunks


@lru_cache(maxsize=1)
def _brochure_chunks() -> list[dict]:
    """제품 브로슈어 청크(2026-11-26, 공지 #735). retrieval.include_brochure_documents 가 꺼져 있으면 파일을 읽지 않는다.

    가이드와 같은 이유로 파일을 따로 둔다(끔 = 브로슈어 추가 전과 같은 요청, 켜도 설명서·가이드는 다시 임베딩하지 않음).
    파일이 옛것이거나 다른 문서와 겹치면 시작할 때 멈춘다(ValueError). 읽은 뒤 메모리에서만 두 필드를 바꾼다(파일 그대로):
    - footnote_chunk_ids → note_chunk_ids: 근거 묶음의 footnote_chunk_ids('글에 더한 각주 줄의 출처', render_page_context)와
      이름이 같아 그 기록에 섞이지 않게 한다. 각주 글은 attach_brochure_notes 가 마지막 표시 뒤에 붙인다.
    - models_source → "brochure_listed"(파일 값은 brochure_models_source): 브로슈어 표의 모델 열은 '그 표에 실린 모델'일
      뿐이므로 원문 명시 범위(EXPLICIT_MODEL_SOURCES·FEATURE_SCOPE_SOURCES)·모델 묶음·미확인 처리에 넣지 않는다.
    다 읽으면 OFFICIAL_DOCUMENT_IDS 에 브로슈어 공식 ID 를 더한다(인용·API evidence).
    """
    if not _use_brochures():
        return []
    try:
        chunks = load_chunks(BROCHURE_CHUNKS_PATH)
    except FileNotFoundError as exc:
        # 켠 상태에서 파일이 없으면 조용히 브로슈어를 빼지 않는다(공식 서버가 브로슈어 없이 도는 것을 막는다).
        raise FileNotFoundError(
            f"{BROCHURE_CHUNKS_PATH} 가 없습니다. 제품 브로슈어 조각을 먼저 만드세요: "
            "python scripts/build_brochure_chunks.py --download (PDF 가 data/raw 에 있으면 --download 없이). "
            "브로슈어 없이 실행하려면 configs/official.yaml 의 retrieval.include_brochure_documents 를 false 로 둡니다.") from exc
    name = BROCHURE_CHUNKS_PATH.name
    if not chunks:
        raise ValueError(f"{name} 가 비어 있습니다. python scripts/build_brochure_chunks.py 로 다시 만드세요.")
    official = brochure_official_ids()
    wrong = sorted({c.get("document_id") for c in chunks} - set(official), key=str)
    if wrong:
        raise ValueError(f"{name} 에 configs/brochures.yaml 의 브로슈어가 아닌 document_id 가 있습니다: {wrong}")
    stale = sorted({c.get("official_document_id") for c in chunks
                    if c.get("official_document_id") != official[c["document_id"]]}, key=str)
    if stale:
        raise ValueError(f"{name} 의 official_document_id 가 configs/brochures.yaml 과 다릅니다(옛 파일이면 "
                         f"python scripts/build_brochure_chunks.py 로 다시 만드세요): {stale}")
    types = sorted({c.get("document_type") for c in chunks} - {BROCHURE_TYPE}, key=str)
    if types:
        raise ValueError(f"{name} 의 document_type 은 {BROCHURE_TYPE} 이어야 합니다: {types}")
    ids = [c["chunk_id"] for c in chunks]
    base_ids = {c["chunk_id"] for c in _main_chunks() + _companion_chunks()}
    if len(ids) != len(set(ids)) or base_ids.intersection(ids):
        raise ValueError(f"{name} 의 chunk_id 가 중복되거나 설명서·가이드 청크와 겹칩니다.")
    known = set(ids)
    dangling = sorted({n for c in chunks for n in c.get("footnote_chunk_ids") or () if n not in known})
    if dangling:
        raise ValueError(f"{name} 의 footnote_chunk_ids 가 없는 청크를 가리킵니다: {dangling}")
    view = []
    for chunk in chunks:
        item = dict(chunk)
        notes = item.pop("footnote_chunk_ids", None)
        if notes:
            item["note_chunk_ids"] = list(notes)
        item["brochure_models_source"] = item.get("models_source")
        item["models_source"] = "brochure_listed"
        view.append(item)
    OFFICIAL_DOCUMENT_IDS.update(official)
    return view


@lru_cache(maxsize=1)
def _chunks():
    # 브로슈어는 맨 뒤에 둔다(설명서·가이드 청크의 읽는 순서 위치 PageIndex.pos 가 그대로다). 끄면 빈 목록이다.
    chunks = _main_chunks() + _companion_chunks() + _brochure_chunks()
    return chunks, {chunk["chunk_id"]: chunk for chunk in chunks}


def _base_chunks() -> list[dict]:
    """설명서·가이드 청크(브로슈어를 뺀 목록). 브로슈어를 끄면 _chunks()[0] 그대로다.
    BM25·사양 행 제목·절 제목·절차 색인, 질의 어휘, 행 제목 패턴, 표 사실 찾기는 늘 이 목록으로 만든다. 그래서 브로슈어를
    켜도 브로슈어로 보내지 않는 질문은 끈 때와 같은 요청이 나간다(브로슈어로 보내는 질문만 _bm25_all·_spec_bm25_all·
    _vector_all 을 쓴다). 캐시하지 않는다(_chunks 를 바꿔 끼우는 테스트가 있다)."""
    chunks = _chunks()[0]
    return [c for c in chunks if not is_brochure(c)] if _use_brochures() else chunks


@lru_cache(maxsize=1)
def _page_index() -> PageIndex:
    """(문서, 쪽) → 그 쪽 청크(읽는 순서). 생성 근거를 쪽 단위로 넓힐 때 쓴다."""
    return PageIndex(_chunks()[0])


def _bm25_kwargs(chunks: list[dict] | None = None) -> dict:
    """bm25_query_normalize 가 켜져 있으면 질문 쪽만 질문 틀·조사·어미 bigram을 뺀 토큰으로 찾는다(색인은 그대로).
    어휘는 chunks(기본 = 설명서·가이드, _base_chunks)에서 모은다."""
    if not CONFIG["retrieval"].get("bm25_query_normalize", False):
        return {}
    vocab = hangul_words(c["text"] for c in (_base_chunks() if chunks is None else chunks))
    return {"query_tokenizer": partial(query_tokens, vocab=vocab)}


@lru_cache(maxsize=1)
def _bm25():
    cfg = CONFIG["retrieval"]
    return BM25Retriever(_base_chunks(), cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs())


@lru_cache(maxsize=1)
def _bm25_all():
    """설명서·가이드 + 브로슈어 BM25(2026-11-26). 브로슈어로 보내는 질문에만 쓴다. 어휘도 같은 목록에서 모은다."""
    cfg = CONFIG["retrieval"]
    chunks = _chunks()[0]
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs(chunks))


def _spec_label_text(chunk: dict) -> str:
    """사양 표의 긴 값·모델 목록 대신 절과 행 제목만 검색할 텍스트로 만든다."""
    lines = (chunk.get("text") or "").splitlines()
    heading = lines[0] if lines else ""
    row_label = lines[1].split("|", 1)[0] if len(lines) > 1 else heading
    section = " ".join(chunk.get("section_path") or [])
    return f"{section} {heading} {row_label}".strip()


def _is_spec_question(question: str) -> bool:
    folded = question.casefold()
    return any(term.casefold() in folded for term in CONFIG["retrieval"]["spec_intent_terms"])


def _clean_row_label(label: str) -> str:
    """'소비 전력 (평균)' -> '소비 전력', '컬러/흑백: 해상도' -> '해상도', '인쇄 속도 1 2' -> '인쇄 속도'."""
    label = re.sub(r"\([^)]*\)", " ", label)
    if ":" in label:
        label = label.split(":", 1)[1]
    label = re.sub(r"[0-9.,*•]+", " ", label)
    return re.sub(r"\s+", " ", label).strip()


@lru_cache(maxsize=1)
def _spec_row_label_patterns() -> tuple[re.Pattern, ...]:
    """사양 표 행 제목(청크에서 직접 모음)을 띄어쓰기와 무관하게 찾는 정규식.

    절차 신호를 볼 때 이 부분을 가린다. 예: 행 제목 '인쇄 방법'의 '방법'은 절차 질문 신호가 아니다.
    청크 파일이 없으면(테스트 환경 등) 가리지 않는다.
    """
    try:
        chunks = _base_chunks()
    except FileNotFoundError:
        return ()
    markers = CONFIG["retrieval"]["spec_section_markers"]
    labels = set()
    for chunk in chunks:
        lines = (chunk.get("text") or "").splitlines()
        if chunk.get("chunk_type") != "table_row" or len(lines) < 2:
            continue
        if not any(marker in " ".join(chunk.get("section_path") or []) for marker in markers):
            continue
        label = re.sub(r"\s", "", _clean_row_label(lines[1].split("|", 1)[0]))
        if len(label) >= 3 and re.search(r"[가-힣]{2}", label):
            labels.add(label)
    return tuple(re.compile(r"\s*".join(map(re.escape, label))) for label in sorted(labels, key=len, reverse=True))


def _is_procedure_question(question: str) -> bool:
    """방법·조치·메시지 대처처럼 절차를 묻는 질문인가 (configs/official.yaml 의 spec_procedure_patterns)."""
    text = question or ""
    for pattern in _spec_row_label_patterns():
        text = pattern.sub(" ", text)
    return any(re.search(p, text) for p in CONFIG["retrieval"]["spec_procedure_patterns"])


@lru_cache(maxsize=1)
def _expansion_rules() -> tuple[tuple[re.Pattern, str], ...]:
    rules = CONFIG["retrieval"].get("query_expansions") or []
    return tuple((re.compile(rule["pattern"], re.I), rule["add"]) for rule in rules)


def expand_query(question: str) -> str | None:
    """일상 표현을 설명서 용어로 넓힌 질의. 해당 표현이 없으면 None (configs/official.yaml query_expansions)."""
    adds = [add for pattern, add in _expansion_rules() if pattern.search(question or "")]
    if not adds:
        return None
    extra = " ".join(dict.fromkeys(" ".join(adds).split()))
    return f"{question} {extra}"


def search_document_filter(documents: list[str], include_companions: bool) -> list[str]:
    """검색(doc_ids)에 넘길 문서 목록. 빈 목록은 '전체 문서'다.

    documents 는 질문 모델의 사용자 설명서(문서 균형·기록용, 기존 의미 그대로)다.
    - include_companions=False: documents 그대로(기존 동작). 이때는 가이드 청크를 읽지도 않는다(_chunks).
    - include_companions=True : 각 설명서 뒤에 같은 제품군의 빠른 설정 가이드를 붙인다.
      모델이 없는 질문은 빈 목록 = 설명서와 가이드 전체.
    """
    if not include_companions:
        return list(documents)
    extra = companion_documents()
    return list(dict.fromkeys(doc for d in documents for doc in (d, *extra.get(d, ()))))


def balance_documents(ranked: list[dict], by_id: dict, documents: list[str], k: int) -> list[dict]:
    """두 PDF에 걸친 비교 질문이면 상위 k개에 문서마다 최소 k // 문서 수(최대 2)개를 남긴다.
    부족한 문서의 다음 순위 청크를 넣고, 많은 문서의 가장 낮은 순위 청크를 뒤로 미룬다. 표 조회·절차 연결 항목은 옮기지 않는다."""
    if len(documents) < 2 or len(ranked) <= k:
        return ranked
    need = min(2, k // len(documents))
    top, rest = list(ranked[:k]), list(ranked[k:])
    primary = {c: p for p, extra in companion_documents().items() for c in extra}  # 가이드 → 같은 제품군 설명서
    if _use_brochures():
        primary.update(brochure_family())   # 브로슈어 → 같은 제품군 설명서(2026-11-26)
    doc_of = lambda item: primary.get(by_id[item["chunk_id"]]["document_id"],  # noqa: E731
                                      by_id[item["chunk_id"]]["document_id"])
    pinned = lambda item: item.get("manual_table_match") or item.get("related_procedure")  # noqa: E731
    for doc in documents:
        while sum(doc_of(i) == doc for i in top) < need:
            incoming = next((i for i in rest if doc_of(i) == doc), None)
            counts = {d: sum(doc_of(i) == d for i in top) for d in documents}
            victims = [i for i in top if counts.get(doc_of(i), 0) > need and doc_of(i) != doc and not pinned(i)]
            if incoming is None or not victims:
                break
            out = victims[-1]
            top.remove(out)
            rest.remove(incoming)
            top.append(incoming)
            rest.insert(0, out)
    return top + rest


def balance_models(ranked: list[dict], by_id: dict, targets: list[str], k: int, need: int) -> list[dict]:
    """두 모델 이상을 묻는 질문이면 상위 k개에 모델마다 그 모델이 적용되는(applicable_models 에 있는) 청크를 need 개 이상 남긴다.
    한 모델의 절차·표만 가져와 다른 모델에 섞어 답하는 일을 막는다. 표 조회·절차 연결 항목은 옮기지 않는다."""
    if need <= 0 or len(targets) < 2 or len(ranked) <= k:
        return ranked
    top, rest = list(ranked[:k]), list(ranked[k:])
    applies = lambda item, m: m in (by_id[item["chunk_id"]].get("applicable_models") or [])  # noqa: E731
    pinned = lambda item: item.get("manual_table_match") or item.get("related_procedure")  # noqa: E731
    for model in targets:
        while sum(applies(i, model) for i in top) < need:
            incoming = next((i for i in rest if applies(i, model)), None)
            # 다른 모델에만 적용되는(이 모델 비적용) 가장 낮은 순위 항목을 뒤로 민다
            victims = [i for i in top if not pinned(i) and not applies(i, model)
                       and sum(applies(j, m) for j in top for m in targets if m != model and applies(i, m)) > need]
            if incoming is None or not victims:
                break
            out = victims[-1]
            top.remove(out)
            rest.remove(incoming)
            top.append(incoming)
            rest.insert(0, out)
    return top + rest


def _mentions_spec_row_label(question: str) -> bool:
    """질문에 사양 표의 실제 행 제목(청크에서 자동으로 모은 목록, 예: '주소록', '문서 길이')이 있는가."""
    return any(pattern.search(question or "") for pattern in _spec_row_label_patterns())


def _spec_label_weight(question: str) -> float:
    """사양 행 제목 BM25 신호의 RRF 가중치.

    사양 용어가 있으면 spec_label_weight. 그 밖에는 절차 질문(방법·조치·메시지 대처)이면
    spec_label_procedure_weight(기본 0 = 끔). 질문에 사양 표의 행 제목이 그대로 있으면
    spec_label_row_match_weight, 아니면 spec_label_default_weight.
    행 제목도 사양 용어도 없는 질문(기능 지원 여부, 모델명 없는 질문, 구어체 등)에 높은 가중치를 주면
    부록 사양 쪽이 본문 쪽을 밀어내므로 둘을 나눈다.
    """
    cfg = CONFIG["retrieval"]
    if _is_spec_question(question):
        return float(cfg["spec_label_weight"])
    if cfg.get("spec_procedure_patterns") and _is_procedure_question(question):
        return float(cfg.get("spec_label_procedure_weight", 0.0))
    if _mentions_spec_row_label(question):
        return float(cfg.get("spec_label_row_match_weight", cfg.get("spec_label_default_weight", 0.0)))
    return float(cfg.get("spec_label_default_weight", 0.0))


@lru_cache(maxsize=1)
def _question_bm25():
    """미리 만든 '사용자 질문' 색인(scripts/build_question_index.py)의 BM25. 파일이 없으면 None."""
    digest = hashlib.sha256(CHUNKS_PATH.read_bytes()).hexdigest()[:16]
    path = ROOT / CONFIG["embedding"]["cache_dir"] / f"question_index_{digest}.jsonl"
    if not path.exists():
        return None
    _, by_id = _chunks()
    docs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            if rec["chunk_id"] in by_id:
                docs.append({"chunk_id": rec["chunk_id"], "document_id": by_id[rec["chunk_id"]]["document_id"],
                             "text": rec["question"]})
    cfg = CONFIG["retrieval"]
    return BM25Retriever(docs, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs()) if docs else None


def _dedupe_ranking(items: list[dict]) -> list[dict]:
    """같은 청크가 여러 번 나오면(생성 질문 여러 개) 첫 번째만 남기고 순위를 다시 매긴다."""
    seen, out = set(), []
    for item in items:
        if item["chunk_id"] not in seen:
            seen.add(item["chunk_id"])
            out.append({**item, "rank": len(out) + 1})
    return out


@lru_cache(maxsize=1)
def _section_bm25():
    """절 경로(Home > 장 > 절 > 소절)와 절 제목만 색인한 BM25. 절차·문제 해결 질문이 절 이름과 맞을 때 쓴다."""
    cfg = CONFIG["retrieval"]
    chunks = [{**c, "text": " ".join(dict.fromkeys([*(c.get("section_path") or []), c.get("section_title") or ""]))}
              for c in _base_chunks()]
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs())


def _spec_label_index(source: list[dict]) -> BM25Retriever:
    """사양 절(spec_section_markers) 청크의 절·행 제목만 색인한 BM25. 어휘는 source 에서 모은다."""
    cfg = CONFIG["retrieval"]
    markers = cfg["spec_section_markers"]
    rows_only = bool(cfg.get("spec_rows_only", False))
    chunks = []
    for chunk in source:
        section = " ".join(chunk.get("section_path") or [])
        if rows_only and chunk.get("chunk_type") != "table_row":
            continue  # 주석·안내 문장은 행 제목이 없어 첫 줄 전체가 '제목'이 되므로 제외
        if any(marker in section for marker in markers):
            chunks.append({**chunk, "text": _spec_label_text(chunk)})
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs(source))


@lru_cache(maxsize=1)
def _spec_bm25():
    return _spec_label_index(_base_chunks())


@lru_cache(maxsize=1)
def _spec_bm25_all():
    """설명서·가이드 + 브로슈어의 사양 행 제목 BM25(브로슈어 절 '브로슈어 사양표'도 '사양' 표식에 걸린다)."""
    return _spec_label_index(_chunks()[0])


@lru_cache(maxsize=1)
def _bm25_brochures():
    """브로슈어만의 BM25(꼬리 병합 search.merge: tail, 2026-11-26). IDF·평균 길이·질의 어휘를 브로슈어 청크에서만 센다.
    설명서와 함께 센 _bm25_all 과 달리, 모든 브로슈어 청크의 첫 줄(절 경로 '브로슈어 > …')에 있는 낱말은 여기서 흔한 말이라
    가중치가 거의 0 이다(브로슈어끼리의 순위를 질문 내용 낱말로 정한다)."""
    cfg = CONFIG["retrieval"]
    chunks = _brochure_chunks()
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs(chunks))


@lru_cache(maxsize=1)
def _spec_bm25_brochures():
    """브로슈어만의 사양 행 제목 BM25(꼬리 병합, 2026-11-26)."""
    return _spec_label_index(_brochure_chunks())


@lru_cache(maxsize=1)
def _embedder():
    cfg = CONFIG["embedding"]
    return OpenAIEmbedder(cfg["model"], batch_size=cfg["batch_size"])


def _vector_cache_path(chunks_path: Path | None = None) -> Path:
    cfg = CONFIG["embedding"]
    digest = hashlib.sha256((chunks_path or CHUNKS_PATH).read_bytes()).hexdigest()[:16]
    model = cfg["model"].replace("/", "_")
    return ROOT / cfg["cache_dir"] / f"openai_{model}_{digest}.npy"


@lru_cache(maxsize=1)
def _vector():
    """설명서 벡터 색인 + (켰을 때) 가이드 벡터 색인. 청크 파일마다 저장본이 따로라 설명서는 다시 임베딩하지 않는다."""
    main = VectorRetriever(_main_chunks(), _embedder(), _vector_cache_path())
    companions = _companion_chunks()
    if not companions:
        return main
    extra = VectorRetriever(companions, _embedder(), _vector_cache_path(COMPANION_CHUNKS_PATH))
    return VectorRetriever.merged([main, extra])


@lru_cache(maxsize=1)
def _vector_all():
    """_vector() + 브로슈어 벡터 색인(브로슈어 조각 파일 해시의 저장본, 처음 한 번만 158조각을 임베딩한다). 브로슈어로
    보내는 질문에만 쓴다. 설명서·가이드는 다시 임베딩하지 않는다."""
    brochures = _brochure_chunks()
    if not brochures:
        return _vector()
    extra = VectorRetriever(brochures, _embedder(), _vector_cache_path(BROCHURE_CHUNKS_PATH))
    return VectorRetriever.merged([_vector(), extra])


@lru_cache(maxsize=1)
def _vector_brochures():
    """브로슈어만의 벡터 색인(꼬리 병합, 2026-11-26). _vector_all() 이 설명서 뒤에 잇는 것과 같은 저장본(브로슈어 조각 파일
    해시)이다. 질의 벡터는 설명서 검색에서 만든 것을 다시 쓴다(_EncodeOnce, 임베딩 호출은 그대로 한 번)."""
    return VectorRetriever(_brochure_chunks(), _embedder(), _vector_cache_path(BROCHURE_CHUNKS_PATH))


def _query_retry_settings() -> tuple[int, float]:
    """embedding.query_retries(0 또는 1)·query_retry_delay_s(0~1초). 키가 없으면 다시 부르지 않는다(2026-11-27 전과 같음)."""
    cfg = CONFIG["embedding"]
    return cfg.get("query_retries", 0), float(cfg.get("query_retry_delay_s", 0))


# OpenAIEmbedder 가 상태 코드만 넣어 만드는 오류 글(openai_models.OpenAIEmbedder). 이 꼴이 아닌 글은 오류 글에 옮겨 적지 않는다.
_STATUS_ONLY_EMBEDDING_ERROR = re.compile(r"OpenAI 임베딩 (?:API 오류|요청 한도 초과|서버 오류) \d{3}")


def _retry_failure_label(exc: Exception) -> str:
    """다시 부른 질의 임베딩 호출이 실패한 까닭을 오류 글에 적을 때 쓰는 말(2026-11-27 PR #69 리뷰).

    이 오류 글은 키워드 검색 결과도 없으면 그대로 올라가 평가 기록(runner.run_one 의 error.message)에 남는다. 그래서
    OpenAIEmbedder 가 상태 코드만 넣어 만든 글('OpenAI 임베딩 요청 한도 초과 429', 'OpenAI 임베딩 API 오류 401' 꼴)만
    그대로 쓰고, 그 밖의 예외(깨진 응답을 읽다 난 오류 등)는 글에 응답 본문·키 같은 것이 들어 있을 수 있어 종류 이름만
    쓴다. 시도마다의 까닭은 trace.embedding_calls 의 reason 에 따로 남는다."""
    text = str(exc)
    if isinstance(exc, (RetryableError, RetrievalError)) and _STATUS_ONLY_EMBEDDING_ERROR.fullmatch(text):
        return text
    return type(exc).__name__


class _RetryQueryEncode:
    """질의 임베딩이 연결 오류·시간 초과·HTTP 5xx·요청 한도 초과(429)(OpenAIEmbedder 가 올리는 RetryableError)로 실패하면
    한 번만 다시 부른다(embedding.query_retries: 1, 2026-11-27).

    - 첫 호출은 받은 인자 그대로 부른다. 첫 호출이 성공하면 요청·벡터·기록이 이 래퍼가 없을 때와 같다.
    - 429 는 2026-11-27 공식 1차 제출 2회차(30문항 모두 질의 임베딩 429 → HTTP 500) 뒤 5xx 와 같게 다룬다: 한 번 다시
      부르고, 그래도 실패하면 retrieve() 가 키워드 검색으로 이어 간다. 기록 사유는 'HTTP 429 (rate_limit_exceeded)' 꼴이다.
    - 첫 호출의 그 밖의 4xx(400·401·403·404 등 잘못된 요청·인증 실패)는 OpenAIEmbedder 가 RetrievalError 로 올리므로 다시
      부르지 않는다(그대로 올라간다. 키워드 검색으로 넘어가지도 않는다).
    - delay_s 초 쉰 뒤 다시 부른다. 질문 시간 예산(trace.deadline)이 있으면, 쉰 뒤 남은 시간이 query_timeout_s 의 두 배
      이상일 때만 다시 부른다(다시 부른 호출이 제 한도를 다 써도 생성에 query_timeout_s 이상 남게). 다시 부를 때의 시간 한도는
      그때의 남은 시간으로 새로 잰다.
    - 시도마다 OpenAIEmbedder 가 trace.embedding_calls 에 한 줄씩 남긴다(실패한 시도도 지우지 않는다). retried 는 다시 부른
      횟수(0 또는 1)다.
    - 다시 부른 호출도 실패하면(4xx 같은 API 오류든, 깨진 응답 본문을 읽다 난 예외 같은 예상 밖 오류든) RetryableError 를
      올린다. retrieve() 는 다시 부르지 않았을 때처럼 키워드 검색으로 이어 간다(vector_fallback). 다시 부른 호출만 실패해도
      질문이 검색 오류·파이프라인 오류로 바뀌지 않게 하려는 것이다(첫 호출의 예상 밖 오류는 그 전처럼 그대로 올라간다)."""

    def __init__(self, encode, trace: Trace, delay_s: float):
        self.encode, self.trace, self.delay_s = encode, trace, delay_s
        self.retried = 0

    def _time_left(self) -> bool:
        if self.trace.deadline is None:
            return True
        remaining = self.trace.deadline - time.monotonic() - self.delay_s
        return remaining >= 2 * float(CONFIG["embedding"]["query_timeout_s"])

    def __call__(self, texts, **kwargs):
        try:
            return self.encode(texts, **kwargs)
        except RetryableError as exc:
            if not self._time_left():
                raise
            first = exc
        self.retried += 1
        time.sleep(self.delay_s)
        if "timeout" in kwargs:
            kwargs = {**kwargs, "timeout": self.trace.call_timeout(CONFIG["embedding"]["query_timeout_s"])}
        # 올리는 오류의 종류(평가 실행기가 답 전체를 다시 할지를 가른다, tracing.RateLimitedError): 두 시도 가운데 연결 오류·
        # 시간 초과·5xx 가 하나라도 있으면 RetryableError, 429 만 있었으면(429 뒤 4xx·예상 밖 오류 포함) RateLimitedError.
        rate_limited = isinstance(first, RateLimitedError)
        try:
            return self.encode(texts, **kwargs)
        except RetryableError as exc:
            if rate_limited or not isinstance(exc, RateLimitedError):
                raise
            # 첫 호출이 연결 오류·5xx, 다시 부른 호출이 429: 첫 오류의 종류로 올린다(429 가 RetrievalError 이던 때와 같다)
            raise RetryableError(f"{first} (다시 부른 호출: {_retry_failure_label(exc)})", stage="retrieval") from exc
        except Exception as exc:  # noqa: BLE001 - 다시 부른 호출의 4xx(RetrievalError)와 예상 밖 오류(응답 형식 등)
            error = RateLimitedError if rate_limited else RetryableError
            raise error(f"{first} (다시 부른 호출: {_retry_failure_label(exc)})", stage="retrieval") from exc


class _EncodeOnce:
    """질의 임베딩을 한 번만 만든다(꼬리 병합: 설명서 검색과 브로슈어 검색이 같은 질의 목록의 벡터를 쓴다). 같은 질의
    목록으로 다시 부르면 처음 만든 벡터를 돌려준다. 처음 호출이 실패하면 아무것도 기억하지 않는다."""

    def __init__(self, encode):
        self.encode, self.queries, self.vectors = encode, None, None

    def __call__(self, queries):
        queries = list(queries)
        if queries != self.queries:
            self.vectors = self.encode(queries)
            self.queries = queries
        return self.vectors


@lru_cache(maxsize=64)
def _brochure_drop_ids(targets: tuple[str, ...]) -> frozenset[str]:
    """질문 모델(targets)이 applicable_models 에 하나도 없는 브로슈어 청크 ID(2026-11-26). 검색 후보와 근거 묶음에서 뺀다
    (예: DCP-T830DW 질문에 6쪽 DCP-T730DW 열의 행). 모델이 없는 질문이거나 브로슈어를 끄면 빈 집합이다."""
    if not targets or not _use_brochures():
        return frozenset()
    asked = set(targets)
    return frozenset(c["chunk_id"] for c in _brochure_chunks() if asked.isdisjoint(c.get("applicable_models") or ()))


def _drop_hits(hits: list[dict], drop: frozenset, k: int) -> list[dict]:
    """k + len(drop) 개를 찾은 순위에서 drop 을 빼고 앞의 k 개를 남겨 순위를 다시 매긴다. drop 이 처음부터 없는 후보
    목록에서 k 개를 찾은 것과 같은 결과다. drop 이 비면 hits 를 그대로 돌려준다."""
    if not drop:
        return hits
    kept = [hit for hit in hits if hit["chunk_id"] not in drop][:k]
    return [{**hit, "rank": rank} for rank, hit in enumerate(kept, 1)]


@lru_cache(maxsize=1)
def _generator():
    cfg = CONFIG["generation"]
    return OpenAIResponseGenerator(
        cfg["model"],
        reasoning_effort=cfg["reasoning_effort"],
        max_output_tokens=cfg["max_output_tokens"],
        timeout_s=cfg["timeout_s"],
        service_tier=cfg.get("service_tier"),
        temperature=cfg.get("temperature"),
        compact_context=cfg.get("context_profile") in {"adaptive", "budget"},
        budget_context=cfg.get("context_profile") == "budget",
        prompt_options=cfg.get("budget_prompt") or {},
    )


def warmup() -> dict:
    """서버가 요청을 받기 전에 청크·BM25·공식 벡터 색인을 준비한다."""
    times: dict[str, float | bool | int | dict] = {}
    if GENERATION_OVERRIDE:
        logging.getLogger(__name__).warning("BRAG_OFFICIAL_GENERATION 로 생성 설정을 덮어썼습니다: %s", GENERATION_OVERRIDE)
    if RETRIEVAL_OVERRIDE:
        times["retrieval_override"] = RETRIEVAL_OVERRIDE  # 운영 서버에서는 비어 있어야 한다
        logging.getLogger(__name__).warning("BRAG_OFFICIAL_RETRIEVAL 로 검색 설정을 덮어썼습니다(실험용): %s", RETRIEVAL_OVERRIDE)
    start = time.perf_counter()
    _chunks()
    times["chunks_ms"] = round((time.perf_counter() - start) * 1000)
    times["companion_chunks"] = len(_companion_chunks())  # 0 = 설명서만 검색(가이드 꺼짐)
    start = time.perf_counter()
    _bm25()
    times["bm25_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    _spec_bm25()
    times["spec_bm25_ms"] = round((time.perf_counter() - start) * 1000)
    _page_index()
    _spec_row_label_patterns()
    start = time.perf_counter()
    vector = _vector()
    times["vector_ms"] = round((time.perf_counter() - start) * 1000)
    times["vector_from_cache"] = vector.from_cache
    times["vector_count"] = int(vector.matrix.shape[0])
    if _use_brochures():
        # 제품 브로슈어(2026-11-26): 켜면 조각 파일과 검색 설정(configs/brochures.yaml 의 search)을 여기서 확인한다.
        # 파일이 없거나 옛것이면 서버가 요청을 받기 전에 멈춘다. 끄면 이 키들이 없다(지금과 같은 기록).
        times["brochure_chunks"] = len(_brochure_chunks())
        settings = search_settings()
        times["brochure_routing"] = settings["routing"]
        times["brochure_search"] = brochure_search_identity()   # 확인한 search 값(question_terms 뺌, 2026-11-27)
        if settings["merge"] == "tail":
            # 꼬리 병합(2026-11-26): 설명서 쪽은 위의 색인을 그대로 쓰고, 브로슈어만의 색인을 따로 만든다.
            times["brochure_merge"] = "tail"
            start = time.perf_counter()
            _bm25_brochures()
            _spec_bm25_brochures()
            times["brochure_bm25_ms"] = round((time.perf_counter() - start) * 1000)
            times["brochure_vector_from_cache"] = _vector_brochures().from_cache
        else:
            start = time.perf_counter()
            _bm25_all()
            _spec_bm25_all()
            times["brochure_bm25_ms"] = round((time.perf_counter() - start) * 1000)
            times["brochure_vector_from_cache"] = _vector_all().from_cache
    _generator()
    return times


def _citation(chunk: dict) -> dict:
    return {
        "chunk_id": chunk["chunk_id"],
        "document_id": OFFICIAL_DOCUMENT_IDS[chunk["document_id"]],
        "pdf_page": int(chunk["page_pdf"]),
        "title": chunk.get("title") or None,
        "section": " > ".join(chunk.get("section_path") or []) or None,
        "url": chunk.get("source_url") or None,
    }


# 생성 모델이 아니라 코드가 원래 근거에서 값을 찾아 만든 답. 이 답의 인용은 원래 근거 묶음에서 만든다.
CODE_RESCUE_ISSUES = {"direct_specification_restored", "spec_row_restored", "explicit_scope_exclusion",
                      "manual_fact_restored"}


def citation_contexts(contexts: list[dict], sent: dict[int, dict] | None, issues) -> list[dict]:
    """인용을 만들 근거 목록. budget 경로는 근거를 줄이거나 청크를 더한 묶음을 생성 모델에 보내므로(sent: 1부터 센
    원래 번호 → 실제로 보낸 묶음), 생성 모델이 쓴 답의 인용은 실제로 보낸 묶음의 청크에서만 만든다(PR #32 리뷰,
    모델이 읽지 않은 청크 인용 방지). 코드가 원래 근거에서 찾아 만든 답(CODE_RESCUE_ISSUES)은 원래 묶음을 쓴다."""
    if not sent or CODE_RESCUE_ISSUES.intersection(issues or ()):
        return contexts
    return [sent.get(number, context) for number, context in enumerate(contexts, 1)]


def _citations_for_context(context: dict, by_id: dict[str, dict]) -> list[dict]:
    """쪽 묶음에 포함되어 모델이 읽은 각 원본 청크를 실제 쪽으로 인용한다."""
    chunk_ids = context.get("citation_chunk_ids") or [context["chunk_id"]]
    citations = []
    for chunk_id in dict.fromkeys(chunk_ids):
        source = by_id.get(chunk_id)
        if source is None and chunk_id == context["chunk_id"]:
            source = context
        if source is not None:
            citations.append(_citation(source))
    return citations


def _menu_labels(text: str) -> set[str]:
    return {"".join(label.split()).casefold() for label in MENU_LABEL.findall(text)}


def _prioritize_menu_steps(fused: list[dict], by_id: dict, question: str, targets: list[str], boost: float) -> None:
    if boost <= 0 or len(targets) != 1:
        return
    labels = _menu_labels(question)
    outside_menu = MENU_LABEL.sub(" ", question)
    if not labels or not _is_procedure_question(outside_menu) or not re.search(r"설정|변경|선택", outside_menu):
        return
    model = targets[0]
    for item in fused:
        chunk = by_id[item["chunk_id"]]
        if chunk.get("chunk_type") != "text" or model not in (chunk.get("applicable_models") or []):
            continue
        steps = NUMBERED_STEP.findall(chunk["text"])
        if len(steps) >= 2 and labels & _menu_labels("\n".join(steps)):
            item["score"] = round(item["score"] * (1 + boost), 6)
    fused.sort(key=lambda item: -item["score"])
    for rank, item in enumerate(fused, 1):
        item["rank"] = rank


def _action_words(text: str) -> tuple[str, ...]:
    words = (re.sub(r"(?:하십시오|하세요|합니다|[을를])$", "", term)
             for term in re.findall(r"[가-힣A-Za-z0-9]+", text.casefold()))
    return tuple(word for word in words if len(word) >= 2)


@lru_cache(maxsize=1)
def _procedure_index() -> list[tuple[tuple[str, ...], dict]]:
    """정확한 조치명으로 연결할 수 있는 번호 매긴 절차만 모은다."""
    entries = []
    for chunk in _base_chunks():
        if chunk.get("chunk_type") != "text" or len(NUMBERED_STEP.findall(chunk["text"])) < 2:
            continue
        title = _action_words(chunk.get("section_title") or "")
        if len(title) >= 3:
            entries.append((title, chunk))
    return entries


def _named_menu_procedure(question: str, model: str) -> dict | None:
    """유일한 모델별 절차에 제목의 핵심 단어와 번호 매긴 메뉴 경로가 함께 있어야 연결한다."""
    if not MENU_PATH_REQUEST.search(question) or _compound_parts(question):
        return None
    words = _action_words(re.sub(r"(?:하려면|하는지|하려고)", " ", question))
    terms = {"종류" if word == "유형" else word for word in words} - MENU_TITLE_COMMON
    matches = {}
    for title, procedure in _procedure_index():
        if model not in procedure.get("applicable_models", ()):
            continue
        if not any(MENU_PATH_STEP.search(step) for step in NUMBERED_STEP.findall(procedure["text"])):
            continue
        signature = {"종류" if word == "유형" else word for word in title}
        if len(terms & signature) >= 3:
            matches[page_of(procedure)] = procedure
    return next(iter(matches.values())) if len(matches) == 1 else None


def _linked_procedures(fused: list[dict], by_id: dict, question: str,
                       targets: list[str], limit: int) -> list[dict]:
    if limit <= 0 or len(targets) != 1 or not _is_procedure_question(question):
        return []
    labels = _menu_labels(question)
    if not labels:
        return []
    model = targets[0]
    matches = []
    seen = set()
    for item in fused[:20]:
        source = by_id[item["chunk_id"]]
        fields = source.get("cells") or {}
        if model not in source.get("applicable_models", ()) or not labels & _menu_labels(fields.get("오류 메시지") or ""):
            continue
        action = _action_words(fields.get("조치") or "")
        for title, procedure in _procedure_index():
            page = page_of(procedure)
            if page in seen or page[0] != source["document_id"] or model not in procedure.get("applicable_models", ()):
                continue
            words = iter(action)
            if all(word in words for word in title):
                seen.add(page)
                matches.append(procedure)
                if len(matches) >= limit:
                    return matches
    return matches


def _compound_parts(question: str) -> list[str]:
    split = r"[?？]|\s+(?:그리고|또한)\s+|[와과]\s+(?=[^?？]*(?:각각|비교))"
    parts = [part.strip() for part in re.split(split, question)]
    parts = [part for part in parts if len(part.split()) >= 3]
    return parts[:3] if len(parts) > 1 else []


def _keyword_default_setting(question: str, targets: list[str], hits: list[dict], by_id: dict) -> dict | None:
    """초기값 질문에서 BM25 첫 후보가 실제 초기값을 명시하면 합산 순위에 보존한다."""
    if len(targets) != 1 or not hits or not re.search(r"(?:기본|초기)\s*(?:설정|값)|출고\s*시", question):
        return None
    chunk = by_id[hits[0]["chunk_id"]]
    if (chunk.get("chunk_type") == "text" and targets[0] in chunk.get("applicable_models", ())
            and re.search(r"(?m)^\s*(?:기본|초기)\s*(?:설정|값)(?:은|는|이|가)?\s+\S+", chunk["text"])):
        return chunk
    return None


def _same_page_procedure(anchor: dict, chunks: list[dict], model: str) -> dict | None:
    """같은 절의 번호 매긴 본 절차가 안내문이나 예외 절차에 밀리지 않게 한다."""
    section = anchor.get("section_path")
    if not section or anchor.get("chunk_type") != "text" or model not in anchor.get("applicable_models", ()):
        return None
    for chunk in chunks:
        if (chunk.get("section_path") == section and chunk.get("chunk_type") == "text"
                and model in chunk.get("applicable_models", ()) and len(NUMBERED_STEP.findall(chunk["text"])) >= 2):
            return chunk if chunk["chunk_id"] != anchor["chunk_id"] else None
    return None


def _same_page_model_variant(anchor: dict, chunks: list[dict], model: str) -> dict | None:
    """같은 절의 모델별 본문에서 질문 모델에 해당하는 청크를 찾는다(설명서만).

    빠른 설정 가이드의 모델별 단계는 context_builder.asked_model_variants 가 다른 쪽까지 보고 고른다(PR #33).
    여기서 같은 쪽 조각으로 먼저 바꾸면 그 선택이 막혀 앞쪽 단계가 빠지므로 가이드 청크는 건드리지 않는다.
    """
    if (anchor.get("chunk_type") != "text" or anchor.get("models_source") != "model_group"
            or model in (anchor.get("applicable_models") or ()) or not anchor.get("section_path")
            or primary_document(anchor.get("document_id")) != anchor.get("document_id")):
        return None
    return next((chunk for chunk in chunks if chunk.get("chunk_type") == "text"
                 and chunk.get("models_source") == "model_group"
                 and chunk.get("section_path") == anchor["section_path"]
                 and chunk.get("subsection") == anchor.get("subsection")
                 and model in (chunk.get("applicable_models") or ())), None)


def _exact_value_chunk(chunks: list[dict], values: set[str], targets: list[str]) -> str | None:
    """질문에 나온 오류 코드나 버전·네트워크 값이 적힌 같은 쪽 문단을 남긴다."""
    models = set(targets)
    for chunk in chunks:
        if models and models.isdisjoint(chunk.get("applicable_models", ())):
            continue
        if values & set(EXACT_MANUAL_VALUE.findall(chunk["text"])):
            return chunk["chunk_id"]
    return None


def _alternate_procedure(fused: list[dict], by_id: dict, parts: list[str],
                         targets: list[str]) -> tuple[dict, dict] | None:
    """첫 기능이 적용되지 않을 때, 같은 장의 해당 모델 조작 절을 찾는다."""
    if len(targets) != 1 or len(parts) < 2 or not _is_procedure_question(parts[-1]):
        return None
    if not re.search(r"지원|가능|있나|있습|되나|됩니", parts[0]):
        return None
    model = targets[0]
    query_terms = set(query_tokens(parts[-1]))
    for row in fused[:5]:
        source = by_id[row["chunk_id"]]
        path = source.get("section_path") or []
        applies = source.get("applicable_models") or []
        if len(path) < 3 or source.get("models_source") != "section_related_models" or not applies or model in applies:
            continue
        alternatives = [chunk for _, chunk in _procedure_index()
                        if chunk["document_id"] == source["document_id"]
                        and model in chunk.get("applicable_models", ())
                        and chunk.get("section_path", [])[:-1] == path[:-1]
                        and chunk.get("section_path") != path]
        if alternatives:
            procedure = max(alternatives, key=lambda c: (len(query_terms & set(tokenize(c["text"]))),
                                                         -len(c["applicable_models"])))
            return source, procedure
    return None


def _scope_subject(title: str, question: str) -> str:
    """원문 절과 질문의 첫 요청에 기능 이름이 그대로 있는 경우만 연결한다."""
    words = title.casefold().split()
    if len(words) < 2:
        return ""
    term = re.sub(r"(?:에서|으로|에|로)$", "", words[1])
    if len(term) < 2:
        return ""
    subject = f"{words[0]} {term}"
    return subject if subject in question.casefold() else ""


def _complete_alternative_citation(contexts: list[dict], used: list[int], answer: str,
                                   pair: dict) -> list[int]:
    """대체 절차와 원래 기능의 미지원을 모두 설명한 답변에 두 원문을 연결한다."""
    subject = pair.get("subject")
    if not subject:
        return used
    negative = (
        rf"{re.escape(subject)}[은는이가을를]?\s*(?:"
        r"없(?:습니다|어요|다)|미지원|지원(?:하지|되지)\s*않(?:습니다|아요|는다)|"
        r"사용할 수 없(?:습니다|어요|다)|불가|아니라)"
    )
    if not re.search(negative, answer.casefold().replace("**", "")):
        return used
    numbers = {cid: number for number, context in enumerate(contexts, 1)
               for cid in context.get("context_chunk_ids", [context["chunk_id"]])}
    primary = numbers.get(pair["primary"])
    if primary and primary not in used and numbers.get(pair["alternative"]) in used:
        return [*used, primary]
    return used


def _direct_specification(question: str, model: str, contexts: list[dict]) -> tuple[int, str, str] | None:
    """단일 제원의 원문 표 값이 하나로 정해질 때 근거와 값을 반환한다."""
    if not _is_spec_question(question) or _compound_parts(question) or ROW_NEGATIVE_QUESTION.search(question):
        return None
    asked = _asked_words(question, model)
    modes = _mode_names(question)
    question = " ".join(question.casefold().split())
    matches, limited = {}, None
    for number, context in enumerate(contexts, 1):
        scope = context.get("anchor_applicable_models", context.get("applicable_models", ()))
        # 브로슈어 행은 칸이 '항목 | 모델 열…'이라 '앞 칸 = 행 이름, 끝 칸 = 값'으로 읽으면 다른 모델의 값이 된다(2026-11-26).
        if context.get("chunk_type") != "table_row" or model not in (scope or ()) or is_brochure(context):
            continue
        cells = [part for part in (context.get("cells") or {}).values() if part]
        if len(cells) != 2 or "\n" in cells[1] or len(cells[1]) > 80:
            continue
        # 적용 모델이 '미확인'인 행, 다른 계열 전용 소절('이 기능은 MFC 모델에서 …')의 행은 값을 되살리지 않는다.
        if context.get("anchor_models_source", context.get("models_source")) == "unresolved":
            continue
        if context.get("subsection"):
            limited = _family_limited_subtables() if limited is None else limited
            if _outside_limited_subtable(context, model, limited):
                continue
        label = " ".join(cells[0].split())
        value = _row_value_for(cells[1], model)
        # 질문이 행 제목·소절 이름에 없는 조건을 더 말하면(예: 스캐너 사양의 '스캔 너비'에 '팩스') 그 행의 값이 아니다.
        named = [*sum(_row_label_words((label,)), []), *_subtable_words(context)]
        if not all(_row_covers(word, named, value, modes) for word in asked):
            continue
        if value and len(label.split()) >= 2 and label.casefold() in question:
            matches.setdefault((label, value), number)
    if len(matches) != 1:
        return None
    (label, value), number = next(iter(matches.items()))
    if not _is_procedure_question(question.replace(label.casefold(), " ")):
        return number, label, value
    return None


ROW_FOOTNOTE_MARKS = re.compile(r"(?:\s+\d)+\s*$")           # 행 제목 끝의 각주 번호: '인쇄 2', '전원 Off 2 3 4'
ROW_NOTE_NUMBER = re.compile(r"^주\s*(\d+)", re.MULTILINE)       # 행 본문의 각주 줄 '주2) …'
ROW_LONE_DIGIT = re.compile(r"(?:(?<=[가-힣])|(?<![\w.,\-/]))\d(?![\w.,\-/])")  # 따로 서거나 한글에 붙은 한 자리 숫자
ROW_PARENTHESES = re.compile(r"\(([^)]*)\)")
ROW_WORD = re.compile(r"[가-힣]+|[A-Za-z0-9][A-Za-z0-9.\-/]*[A-Za-z0-9]|[A-Za-z0-9]")
ROW_NEGATIVE_QUESTION = re.compile(r"\b(?:없\w*|않\w*|아닌|아니면|안)\b")
ROW_MODEL_GROUP = re.compile(r"\(([A-Z0-9/ \-]+)\)\s*(.*)")    # '(A/B) 값' — 값 칸의 모델별 묶음 하나
ROW_MODEL_NAME = re.compile(r"\b[A-Z]{2,4}-[A-Z]?\d{3,4}")
# 소절 머리말이 기능을 한 계열로 제한하는 문장. 예: '이 기능은 MFC 모델에서 사용할 수 있습니다.'
SUBTABLE_FAMILY_NOTE = re.compile(r"이 기능은\s*([A-Z]{2,4}(?:\s*[/,]\s*[A-Z]{2,4})*)\s*모델에서?만?\s*사용할 수 있습니다")
# 행 제목에 없어도 되는 질문 단어(값을 묻는 틀·일반 수식어). 평가 질문에서 뽑지 않고 사양 질문의 일반 표현으로 정했다.
# 어느 값인지를 바꾸는 조건어(ROW_CONDITION_WORDS)는 여기 넣지 않는다: '최대 인쇄 소비 전력'에 평균 인쇄 행 값을 답하면 안 된다.
ROW_GENERIC_WORDS = frozenset(
    "사양 사양표 값 수치 제품 본체 기기 프린터 복합기 경우 상태 정도 범위 허용 기준 사용 동안 중 시 때 약".split())
# 값의 조건을 정하는 질문 단어. 행 제목·괄호·소절 이름에 있거나 그 행의 값 칸이 같은 말을 쓸 때('최대 250매')만 맞는다.
ROW_CONDITION_WORDS = frozenset("최대 최소 평균 모드".split())
MODE_NAME = re.compile(r"([가-힣A-Za-z]+)\s*모드")                 # '절전 모드', '최대 절전 모드' → 절전


def _in_spec_section(chunk: dict) -> bool:
    section = " ".join(chunk.get("section_path") or [])
    return any(marker in section for marker in CONFIG["retrieval"]["spec_section_markers"])


def _subtable(chunk: dict) -> tuple[str, str]:
    return chunk.get("document_id") or "", chunk.get("subsection") or ""


def _subtable_words(chunk: dict) -> list[str]:
    """행이 속한 소절 이름의 단어. 예: '팩스 사양' → 팩스, 사양 (질문이 '팩스 인쇄 너비'처럼 소절을 말할 때 쓴다)."""
    return [word.casefold() for word in ROW_WORD.findall(chunk.get("subsection") or "")]


def _question_words(question: str, model: str) -> list[str]:
    """모델명만 빼고 행을 구분하는 번호와 수치 조건은 보존한다."""
    text = strip_models(question).replace(model, " ")
    return query_words(text)


def _asked_words(question: str, model: str) -> list[str]:
    """질문의 내용어에서 일반 수식어를 뺀 것. 표 행이 이 단어들을 모두 담아야 그 행을 묻는 질문이다."""
    return [word for word in _question_words(question, model) if word not in ROW_GENERIC_WORDS]


def _family_limited_subtables() -> dict[tuple[str, str], frozenset[str]]:
    """머리말이 기능을 특정 계열로 제한한 사양 소절: (문서, 소절) → 계열 접두어. 예: 레이저 '팩스 사양' → {'MFC'}.

    그런 소절의 행은 청크의 적용 모델이 문서 기본값(전 모델)이어도 그 계열 모델에만 쓴다.
    청크 파일이 없으면(테스트 환경 등) 빈 표를 돌려준다.
    """
    try:
        pages = _page_index().pages
    except FileNotFoundError:
        return {}
    limited: dict[tuple[str, str], set[str]] = {}
    for chunks in pages.values():
        for chunk in chunks:
            if chunk.get("chunk_type") == "table_row" or "이 기능은" not in (chunk.get("text") or ""):
                continue
            if not _in_spec_section(chunk):
                continue
            for families in SUBTABLE_FAMILY_NOTE.findall(chunk["text"]):
                limited.setdefault(_subtable(chunk), set()).update(re.findall(r"[A-Z]{2,4}", families))
    return {key: frozenset(value) for key, value in limited.items()}


def _outside_limited_subtable(chunk: dict, model: str, limited: dict[tuple[str, str], frozenset[str]]) -> bool:
    """이 행의 소절이 다른 계열 전용인가 (예: DCP 모델에게 'MFC 모델에서 사용' 소절의 행)."""
    families = limited.get(_subtable(chunk))
    return bool(families) and model.split("-", 1)[0] not in families


def _said(label: str, words: list[str]) -> bool:
    """행 제목 단어가 질문에 있는가. 붙여 쓴 질문 단어('소비전력')는 제목 단어를 품고 있으면 된다."""
    if re.search(r"\d", label):
        return label in words
    return any(label == word or (len(label) >= 2 and label in word) for word in words)


def _covered(word: str, labels: list[str]) -> bool:
    """질문 단어가 행 제목 단어들 안에 있는가."""
    if re.search(r"\d", word):
        return word in labels
    return any(word == label or (len(label) >= 2 and label in word) or (len(word) >= 2 and word in label)
               for label in labels)


def _mode_names(question: str) -> list[str]:
    """질문이 이름을 붙여 말한 모드. 예: '최대 절전 모드의 소비 전력' → ['절전']."""
    return [name.casefold() for name in MODE_NAME.findall(question)]


def _row_covers(word: str, labels: list[str], value: str | None, modes: list[str]) -> bool:
    """질문 단어가 이 행의 제목·괄호·소절 이름 단어(labels)에 있는가.

    조건어는 값 칸이 같은 말을 쓸 때도 맞는다(질문 '최대 몇 매' ↔ 값 '최대 150매').
    '모드'는 질문이 붙인 모드 이름이 행 제목에 있으면 맞는다(질문 '절전 모드' ↔ 행 '절전').
    """
    if _covered(word, labels):
        return True
    if word not in ROW_CONDITION_WORDS:
        return False
    if _covered(word, [part.casefold() for part in ROW_WORD.findall(value or "")]):
        return True
    return word == "모드" and any(_covered(name, labels) for name in modes)


def _row_label_cells(chunk: dict, cells: list[str]) -> tuple[str, ...]:
    """행 제목 칸에서 각주 번호를 뺀다. 칸 끝의 번호('인쇄 2')와, 그 행의 각주(주N)와 같은 번호가 칸 가운데
    따로 서거나 한글에 붙은 경우('다용도 용지함 2 (DCP-…)'의 2 = 주2). 그 행에 같은 번호의 각주가 없으면
    숫자는 행 이름의 일부('용지함 2')로 남는다. 각주 번호가 필수 단어가 되면 질문한 행이 빠지고 더 넓은 행이
    답으로 남았다(B안 병합 점검: '다용도 용지함 최대 용지용량'에 표준 용지함의 150매)."""
    notes = set(ROW_NOTE_NUMBER.findall(chunk.get("text") or ""))
    labels = []
    for cell in cells:
        cell = ROW_FOOTNOTE_MARKS.sub("", cell)
        if notes:
            cell = " ".join(ROW_LONE_DIGIT.sub(lambda m: " " if m[0] in notes else m[0], cell).split())
        labels.append(cell)
    return tuple(labels)


def _row_label_words(cells: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """표 행 제목 칸들의 (필수 단어, 괄호 안 선택 단어)."""
    core, optional = [], []
    for cell in cells:
        optional += [w.casefold() for part in ROW_PARENTHESES.findall(cell) for w in ROW_WORD.findall(part)]
        core += [w.casefold() for w in ROW_WORD.findall(ROW_PARENTHESES.sub(" ", cell))]
    return core, optional


def _row_value_for(value: str, model: str, *, listed_only: bool = False) -> str | None:
    """값 칸에서 이 모델의 값. '• (A/B) 값 • (C) 값' 나열이면 이 모델이 든 묶음 하나의 값, 아니면 칸 전체.

    listed_only: 모델별 나열에서 찾은 값만 인정한다(행의 적용 모델이 '미확인'일 때).
    쪽이 넘어가며 값이 잘린 묶음, 모델 이름이 섞인 값, 80자를 넘는 값은 돌려주지 않는다.
    """
    value = " ".join((value or "").split())
    if "•" not in value:
        plain = value and not listed_only and len(value) <= 80 and not ROW_MODEL_NAME.search(value)
        return value if plain else None
    picked = []
    for group in filter(None, (part.strip() for part in value.split("•"))):
        match = ROW_MODEL_GROUP.fullmatch(group)
        if match is None:
            return None
        if model in {name.strip() for name in match[1].split("/")}:
            picked.append(match[2].strip())
    if len(picked) != 1 or not picked[0] or len(picked[0]) > 80 or ROW_MODEL_NAME.search(picked[0]):
        return None
    return picked[0]


def _refused_spec_row(question: str, model: str, contexts: list[dict]) -> tuple[int, str, str, list[str], str] | None:
    """생성 모델이 거부한 단일 사양 질문 구제: 아래 _spec_row_match 의 결과에서 원본 행 청크 대신 그 ID를 돌려준다."""
    match = _spec_row_match(question, model, contexts)
    return None if match is None else (*match[:4], match[4]["chunk_id"])


def _spec_row_match(question: str, model: str, contexts: list[dict]) -> tuple[int, str, str, list[str], dict] | None:
    """생성 모델이 거부한 단일 사양 질문을, 사양표 행 하나와 양방향으로 정확히 맞을 때만 구제한다.

    - 행 제목의 필수 단어가 모두 질문에 있고(예: '소비 전력 (평균) | 피크' → 소비·전력·피크),
    - 질문의 내용어가 모두 그 행 제목(괄호 안 포함)·소절 이름이나 일반 수식어에 속하며,
      조건어('최대'·'평균'·'모드' 등)는 행 제목·괄호·소절 이름이나 대상 모델의 값에 같은 말이 있어야 하고
      (예: '최대 인쇄 소비 전력'은 '소비 전력 (평균) | 인쇄' 행이 아니다),
    - 그 행이 질문 모델에 적용되고 값이 하나로 정해질 때만 (쪽 근거 번호, 행 제목, 값, 각주, 원본 행 청크)를 돌려준다.

    행 제목은 검색된 문서의 사양표 전체에서 겨룬다(검색에 안 잡힌 쪽에 같은 제목의 다른 값이 있으면 구제하지 않는다).
    가장 잘 맞는 행의 값을 정할 수 없으면 덜 맞는 행으로 내려가지 않는다. 쓰지 않는 행:
    다른 계열 전용 소절의 행, 적용 모델이 '미확인'인데 값 칸에 모델별 나열이 없는 행,
    다른 행들의 머리 칸만 가진 행(쪽이 넘어가며 잘린 행 포함). 절차 질문·복합 질문은 다루지 않는다.
    """
    if not _is_spec_question(question) or _is_procedure_question(question) or _compound_parts(question):
        return None
    if ROW_NEGATIVE_QUESTION.search(question):
        return None
    words = _question_words(question, model)
    needed = _asked_words(question, model)
    modes = _mode_names(question)
    if len(needed) < 2:
        return None
    numbers: dict[tuple, int] = {}
    for number, context in enumerate(contexts, 1):
        numbers.setdefault((context.get("document_id"), context.get("page_pdf")), number)
    documents = {document for document, _ in numbers}
    rows, paths = [], defaultdict(set)
    for (document, _), chunks in _page_index().pages.items():
        if document not in documents:
            continue
        for chunk in chunks:
            # 브로슈어 행은 모델마다 값 칸이 따로라 '끝 칸 = 값'으로 읽지 않는다(2026-11-26, 생성 모델이 읽는다).
            if chunk.get("chunk_type") != "table_row" or not _in_spec_section(chunk) or is_brochure(chunk):
                continue
            cells = [" ".join(cell.split()) for cell in (chunk.get("cells") or {}).values() if cell and cell.strip()]
            if len(cells) >= 2:
                labels = _row_label_cells(chunk, cells[:-1])
                rows.append((chunk, labels, cells[-1]))
                paths[_subtable(chunk)].add(labels)
    limited = _family_limited_subtables()
    best, top = None, []
    for chunk, labels, value in rows:
        if model not in (chunk.get("applicable_models") or ()) or _outside_limited_subtable(chunk, model, limited):
            continue
        if any(len(other) > len(labels) and other[:len(labels)] == labels for other in paths[_subtable(chunk)]):
            continue
        core, optional = _row_label_words(labels)
        if len(core) < 2 or not all(_said(label, words) for label in core):
            continue
        model_value = _row_value_for(value, model, listed_only=chunk.get("models_source") == "unresolved")
        if not all(_row_covers(word, [*core, *optional, *_subtable_words(chunk)], model_value, modes) for word in needed):
            continue
        matched = sum(_said(label, words) for label in optional)
        score = len(core) + matched - (len(optional) - matched)
        if best is None or score > best:
            best, top = score, []
        if score == best:
            top.append((chunk, labels, model_value))
    values = {value for _, _, value in top}
    if len(values) != 1 or None in values:
        return None
    for chunk, labels, _ in top:
        number = numbers.get((chunk.get("document_id"), chunk.get("page_pdf")))
        if number is not None:
            notes = [line for line in (chunk.get("text") or "").splitlines() if line.startswith("주")]
            return number, " ".join(labels), next(iter(values)), notes, chunk
    return None


def _preserve_manual_ranking(ranked: list[dict], by_id: dict[str, dict], limit: int) -> list[dict]:
    """브로슈어 검색의 상위 5위는 그대로 두고 뒤쪽에 설명서·가이드 근거 자리를 보호한다.

    브로슈어가 상위 후보를 채워 설명서 페이지가 생성 후보에서 빠지는 문제를 막는다.
    원래 순위 목록의 청크는 하나도 버리지 않으며, 질문이 브로슈어를 명시하면 이 함수를 호출하지 않는다.
    """
    head = ranked[:min(5, limit)]
    tail = ranked[len(head):]
    brochures = [item for item in tail if is_brochure(by_id[item["chunk_id"]])]
    if not brochures or len(head) >= limit:
        return ranked
    manuals = [item for item in tail if not is_brochure(by_id[item["chunk_id"]])]
    early = sum(is_brochure(by_id[item["chunk_id"]]) for item in head)
    slots = min(len(brochures), max(0, CONFIG["retrieval"].get("brochure_context_extra", 2) - early),
                limit - len(head))
    manual_slots = max(0, limit - len(head) - slots)
    return [*head, *manuals[:manual_slots], *brochures[:slots],
            *manuals[manual_slots:], *brochures[slots:]]


def _brochure_tail(documents: list[str], targets: list[str], queries: dict[str, str], spec_query: str | None,
                   parts: list[str], weights: dict[str, float], encode, start: int) -> tuple[list[dict], dict]:
    """꼬리 병합(configs/brochures.yaml 의 search.merge: tail, 2026-11-26)의 브로슈어 검색.

    설명서 검색과 같은 질의(원문·모델명 뺀 질의·넓힌 질의 = queries), 사양 행 제목 질의(spec_query, 설명서 검색이 그 채널을
    쓸 때만), 항목 질의(parts)로 브로슈어(documents)만 찾는다. 색인은 브로슈어만의 BM25·사양 행 제목 BM25·벡터
    (_bm25_brochures·_spec_bm25_brochures·_vector_brochures)다. 질문 모델(targets)이 하나도 없는 브로슈어 청크는 채널마다
    k + len(drop) 개를 찾은 뒤 뺀다(_drop_hits). 설명서와 같은 rrf_k·채널 가중치(weights)로 합친 뒤 쪽마다 첫 청크 하나만
    남기고(page_hits = 그 쪽에서 함께 걸린 청크), 두 제품군 브로슈어를 함께 찾으면 제품군마다 자리를 남겨(balance_documents)
    앞의 tail_k 쪽을 돌려준다. 질문 색인·절 제목 색인 채널은 설명서 전용이라 쓰지 않는다. encode(질의 벡터 함수)가 None 이면
    (설명서 벡터 검색이 실패했거나 질의 벡터를 만들 수 없으면) 벡터 채널 없이 찾는다.

    돌려주는 값: (꼬리 항목, trace.retrieval 에 더할 기록). 꼬리 항목은 brochure_tail=True, rank 는 start + 1 부터(설명서 순위
    뒤), rank_before 는 브로슈어만 합친 RRF 순위다. 설명서 항목에 쓰는 같은 쪽 보강(표 행 이름 맞추기·절차·값 찾기)은 하지 않는다."""
    cfg = CONFIG["retrieval"]
    try:
        _, by_id = _chunks()
        bm25 = _bm25_brochures()
        spec_index = _spec_bm25_brochures() if spec_query else None
        vector = _vector_brochures() if encode is not None else None
    except FileNotFoundError as exc:
        raise RetrievalError(str(exc)) from exc
    drop = _brochure_drop_ids(tuple(targets))
    per_k = cfg["per_retriever_k"]
    fetch_k = per_k + len(drop)
    rankings: dict[str, list[dict]] = {}
    vector_hits = (vector.search_many(list(queries.values()), k=fetch_k, doc_ids=documents, encode_queries=encode)
                   if vector is not None else [[] for _ in queries])
    for (suffix, query), hits in zip(queries.items(), vector_hits):
        rankings[f"bm25_{suffix}"] = _drop_hits(bm25.search(query, k=fetch_k, doc_ids=documents), drop, per_k)
        rankings[f"vector_{suffix}"] = _drop_hits(hits, drop, per_k)
    if spec_index is not None:
        rankings["bm25_spec_labels"] = _drop_hits(spec_index.search(spec_query, k=fetch_k, doc_ids=documents),
                                                  drop, per_k)
    part_rankings = []
    for index, part in enumerate(parts):
        key = f"bm25_part_{index + 1}"
        rankings[key] = _drop_hits(bm25.search(part, k=fetch_k, doc_ids=documents), drop, per_k)
        part_rankings.append(rankings[key])
    fused = rrf_fuse(rankings, k=cfg["rrf_k"], weights=weights)
    hits = page_hits(fused, by_id, cfg.get("context_hit_depth", 50))
    if part_rankings:   # 설명서 검색과 같이, 같은 쪽 안에서도 질문의 각 항목에 직접 맞는 행을 앞에 남긴다
        part_page_hits = [page_hits(items, by_id, per_k) for items in part_rankings]
        for page, candidates in hits.items():
            first_for_each_part = [pages[page][0] for pages in part_page_hits if page in pages]
            hits[page] = list(dict.fromkeys(first_for_each_part + candidates))
    firsts, seen = [], set()
    for row in fused:
        page = page_of(by_id[row["chunk_id"]])
        if page not in seen:
            seen.add(page)
            firsts.append(row)
    k = search_settings()["tail_k"]
    families = list(dict.fromkeys(brochure_family()[doc] for doc in documents))
    ranked = balance_documents(firsts, by_id, families, k)
    ranked = balance_models(ranked, by_id, list(targets), k, int(cfg.get("model_balance_min", 0) or 0))
    items = []
    for n, row in enumerate(ranked[:k], 1):
        chunk = by_id[row["chunk_id"]]
        items.append({**row, "rank_before": row["rank"], "rank": start + n, "brochure_tail": True,
                      "page_pdf": chunk["page_pdf"], "page_pdf_end": chunk.get("page_pdf_end", chunk["page_pdf"]),
                      "page_hits": hits.get(page_of(chunk), [row["chunk_id"]])})
    record = {"brochure_documents": list(documents), "brochure_dropped": len(drop), "brochure_merge": "tail",
              "brochure_tail_ids": [item["chunk_id"] for item in items], "brochure_tail_pages": len(firsts),
              "brochure_tail_candidates": rankings | {"fused": fused}}
    return items, record


def retrieve(question: str, found: dict, trace: Trace, *, manual_chunk: dict | None = None) -> list[dict]:
    cfg = CONFIG["retrieval"]
    try:
        _, by_id = _chunks()
        bm25 = _bm25()
        vector = _vector()
    except FileNotFoundError as exc:
        raise RetrievalError(str(exc)) from exc

    documents = documents_for(found["targets"]) if cfg["route_by_document"] else []
    search_documents = search_document_filter(documents, _use_companions())
    # 제품 브로슈어(2026-11-26): 질문 모델이 모두 브로슈어 모델이거나 질문이 브로슈어를 말할 때만(configs/brochures.yaml 의
    # search) 그 브로슈어도 찾는다. 그때만 브로슈어가 든 색인(_bm25_all·_vector_all·_spec_bm25_all)을 쓰고, 질문 모델이 하나도
    # 없는 브로슈어 청크(drop)는 채널마다 k + len(drop) 개를 찾은 뒤 뺀다(_drop_hits, 처음부터 뺀 것과 같은 후보).
    # 브로슈어로 보내지 않는 질문은 끈 때와 같은 색인·k·문서 목록이다.
    brochure_docs = brochures_for(found["targets"], question) if _use_brochures() else []
    # 꼬리 병합(search.merge: tail, 2026-11-26): 설명서 쪽은 브로슈어로 보내지 않는 질문과 같은 색인·k·문서 목록으로 찾고
    # (아래 unified_docs 가 빈다), 브로슈어는 _brochure_tail 이 따로 찾아 설명서 순위 뒤에 붙인다.
    tail_docs = brochure_docs if brochure_docs and search_settings()["merge"] == "tail" else []
    unified_docs = [] if tail_docs else brochure_docs
    drop = frozenset()
    if unified_docs:
        if search_documents:   # 빈 목록은 이미 '전체 문서'(브로슈어 포함)다
            search_documents = list(dict.fromkeys([*search_documents, *unified_docs]))
        try:
            bm25, vector = _bm25_all(), _vector_all()
        except FileNotFoundError as exc:
            raise RetrievalError(str(exc)) from exc
        drop = _brochure_drop_ids(tuple(found["targets"]))
    per_k = cfg["per_retriever_k"]
    fetch_k = per_k + len(drop)
    rewritten = strip_models(question) if cfg["strip_models"] and found["targets"] else None
    if rewritten == question or not rewritten:
        rewritten = None
    queries = {"original": question}
    if rewritten:
        queries["rewrite"] = rewritten
    # 일상 표현 → 설명서 용어로 넓힌 질의(모호한 질문 해석). 벡터는 같은 호출에 묶여 지연이 거의 늘지 않는다.
    expansion_weight = float(cfg.get("query_expansion_weight", 0) or 0)
    expanded = expand_query(rewritten or question) if expansion_weight > 0 else None
    if expanded:
        queries["expansion"] = expanded

    rankings: dict[str, list[dict]] = {}
    # 두 질의의 임베딩을 한 번에 만든다. 일시적인 연결 장애에서는 키워드 검색을 이어 간다.
    vector_options = {}
    encode_kwargs = {}
    if trace.deadline is not None:
        encode_kwargs["timeout"] = trace.call_timeout(CONFIG["embedding"]["query_timeout_s"])
    provider = getattr(vector, "encode", None)
    retry_encode = None
    if isinstance(provider, OpenAIEmbedder):
        # 질의 임베딩도 과금 호출이라 요청 ID·사용량을 Trace 로그에 남긴다(공식 usage 합계에는 넣지 않음).
        encode_kwargs["trace"] = trace
        retries, delay_s = _query_retry_settings()
        if retries:
            # 연결 오류·시간 초과·5xx·요청 한도 초과(429)면 한 번 더 부른다(2026-11-27). 첫 호출의 인자는 그대로라 성공하면 요청이 같다.
            retry_encode = provider = _RetryQueryEncode(vector.encode, trace, delay_s)
        if cfg.get("query_embedding_cache"):
            path = ROOT / CONFIG["embedding"]["cache_dir"] / "query_embeddings.sqlite3"
            cache = QueryEmbeddingCache(path, vector.encode.model, vector.matrix.shape[1], vector.encode.normalization)
            vector_options["encode_queries"] = partial(cache.encode, provider=provider, **encode_kwargs)
    if encode_kwargs and "encode_queries" not in vector_options:
        vector_options["encode_queries"] = partial(retry_encode or vector.encode, **encode_kwargs)
    encode_once = None
    if tail_docs:
        # 꼬리 병합: 브로슈어 검색도 이 질의 벡터를 쓴다(임베딩 호출 한 번, 설명서 검색 결과는 그대로).
        encode = vector_options.get("encode_queries") or getattr(vector, "encode", None)
        if callable(encode):
            encode_once = vector_options["encode_queries"] = _EncodeOnce(encode)
    vector_error = None
    try:
        vector_hits = vector.search_many(list(queries.values()), k=fetch_k, doc_ids=search_documents,
                                         **vector_options)
    except RetryableError as exc:
        vector_error = exc
        vector_hits = [[] for _ in queries]
    for (suffix, query), hits in zip(queries.items(), vector_hits):
        rankings[f"bm25_{suffix}"] = _drop_hits(bm25.search(query, k=fetch_k, doc_ids=search_documents), drop, per_k)
        rankings[f"vector_{suffix}"] = _drop_hits(hits, drop, per_k)
    spec_intent = _is_spec_question(question)
    spec_weight = _spec_label_weight(question)
    if spec_weight > 0:
        spec_index = _spec_bm25_all() if unified_docs else _spec_bm25()
        rankings["bm25_spec_labels"] = _drop_hits(spec_index.search(
            rewritten or question, k=fetch_k, doc_ids=search_documents
        ), drop, per_k)
    weights = {"bm25_spec_labels": spec_weight} if spec_weight > 0 else {}
    question_weight = float(cfg.get("question_index_weight", 0) or 0)
    if question_weight > 0 and _question_bm25() is not None:
        rankings["bm25_questions"] = _dedupe_ranking(_question_bm25().search(
            rewritten or question, k=cfg["per_retriever_k"] * 4, doc_ids=search_documents))[:cfg["per_retriever_k"]]
        weights["bm25_questions"] = question_weight
    section_weight = float(cfg.get("section_title_weight", 0) or 0)
    if section_weight > 0:
        rankings["bm25_sections"] = _section_bm25().search(expanded or rewritten or question,
                                                           k=cfg["per_retriever_k"], doc_ids=search_documents)
        weights["bm25_sections"] = section_weight
    if expanded:
        weights.update({"bm25_expansion": expansion_weight, "vector_expansion": expansion_weight})
    part_weight = cfg.get("compound_part_weight", 0)
    part_rankings = []
    parts = []
    if part_weight > 0:
        parts = _compound_parts(rewritten or question)
        for index, part in enumerate(parts):
            key = f"bm25_part_{index + 1}"
            rankings[key] = _drop_hits(bm25.search(part, k=fetch_k, doc_ids=search_documents), drop, per_k)
            part_rankings.append(rankings[key])
            weights[key] = part_weight
    fused = rrf_fuse(rankings, k=cfg["rrf_k"], weights=weights)
    _prioritize_menu_steps(fused, by_id, question, found["targets"], cfg.get("procedure_step_boost", 0))
    # Hit@5 는 쪽 단위다. 같은 쪽 청크가 상위 5개를 독차지하지 않게 쪽마다 max_chunks_per_page 개만
    # 앞에 두고 나머지는 순서를 지킨 채 뒤로 미룬다. 각 쪽의 첫 청크 순서는 그대로라 쪽 단위 적중은 줄지 않는다.
    ranked = diversify_pages(fused, by_id, cfg.get("max_chunks_per_page", 0))
    hits = page_hits(fused, by_id, cfg.get("context_hit_depth", 50))
    if part_rankings:
        # 같은 PDF 쪽 안에서도 질문의 각 항목에 직접 맞는 행을 앞에 남긴다.
        part_page_hits = [page_hits(items, by_id, cfg["per_retriever_k"]) for items in part_rankings]
        for page, candidates in hits.items():
            first_for_each_part = [pages[page][0] for pages in part_page_hits if page in pages]
            hits[page] = list(dict.fromkeys(first_for_each_part + candidates))
    procedure_limit = cfg.get("related_procedure_k", 0)
    procedures = _linked_procedures(fused, by_id, question, found["targets"], procedure_limit)
    if len(found["targets"]) == 1 and procedure_limit > 0:
        named_procedure = _named_menu_procedure(rewritten or question, found["targets"][0])
        if named_procedure and page_of(named_procedure) not in {page_of(procedure) for procedure in procedures}:
            procedures.insert(0, named_procedure)
            procedures = procedures[:procedure_limit]
    alternate_pair = _alternate_procedure(fused, by_id, parts, found["targets"])
    scope_pair = {}
    if alternate_pair:
        primary, alternate = alternate_pair
        if page_of(alternate) not in {page_of(procedure) for procedure in procedures}:
            procedures.append(alternate)
        scope_pair = {
            "primary": primary["chunk_id"],
            "alternative": alternate["chunk_id"],
            "subject": _scope_subject(primary.get("section_title") or "", parts[0]),
        }
    if procedures:
        linked_pages = {page_of(procedure) for procedure in procedures}
        ranked = [item for item in ranked if page_of(by_id[item["chunk_id"]]) not in linked_pages]
        linked = [{"chunk_id": procedure["chunk_id"], "rank": None, "score": None,
                   "related_procedure": True} for procedure in procedures]
        ranked[2:2] = linked
    default_setting = _keyword_default_setting(
        question, found["targets"], rankings.get("bm25_rewrite") or rankings.get("bm25_original", []), by_id,
    )
    if default_setting is not None and not any(
        item["chunk_id"] == default_setting["chunk_id"] for item in ranked[:3]
    ):
        page = page_of(default_setting)
        ranked = [item for item in ranked if page_of(by_id[item["chunk_id"]]) != page]
        ranked.insert(2, {"chunk_id": default_setting["chunk_id"], "rank": None, "score": None,
                          "default_setting_match": True})
    if manual_chunk is not None:
        # 표 조회가 확인한 원문을 실제 검색 결과에 올리고 같은 쪽의 다른 앵커를 제거한다.
        page = page_of(manual_chunk)
        ranked = [item for item in ranked if page_of(by_id[item["chunk_id"]]) != page]
        ranked.insert(0, {"chunk_id": manual_chunk["chunk_id"], "rank": None, "score": None,
                          "manual_table_match": True})
    # 두 PDF의 모델을 비교하는 질문은 문서마다 근거 자리를 남긴다(한쪽 PDF 근거가 통째로 빠지는 일 방지).
    ranked = balance_documents(ranked, by_id, documents, cfg["final_k"])
    ranked = balance_models(ranked, by_id, found["targets"], cfg["final_k"], int(cfg.get("model_balance_min", 0) or 0))
    if unified_docs and not mentions_brochure(question):
        ranked = _preserve_manual_ranking(ranked, by_id, cfg["final_k"])
    final = [dict(item) for item in ranked[:cfg["final_k"]]]
    single_model = found["targets"][0] if len(found["targets"]) == 1 else None
    procedure_model = single_model if _is_procedure_question(question) else None
    exact_values = set(EXACT_MANUAL_VALUE.findall(rewritten or question))
    asks_for_alternative = parts and re.search(r"안\s*(?:되|돼)면|불가하면|못하면|없으면", parts[-1])
    for rank, item in enumerate(final, 1):
        item["rank_before"] = item["rank"]
        item["rank"] = rank
        chunk = by_id[item["chunk_id"]]
        item["page_pdf"] = chunk["page_pdf"]
        item["page_pdf_end"] = chunk.get("page_pdf_end", chunk["page_pdf"])
        # 같은 쪽에서 함께 걸린 청크(원래 RRF 순위 순). 생성 근거를 쪽 단위로 넓힐 때 중심으로 쓴다.
        page = page_of(chunk)
        item["page_hits"] = hits.get(page, [item["chunk_id"]])
        if single_model and chunk.get("models_source") == "model_group" and chunk.get("chunk_type") == "text":
            variant = _same_page_model_variant(chunk, _page_index().pages[page], single_model)
            if variant is not None:
                item["context_anchor_id"] = variant["chunk_id"]
                item["page_hits"] = [cid for cid in item["page_hits"] if cid != item["chunk_id"]]
        if part_rankings and chunk.get("chunk_type") == "table_row":
            page_chunks = _page_index().pages[page]
            scoped = scoped_table_rows(page_chunks, item["page_hits"], found["targets"], question)
            if scoped:
                item["context_anchor_id"] = scoped[0]
                item["page_hits"] = scoped
                item["required_context_hits"] = min(3, len(scoped))
            else:
                named = named_table_rows(page_chunks, chunk, question)
                item["page_hits"] = list(dict.fromkeys(named + item["page_hits"]))
                item["required_context_hits"] = min(3, len(set(named) | {item["chunk_id"]}))
                if asks_for_alternative:
                    options = alternative_table_rows(page_chunks, chunk, question, found["targets"])
                    if options:
                        item["page_hits"] = list(dict.fromkeys(options + item["page_hits"]))
                        item["required_context_hits"] = len(set(options + named) | {item["chunk_id"]})
        if cfg.get("context_parallel_rows") and chunk.get("chunk_type") == "table_row":
            # 조건별로 나뉜 표(소제목만 다른 표)의 같은 이름 행을 앵커 바로 뒤에 두고, 원래 hit 수만큼은 그대로 남긴다(2026-11-26).
            anchor_id = item.get("context_anchor_id", item["chunk_id"])
            parallel = parallel_table_rows(_page_index().pages[page], by_id[anchor_id])
            if parallel:
                item["page_hits"] = list(dict.fromkeys([anchor_id, *parallel, *item["page_hits"]]))
                item["required_context_hits"] = (max(item.get("required_context_hits", 0),
                                                     int(cfg.get("context_hits_per_page", 3))) + len(parallel))
        if (procedure_model and chunk.get("chunk_type") == "text") or exact_values:
            page_chunks = _page_index().pages[page]
            procedure = _same_page_procedure(chunk, page_chunks, procedure_model) if procedure_model else None
            literal = _exact_value_chunk(page_chunks, exact_values, found["targets"]) if exact_values else None
            preferred = [cid for cid in (literal, procedure["chunk_id"] if procedure else None) if cid]
            if preferred:
                item["page_hits"] = list(dict.fromkeys(preferred + item["page_hits"]))
                anchor = item.get("context_anchor_id", item["chunk_id"])
                item["required_context_hits"] = max(item.get("required_context_hits", 0), len(set(preferred) | {anchor}))
        if drop:
            # 같은 쪽에서 더한 후보(표 행 이름 맞추기 등)에도 질문 모델이 없는 브로슈어 청크는 넣지 않는다(2026-11-26).
            item["page_hits"] = [cid for cid in item["page_hits"] if cid not in drop]
            if item.get("context_anchor_id") in drop:
                del item["context_anchor_id"]

    tail, tail_record = [], {}
    if tail_docs:
        # 꼬리 병합: 위 설명서 순위(final)는 그대로 두고 브로슈어만 찾은 쪽(tail_k 개까지)을 그 뒤에 붙인다.
        tail, tail_record = _brochure_tail(tail_docs, found["targets"], queries,
                                           (rewritten or question) if spec_weight > 0 else None, parts, weights,
                                           encode_once if vector_error is None else None, len(final))
    ranking = final + tail if tail else final
    trace.retrieval = {
        "retriever": "official_hybrid_openai+route" if documents else "official_hybrid_openai",
        "detected_models": found,
        "documents": documents,
        # 가이드·브로슈어 포함 검색일 때만 기록(꼬리 병합의 설명서 검색은 브로슈어를 끈 때와 같은 문서 목록이다)
        **({"search_documents": search_documents} if _use_companions() or unified_docs else {}),
        # 브로슈어로 보낸 질문만: 함께 찾은 브로슈어(내부 ID)와 질문 모델이 없어 뺀 브로슈어 청크 수(2026-11-26)
        **({"brochure_documents": unified_docs, "brochure_dropped": len(drop)} if unified_docs else {}),
        # 꼬리 병합으로 브로슈어를 따로 찾은 질문만: 위 두 키와 brochure_merge("tail")·brochure_tail_ids(붙인 순서)·
        # brochure_tail_pages(브로슈어만 찾아 걸린 쪽 수)·brochure_tail_candidates(채널별 순위와 fused)
        **tail_record,
        "query_rewrite": {"original": question, "rewritten": rewritten} if rewritten else None,
        "spec_intent": spec_intent,
        "spec_label_weight": spec_weight,
        "related_procedure_ids": [procedure["chunk_id"] for procedure in procedures],
        "alternative_scope_pair": scope_pair,
        "vector_fallback": vector_error is not None,
        # 질의 임베딩을 다시 부른 질문만(2026-11-27): 다시 부른 횟수. 시도마다 embedding_calls 에 한 줄씩 남는다.
        **({"vector_retries": retry_encode.retried} if retry_encode is not None and retry_encode.retried else {}),
        "max_chunks_per_page": cfg.get("max_chunks_per_page", 0),
        "candidates": rankings | {"fused": fused},
        "final_ranking": ranking,
        "final_context_ids": [item["chunk_id"] for item in ranking],
    }
    # 벡터 검색이 실패했고 보낼 근거가 하나도 없을 때만 오류로 끝낸다. 설명서 키워드 결과가 없어도 꼬리 병합으로 찾은
    # 브로슈어 근거가 있으면(ranking) 그것으로 이어 간다(2026-11-27, 그 전에는 설명서 목록 final 만 보았다).
    if not ranking and vector_error is not None:
        raise vector_error
    return ranking


def _contexts(final: list[dict], by_id: dict, targets: list[str] | tuple = ()) -> list[dict]:
    """생성 모델에 줄 근거. context_mode=page 이면 final 의 쪽마다 근거 1개(같은 쪽 행·안내문·각주를
    context_page_chars 글자까지), chunk 이면 예전처럼 청크 그대로. page 묶음의 공식 evidence는
    묶음에 포함된 원본 청크의 위치를 보존한다. targets(질문 모델)는 빠른 설정 가이드의 모델 묶음 고르기에만 쓴다.
    꼬리 병합(2026-11-26)으로 붙인 브로슈어 항목(brochure_tail)은 설명서 근거(브로슈어를 끈 때와 같은 묶음) 뒤에 같은
    방식으로 따로 묶어 붙인다(context_k 에 세지 않고, 상위 쪽 깊게 읽기 context_top_pages 는 쓰지 않는다)."""
    cfg = CONFIG["retrieval"]
    tail = [item for item in final if item.get("brochure_tail")]
    if tail:
        final = [item for item in final if not item.get("brochure_tail")]
    selected = final[:cfg["context_k"]]
    if cfg.get("context_mode", "chunk") == "page":
        options = dict(
            page_chars=cfg.get("context_page_chars", 800),
            max_hits_per_page=cfg.get("context_hits_per_page", 3),
            carry_scope_notes=cfg.get("context_carry_scope_notes", True),
            keep_hit_groups=cfg.get("context_keep_hit_groups", False),
            continuation_chars=int(cfg.get("context_continuation_chars", 0) or 0),
            top_pages=int(cfg.get("context_top_pages", 0) or 0),
            top_page_chars=int(cfg.get("context_top_page_chars", 0) or 0),
            variant_models=tuple(targets) if _use_companions() else (),
            # 질문 모델이 없는 브로슈어 청크는 브로슈어 쪽 채움에서도 뺀다(2026-11-26, 끄면 넘기지 않는다).
            **({"drop_ids": drop} if (drop := _brochure_drop_ids(tuple(targets))) else {}),
        )
        contexts = build_page_contexts_with_brochure_hits(
            [dict(item, chunk_id=item.get("context_anchor_id", item["chunk_id"])) for item in selected],
            by_id, _page_index(), minimum_hits=cfg.get("context_brochure_min_hits", 0), **options,
        )
        if tail:
            contexts += build_page_contexts_with_brochure_hits([dict(item) for item in tail], by_id, _page_index(),
                                            minimum_hits=cfg.get("context_brochure_min_hits", 0),
                                            **{**options, "top_pages": 0})
        return contexts
    return [by_id[item["chunk_id"]] for item in selected] + [by_id[item["chunk_id"]] for item in tail]


def _generation_context_count(question: str, contexts: list[dict], models: list[str]) -> int:
    """Preserve the full context for multiple models, requests, or weak initial scope."""
    count = len(contexts)
    if (len(models) != 1 or count <= 8 or _compound_parts(question)
            or COMPOUND_CONTEXT_HINT.search(question)):
        return count
    model = models[0]
    if not any(model in context.get("anchor_applicable_models", context.get("applicable_models") or ())
               for context in contexts[:3]):
        return count
    if _is_procedure_question(question):
        return min(10, count)
    return min(6 if _is_spec_question(question) else 8, count)


def _comparison_row_key(context: dict) -> tuple[str, tuple[str, ...]] | None:
    """두 매뉴얼에서 같은 사양 소절과 행 이름을 찾을 때 쓰는 키. 브로슈어 행은 칸이 모델 열이라 쓰지 않는다(2026-11-26)."""
    if context.get("chunk_type") != "table_row" or not _in_spec_section(context) or is_brochure(context):
        return None
    subsection = " ".join((context.get("subsection") or "").split()).removesuffix("참고").strip()
    cells = list((context.get("cells") or {}).values())
    labels = tuple(ROW_FOOTNOTE_MARKS.sub("", cell).strip() for cell in cells[:-1] if cell)
    return (subsection, labels) if subsection and labels else None


def _exclude_competing_spec_rows(question: str, model: str, contexts: list[dict], by_id: dict) -> list[dict]:
    """한 기능 아래 나열된 두 표 항목에 근거가 있으면 다른 소절의 동명 행을 제외한다."""
    question = " ".join(question.casefold().split())
    keyed = [(context, key) for context in contexts if (key := _comparison_row_key(context))]
    omitted = set()
    limited = None
    for source, (section, labels) in keyed:
        scope = section.removesuffix("사양").strip()
        if len(scope) < 2 or scope.casefold() not in question or len(labels) != 1:
            continue
        members = [by_id[cid] for cid in source.get("context_chunk_ids", ()) if cid in by_id]
        supported = {key for row in members if model in (row.get("applicable_models") or ())
                     and row.get("models_source") != "unresolved" and (key := _comparison_row_key(row))}
        if (section, labels) not in supported or len(supported) < 2:
            continue
        for other, (other_section, other_labels) in keyed:
            other_scope = other_section.removesuffix("사양").strip()
            if (section == other_section or len(other_labels) != 1 or other_labels == labels
                    or not other_scope or other_scope.casefold() in question
                    or (section, other_labels) not in supported):
                continue
            scope_text, left, right = map(re.escape, (scope.casefold(), labels[0].casefold(), other_labels[0].casefold()))
            connector = r"\s*(?:와|과|및|·|,|랑)\s*"
            pair = rf"\b{scope_text}\s+(?:{left}{connector}{right}|{right}{connector}{left})(?:은|는|을|를|이|가)?(?=\W|$)"
            if not re.search(pair, question):
                continue
            other_rows = [by_id[cid] for cid in other.get("context_chunk_ids", ()) if cid in by_id]
            if any(other_key != (other_section, other_labels) and " ".join(other_key[1]).casefold() in question
                   for row in other_rows if (other_key := _comparison_row_key(row))):
                continue
            limited = _family_limited_subtables() if limited is None else limited
            if not _outside_limited_subtable(source, model, limited):
                omitted.add(other["chunk_id"])
    return [context for context in contexts if context["chunk_id"] not in omitted]


REFER_SENTENCE = re.compile(r"[^.\n]*참조[^.\n]*")   # 근거 글의 '… 참조하십시오.' 문장


def _folded(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def _anchor_scope(context: dict) -> tuple[str | None, tuple[str, ...]]:
    """근거 묶음 중심 청크의 범위(출처, 적용 모델)."""
    return (context.get("anchor_models_source", context.get("models_source")),
            tuple(context.get("anchor_applicable_models", context.get("applicable_models")) or ()))


def _referenced_context(contexts: list[dict], selected: list[int], pool: set[int], models: list[str]) -> int | None:
    """고른 근거가 가리키는 후보 근거 하나(검색 순위 순, 2026-11-26 retrieval.context_follow_refs). 다음 둘 중 하나다.
    (가) 참조: 고른 근거의 '참조' 문장이 후보의 절 제목(공백 정리·소문자, 공백 뺀 4글자 이상)을 담고, 후보의 절 경로가
         두 단계 이상이다('문제 해결' 같은 장 이름 한 단계는 뺀다).
    (나) 상위 절: 후보가 고른 근거의 상위 절(절 경로가 그 앞부분)이고 원문 관련 모델 줄이 같은 문서의 질문 모델을 빼는데,
         고른 하위 근거 가운데 그 모델을 빼는 관련 모델 줄이 아직 없다(모델 묶음별 절차로는 보이지 않는 기능 범위)."""
    refs = [_folded(m[0]) for i in selected for m in REFER_SENTENCE.finditer(contexts[i].get("text") or "")]
    paths = [(i, tuple(contexts[i].get("section_path") or ())) for i in selected]
    targets = catalog()["targets"]
    for j in sorted(pool):
        context = contexts[j]
        title = _folded(context.get("section_title"))
        path = tuple(context.get("section_path") or ())
        if len(title.replace(" ", "")) >= 4 and len(path) >= 2 and any(title in ref for ref in refs):
            return j
        source, scope = _anchor_scope(context)
        below = [i for i, p in paths if path and len(p) > len(path) and p[:len(path)] == path]
        if source != "section_related_models" or not below:
            continue
        for model in models:
            if (model not in scope and targets.get(model) == context.get("document_id")
                    and not any(_anchor_scope(contexts[i])[0] == "section_related_models"
                                and model not in _anchor_scope(contexts[i])[1] for i in below)):
                return j
    return None


def _model_section_context(contexts: list[dict], pool: set[int], selected: list[int], model: str) -> int | None:
    """단일 모델 질문에서 고른 근거에 그 모델이 든 원문 관련 모델 절이나 모델 묶음 절차가 없으면, 상위 세 근거와 같은
    장(절 경로 앞 두 단계)에서 일부 모델 전용(관련 모델 줄이 같은 문서 모델 전부가 아님)이고 질문 모델이 든, 번호 단계
    둘 이상인 절 하나(검색 순위 순, 2026-11-26 retrieval.context_model_sections). 설정 메뉴 표 아래 절은 뺀다.
    pool 은 고를 수 있는 후보. 그 모델의 모델 묶음 절차가 이미 있으면 같은 장의 다른 기능·특수한 경우를 더하게 되므로 쓰지 않는다."""
    if any(_anchor_scope(contexts[i])[0] in ("section_related_models", "model_group")
           and model in _anchor_scope(contexts[i])[1] for i in selected):
        return None
    document = catalog()["targets"].get(model)
    family = {m for m, d in catalog()["targets"].items() if d == document}
    chapters = {tuple((context.get("section_path") or ())[:2]) for context in contexts[:3]}
    for j in sorted(pool):
        source, scope = _anchor_scope(contexts[j])
        chapter = tuple((contexts[j].get("section_path") or ())[:2])
        if (source == "section_related_models" and model in scope and not family <= set(scope)
                and len(chapter) == 2 and chapter in chapters
                and not under_settings_table(contexts[j].get("section_path"))
                and len(NUMBERED_STEP.findall(contexts[j].get("text") or "")) >= 2):
            return j
    return None


def _budget_fill_signals(question: str, contexts: list[dict]) -> tuple[list[set], list[set], set[int]]:
    """근거 고르기의 낱말 채움 신호: 근거마다 절 제목·글에 든 질문 토큰, 그리고 제목이 질문 토큰 둘 이상과 맞고
    같은 절이 다음 쪽 근거로 이어지는 근거(section_leads)."""
    terms = set(query_tokens(strip_models(question)))
    title_matches = [terms.intersection(tokenize(context.get("section_title", ""))) for context in contexts]
    body_matches = [terms.intersection(tokenize(context["text"])) for context in contexts]
    pages = {(context.get("document_id"), context.get("page_pdf")): context for context in contexts}
    section_leads = set()
    for i, context in enumerate(contexts):
        page = context.get("page_pdf")
        if not isinstance(page, int) or len(title_matches[i]) < 2:
            continue
        following = pages.get((context.get("document_id"), page + 1))
        section = context.get("section_path")
        if section and following and following.get("section_path") == section:
            section_leads.add(i)
    return title_matches, body_matches, section_leads


def _excludes_asked_models(context: dict, models: set[str], require_all: bool = False) -> bool:
    """근거 중심 청크의 적용 모델이 원문에 명시된 범위(EXPLICIT_MODEL_SOURCES)인데 질문 모델(models)을 하나도 담지 않는가
    (다른 모델 전용 절차·표). 문서 기본값·미확인 범위나 질문 모델이 없을 때는 거짓이다.
    require_all 이면(retrieval.context_budget_extra_scope: "all") 그 근거와 같은 설명서(제품군)에 속한 질문 모델 가운데
    하나라도 범위에서 빠지면 참이다(한 모델만 가리키는 절이 같은 설명서의 다른 질문 모델을 '미지원'으로 오해하게 하지
    않도록). 다른 설명서의 질문 모델은 보지 않는다(잉크젯·레이저를 함께 묻는 질문에서 한쪽 제품군 근거를 모두 빼지 않도록).
    같은 설명서의 질문 모델이 없으면 any 와 같이 판단한다."""
    source, scope = _anchor_scope(context)
    if not models or source not in EXPLICIT_MODEL_SOURCES:
        return False
    if require_all:
        document = primary_document(context.get("document_id"))
        same_family = {model for model in models if document_for(model) == document}
        if same_family:
            return not same_family.issubset(scope)
    return not models.intersection(scope)


def _budget_extra_indices(question: str, contexts: list[dict], selected: list[int],
                          models: list[str] | tuple = ()) -> list[int]:
    """근거 수 늘리기(2026-11-26, retrieval.context_budget_extra). 묻는 내용어(모델명 뺀 query_words, 두 글자 이상,
    같은 말은 한 번)가 context_budget_extra_min_words 개 이상인 긴 질문에서, 고른 근거(selected)가 한도 때문에 남긴 후보를
    낱말 채움과 같은 점수(아직 안 덮인 질문 토큰·맞는 토큰·제목 토큰·다음 쪽으로 이어지는 절·순위)로 이어서 골라
    context_budget_extra 개까지 돌려준다(고른 순서). 고른 근거는 빼거나 바꾸지 않는다. 0 이면 끔(빈 목록).
    제목과 본문 모두 질문 토큰과 겹치지 않으면 남은 자리를 채우지 않는다.
    중심 청크의 원문 명시 범위가 질문 모델(models)을 하나도 담지 않는 후보는 더하지 않고 다음 후보로 채운다
    (2026-11-26 검토 반영: 다른 모델 전용 절차·표가 엉뚱한 절차와 '모델 목록에 없음' 줄을 더하던 것)."""
    cfg = CONFIG["retrieval"]
    cap = int(cfg.get("context_budget_extra", 0) or 0)
    if cap <= 0:
        return []
    chosen, asked = set(selected), set(models)
    require_all = cfg.get("context_budget_extra_scope", "any") == "all"
    pool = [i for i in range(len(contexts))
            if i not in chosen and not _excludes_asked_models(contexts[i], asked, require_all)]
    if not pool:
        return []
    words = {word.casefold() for word in query_words(strip_models(question)) if len(word) >= 2}
    if len(words) < int(cfg.get("context_budget_extra_min_words", 12) or 0):
        return []
    title_matches, body_matches, section_leads = _budget_fill_signals(question, contexts)
    pool = [i for i in pool if title_matches[i] or body_matches[i]]
    covered = set().union(*(body_matches[i] for i in selected))
    added = []
    while pool and len(added) < cap:
        index = max(pool, key=lambda i: (
            2 * len(body_matches[i] - covered) + len(body_matches[i]) + 3 * len(title_matches[i])
            + 4 * (i in section_leads) - i / 2,
            -i,
        ))
        added.append(index)
        pool.remove(index)
        covered |= body_matches[index]
    return added


def _budget_context_indices_base(question: str, contexts: list[dict], models: list[str],
                            fill: list[int] | None = None) -> list[int]:
    """Keep the strongest retrieval results and fill remaining slots with question-matched pages.
    fill(빈 목록)을 주면 맨 끝의 낱말 채움이 고른 번호를 고른 순서대로 그 목록에 더한다(앞 세 근거·모델 근거·비교 짝·
    참조·모델 절은 넣지 않는다). 꼬리 병합의 tail_mode: replace 가 쓴다(2026-11-26). 돌려주는 값은 fill 과 상관없이 같다."""
    if len(models) != 1 or _compound_parts(question) or COMPOUND_CONTEXT_HINT.search(question):
        limit = 8
    elif _is_procedure_question(question):
        limit = 6
    else:
        limit = 4 if _is_spec_question(question) else 5
    count = len(contexts)
    if count <= limit:
        return list(range(count))

    title_matches, body_matches, section_leads = _budget_fill_signals(question, contexts)
    selected = list(range(min(3, limit)))
    pool = set(range(len(selected), count))
    for model in models:
        scoped = [i for i, context in enumerate(contexts)
                  if model in (context.get("anchor_applicable_models", context.get("applicable_models")) or ())]
        if scoped and not any(i in selected for i in scoped):
            selected.append(scoped[0])
            pool.remove(scoped[0])
        if len(selected) == limit:
            return sorted(selected)
    if len(documents_for(models)) > 1:
        keys = [_comparison_row_key(context) for context in contexts]
        preferred = {key for key in keys[:3] if key is not None}
        covered_tables = {(contexts[i].get("document_id"), keys[i]) for i in selected}
        peer = next((i for i, context in enumerate(contexts) if i in pool and keys[i] in preferred
                     and (context.get("document_id"), keys[i]) not in covered_tables
                     and set(models).intersection(context.get("anchor_applicable_models",
                                                              context.get("applicable_models")) or ())), None)
        if peer is not None:
            selected.append(peer)
            pool.remove(peer)
    # 2026-11-26: 고른 근거가 가리키는 절(context_follow_refs)과 질문 모델 전용 절(context_model_sections)을 하나씩까지
    # 낱말 채움 전에 채움 자리에 넣는다(한도는 그대로). 모델 전용 절은 앞의 것까지 고른 근거로 보고 찾는다.
    extra = []
    if CONFIG["retrieval"].get("context_follow_refs"):
        extra.append(_referenced_context(contexts, selected, pool, models))
    if CONFIG["retrieval"].get("context_model_sections") and len(models) == 1 and not _is_spec_question(question):
        chosen = selected + [index for index in extra if index is not None]
        extra.append(_model_section_context(contexts, {j for j in pool if title_matches[j]}, chosen, models[0]))
    for index in dict.fromkeys(index for index in extra if index is not None):
        if len(selected) < limit:
            selected.append(index)
            pool.remove(index)
    while len(selected) < limit:
        covered = set().union(*(body_matches[i] for i in selected))
        index = max(pool, key=lambda i: (
            2 * len(body_matches[i] - covered) + len(body_matches[i]) + 3 * len(title_matches[i])
            + 4 * (i in section_leads) - i / 2,
            -i,
        ))
        selected.append(index)
        pool.remove(index)
        if fill is not None:
            fill.append(index)
    return sorted(selected)


def _qsg_wired_cable_scope(question, candidate, model, terms):
    """Verify an unresolved QSG cable item against explicit source scope."""
    query = strip_models(question)

    if not (
        "유선" in query
        and "케이블" in query
        and re.search(r"네트워크|LAN|이더넷", query, re.I)
    ):
        return False

    family = document_for(model)

    if candidate.get("document_id") not in companion_documents().get(family, ()):
        return False

    decisions = []

    for raw in (candidate.get("text") or "").splitlines():
        line = raw.strip()

        if not line.startswith("•") or "케이블" not in line:
            continue

        if re.search(r"USB|무선", line, re.I):
            continue

        if not re.search(
            r"유선\s*네트워크|이더넷|10BASE-T|100BASE-TX",
            line, re.I
        ):
            continue

        if sum(word in line.casefold() for word in terms) < 2:
            continue

        # Explicit model list at the end of this particular item.
        suffix = re.search(r"\(([^()]*)\)\s*\.?$", line)

        model_pattern = r"(?:DCP|MFC|HL)-[A-Z]\d{3,4}[A-Z]+"

        if suffix and re.fullmatch(
            model_pattern + r"(?:\s*/\s*" + model_pattern + r")*",
            suffix.group(1),
            re.I
        ):
            found = detect_models(suffix.group(1))
            decisions.append(
                not found["unknown"] and model in found["targets"]
            )
            continue

        # Conditional scope must be confirmed by an authoritative LAN row.
        if re.search(r"유선\s*네트워크\s*모델만\s*해당", line):
            scopes = []

            for chunk in _main_chunks():
                if chunk.get("document_id") != family:
                    continue
                if chunk.get("chunk_type") != "table_row":
                    continue
                if chunk.get("models_source") != "table_cell_models":
                    continue

                for row in (chunk.get("text") or "").splitlines():
                    if not re.match(
                        r"^\s*LAN(?:\s*\([^)]*\))?\s*\|",
                        row, re.I
                    ):
                        continue
                    if not re.search(
                        r"10BASE-T|100BASE-TX|이더넷",
                        row, re.I
                    ):
                        continue

                    scopes.append(
                        set(chunk.get("applicable_models") or [])
                    )

            decisions.append(
                bool(scopes) and all(model in scope for scope in scopes)
            )
            continue

        decisions.append(False)

    return bool(decisions) and all(decisions)


def _budget_context_indices(question: str, contexts: list[dict], models: list[str],
                            fill: list[int] | None = None) -> list[int]:
    """Preserve an omitted QSG only when scope and relevance are confirmed."""
    selected = _budget_context_indices_base(
        question, contexts, models, fill
    )
    if not CONFIG["retrieval"].get("context_qsg_fourth_slot", False):
        return selected
    if len(contexts) < 4 or 3 in selected or len(models) != 1:
        return selected

    # Protect quoted message handling (PR #75) and brochure requests.
    if MENU_LABEL.findall(question) and MESSAGE_WORD.search(
        MENU_LABEL.sub(" ", question)
    ):
        return selected
    if mentions_brochure(question):
        return selected

    candidate = contexts[3]
    document = candidate.get("document_id", "")
    family = document_for(models[0])
    if "_qsg_" not in document or document not in companion_documents().get(family, ()):
        return selected

    source, scope = _anchor_scope(candidate)
    if source not in EXPLICIT_MODEL_SOURCES | {"document_default", "unresolved"}:
        return selected
    if models[0] not in scope:
        return selected
    if _excludes_asked_models(candidate, set(models), require_all=True):
        return selected

    # Require meaningful word overlap with the actual context body.
    generic = {'제품', '사용', '방법', '설정', '연결', '가능', '지원', '경우', '필요'}
    terms = {
        w.casefold()
        for w in query_words(strip_models(question))
        if len(w) >= 2
    } - generic
    body = {
        w.casefold()
        for w in query_words(strip_models(candidate.get("text") or ""))
    }
    if source == "unresolved":
        if not _qsg_wired_cable_scope(
            question, candidate, models[0], terms
        ):
            return selected
    elif len(terms & body) < 2:
        return selected

    # Do not displace previously selected additional evidence.
    before_extra = _budget_extra_indices(question, contexts, selected, models)
    if 3 in before_extra:
        return selected

    updated = sorted(selected + [3])
    after_extra = _budget_extra_indices(question, contexts, updated, models)
    if before_extra != after_extra:
        return selected

    return updated



# ---------------------------------------------------------------- 인용한 메시지 행의 쪽 자리 (2026-11-27)
# retrieval.context_message_row_slot. 질문이 화면 메시지를 대괄호로 그대로 옮겼는데('[문구] 메시지가 …') 그 행이 있는 쪽이
# 근거 후보에 있으면서도 낱말 채움 점수에 밀려 보내지지 않던 것을 고친다(noevA NT27-15). 검색 순위와 근거 고르기는 그대로
# 두고, 고르기가 끝난 뒤 낱말 채움 자리 하나를 그 쪽으로 바꾼다. 새 지시 문장은 없다.
MESSAGE_CELL = "오류 메시지"                           # 오류 메시지 표에서 문구가 적힌 칸의 이름
MESSAGE_WORD = re.compile(r"메시지|오류|에러")         # 대괄호 밖에 이 말이 있어야 메시지를 묻는 질문으로 본다
MESSAGE_PAIR = re.compile(r"\s*(.+?)\s*\((.+)\)\s*")   # 'Cannot Print (인쇄 불가)' 꼴(영문 (한글))


def _message_key(text: str) -> str:
    """메시지 문구를 견주는 꼴: 공백을 모두 빼고 소문자로 바꾸고 끝 마침표를 뗀다."""
    return "".join(text.split()).casefold().rstrip(".")


def _message_cell_keys(cell: str) -> set[str]:
    """'오류 메시지' 칸에 적힌 문구의 키(_message_key). 맨 바깥 대괄호 묶음마다(안쪽 대괄호는 문구에 든다) 문구 전체와,
    'A (B)' 꼴이면 A 와 B 를 따로 넣는다. 두 글자 미만은 뺀다."""
    phrases, depth, start = [], 0, 0
    for i, char in enumerate(cell):
        if char == "[":
            depth += 1
            if depth == 1:
                start = i + 1
        elif char == "]" and depth:
            depth -= 1
            if not depth:
                phrases.append(cell[start:i])
    keys = set()
    for phrase in phrases:
        pair = MESSAGE_PAIR.fullmatch(phrase)
        keys.update(map(_message_key, (phrase, *(pair.groups() if pair else ()))))
    return {key for key in keys if len(key) >= 2}


def _message_row_match(question: str, contexts: list[dict], models: list[str]) -> dict | None:
    """질문이 대괄호로 인용한 문구와 '오류 메시지' 칸의 문구가 정확히 같은 질문 모델의 표 행을 찾는다.
    다음을 모두 채울 때만 dict 를 돌려주고 아니면 None 이다(None 이면 요청은 지금과 같다).
    - 스위치가 켜져 있고 질문 모델이 있으며 근거가 모두 쪽 묶음이다(표 사실 경로와 청크 그대로 보내는 방식에는 쓰지 않는다).
    - 질문에 대괄호로 묶은 문구가 있고, 대괄호 밖 글에 '메시지'·'오류'·'에러'가 있다(메뉴·버튼 이름만 묶은 질문은 뺀다).
    - 그 문구(_message_key)가, 적용 모델이 원문에 명시되고(EXPLICIT_MODEL_SOURCES) 질문 모델이 그 안에 든 표 행의 문구
      키(_message_cell_keys, 두 글자 이상)와 정확히 같다. 부분 일치와 다른 모델에만 있는 문구는 쓰지 않는다.
    돌려주는 값: rows(일치 행. 인용한 문구 → 질문 모델 → 읽는 순서), pages(그 행의 쪽 가운데 자리를 보장하는 앞 2개),
    selected·replaced·continued(_message_row_indices 와 _message_row_chunks 가 채운다. trace 의 message_row_match).
    조회표는 캐시하지 않는다(_base_chunks 와 같은 이유). 인용 문구와 위 낱말이 있는 질문에서만 청크를 한 번 훑는다.
    알려진 한계: 메뉴·버튼 이름이 메시지 문구와 글자가 같으면(지금 자료에서 문구 2개) 메뉴를 묻는 질문에서도 움직인다."""
    if not CONFIG["retrieval"].get("context_message_row_slot") or not models:
        return None
    if not contexts or not all(context.get("context_chunk_ids") for context in contexts):
        return None
    phrases = list(dict.fromkeys(map(_message_key, MENU_LABEL.findall(question))))
    if not phrases or not MESSAGE_WORD.search(MENU_LABEL.sub(" ", question)):
        return None
    found = []
    for position, chunk in enumerate(_base_chunks()):
        cells = chunk.get("cells") or {}
        if (chunk.get("chunk_type") != "table_row" or MESSAGE_CELL not in cells
                or chunk.get("models_source") not in EXPLICIT_MODEL_SOURCES):
            continue
        asked = [n for n, model in enumerate(models) if model in (chunk.get("applicable_models") or ())]
        keys = _message_cell_keys(cells[MESSAGE_CELL] or "") if asked else ()
        quoted = [n for n, phrase in enumerate(phrases) if phrase in keys]
        if quoted:
            found.append((quoted[0], asked[0], position, chunk))
    if not found:
        return None
    rows = [chunk for *_, chunk in sorted(found, key=lambda item: item[:3])]
    return {"rows": rows, "pages": list(dict.fromkeys(page_of(row) for row in rows))[:2],
            "selected": [], "replaced": [], "continued": []}


def _message_row_indices(question: str, contexts: list[dict], models: list[str], fill: list[int] | None = None,
                         *, match: dict) -> list[int]:
    """근거 고르기(_budget_context_indices)가 끝난 뒤 일치 행의 쪽에 자리를 준다(match = _message_row_match 결과).
    일치 행의 쪽(match["pages"])이 근거 후보(contexts)에 있는데 고른 근거에 없으면, 낱말 채움이 가장 나중에 고른 근거부터
    그 수만큼 빼고 그 쪽을 넣는다. 앞 세 근거·모델 근거·비교 짝·참조·모델 절과 다른 일치 행의 쪽은 빼지 않고, 뺄 낱말 채움
    근거가 모자라면 나머지는 더한다. 그 쪽이 이미 고른 근거에 있거나 후보에 없으면 돌려주는 값은 근거 고르기 그대로다.
    모델을 둘 이상 묻는 질문은 빼지 않고 더하기만 한다(낱말 채움의 마지막 근거가 다른 질문 모델의 근거일 수 있다.
    2026-11-27 검토 때 만든 질문 531개 가운데 두 모델 질문 3개에서 자리를 내준 근거가 정답 쪽이었다, 오프라인 실측).
    돌려주는 번호는 근거 고르기와 같이 작은 번호부터다(보내는 순서 = 검색 순서).
    근거 수 늘리기(context_budget_extra)는 이 뒤에 고르므로, 긴 질문에서는 뺀 근거가 짧게 보내는 더한 근거로 다시 들어올 수
    있다(그때는 더한 근거의 마지막 것이 대신 빠진다).
    fill 에는 낱말 채움 번호를 넣되 뺀 번호와 일치 행의 쪽은 넣지 않는다(꼬리 병합 replace 가 같은 자리를 다시 빼거나
    낱말 채움이 고른 일치 행의 쪽을 빼지 않게).
    match 의 selected(넣은 근거)와 replaced(뺀 근거)에 그 근거의 중심 청크 ID 를 적는다."""
    picks: list[int] = []
    selected = _budget_context_indices(question, contexts, models, picks)
    missing = [i for i, context in enumerate(contexts) if i not in selected and page_of(context) in match["pages"]]
    free = [i for i in picks if page_of(contexts[i]) not in match["pages"]]
    replaced = free[len(free) - min(len(missing), len(free)):] if len(models) == 1 else []
    match["selected"] = [contexts[i]["chunk_id"] for i in missing]
    match["replaced"] = [contexts[i]["chunk_id"] for i in replaced]
    if fill is not None:
        fill.extend(i for i in free if i not in replaced)
    return sorted([*(i for i in selected if i not in replaced), *missing])


def _message_row_chunks(selected: list[dict], models: list[str], match: dict,
                        leaving: frozenset[int] | set[int] = frozenset()) -> dict[int, list[dict]]:
    """보낼 근거(selected, 보낼 순서)의 묶음에 넣을 청크({보낼 순서: [청크]}, match = _message_row_match 결과).
    - 일치 행의 쪽(match["pages"]) 묶음에는 그 쪽의 일치 행.
    - 일치 행이 다음 쪽으로 이어지고(continuing_row) 그 행에 든 질문 모델이 이어지는 행의 적용 모델에도 모두 있으면 그
      이어지는 행. 다음 쪽을 따로 보내지 않으면 일치 행의 쪽 묶음에(다음 쪽 이어짐으로), 따로 보내면 그 쪽 묶음에 둔다.
    leaving(보낼 순서 번호)은 이 뒤에 빠질 근거다(꼬리 병합 replace). 보내지 않는 근거로 보고 그 묶음에는 넣지 않는다.
    묶음에 두는 이어지는 행의 ID 를 match 의 continued 에 적는다(일치 행의 쪽을 보내지 않으면 적지 않는다)."""
    index = _page_index()
    numbers = {page_of(context): n for n, context in enumerate(selected) if n not in leaving}
    held: dict[int, list[dict]] = {}
    continued = []
    for row in match["rows"]:
        n = numbers.get(page_of(row)) if page_of(row) in match["pages"] else None
        if n is None:
            continue
        held.setdefault(n, []).append(row)
        following = continuing_row(row, index)
        asked = set(models).intersection(row.get("applicable_models") or ())
        if following is not None and asked <= set(following.get("applicable_models") or ()):
            held.setdefault(numbers.get(page_of(following), n), []).append(following)
            continued.append(following["chunk_id"])
    match["continued"] = continued
    return held


def _record_message_rows(trace: Trace, match: dict | None) -> None:
    """trace.retrieval 의 message_row_match(일치 행이 있는 질문에만 생긴다). 청크 ID 와 쪽만 적는다."""
    if match and trace.retrieval is not None:
        trace.retrieval["message_row_match"] = {**match, "rows": [row["chunk_id"] for row in match["rows"]],
                                                "pages": [list(page) for page in match["pages"]]}


def _brochure_safe_budget_indices(question: str, contexts: list[dict], models: list[str],
                                  match: dict | None = None) -> list[int]:
    """일반 질문의 설명서·가이드 근거를 먼저 선정하고 관련 브로슈어를 후순위로 추가한다.

    브로슈어가 생성 budget 상위 세 자리를 차지해 설명서 근거가 빠지는 회귀를 방지한다.
    브로슈어를 직접 요청한 질문은 원래 선택을 보존한다.
    선택 결과는 원본 contexts의 인덱스이므로 인용 번호 역변환은 유지된다.
    match(_message_row_match 결과, 2026-11-27)가 있으면 근거 고르기 뒤에 일치 행의 쪽 자리를 준다(_message_row_indices).
    """
    select = partial(_message_row_indices, match=match) if match else _budget_context_indices
    baseline = select(question, contexts, models)
    brochures = [i for i, c in enumerate(contexts) if is_brochure(c)]
    if not brochures or mentions_brochure(question):
        return baseline
    manual_positions = [i for i, c in enumerate(contexts) if not is_brochure(c)]
    if not manual_positions:
        return baseline
    manual_selected = select(question, [contexts[i] for i in manual_positions], models)
    chosen = [manual_positions[i] for i in manual_selected]
    cap = CONFIG["retrieval"].get("brochure_context_extra", 2)
    if not cap:
        return chosen
    title_matches, body_matches, _ = _budget_fill_signals(question, contexts)
    relevant = [i for i in brochures if title_matches[i] or body_matches[i]]
    distinct, seen_docs = [], set()
    for i in relevant:
        doc = contexts[i].get("document_id")
        if doc not in seen_docs:
            distinct.append(i)
            seen_docs.add(doc)
    extra = (distinct + [i for i in relevant if i not in distinct])[:cap]
    return [*chosen, *extra]


def _render_options(procedure: bool = False) -> RenderOptions:
    """보낼 근거 글의 표시 방식(retrieval.context_tag_runs·context_scope_source_names·context_table_cells·
    context_row_continuation·context_footnote_marks·context_footnote_chars·context_prereq_step). 모두 기본값이면
    DEFAULT_RENDER(지금과 같은 글자). procedure(절차 질문인가)가 참일 때만 context_prereq_step 을 쓴다."""
    cfg = CONFIG["retrieval"]
    return RenderOptions(tag_runs=cfg.get("context_tag_runs", "off"),
                         source_names=cfg.get("context_scope_source_names", True),
                         table_cells=cfg.get("context_table_cells", "text"),
                         row_continuation=cfg.get("context_row_continuation", False),
                         footnote_marks=cfg.get("context_footnote_marks", False),
                         footnote_chars=cfg.get("context_footnote_chars", 0),
                         prereq_step=bool(cfg.get("context_prereq_step", False)) and procedure)


def _sent_context_ids(number: int, context: dict) -> dict:
    """generation_context_chunk_ids 의 한 칸: 생성 호출에 보낸 근거 하나(number = 1부터 센 원래 근거 번호)의 청크 ID.
    근거 글의 표 행 뒤에 같은 쪽 다른 청크의 각주 줄을 더했으면(render_page_context 의 footnote_chunk_ids, 2026-11-26
    양성용 리뷰 P1) 그 출처도 보낸 근거이므로 chunk_ids 뒤에 넣고 footnote_chunk_ids 로 따로 적는다.
    더한 줄이 없으면 지금과 같은 기록이다."""
    notes = context.get("footnote_chunk_ids") or []
    if not notes:
        return {"context_number": number, "chunk_ids": context.get("context_chunk_ids", [context["chunk_id"]])}
    sent = context.get("context_chunk_ids") or [context["chunk_id"]]
    return {"context_number": number, "chunk_ids": list(dict.fromkeys([*sent, *notes])),
            "footnote_chunk_ids": list(notes)}


def _budget_selected(question: str, contexts: list[dict], indices: list[int], base_count: int,
                     models: list[str], match: dict | None = None, leaving: list[int] | tuple = ()) -> list[dict]:
    """budget 경로에서 고른 근거(contexts 의 indices, 앞의 base_count 개는 근거 고르기, 나머지는 근거 수 늘리기)를 보낼 모양으로
    만든다(줄이기·더하기·짧게 보내기·마지막 표시, 보낼 순서 그대로). 브로슈어 각주는 붙이지 않는다(부르는 쪽에서 마지막에).
    match(_message_row_match 결과, 2026-11-27)가 있으면 줄이기·더하기·짧게 보내기가 끝난 묶음에, 빠져 있는 일치 행과 다음
    쪽으로 이어지는 행만 넣는다(_message_row_chunks). 줄이기 앞에 넣지 않으므로 다른 청크는 끌 때와 같다(먼저 넣으면
    '질문과 맞는 청크 더하기'가 그 글자 수로 다른 행을 더 넣는다). leaving 은 부르는 쪽이 이 뒤에 뺄 번호(꼬리 병합
    replace)이고 그 묶음에는 넣지 않는다. match 가 None 이면 지금과 같다."""
    selected = [contexts[i] for i in indices]
    keep_full = int(CONFIG["retrieval"].get("context_prune_from_rank", 0) or 0)
    match_chars = int(CONFIG["retrieval"].get("context_match_chars", 0) or 0)
    # 더한 근거는 이 글자 수 안에서 중심 청크·범위 안내·질문과 맞는 청크만 짧게 보낸다(context_budget_extra_chars, 0 = 그대로).
    thin_chars = int(CONFIG["retrieval"].get("context_budget_extra_chars", 0) or 0) if len(indices) > base_count else 0
    procedure = _is_procedure_question(question)
    # 절차 질문의 첫 근거에서 모델 묶음 절차의 뒷부분을 이 글자 수까지 더한다(2026-11-26, context_group_tail_chars).
    tail_chars = int(CONFIG["retrieval"].get("context_group_tail_chars", 0) or 0) if procedure else 0
    if keep_full > 0 or match_chars > 0 or tail_chars > 0 or thin_chars > 0:
        # 상위 keep_full 개 근거는 그대로, 그 아래는 질문과 겹치는 청크만 남긴다(토큰 절약 실험).
        # match_chars > 0 이면 각 근거 쪽에서 빠져 있던, 질문과 맞는 청크를 그만큼 더 넣는다(정확도 실험).
        words = query_words(strip_models(question))
        by_id = _chunks()[1]
        index = _page_index()
        # 질문이 대괄호·따옴표로 묶은 이름은 조사를 떼지 않고 통째로 맞춘다(2026-11-26, context_match_literals).
        literals = quoted_terms(strip_models(question)) if CONFIG["retrieval"].get("context_match_literals") else ()
        tiebreak = CONFIG["retrieval"].get("context_match_tiebreak", "position")

        def extras(context: dict, n: int) -> list[dict]:
            if is_brochure(context):   # 브로슈어 쪽은 더 채우지 않는다(다른 모델 열 행이 들어오지 않게, 각주는 아래에서)
                return []
            found = (matching_page_chunks(context, index, words, match_chars, literals, tiebreak)
                     if match_chars > 0 else [])
            if n == 0 and tail_chars > 0:   # 첫 근거에만, 질문과 맞는 청크와 겹치지 않게
                seen = {c["chunk_id"] for c in found}
                found += [c for c in group_tail_chunks(context, index, models, tail_chars)
                          if c["chunk_id"] not in seen]
            return found
        selected = [trim_page_context(c, by_id, words, thin_chars) if thin_chars > 0 and n >= base_count else
                    prune_page_context(c, by_id, words, extra=extras(c, n), prune=keep_full > 0 and n >= keep_full)
                    for n, c in enumerate(selected)]
    if match:
        held = _message_row_chunks(selected, models, match, {n for n, i in enumerate(indices) if i in leaving})
        selected = [add_context_chunks(c, _chunks()[1], _page_index(), held.get(n, ())) for n, c in enumerate(selected)]
    render = _render_options(procedure)
    procedure_chars = CONFIG["retrieval"].get("context_same_page_procedure_chars", 0)
    if procedure_chars > 0 and procedure and len(models) == 1:
        selected = supplement_same_page_procedure(
            selected, _chunks()[1], _page_index(), models[0], procedure_chars, render)
    if render != DEFAULT_RENDER:
        # 토큰 절약 A안·표 칸(2026-11-26): 고르기·줄이기가 끝난 근거의 표시와 표 행 줄만 다시 쓴다
        # (보내는 청크·순서는 그대로. 같은 쪽 다른 청크에서 더한 각주 줄의 출처만 footnote_chunk_ids·인용 뒤에 붙는다).
        by_id = _chunks()[1]
        selected = [render_page_context(c, by_id, render, _page_index()) for c in selected]
    return selected


def _brochure_tail_start(contexts: list[dict]) -> int | None:
    """꼬리 병합(search.merge: tail, 2026-11-26)으로 붙인 브로슈어 근거가 시작하는 번호(0부터). 브로슈어를 껐거나
    merge: unified 이거나 끝에 브로슈어 근거가 없으면 None 이다(그때 생성은 지금과 같다). 꼬리 병합에서 설명서 검색은
    브로슈어 색인을 쓰지 않으므로 근거 목록의 브로슈어 근거는 모두 끝에 붙인 것이다."""
    if not _use_brochures() or search_settings()["merge"] != "tail":
        return None
    start = len(contexts)
    while start and is_brochure(contexts[start - 1]):
        start -= 1
    return start if start < len(contexts) else None


def _brochure_tail_picks(question: str, contexts: list[dict]) -> tuple[list[int], list[int]]:
    """꼬리 병합에서 생성에 보낼 브로슈어 근거(contexts = 붙인 브로슈어 근거만, 검색 순서). 앞에서부터 질문 토큰을
    tail_min_words 개 이상 담은 근거를 tail_contexts 개까지 고른다. 질문 토큰은 낱말 채움(_budget_fill_signals)과 같이
    모델명을 뺀 질문의 query_tokens 이고, 근거의 절 제목·글 토큰과 맞춘다. 브로슈어를 가리키는 말(search.question_terms,
    질문에 있을 때)의 토큰과 브로슈어 범위 표시 줄(BROCHURE_TAG_HEAD)은 모든 브로슈어 근거에 맞으므로 세지 않는다.
    돌려주는 값: (고른 번호, 토큰이 모자라 건너뛴 번호). 번호는 contexts 안의 0부터다."""
    settings = search_settings()
    cap, need = settings["tail_contexts"], settings["tail_min_words"]
    terms = set(query_tokens(strip_models(question)))
    folded = (question or "").casefold()
    for term in settings["question_terms"]:
        if term.casefold() in folded:
            terms -= set(tokenize(term))
    picks, skipped = [], []
    for j, context in enumerate(contexts):
        if len(picks) >= cap:
            break
        text = "\n".join(line for line in (context.get("text") or "").split("\n")
                         if not line.startswith(BROCHURE_TAG_HEAD))
        matched = terms.intersection(tokenize(context.get("section_title") or "")) | terms.intersection(tokenize(text))
        (picks if len(matched) >= need else skipped).append(j)
    return picks, skipped


def _brochure_send_contexts(items: list[dict], models: list[str]) -> list[dict]:
    """브로슈어 근거를 생성에 보내기 직전의 마지막 손질(브로슈어를 켰을 때만 부른다).
    1. 각주 붙이기(attach_brochure_notes, 2026-11-26): 행이 가리키는 다른 쪽 각주 글을 붙인다.
    2. 질문 모델 칸만 남기기(search.asked_model_cells, 2026-11-27): 표 행에서 질문 모델이 없는 모델 칸을 뺀다
       (keep_asked_model_cells). 청크·인용 ID 는 그대로다.
    바뀐 것이 없으면 items 를 그대로(같은 목록) 돌려준다."""
    noted = attach_brochure_notes(items, _chunks()[1], _brochure_drop_ids(tuple(models)))
    return keep_asked_model_cells(noted, models) if search_settings()["asked_model_cells"] else noted


def _record_country_scope_masking(result: dict, numbers: list[int], selected: list[dict], trace: Trace,
                                  by_id: dict | None = None) -> None:
    """Translate generator-local context numbers and record uniquely matched original rows."""
    local = result.pop("country_scope_masked_evidence", [])
    local_rows = result.pop("country_scope_masked_rows", {})
    masked = [i for i in local if type(i) is int and 1 <= i <= len(numbers)]
    if not masked:
        return
    result["country_scope_masked_evidence"] = [numbers[i - 1] + 1 for i in masked]
    mapped_rows = {numbers[i - 1] + 1: local_rows[i] for i in masked if local_rows.get(i)}
    if mapped_rows:
        result["country_scope_masked_rows"] = mapped_rows
    if trace.retrieval is not None:
        if by_id is None:
            by_id = _chunks()[1] if mapped_rows else {}
        entries = []
        for i in masked:
            lines = local_rows.get(i, [])
            ids = masked_chunk_ids(selected[i - 1], lines, by_id) if lines else []
            entries.append({
                "context_number": numbers[i - 1] + 1,
                "anchor_chunk_id": selected[i - 1].get("chunk_id"),
                "masked_chunk_ids": ids,
                "unresolved_row_count": len(lines) - len(ids),
                "reason": "country_model_value_masked",
            })
        trace.retrieval.setdefault("country_scope_filter", []).append(entries)


def _generate_with_brochure_tail(question: str, contexts: list[dict], start: int, models: list[str],
                                 trace: Trace) -> dict:
    """꼬리 병합(search.merge: tail, 2026-11-26)의 생성. contexts[:start] 는 설명서·가이드 근거(브로슈어를 끈 때와 같은
    묶음), contexts[start:] 는 브로슈어만 찾은 근거(검색 순서)다.
    - 설명서 근거는 끈 때와 똑같이 고르고 만든다(budget: 근거 고르기·근거 수 늘리기·줄이기·더하기·표시. adaptive: 같은
      앞부분, 다시 보낼 때는 전부. 그 밖: 전부).
    - 브로슈어 근거는 _brochure_tail_picks 가 고른 것(tail_contexts 개까지, tail_min_words)만 표시만 다시 써서(budget 의
      마지막 표시) 설명서 근거 뒤에 둔다. 줄이기·더하기·짧게 보내기는 하지 않고, 각주(attach_brochure_notes)는 마지막에 붙인다.
    - budget + tail_mode=replace: 보낼 브로슈어 근거 수만큼, 낱말 채움이 가장 나중에 고른 설명서 근거부터 뺀다(앞 세 근거·
      모델 근거·비교 짝·참조·모델 절·근거 수 늘리기로 고른 근거는 빼지 않는다). 뺄 낱말 채움 근거가 모자라면 나머지는 더한다.
      tail_mode=append 와 다른 profile 은 늘 더한다.
    보낸 근거의 번호는 contexts 안의 원래 번호다(used_evidence·generation_context_chunk_ids·sent_contexts)."""
    generator = _generator()
    profile = CONFIG["generation"].get("context_profile")
    settings = search_settings()
    manual, brochures = contexts[:start], contexts[start:]
    picks, skipped = _brochure_tail_picks(question, brochures)
    by_id = _chunks()[1]

    def record(numbers: list[int], replaced: list[int]) -> None:
        if trace.retrieval is not None:
            trace.retrieval["brochure_tail_selection"] = {
                "mode": settings["tail_mode"] if profile == "budget" else "append",
                "sent": [n + 1 for n in numbers if n >= start],
                "skipped_min_words": [start + j + 1 for j in skipped],
                "replaced": [i + 1 for i in replaced],
            }

    def finish(result: dict, numbers: list[int], sent: list[dict]) -> dict:
        _record_country_scope_masking(result, numbers, sent, trace, by_id)
        result["used_evidence"] = [numbers[i - 1] + 1 for i in result["used_evidence"]]
        result["sent_contexts"] = {n + 1: context for n, context in zip(numbers, sent)}
        return result

    if profile == "budget":
        fill: list[int] = []
        # 인용한 메시지 행의 쪽 자리(2026-11-27, context_message_row_slot). 일치 행이 없으면 None 이고 아래는 지금과 같다.
        match = _message_row_match(question, manual, models)
        indices = (_message_row_indices(question, manual, models, fill, match=match) if match
                   else _budget_context_indices(question, manual, models, fill))
        base_count = len(indices)
        indices = indices + _budget_extra_indices(question, manual, indices, models)
        replaced = fill[len(fill) - min(len(picks), len(fill)):] if settings["tail_mode"] == "replace" else []
        selected = _budget_selected(question, manual, indices, base_count, models, match, replaced)
        if replaced:
            kept = [(i, c) for i, c in zip(indices, selected) if i not in replaced]
            indices, selected = [i for i, _ in kept], [c for _, c in kept]
        render = _render_options(_is_procedure_question(question))
        added = [brochures[j] for j in picks]
        if render != DEFAULT_RENDER:
            added = [render_page_context(c, by_id, render, _page_index()) for c in added]
        numbers = indices + [start + j for j in picks]
        selected = _brochure_send_contexts(selected + added, models)
        record(numbers, replaced)
        _record_message_rows(trace, match)
        if trace.retrieval is not None:
            trace.retrieval.setdefault("generation_context_chunk_ids", []).append(
                [_sent_context_ids(n + 1, c) for n, c in zip(numbers, selected)])
        return finish(generator.generate(question, selected, models, trace), numbers, selected)

    def send(count: int) -> dict:
        numbers = list(range(count)) + [start + j for j in picks]
        noted = _brochure_send_contexts([contexts[n] for n in numbers], models)
        return finish(generator.generate(question, noted, models, trace), numbers, noted)

    record(list(range(len(manual))) + [start + j for j in picks], [])
    if profile != "adaptive":
        return send(len(manual))
    count = _generation_context_count(question, manual, models)
    result = send(count)
    if count < len(manual) and (
        result.get("status") != "answered" or result.get("unavailable_items")
        or result.get("issues") or not result.get("used_evidence")
    ):
        return send(len(manual))
    return result


def _generate_grounded(question: str, contexts: list[dict], models: list[str], trace: Trace) -> dict:
    generator = _generator()
    profile = CONFIG["generation"].get("context_profile")
    tail_start = _brochure_tail_start(contexts)
    if tail_start is not None:
        # 꼬리 병합(2026-11-26): 설명서 근거는 아래와 같이 고르고, 고른 브로슈어 근거를 그 뒤에 둔다.
        return _generate_with_brochure_tail(question, contexts, tail_start, models, trace)
    if profile == "budget":
        # 인용한 메시지 행의 쪽 자리(2026-11-27, context_message_row_slot). 일치 행이 없으면 None 이고 아래는 지금과 같다.
        match = _message_row_match(question, contexts, models)
        indices = _brochure_safe_budget_indices(question, contexts, models, match)
        # 근거 수 늘리기(2026-11-26, context_budget_extra): 긴 질문이면 한도 때문에 남긴 후보를 낱말 채움 순서로 몇 개 더
        # 보낸다(질문 모델을 빼는 원문 명시 범위의 후보는 건너뜀). 고른 근거는 번호·순서 그대로 두고 그 뒤에 붙인다.
        # 끄면(0) 빈 목록이다.
        base_count = len(indices)
        indices = indices + _budget_extra_indices(question, contexts, indices, models)
        selected = _budget_selected(question, contexts, indices, base_count, models, match)
        _record_message_rows(trace, match)
        if _use_brochures():
            # 브로슈어 각주(2026-11-26): 마지막 표시 뒤에 행이 가리키는 각주 글을 붙인다(보낸 근거 기록·인용에도 들어간다).
            selected = _brochure_send_contexts(selected, models)
        if trace.retrieval is not None:
            # 생성 호출에 실제로 보낸 근거의 청크 ID(줄이기·더하기 뒤). 원래 묶음은 context_chunk_ids 에 남는다.
            # 표 행 뒤에 같은 쪽 다른 청크의 각주 줄을 더한 근거는 그 출처 청크도 넣는다(_sent_context_ids).
            trace.retrieval.setdefault("generation_context_chunk_ids", []).append(
                [_sent_context_ids(i + 1, c) for i, c in zip(indices, selected)])
        result = generator.generate(question, selected, models, trace)
        _record_country_scope_masking(result, indices, selected, trace)
        result["used_evidence"] = [indices[i - 1] + 1 for i in result["used_evidence"]]
        result["sent_contexts"] = {index + 1: context for index, context in zip(indices, selected)}
        return result

    def send(items: list[dict]) -> dict:
        # 브로슈어 각주(2026-11-26)를 붙였으면 인용이 붙인 묶음에서 나오도록 sent_contexts 로 돌려준다(끄면 그대로 보낸다).
        noted = _brochure_send_contexts(items, models) if _use_brochures() else items
        result = generator.generate(question, noted, models, trace)
        if noted is not items:
            result["sent_contexts"] = dict(enumerate(noted, 1))
        return result

    if profile != "adaptive":
        return send(contexts)
    count = _generation_context_count(question, contexts, models)
    result = send(contexts[:count])
    if count < len(contexts) and (
        result.get("status") != "answered" or result.get("unavailable_items")
        or result.get("issues") or not result.get("used_evidence")
    ):
        # A prefix keeps evidence numbering consistent. Both calls share the request budget and trace.
        return send(contexts)
    return result


def _asks_for_current_router_password(question: str) -> bool:
    """현재 공유기 설정의 실제 값을 묻는 단일 요청만 정적 매뉴얼 범위 밖으로 처리한다."""
    return bool(ROUTER_PASSWORD.search(question) and re.search(r"현재|지금|실제", question)
                and re.search(r"값|무엇|뭐", question) and not PASSWORD_GUIDANCE.search(question)
                and not re.search(r"[?？]\s*\S", question) and not _compound_parts(question))


def _asks_for_current_device_ip(question: str) -> bool:
    """매뉴얼에 없는 현재 주소값만 요구하는 질문을 구별한다."""
    return bool(IP_VALUE_REQUEST.search(question) and LIVE_SETTING.search(question)
                and not IP_MANUAL_REQUEST.search(question) and not _compound_parts(question))


def _evidence_first(final: list[dict], citations: list[dict], by_id: dict) -> list[dict]:
    """답에 실제로 쓴 근거 쪽을 검색 순위 맨 앞으로 올린다(생성 모델이 고른 근거 = 재정렬 신호).
    인용 순서를 지키고, 순위에 없던 인용 청크(같은 쪽 행·앞쪽 범위 안내)는 그 자리에 넣는다. 나머지는 원래 순서."""
    cited_pages, cited_ids = [], []
    for citation in citations:
        chunk = by_id.get(citation["chunk_id"])
        if chunk is None:
            continue
        page = page_of(chunk)
        if page not in cited_pages:
            cited_pages.append(page)
            cited_ids.append(citation["chunk_id"])
    head = []
    for page, cited_id in zip(cited_pages, cited_ids):
        match = next((item for item in final if page_of(by_id[item["chunk_id"]]) == page), None)
        head.append(match or {"chunk_id": cited_id, "rank": None, "score": None, "cited_only": True})
    head_ids = {item["chunk_id"] for item in head}
    reordered = head + [item for item in final if item["chunk_id"] not in head_ids]
    for rank, item in enumerate(reordered, 1):
        item.setdefault("rank_before", item.get("rank"))
        item["rank"] = rank
    return reordered


def answer(question: dict, trace: Trace) -> dict:
    text = question["question"]
    found = detect_models(text)
    multiple_requests = bool(_compound_parts(text) or re.search(r"[?？]\s*\S", text))
    # 대상 10개 모델이 하나도 없고, 범위 밖 모델(표지에만 있음) 또는 두 PDF 어디에도 없는 모델명만 있으면
    # 다른 모델의 근거로 답하지 않도록 검색 없이 거부한다. 모델명이 아예 없는 질문은 두 PDF 전체를 검색한다.
    refusal = ""
    if not multiple_requests and not found["targets"] and (found["out_of_scope"] or found["unknown"]):
        refusal = "요청한 제품은 이번 평가 대상 10개 모델에 포함되지 않습니다."
    elif _asks_for_current_router_password(text):
        refusal = "현재 공유기에 설정된 실제 무선 비밀번호는 제공된 설명서에서 확인할 수 없습니다."
    elif _asks_for_current_device_ip(text):
        refusal = "기기에 현재 할당된 실제 IP 주소는 제공된 설명서에서 확인할 수 없습니다."
    if refusal:
        generated = _generator().generate(text, [], found["targets"], trace)
        return {
            "status": "no_evidence",
            "answer": refusal,
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    fact = partial_fact = None
    remaining_question = text
    # 질문이 브로슈어·카탈로그를 지정하면(브로슈어 켬) 코드가 설명서에서 찾아 쓰는 답(표 사실·표 직답·표 값 되살리기)을
    # 쓰지 않는다. 답은 질문이 지정한 출처(브로슈어)에서 생성 모델이 고른다(docs/data_contract.md §2.2, 2026-11-26).
    brochure_requested = _use_brochures() and mentions_brochure(text)
    if (CONFIG["retrieval"].get("structured_spec_context") and len(found["targets"]) in {1, 2}
            and not (found["unknown"] or found["out_of_scope"]) and not brochure_requested):
        try:
            chunks = _base_chunks()
            if len(found["targets"]) == 2:
                fact = find_manual_comparison(text, found["targets"], chunks)
            else:
                model = found["targets"][0]
                fact = find_manual_fact(text, model, chunks)
                if fact is None:
                    parts = _compound_parts(text)
                    for index, part in enumerate(parts):
                        partial_fact = find_manual_fact(part, model, chunks)
                        if partial_fact is not None:
                            remaining_question = "? ".join(parts[:index] + parts[index + 1:]) + "?"
                            break
        except FileNotFoundError as exc:
            raise RetrievalError(str(exc)) from exc
    lookup = fact or partial_fact
    final = retrieve(text, found, trace, manual_chunk=lookup.chunk) if lookup else retrieve(text, found, trace)
    if not final:
        generated = _generator().generate(text, [], found["targets"], trace)
        return {
            "status": "no_evidence",
            "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    _, by_id = _chunks()
    contexts = [{**fact.chunk, "prepared_answer": fact.answer}] if fact else _contexts(final, by_id, found["targets"])
    if not lookup and len(found["targets"]) == 1 and CONFIG["generation"].get("context_profile") == "budget":
        contexts = _exclude_competing_spec_rows(text, found["targets"][0], contexts, by_id)
    partial_index = None
    if partial_fact:
        source_id = partial_fact.chunk["chunk_id"]
        partial_index = next((index for index, context in enumerate(contexts, 1)
                              if source_id in context.get("citation_chunk_ids", [context["chunk_id"]])), None)
    if trace.retrieval is not None:
        trace.retrieval["final_context_ids"] = [c["chunk_id"] for c in contexts]
        trace.retrieval["context_chunk_ids"] = [c.get("context_chunk_ids", [c["chunk_id"]]) for c in contexts]
        trace.retrieval["citation_chunk_ids"] = [c.get("citation_chunk_ids", [c["chunk_id"]]) for c in contexts]
        trace.retrieval["answer_route"] = ("manual_fact" if fact else "partial_manual_fact" if partial_index else "rag")
    row_first = None
    if (CONFIG["generation"].get("spec_row_first") and not fact and partial_index is None
            and len(found["targets"]) == 1 and not multiple_requests
            and not (found["unknown"] or found["out_of_scope"]) and not brochure_requested):
        row_first = _spec_row_match(text, found["targets"][0], contexts)
    generated = None
    if row_first is not None:
        # 표 직답 우선(2026-11-25 토큰 절약 실험, FrugalGPT 의 '싼 방법 먼저'): 사양표 한 행이 질문과
        # 양방향으로 정확히 맞으면 그 행 하나와 초안만 짧은 확인 호출로 보낸다. 생성 모델이 초안을 확인하지
        # 않으면 일반 경로로 넘어간다(그때는 호출 1회가 더 든다).
        _, label, value, notes, row_chunk = row_first
        model = found["targets"][0]
        draft = " ".join([f"{model}의 {label} 항목은 {value}입니다.", *notes])
        row_id = row_chunk["chunk_id"]
        render = _render_options()
        # 표 칸 스위치(2026-11-26)가 켜져 있으면 확인 호출에 보내는 행 줄도 같은 방식으로 쓴다. 그 글에 같은 쪽 다른
        # 청크의 각주 줄을 더했으면(context_footnote_chars) 그 출처 청크(footnote_ids)도 보낸 근거이므로 행 다음 보조
        # 인용과 이 경로의 기록에 넣는다(2026-11-26 양성용 리뷰 P1). 생성 모델이 읽는 글·context_chunk_ids 는 그대로다.
        row_text, footnote_ids = (table_row_text_with_sources(row_chunk, _page_index(), render)
                                  if rewrites_rows(render) else (None, []))
        row_context = {**row_chunk, "prepared_answer": draft,
                       "context_chunk_ids": [row_id], "citation_chunk_ids": [row_id, *footnote_ids]}
        if footnote_ids:
            row_context["footnote_chunk_ids"] = footnote_ids
        prompt_row = {**row_context, "text": row_text} if rewrites_rows(render) else row_context
        checked = _generator().generate(text, [prompt_row], found["targets"], trace)
        if checked["status"] == "answered" and checked["used_evidence"] == [1]:
            generated = {**checked, "issues": [*checked.get("issues", []), "spec_row_first"]}
            contexts = [row_context]
            if trace.retrieval is not None:
                trace.retrieval["answer_route"] = "spec_row_first"
                trace.retrieval["final_context_ids"] = [row_id]
                trace.retrieval["context_chunk_ids"] = [[row_id, *footnote_ids]]
                trace.retrieval["citation_chunk_ids"] = [[row_id, *footnote_ids]]
    if generated is None:
        generated = _generate_grounded(
            remaining_question if partial_index else text, contexts, found["targets"], trace,
        )
    restored_spec_chunk = None
    if fact:
        if generated["status"] != "answered" or generated["answer"] != fact.answer or generated["used_evidence"] != [1]:
            generated.update(
                status="answered", answer=fact.answer, used_evidence=[1],
                issues=[*generated.get("issues", []), "manual_fact_restored"],
            )
    elif partial_index is not None:
        other_answers = ([generated["answer"]] if generated["status"] == "answered"
                         else generated.get("unavailable_items") or [generated["answer"]])
        used = generated["used_evidence"] if generated["status"] == "answered" else []
        generated.update(
            status="answered", answer="\n".join([partial_fact.answer, *other_answers]),
            used_evidence=list(dict.fromkeys([partial_index, *used])),
        )
    elif len(found["targets"]) == 1 and not multiple_requests and generated.get("item_count", 1) == 1:
        model = found["targets"][0]
        exclusion = supported_scope_exclusion(strip_models(text), model, contexts)
        if exclusion is not None:
            number, label = exclusion
            generated.update(
                status="answered",
                answer=f"{model} 모델은 {label} 기능의 적용 대상 목록에 없어 해당 기능을 지원하지 않습니다.",
                used_evidence=[number],
                issues=[*generated.get("issues", []), "explicit_scope_exclusion"],
            )
        if (generated["status"] == "no_evidence" and not (found["unknown"] or found["out_of_scope"])
                and not brochure_requested):
            literal = _direct_specification(text, model, contexts)
            if literal:
                number, label, value = literal
                generated.update(
                    status="answered",
                    answer=f"{model} 사양의 {label} 항목은 {value}입니다.",
                    used_evidence=[number],
                    issues=[*generated.get("issues", []), "direct_specification_restored"],
                )
            elif (row := _refused_spec_row(text, model, contexts)) is not None:
                number, label, value, notes, row_id = row
                restored_spec_chunk = by_id[row_id]
                if trace.retrieval is not None:
                    trace.retrieval["restored_spec_chunk_id"] = row_id
                generated.update(
                    status="answered",
                    answer=" ".join([f"{model}의 {label} 항목은 {value}입니다.", *notes]),
                    used_evidence=[number],
                    issues=[*generated.get("issues", []), "spec_row_restored"],
                )
    sent = generated.pop("sent_contexts", None)
    citations = []
    if generated["status"] == "answered":
        cited_from = citation_contexts(contexts, sent, generated.get("issues"))
        if partial_index is not None:   # 코드가 찾은 부분 답의 근거는 원래 묶음 그대로
            cited_from = [*cited_from[:partial_index - 1], contexts[partial_index - 1], *cited_from[partial_index:]]
        used = _complete_alternative_citation(
            cited_from, generated["used_evidence"], generated["answer"],
            (trace.retrieval or {}).get("alternative_scope_pair") or {},
        )
        anchors, supplementary = [], []
        for index in used:
            context = restored_spec_chunk if restored_spec_chunk is not None else cited_from[index - 1]
            excluded_ids = set()
            if (
                CONFIG["generation"].get("context_profile") == "budget"
                and CONFIG["generation"].get("budget_prompt", {}).get("country_scope_filter")
                and index in generated.get("country_scope_masked_rows", {})
                and sent and index in sent
                and fact is None and partial_index is None
                and restored_spec_chunk is None
                and not CODE_RESCUE_ISSUES.intersection(generated.get("issues") or ())
            ):
                excluded_ids = masked_citation_ids(
                    text, context, found["targets"], by_id,
                    masked_lines=generated["country_scope_masked_rows"][index],
                )
                if excluded_ids and trace.retrieval is not None:
                    trace.retrieval.setdefault("country_scope_excluded_citations", []).append({
                        "context_number": index, "chunk_ids": sorted(excluded_ids),
                    })
            for citation in _citations_for_context(context, by_id):
                if citation["chunk_id"] in excluded_ids:
                    continue
                if citation["chunk_id"] == context["chunk_id"]:
                    anchors.append(citation)
                else:
                    supplementary.append(citation)

        # 공식 API의 최대 5페이지 제한에서 주요 근거를 먼저 보호한다.
        # 보조 근거도 원본 청크 추적을 위해 내부 인용에 보존한다.
        citations = list({
            citation["chunk_id"]: citation
            for citation in [*anchors, *supplementary]
        }.values())
        if CONFIG.get("grounding", {}).get("check"):   # 1단계: 답과 인용은 그대로 두고 표시만 남긴다(grounding.py)
            cited_texts = [by_id[c["chunk_id"]].get("text") or "" for c in citations if c["chunk_id"] in by_id]
            read_texts = [(restored_spec_chunk or context).get("text") or "" for context in cited_from]
            generated["issues"] = [*generated.get("issues", []),
                                   *check_grounding(generated["answer"], text, cited_texts, read_texts)]
        if CONFIG["retrieval"].get("evidence_first_ranking") and trace.retrieval:
            trace.retrieval["final_ranking"] = _evidence_first(
                trace.retrieval.get("final_ranking") or [], citations, by_id
            )
    return {
        "status": generated["status"],
        "answer": generated["answer"],
        "citations": citations,
        # answer_issues: generate.parse_output 이 상태·인용을 정리한 이유 (빈 답, 잘못된 근거 번호, 인용 없는 답 등)
        "meta": {"generator_model": generated["served_model"], "answer_issues": generated.get("issues", []),
                 "context_k": len(contexts)},
    }
