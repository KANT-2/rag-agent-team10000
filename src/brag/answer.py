"""질문 → 검색 → 답변의 진입점 answer(question, trace).  담당: 장충만 (임시)

평가 실행기와 화면이 모두 이 함수를 부른다.
    python scripts/run_eval.py --questions <파일> --pipeline brag.answer:answer
함수 모양과 오류 규칙은 src/brag/tracing.py 맨 위 설명을 따른다.

지금 구현된 것
- 질문에서 모델명 인식 (brag.models). 평가 정답의 target_models 는 쓰지 않는다(실제 사용자는 질문 문장만 준다).
- 범위 밖 모델만 물으면 근거 없음으로 안내
- 검색 구성 4가지 (configs/retrieval.yaml 의 retriever, 또는 환경변수 BRAG_RETRIEVER)
  bm25(기준점) / vector(A, BGE-M3) / hybrid(B, BM25+Vector RRF) / hybrid_rerank(C, + bge-reranker-v2-m3)
  공통: 질문 모델의 PDF로 제한(route_by_document) + 모델 가산점(model_boost, 기본 끔)
- warmup(): 평가 전에 모델·색인을 미리 올린다 (모델 로딩 시간이 질문별 지연에 섞이지 않게)
- 답변 생성 (configs/generation.yaml, src/brag/generate.py): none(근거만) / extractive(모델 없는 기준점) / claude
  근거 context_k 개를 관련 높은 순서로 넣고, 모델이 실제로 쓴 근거(used_evidence)만 인용한다.
  claude 는 allow_external_api: true 일 때만 호출한다(수업 정책 확인 전 기본 false).
- BRAG_REPLAY_RUN=runs/<id>: 그 실행의 검색 결과를 그대로 써서 생성 모델만 바꿔 비교 (같은 근거·같은 프롬프트)

구현할 것 (장충만)
- 근거 부족 판단 기준 조정(정답형 거부는 오답이므로 너무 엄격하지 않게), 캐싱 또는 쿼리 리라이트
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from functools import lru_cache
from pathlib import Path

import yaml

from .generate import (PROMPT_VERSION, ClaudeGenerator, ExtractiveGenerator, LocalHFGenerator, OpenAIGenerator,
                       system_prompt)

from .cache import AnswerCache, cache_key

PROMPT_IN_USE = PROMPT_VERSION  # _load_config 가 설정 값으로 바꾼다 (생성기가 실제로 쓰는 프롬프트 버전)
from .models import detect_models, documents_for, strip_models
from .retrieval import (BM25Retriever, Reranker, VectorRetriever, boost_by_models, load_chunks, load_st_cross_encoder,
                        load_st_encoder, rrf_fuse)
from .tracing import GenerationError, RetrievalError, Trace

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> bool:
    """저장소 루트의 .env(API 키 등, 커밋 금지)를 환경변수로 읽는다. 이미 설정된 환경변수가 우선한다."""
    path = ROOT / ".env"
    if not path.exists():
        return False
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv 미설치: 키는 환경변수로 직접 넣어야 한다
        return False
    return load_dotenv(path, override=False, encoding="utf-8")


_load_dotenv()  # CONFIG 보다 먼저: .env 에 BRAG_* 실험 변수를 적어도 반영되게
RETRIEVERS = {"bm25", "vector", "hybrid", "hybrid_rerank"}
MISSING_MODELS_HELP = ("검색 모델(PyTorch·sentence-transformers)이 설치돼 있지 않습니다. README '검색 모델 설치'를 따르거나, "
                       "잠시 확인만 할 때는 환경변수 BRAG_RETRIEVER=bm25 로 실행하세요")
LLM_APIS = {"claude", "openai"}  # 외부 API 생성기 (configs/generation.yaml 에 같은 이름의 설정 절)
MODEL_GENERATORS = LLM_APIS | {"local"}  # 모델 이름을 갖는 생성기 (local: 내 PC의 Hugging Face 모델)
API_KEY_VARS = {"claude": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
LABEL = {"bm25": "BM25", "vector": "A_vector", "hybrid": "B_hybrid", "hybrid_rerank": "C_hybrid_rerank"}


def _load_config() -> dict:
    cfg = yaml.safe_load((ROOT / "configs" / "retrieval.yaml").read_text(encoding="utf-8"))
    env = os.environ
    if "BRAG_RETRIEVER" in env:
        cfg["retriever"] = env["BRAG_RETRIEVER"]
    if cfg["retriever"] not in RETRIEVERS:
        raise ValueError(f"retriever 는 {sorted(RETRIEVERS)} 중 하나여야 합니다: {cfg['retriever']}")
    if "BRAG_ROUTE" in env:
        cfg["route_by_document"] = env["BRAG_ROUTE"] not in ("0", "false", "False")
    if "BRAG_MODEL_BOOST" in env:
        cfg["model_boost"] = float(env["BRAG_MODEL_BOOST"])
    if "BRAG_CANDIDATES_K" in env:
        cfg["candidates_k"] = int(env["BRAG_CANDIDATES_K"])
    if "BRAG_FINAL_K" in env:
        cfg["final_k"] = int(env["BRAG_FINAL_K"])
    if "BRAG_RERANK_TOP_N" in env:
        cfg["rerank"]["top_n_in"] = int(env["BRAG_RERANK_TOP_N"])
    on = lambda v: v not in ("0", "false", "False", "")  # noqa: E731
    cfg.setdefault("query_rewrite", {"strip_models": False})
    if "BRAG_STRIP_MODELS" in env:
        cfg["query_rewrite"]["strip_models"] = on(env["BRAG_STRIP_MODELS"])
    if "BRAG_RERANK_PASSAGE_MODELS" in env:
        cfg["rerank"]["passage_models"] = on(env["BRAG_RERANK_PASSAGE_MODELS"])
    # 실제로 쓰지 않는 단계 설정은 해시에서 빼서, 같은 검색 구성이면 같은 해시가 나오게 한다
    if cfg["retriever"] == "bm25":
        cfg.pop("vector"); cfg.pop("hybrid"); cfg.pop("rerank")
    elif cfg["retriever"] == "vector":
        cfg.pop("bm25"); cfg.pop("hybrid"); cfg.pop("rerank")
    elif cfg["retriever"] == "hybrid":
        cfg.pop("rerank")
    gen = yaml.safe_load((ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8"))
    if "BRAG_GENERATOR" in env:
        gen["generator"] = env["BRAG_GENERATOR"]
    api = gen["generator"] if gen["generator"] in MODEL_GENERATORS else None  # 지금 쓰는 모델 생성기의 설정 절
    if api and "BRAG_GEN_MODEL" in env:
        gen[api]["model"] = env["BRAG_GEN_MODEL"]
    if api and "BRAG_GEN_EFFORT" in env:
        gen[api]["effort"] = env["BRAG_GEN_EFFORT"]
    gen.pop("compare_models", None)  # 화면 전용 목록: 평가 설정 해시가 바뀌지 않게 뺀다
    for other in MODEL_GENERATORS - {api}:  # 쓰지 않는 생성기 설정은 해시에서 뺀다
        gen.pop(other, None)
    # 프롬프트 버전: configs/generation.yaml 의 prompt_version(기본 p1) 또는 BRAG_PROMPT_VERSION. 생성 없음이면 "none"
    gen["prompt_version"] = env.get("BRAG_PROMPT_VERSION") or gen.get("prompt_version") or PROMPT_VERSION
    system_prompt(gen["prompt_version"])  # 없는 버전이면 여기서 바로 오류
    global PROMPT_IN_USE
    PROMPT_IN_USE = gen["prompt_version"]
    if gen["generator"] == "none":
        gen["prompt_version"] = "none"
    # 답변 캐시: 켰을 때만 설정에 넣는다(끈 상태의 설정 해시는 예전 실행과 같게 유지)
    cache_cfg = gen.pop("cache", None) or {}
    cache_on = env["BRAG_CACHE"] not in ("0", "false", "False", "") if "BRAG_CACHE" in env else cache_cfg.get("enabled")
    if cache_on:
        cfg["answer_cache"] = {"path": env.get("BRAG_CACHE_PATH") or cache_cfg.get("path", ".cache/answer_cache.jsonl")}
    gen["replay_run"] = env.get("BRAG_REPLAY_RUN")  # 같은 근거로 생성 모델을 비교할 때: 그 실행의 검색 결과를 그대로 씀
    cfg["generation"] = gen
    # 재현성: 어떤 조각 파일로 검색했는지 설정 해시에 들어가게 한다 (조각 규칙이 바뀌면 해시도 바뀜)
    chunks_path = ROOT / cfg["chunks"]
    if chunks_path.exists():
        cfg["chunks_sha256"] = hashlib.sha256(chunks_path.read_bytes()).hexdigest()[:16]
        first = json.loads(chunks_path.open(encoding="utf-8").readline() or "{}")
        cfg["chunker_version"] = first.get("chunker_version")
    return cfg


CONFIG = _load_config()  # 실험 설정 (run_eval 이 run_meta.json 에 해시와 함께 남긴다)


@lru_cache(maxsize=1)
def _chunks():
    chunks = load_chunks(ROOT / CONFIG["chunks"])
    return chunks, {c["chunk_id"]: c for c in chunks}


@lru_cache(maxsize=1)
def _bm25():
    return BM25Retriever(_chunks()[0], CONFIG["bm25"]["k1"], CONFIG["bm25"]["b"])


@lru_cache(maxsize=1)
def _vector():
    v = CONFIG["vector"]
    enc = load_st_encoder(v["model"], v.get("device"), v["max_seq_length"], v["batch_size"])
    cache = ROOT / v["cache_dir"] / f"vec_{v['model'].replace('/', '_')}_{CONFIG.get('chunks_sha256', 'nohash')}.npy"
    return VectorRetriever(_chunks()[0], enc, cache)


@lru_cache(maxsize=1)
def _reranker():
    r = CONFIG["rerank"]
    return Reranker(load_st_cross_encoder(r["model"], r.get("device"), r["max_length"], r["batch_size"]))


EXTERNAL_API_OFF = ("allow_external_api=false: 수업 정책·이용 조건 확인 전에는 매뉴얼 내용을 외부 API로 보내지 않습니다 "
                    "(configs/generation.yaml)")


def default_generator_spec() -> str:
    """설정 파일(또는 환경변수)로 정한 기본 생성기. 'none' | 'extractive' | 'claude:<모델>'"""
    g = CONFIG["generation"]
    return f"{g['generator']}:{g[g['generator']]['model']}" if g["generator"] in MODEL_GENERATORS else g["generator"]


def _gen_yaml() -> dict:
    return yaml.safe_load((ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8"))


def generator_options() -> list[dict]:
    """화면에서 고를 수 있는 생성기 목록. [{spec, label, available, reason}]

    claude 모델은 configs/generation.yaml 의 claude.model 과 compare_models 에서 가져온다.
    allow_external_api 가 false 이면 available=False (화면에서 골라도 호출하지 않고 생성 오류로 표시).
    """
    raw = _gen_yaml()
    allowed = bool(raw.get("allow_external_api"))
    opts = [{"spec": "none", "label": "생성 안 함 (검색 근거만)", "available": True, "reason": None},
            {"spec": "extractive", "label": "extractive (모델 없는 기준점)", "available": True, "reason": None}]
    compare = raw.get("compare_models") or {}
    for api, label in (("openai", "OpenAI"), ("claude", "Claude")):
        key_var = API_KEY_VARS[api]
        reason = EXTERNAL_API_OFF if not allowed else (None if os.environ.get(key_var) else f"{key_var} 없음 (.env)")
        models = list(dict.fromkeys([raw.get(api, {}).get("model")] + list(compare.get(api) or [])))
        for m in filter(None, models):
            opts.append({"spec": f"{api}:{m}", "label": f"{label} {m}", "available": reason is None, "reason": reason})
    local = raw.get("local", {}).get("model")
    if local:  # 내 PC 모델: 외부 전송이 없어 항상 고를 수 있다 (처음 한 번 내려받기·GPU 필요)
        opts.append({"spec": f"local:{local}", "label": f"로컬 {local}", "available": True, "reason": None})
    return opts


def _generator(spec: str | None = None):
    """spec 이 None 이면 설정 파일의 기본 생성기. 화면의 모델 비교는 spec 으로 생성기만 바꾼다.

    None 과 기본 spec 문자열이 같은 캐시 항목을 쓰게 먼저 정규화한다.
    (안 그러면 warmup 이 올린 로컬 모델과 별도로 두 번째 사본을 GPU에 올려 메모리가 넘친다)
    """
    return _build_generator(spec or default_generator_spec())


_generator.cache_clear = lambda: _build_generator.cache_clear()  # 테스트에서 쓰던 이름 유지


@lru_cache(maxsize=8)
def _build_generator(spec: str):
    g = _new_generator(spec)
    if g is not None and hasattr(g, "prompt_version"):
        g.prompt_version = PROMPT_IN_USE
    return g


def _new_generator(spec: str):
    kind, _, model = spec.partition(":")
    if kind == "none":
        return None
    if kind == "extractive":
        return ExtractiveGenerator()
    if kind == "local":  # 내 PC에서 실행: 외부 전송이 없어 allow_external_api 와 무관
        c = {**_gen_yaml()["local"], **CONFIG["generation"].get("local", {})}
        return LocalHFGenerator(model or c["model"], c["max_new_tokens"], c.get("device"), c.get("dtype", "bfloat16"))
    if kind in LLM_APIS:
        raw = _gen_yaml()
        if not raw.get("allow_external_api"):
            raise GenerationError(EXTERNAL_API_OFF)
        if not os.environ.get(API_KEY_VARS[kind]):  # 키 없는 PC: 프로그램은 멈추지 않고 질문마다 생성 오류로 기록
            raise GenerationError(f"{API_KEY_VARS[kind]} 가 없습니다. .env 에 키를 넣거나, 검색만 볼 때는 "
                                  "BRAG_GENERATOR=none 으로 실행하세요")
        c = {**raw[kind], **CONFIG["generation"].get(kind, {})}  # 환경변수(BRAG_GEN_EFFORT 등) 반영
        if kind == "claude":
            return ClaudeGenerator(model or c["model"], c["effort"], c["max_tokens"], c["timeout_s"], c.get("fallbacks"))
        return OpenAIGenerator(model or c["model"], c.get("effort"), c["max_tokens"], c["timeout_s"])
    raise ValueError(f"generator 는 none / extractive / claude:<모델> / openai:<모델> 중 하나여야 합니다: {spec}")


@lru_cache(maxsize=1)
def _replay() -> dict[str, dict]:
    """BRAG_REPLAY_RUN 실행의 검색 기록 {question_id: retrieval}. 같은 근거로 생성 모델을 비교할 때 쓴다."""
    run = CONFIG["generation"].get("replay_run")
    if not run:
        return {}
    path = (ROOT / run / "retrieval.jsonl") if not Path(run).is_absolute() else Path(run) / "retrieval.jsonl"
    return {r["question_id"]: r for r in (json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip())}


def warmup() -> dict:
    """평가 전에 모델·색인을 미리 올린다(실제 서비스의 시작 단계). 평가 실행기가 있으면 먼저 부르고, 걸린 시간은 따로 기록한다."""
    times = {}
    t = time.perf_counter(); _chunks(); times["chunks_ms"] = round((time.perf_counter() - t) * 1000)
    try:
        t = time.perf_counter()
        g = _generator()
        if hasattr(g, "load"):  # 로컬 모델: 올리는 시간이 첫 질문 지연에 섞이지 않게 미리 올린다
            g.load(); times["generator_load_ms"] = round((time.perf_counter() - t) * 1000)
    except GenerationError as e:  # 외부 API 미허용 등은 질문마다 generation_error 로 기록되게 두고 경고만 남긴다
        times["generator_warning"] = str(e)
    if _replay():
        times["replay_questions"] = len(_replay())
        return times  # 저장된 검색 결과를 재사용하므로 검색 모델을 올릴 필요 없음
    if CONFIG["retriever"] != "vector":
        t = time.perf_counter(); _bm25(); times["bm25_ms"] = round((time.perf_counter() - t) * 1000)
    try:
        if CONFIG["retriever"] != "bm25":
            t = time.perf_counter(); vec = _vector(); times["vector_ms"] = round((time.perf_counter() - t) * 1000)
            times["vector_from_cache"] = vec.from_cache
            vec.search("워밍업", k=1)
        if CONFIG["retriever"] == "hybrid_rerank":
            t = time.perf_counter(); rr = _reranker(); times["rerank_ms"] = round((time.perf_counter() - t) * 1000)
            rr.score([("워밍업", "워밍업")])
    except ImportError:  # 모델 미설치: 멈추지 않고 안내만 남긴다 (질문마다 retrieval_error 로 기록됨)
        times["retrieval_warning"] = MISSING_MODELS_HELP
    return times


def citation(chunk: dict) -> dict:
    return {k: chunk.get(k) for k in ("chunk_id", "document_id", "title", "source_url", "page_pdf", "page_label",
                                       "section_title", "applicable_models", "models_source")} | {
        "section": " > ".join(chunk.get("section_path") or [])}


def retrieve(text: str, found: dict, trace: Trace) -> list[dict]:
    """설정된 검색 구성으로 최종 순위를 만든다. trace.retrieval 에 단계별 후보·순위·점수·시간을 남긴다."""
    lat: dict[str, float] = {}
    mark = time.perf_counter()

    def lap(name):
        nonlocal mark
        now = time.perf_counter()
        lat[name] = round((now - mark) * 1000, 1)
        mark = now

    try:
        chunks, by_id = _chunks()
        mode = CONFIG["retriever"]
        bm25 = _bm25() if mode != "vector" else None
        vec = _vector() if mode != "bm25" else None
        rr = _reranker() if mode == "hybrid_rerank" else None
    except FileNotFoundError as e:
        raise RetrievalError(str(e)) from e
    except ImportError as e:
        raise RetrievalError(MISSING_MODELS_HELP + f" (원인: {e})") from e
    lap("load")

    docs = documents_for(found["targets"]) if CONFIG["route_by_document"] else []
    # 쿼리 리라이트: 모델명을 뺀 질문으로도 검색한다 ("X 모델에서 ○○ 되나요?"의 근거는 X가 빠진 절일 수 있음)
    rewritten = strip_models(text) if CONFIG["query_rewrite"].get("strip_models") and found["targets"] else None
    if rewritten == text or not rewritten:
        rewritten = None
    queries = {"": text} | ({"_rw": rewritten} if rewritten else {})
    rrf_k = CONFIG.get("hybrid", {}).get("rrf_k", 60)
    cands: dict[str, list[dict]] = {}
    if mode in ("bm25", "vector"):
        engine = bm25 if mode == "bm25" else vec
        for suffix, q in queries.items():
            cands[mode + suffix] = engine.search(q, k=CONFIG["candidates_k"], doc_ids=docs)
        lap(mode)
        if rewritten:
            cands["fused"] = rrf_fuse({k_: v for k_, v in cands.items()}, k=rrf_k)
            ranked = cands["fused"]
        else:
            ranked = cands[mode]
    else:
        k = CONFIG["hybrid"]["per_retriever_k"]
        for suffix, q in queries.items():
            cands["bm25" + suffix] = bm25.search(q, k=k, doc_ids=docs)
        lap("bm25")
        for suffix, q in queries.items():
            cands["vector" + suffix] = vec.search(q, k=k, doc_ids=docs)
        lap("vector")
        cands["fused"] = rrf_fuse({k_: v for k_, v in cands.items()}, k=rrf_k); lap("fusion")
        ranked = cands["fused"]
        if rr:
            cands["reranked"] = rr.rerank(text, ranked[: CONFIG["rerank"]["top_n_in"]], by_id,
                                          passage_models=CONFIG["rerank"].get("passage_models", False)); lap("rerank")
            ranked = cands["reranked"]
            if CONFIG["rerank"].get("final", "rerank") == "rrf_with_hybrid":
                ranked = rrf_fuse({"rerank": cands["reranked"], "hybrid": cands["fused"]}, k=rrf_k)

    final = boost_by_models(ranked, by_id, found["targets"], CONFIG["model_boost"])[: CONFIG["final_k"]]
    for c in final:  # 여러 쪽에 걸친 조각도 Hit@k 에서 정확히 판정되도록 쪽 범위를 남긴다
        ch = by_id[c["chunk_id"]]
        c["page_pdf"], c["page_pdf_end"] = ch["page_pdf"], ch.get("page_pdf_end", ch["page_pdf"])
    lap("final")

    trace.retrieval = {
        "retriever": LABEL[mode] + ("+route" if docs else "") + ("+rewrite" if rewritten else "")
                     + ("+passage_models" if rr and CONFIG["rerank"].get("passage_models") else "")
                     + (f"+boost{CONFIG['model_boost']}" if CONFIG["model_boost"] and found["targets"] else ""),
        "detected_models": found,
        "documents": docs,
        # 발제문 리라이트 기록: 원 질문·변환 질의, 제품 코드 보존(문서 제한·생성용 모델은 그대로), 추가 시간은 latency_ms
        "query_rewrite": {"original": text, "rewritten": rewritten,
                          "models_kept_for_routing_and_generation": found["targets"]} if rewritten else None,
        "candidates": cands,
        "final_ranking": final,
        "final_context_ids": [c["chunk_id"] for c in final],
        "latency_ms": lat,
    }
    return final


@lru_cache(maxsize=1)
def _answer_cache() -> AnswerCache | None:
    c = CONFIG.get("answer_cache")
    return AnswerCache(ROOT / c["path"]) if c else None


def answer(question: dict, trace: Trace, generator: str | None = None, shared_retrieval: dict | None = None) -> dict:
    """캐시를 거쳐 질문 1개를 처리한다 (캐시가 꺼져 있으면 바로 _answer).

    적중하면 검색·생성을 건너뛰고 저장한 답을 돌려준다. 토큰·비용 0, trace.cache_hit=True 로 기록된다.
    """
    cache = _answer_cache()
    if cache is None:
        return _answer(question, trace, generator, shared_retrieval)
    spec = generator or default_generator_spec()
    key = cache_key(question["question"], {k: v for k, v in CONFIG.items() if k != "answer_cache"}, spec, PROMPT_IN_USE)
    hit = cache.get(key)
    if hit:
        trace.cache_hit = True
        trace.retrieval = {**(hit.get("retrieval") or {}), "cache_hit": True}
        if shared_retrieval is not None and hit.get("retrieval"):  # 화면 비교: 다음 모델도 같은 근거를 쓰게
            shared_retrieval.setdefault(question["question"], hit["retrieval"])
        return json.loads(json.dumps(hit["result"]))  # 저장본이 바뀌지 않게 복사
    result = _answer(question, trace, generator, shared_retrieval)
    cache.put(key, result, trace.retrieval)
    return result


def _answer(question: dict, trace: Trace, generator: str | None = None, shared_retrieval: dict | None = None) -> dict:
    """질문 1개 처리. 평가 실행기는 (question, trace)만 넘긴다.

    화면의 생성 모델 비교용 선택 인자
    - generator: 'none' | 'extractive' | 'claude:<모델>' (생략하면 설정 파일 기본값)
    - shared_retrieval: 같은 dict 를 여러 번 넘기면 첫 호출의 검색 결과를 재사용한다
      → 모델마다 같은 근거·같은 프롬프트로 답한다 (BRAG_REPLAY_RUN 의 화면판)
    """
    text = question["question"]
    found = detect_models(text)

    if found["out_of_scope"] and not found["targets"]:
        return {
            "status": "no_evidence",
            "answer": (f"{', '.join(found['out_of_scope'])}은(는) 이 프로젝트의 대상 모델이 아니어서 답할 수 없습니다. "
                       "대상 모델: 잉크젯 DCP-T530DW/T730DW/T830DW/T835DW, MFC-T930DW, "
                       "레이저 HL-L2464DW, DCP-L2605DW/L2640DW, MFC-L2805DW/L2885DW."),
            "citations": [],
            "meta": {"detected_models": found, "retriever": CONFIG["retriever"]},
        }

    by_id = _chunks()[1]
    replayed = _replay().get(question.get("question_id"))
    shared = shared_retrieval.get(text) if shared_retrieval is not None else None
    if replayed:  # 생성 모델 비교: 이전 실행과 똑같은 근거를 쓴다
        trace.retrieval = {**replayed, "replayed_from": CONFIG["generation"]["replay_run"]}
        final = replayed.get("final_ranking") or []
    elif shared:  # 화면 비교: 앞 모델이 쓴 검색 결과를 그대로 쓴다
        trace.retrieval = {**shared, "replayed_from": "shared_retrieval"}
        final = shared.get("final_ranking") or []
    else:
        final = retrieve(text, found, trace)
        if shared_retrieval is not None:
            shared_retrieval[text] = trace.retrieval
    spec = generator or default_generator_spec()
    if not final:
        return {"status": "no_evidence", "answer": "매뉴얼에서 관련 근거를 찾지 못했습니다.", "citations": [],
                "meta": {"detected_models": found, "generator": spec}}

    gen = _generator(spec)
    meta = {"detected_models": found, "generator": spec,
            "prompt_version": PROMPT_IN_USE if gen is not None else "none",
            "retriever": trace.retrieval.get("retriever")}
    if gen is None:  # 생성 없이 검색 근거만
        cites = [citation(by_id[c["chunk_id"]]) for c in final[: CONFIG["citations_k"]]]
        return {"status": "answered",
                "answer": "[생성 모델 미연결] 아래는 검색된 근거입니다. 답변 문장은 생성 모델을 연결한 뒤 만들어집니다.",
                "citations": cites, "meta": meta}

    contexts = [by_id[c["chunk_id"]] for c in final[: CONFIG["generation"]["context_k"]]]
    out = gen.generate(text, contexts, found["targets"], trace)
    meta["generator_model"] = out.get("served_model", gen.name)
    meta["used_evidence"] = out["used_evidence"]
    meta["answer_issues"] = out.get("issues", [])
    cites = [citation(contexts[i - 1]) for i in out["used_evidence"]]
    if out["status"] == "no_evidence":
        return {"status": "no_evidence", "answer": out["answer"], "citations": cites, "meta": meta}
    return {"status": "answered", "answer": out["answer"], "citations": cites, "meta": meta}
