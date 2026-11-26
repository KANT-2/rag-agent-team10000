"""retrieval.context_budget_extra_scope(2026-11-26) 테스트. any(기본) = 지금 V6 와 같음, all = 질문 모델 가운데
하나라도 빠지는 원문 명시 범위의 후보는 더하지 않는다. 시험용 가짜 조각을 쓰며 실제 API를 쓰지 않는다."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from test_cov26_budget_extra import LONG, ROOT, chunk, pool, retrieval  # noqa: E402

ASKED = ("DCP-L2640DW", "MFC-L2885DW")


class ExtraScope(unittest.TestCase):
    @staticmethod
    def scoped(context, source, models):
        return {**context, "anchor_models_source": source, "anchor_applicable_models": list(models)}

    def extras(self, contexts, scope=None):
        switches = {"context_budget_extra": 2}
        if scope is not None:
            switches["context_budget_extra_scope"] = scope
        with patch.dict(op.CONFIG, {"retrieval": retrieval(**switches)}):
            base = op._budget_context_indices(LONG, contexts, list(ASKED))
            return base, op._budget_extra_indices(LONG, contexts, base, list(ASKED))

    def test_helper_any_vs_all(self):
        one = chunk(21, 1, "제어판", models=["MFC-L2885DW"], source="section_related_models")
        both = chunk(22, 1, "제어판", models=list(ASKED), source="section_related_models")
        other = chunk(23, 1, "제어판", models=["HL-L2464DW"], source="section_related_models")
        default = chunk(24, 1, "제어판", models=["HL-L2464DW"], source="document_default")
        asked = set(ASKED)
        self.assertFalse(op._excludes_asked_models(one, asked))                      # any: 하나라도 있으면 유지
        self.assertTrue(op._excludes_asked_models(one, asked, require_all=True))     # all: 하나 빠지면 제외
        self.assertFalse(op._excludes_asked_models(both, asked, require_all=True))
        self.assertTrue(op._excludes_asked_models(other, asked))
        self.assertTrue(op._excludes_asked_models(other, asked, require_all=True))
        self.assertFalse(op._excludes_asked_models(default, asked, require_all=True))  # 문서 기본값은 거르지 않는다
        self.assertFalse(op._excludes_asked_models(one, set(), require_all=True))      # 질문 모델이 없으면 거르지 않는다
        self.assertFalse(op._excludes_asked_models(one, {"MFC-L2885DW"}, require_all=True))  # 한 모델 질문은 any 와 같다

    def test_all_looks_only_at_asked_models_of_the_same_manual(self):
        """R26B-01·R26B-03: 잉크젯·레이저를 함께 물어도 잉크젯 근거는 잉크젯 질문 모델만으로 판단한다."""
        asked = {"DCP-T830DW", "DCP-L2640DW"}
        inkjet = chunk(53, 1, "용지", models=["DCP-T830DW", "DCP-T730DW"], source="section_related_models", doc="inkjet_ko")
        laser = chunk(56, 1, "용지", models=["DCP-L2640DW", "MFC-L2885DW"], source="section_related_models", doc="laser_ko")
        guide = chunk(2, 1, "용지", models=["DCP-L2640DW"], source="model_group", doc="laser_qsg_ko")
        for item in (inkjet, laser, guide):
            self.assertFalse(op._excludes_asked_models(item, asked, require_all=True))
        wrong_family = chunk(54, 1, "용지", models=["DCP-T730DW"], source="section_related_models", doc="inkjet_ko")
        self.assertTrue(op._excludes_asked_models(wrong_family, asked, require_all=True))   # 같은 설명서의 질문 모델이 빠짐
        self.assertTrue(op._excludes_asked_models(wrong_family, asked))                     # any 도 건너뜀(교집합 없음)
        self.assertTrue(op._excludes_asked_models(
            chunk(60, 1, "용지", models=["DCP-T830DW"], source="model_group", doc="laser_ko"), {"DCP-L2640DW", "MFC-L2885DW"},
            require_all=True))                                                                # 질문 모델이 모두 같은 설명서이고 하나 빠짐

    def test_default_and_any_choose_the_same_extras_and_all_skips_partial_scope(self):
        contexts = pool()
        _, first = self.extras(contexts)
        self.assertEqual(self.extras(contexts, "any"), self.extras(contexts))
        guarded = list(contexts)
        guarded[first[0]] = self.scoped(contexts[first[0]], "section_related_models", ["MFC-L2885DW"])
        self.assertIn(first[0], self.extras(guarded)[1])                 # any: 질문 모델 하나가 범위에 있어 그대로 더한다
        _, skipped = self.extras(guarded, "all")
        self.assertNotIn(first[0], skipped)                              # all: 한 모델이 빠져 건너뛴다
        self.assertEqual(len(skipped), 2)                                # 한도는 다음 후보로 채운다

    def test_all_changes_nothing_when_no_scope_is_partial(self):
        contexts = pool()
        self.assertEqual(self.extras(contexts, "all"), self.extras(contexts, "any"))

    def test_config_value_is_validated_and_shipped_as_all(self):
        op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_budget_extra_scope": "all"})
        with self.assertRaises(ValueError):
            op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_budget_extra_scope": "some"})
        config = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))["retrieval"]
        self.assertEqual(config["context_budget_extra_scope"], "all")   # 2차 제출 후보: 켠 상태
        self.assertEqual(op.CONFIG["retrieval"].get("context_budget_extra_scope"), "all")


if __name__ == "__main__":
    unittest.main()
