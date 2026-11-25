"""표현 바꾼 질문 세트(견고성 평가용)를 만든다.

방법: Penha, Câmara, Hauff (2022) "Evaluating the Robustness of Retrieval Pipelines with Query
Variation Generators" (ECIR 2022, doi:10.1007/978-3-030-99736-6_27)의 분류 중 뜻을 바꾸지 않는
4가지(오타, 자연어↔키워드, 어순, 바꿔 말하기)에 이 과제 전용 '모델명 표기 바꾸기'를 더했다.
원본: 시험용 40 + 고난도 20(정답이 틀린 1문항 제외 → 59). 문항당 2개(1개는 바꿔 말하기, 1개는 나머지 종류를 돌아가며).
정답 요점·정답 근거·유형은 원본을 그대로 쓴다. 이 세트로는 측정만 하고 설정을 고치지 않는다.

실행: python scripts/make_variations_1125.py  →  eval/variation_questions_1125.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import detect_models  # noqa: E402

SOURCES = ["eval/heldout_questions.jsonl", "eval/high_difficulty_questions_1124.jsonl"]
# 원문 정답이 틀린 문항은 변형을 만들지 않는다. ho-no_evidence-004: 근거 없음으로 분류됐지만 잉크젯 PDF 375쪽에
# 개봉 후 사용 기간이 있다(2026-11-24 안중섭 기록, 2026-11-25 검사 에이전트 재확인). 원문 정답 수정은 팀이 정한다.
EXCLUDE = {"ho-no_evidence-004"}
# category: paraphrase(바꿔 말하기) / keyword(자연어→키워드) / model_form(모델명 표기) / typo(오타·띄어쓰기) / ordering(어순)
VARIANTS = {
    "ho-spec-001": [("paraphrase", "MFC-L2805DW의 팩스 전송 속도(모뎀 속도)가 어떻게 되나요?"),
                    ("keyword", "MFC-L2805DW 팩스 모뎀 속도")],
    "ho-spec-002": [("paraphrase", "MFC-L2805DW 주소록에 팩스 번호를 최대 몇 개 등록할 수 있어요?"),
                    ("model_form", "L2805 팩스 주소록 저장 가능 개수는 몇 개인가요?")],
    "ho-spec-003": [("paraphrase", "MFC-T930DW는 팩스를 보낼 때 모뎀 속도가 얼마나 되나요?"),
                    ("typo", "MFC-T930DW 팩스 모뎀 속도는 얼마 인가요?")],
    "ho-spec-004": [("paraphrase", "HL-L2464DW에서 인쇄된 종이가 나오는 출력 용지함은 최대 몇 매까지 받을 수 있나요?"),
                    ("ordering", "출력 용지함에 몇 장까지 쌓이나요, HL-L2464DW로 인쇄하면?")],
    "ho-spec-005": [("paraphrase", "HL-L2464DW는 몇 도에서 몇 도 사이의 실내 온도에서 쓸 수 있나요?"),
                    ("keyword", "HL-L2464DW 사용 가능 온도 범위")],
    "ho-spec-006": [("paraphrase", "DCP-T835DW 제품 무게가 얼마나 나가나요?"),
                    ("model_form", "T835DW 본체 무게 몇 kg이에요?")],
    "ho-spec-007": [("paraphrase", "DCP-L2640DW에서 평판(스캐너 유리)으로 스캔하면 해상도가 최대 얼마까지 나오나요?"),
                    ("typo", "DCP-L2640DW 스캐너유리에서 스캔할때 최대 해상도는 얼마인가요?")],
    "ho-spec-008": [("paraphrase", "MFC-T930DW를 쓸 때 허용되는 습도는 몇 %에서 몇 %인가요?"),
                    ("keyword", "MFC-T930DW 사용 습도 범위")],
    "ho-spec-009": [("paraphrase", "MFC-T930DW의 ADF(자동 문서 공급장치)로 스캔 가능한 원고 길이는 최대 몇 mm인가요?"),
                    ("model_form", "mfc t930dw ADF 스캔 문서 최대 길이 몇 mm까지 되나요?")],
    "ho-spec-010": [("paraphrase", "DCP-L2605DW가 인쇄하는 동안 나는 소리(음압 수준)는 몇 dB 정도인가요?"),
                    ("ordering", "인쇄할 때 소음(음압)은 어느 정도인가요, DCP-L2605DW는?")],
    "ho-howto-001": [("paraphrase", "MFC-T930DW를 인터넷 전화(VoIP) 회선에 연결해 쓰는데 팩스를 주고받을 때 오류가 자주 생겨요. 어떤 설정을 바꿔야 하나요?"),
                     ("keyword", "MFC-T930DW VoIP 팩스 송수신 오류 설정")],
    "ho-howto-002": [("paraphrase", "DCP-T730DW 화면에 [InkBox Full (잉크통 가득 참)]이라고 뜨는데 어떻게 처리하나요?"),
                     ("model_form", "T730 [InkBox Full (잉크통 가득 참)] 메시지가 나와요. 어떻게 해야 하나요?")],
    "ho-howto-003": [("paraphrase", "DCP-T835DW에서 복사 배율을 원하는 %로 직접 입력해 키우거나 줄이는 방법이 궁금합니다."),
                     ("typo", "DCP-T835DW로 복사할때 배율을 직접 입력해서 확대 축소하려면 어떻게 하나요")],
    "ho-howto-004": [("paraphrase", "MFC-T930DW를 Wi-Fi Direct로 연결하려는데 [장치 없음]이라고 표시돼요. 해결 방법을 알려 주세요."),
                     ("ordering", "[장치 없음] 메시지가 Wi-Fi Direct 연결할 때 MFC-T930DW에 나옵니다. 어떻게 하나요?")],
    "ho-howto-005": [("paraphrase", "DCP-T530DW에 [High Temperature (고온)] 오류가 표시됩니다. 어떻게 대처하면 되나요?"),
                     ("keyword", "DCP-T530DW [High Temperature (고온)] 메시지 조치")],
    "ho-howto-006": [("paraphrase", "DCP-L2640DW가 인쇄 중에 멈추고 [냉각 중]이라고 떠요. 기계가 고장 난 건가요?"),
                     ("model_form", "L2640 [냉각 중] 메시지 나오고 인쇄가 멈췄어요. 고장인가요?")],
    "ho-howto-007": [("paraphrase", "MFC-L2885DW에 [크기 불일치]라는 메시지가 뜨면 어떻게 해결하죠?"),
                     ("typo", "MFC-L2885DW 화면에 [크기 불일치] 메세지가 나옵니다. 어떻게 해결하나요?")],
    "ho-howto-008": [("paraphrase", "HL-L2464DW의 앞쪽 커버를 분명히 닫았는데 [덮개 열림] 표시가 사라지지 않아요. 어디를 점검해야 하나요?"),
                     ("ordering", "[덮개 열림] 메시지가 앞면 커버를 닫았는데도 HL-L2464DW에 계속 나옵니다. 무엇을 확인해야 하나요?")],
    "ho-howto-009": [("paraphrase", "MFC-T930DW 수신 모드에서 [팩스전화]를 선택하면 전화와 팩스를 어떻게 처리하나요?"),
                     ("keyword", "MFC-T930DW 수신 모드 [팩스전화] 동작 방식")],
    "ho-howto-010": [("paraphrase", "MFC-L2805DW에서 [감지가 안됩니다.]라는 메시지가 나오면 무엇을 해야 하나요?"),
                     ("model_form", "MFC L2805DW [감지가 안됩니다.] 메시지가 나와요. 어떻게 해야 하나요?")],
    "ho-model_diff-001": [("paraphrase", "DCP-T830DW로 팩스 수신이 가능한가요? 가능하다면 수신 모드는 어디서 바꾸나요?"),
                          ("typo", "DCP-T830DW로 팩스를 받을수 있나요? 수신 모드는 어디서 설정 하나요?")],
    "ho-model_diff-002": [("paraphrase", "DCP-L2605DW에는 원고를 여러 장 자동으로 넣어 주는 ADF가 달려 있나요?"),
                          ("keyword", "DCP-L2605DW ADF 유무")],
    "ho-model_diff-003": [("paraphrase", "MFC-L2805DW에서 양면으로 된 원고를 자동 양면 방식으로 팩스 전송할 수 있어요?"),
                          ("ordering", "양면 원고를 자동 양면으로 팩스 송신할 수 있나요, MFC-L2805DW로?")],
    "ho-model_diff-004": [("paraphrase", "MFC-L2805DW에서 수신한 팩스를 종이 앞뒤로(양면) 인쇄해서 받을 수 있나요?"),
                          ("model_form", "L2805 받은 팩스 양면 출력 되나요?")],
    "ho-model_diff-005": [("paraphrase", "MFC-T930DW에서 스캔한 걸 USB 메모리에 곧바로 저장할 수 있나요? 저장되는 파일 형식은 무엇인가요?"),
                          ("keyword", "MFC-T930DW USB 메모리로 스캔 저장 가능 여부와 파일 형식")],
    "ho-model_diff-006": [("paraphrase", "DCP-T730DW는 PC에서 팩스를 직접 보내는 PC-Fax 기능을 지원하나요?"),
                          ("typo", "DCP-T730DW로 컴퓨터에서 바로 팩스를 보낼수 있나요(PC-Fax)?")],
    "ho-model_diff-007": [("paraphrase", "HL-L2464DW가 PCL6 또는 BR-Script3 에뮬레이션을 지원하나요?"),
                          ("model_form", "hl-l2464dw PCL6, BR-Script3 에뮬레이션 쓸 수 있어요?")],
    "ho-model_diff-008": [("paraphrase", "DCP-L2640DW로 종이 양면에 자동으로 인쇄할 수 있나요?"),
                          ("keyword", "DCP-L2640DW 자동 양면 인쇄 지원")],
    "ho-complex-001": [("paraphrase", "DCP-L2640DW에서 150 g/m2 두꺼운 종이로 자동 양면 인쇄가 가능한가요? 불가능하면 어떤 방법으로 인쇄해야 하나요?"),
                       ("ordering", "150 g/m2 두꺼운 용지에 자동 양면 인쇄를 DCP-L2640DW로 할 수 있나요? 안 되면 어떻게 인쇄하나요?")],
    "ho-complex-002": [("paraphrase", "HL-L2464DW는 보통 인쇄할 때와 저소음 모드로 인쇄할 때 소음이 각각 몇 dB인가요?"),
                       ("keyword", "HL-L2464DW 인쇄 소음 일반 모드 저소음 모드 각각")],
    "ho-complex-003": [("paraphrase", "DCP-T835DW는 스캐너 유리로 스캔할 때와 ADF로 스캔할 때 최대 광학 해상도가 서로 다른가요?"),
                       ("model_form", "T835 스캔 시 스캐너 유리와 ADF 최대 광학 해상도가 다른가요?")],
    "ho-complex-004": [("paraphrase", "MFC-T930DW를 사용할 수 있는 온도 범위와, 가장 좋은 인쇄 품질을 내는 권장 온도 범위를 각각 알려 주세요."),
                       ("typo", "MFC-T930DW를 쓸수 있는 온도와 인쇄 품질이 가장 좋은 온도 범위는 각각 어떻게 되나요?")],
    "ho-complex-005": [("paraphrase", "DCP-L2640DW의 ADF에는 어떤 크기의 원고를 몇 장까지 넣을 수 있나요?"),
                       ("keyword", "DCP-L2640DW ADF 문서 크기 및 최대 매수")],
    "ho-complex-006": [("paraphrase", "DCP-T530DW와 MFC-T930DW 가운데 인쇄 소음이 더 작은 모델은 어느 쪽이고, 두 모델의 소음은 각각 얼마인가요?"),
                       ("ordering", "인쇄할 때 더 조용한 모델은 DCP-T530DW와 MFC-T930DW 중 무엇인가요? 각각 소음은?")],
    "ho-complex-007": [("paraphrase", "DCP-T730DW에서 한 번에 복사할 수 있는 최대 부수와 확대·축소 배율 범위를 알려 주세요."),
                       ("model_form", "T730 한 번에 몇 부까지 복사 가능하고 확대·축소는 몇 %까지 되나요?")],
    "ho-complex-008": [("paraphrase", "MFC-L2805DW의 수동 급지 슬롯에 넣을 수 있는 용지 종류, 최대 두께(무게), 한 번에 넣는 매수를 알려 주세요."),
                       ("keyword", "MFC-L2805DW 수동 급지 슬롯 용지 종류 무게 매수")],
    "ho-no_evidence-001": [("paraphrase", "DCP-L2640DW를 알렉사 같은 인공지능 스피커와 연결해서 음성 명령으로 출력할 수 있나요?"),
                           ("typo", "DCP-L2640DW를 알렉사같은 AI 스피커에 말로 시켜서 인쇄 할 수 있나요?")],
    "ho-no_evidence-002": [("paraphrase", "HL-L2464DW로 종이 한 장을 출력하면 탄소가 얼마나 배출되나요?"),
                           ("keyword", "HL-L2464DW 한 장 인쇄 탄소 배출량")],
    "ho-no_evidence-003": [("paraphrase", "MFC-T930DW를 무료로 방문 수리 받고 싶은데 신청은 어디에 하나요?"),
                           ("model_form", "T930 무상 방문 수리 신청은 어디에 하나요?")],
    "hd-multi-001": [("paraphrase", "MFC-T930DW와 MFC-L2805DW에서 PC-FAX 수신을 켜 두고 컴퓨터 전원을 끄면 받은 팩스가 없어지나요? 컬러 팩스 수신이 되는지와 컴퓨터를 다시 켰을 때 어떻게 되는지도 두 모델을 비교해 주세요."),
                     ("model_form", "T930과 L2805에서 PC-FAX 수신을 켠 뒤 컴퓨터를 꺼 두면 팩스가 사라지나요? 컬러 수신 가능 여부와 컴퓨터를 다시 켰을 때 동작까지 비교해 주세요.")],
    "hd-multi-002": [("paraphrase", "MFC-L2805DW와 MFC-L2885DW가 ADF에 넣은 원고를 자동으로 양면 스캔하는지, 그리고 자동 양면 복사가 되는지 모델별로 나눠서 알려 주세요."),
                     ("keyword", "MFC-L2805DW MFC-L2885DW ADF 자동 양면 스캔 자동 양면 복사 모델별 비교")],
    "hd-multi-003": [("paraphrase", "용지가 다 떨어진 상태에서 MFC-T930DW, MFC-L2805DW, MFC-L2885DW는 각각 팩스를 몇 페이지까지 메모리에 받아 둘 수 있나요? 페이지 수를 잰 시험 조건이 어떻게 다른지도 알려 주세요."),
                     ("ordering", "MFC-T930DW, MFC-L2805DW, MFC-L2885DW가 메모리에 받을 수 있는 팩스 페이지 수를 용지가 떨어졌을 때 기준으로 비교하고, 그 페이지 수의 시험 조건 차이도 알려 주세요.")],
    "hd-multi-004": [("paraphrase", "MFC-T930DW와 MFC-L2885DW에서 Windows PC-FAX로 컬러 문서를 보낼 때, 받는 팩스기가 컬러를 지원한다면 어느 모델이 컬러로 보내나요? 실제로 전송을 시작하는 절차도 간단히 알려 주세요."),
                     ("typo", "컬러 문서를 MFC-T930DW와 MFC-L2885DW의 Windows PC-FAX로 보내고 상대 팩스기도 컬러를 지원하면 어느 모델이 컬러로 전송 하나요? 실제 전송 시작 절차도 요약해주세요.")],
    "hd-condition-001": [("paraphrase", "DCP-T835DW로 본드지에 테두리 없이(여백 없이) 자동 양면 인쇄를 한꺼번에 하고 싶습니다. 이대로 가능한가요? 안 된다면 어떤 조건을 바꿔야 하나요?"),
                         ("model_form", "T835DW에서 본드지에 여백 없이 자동 양면 인쇄를 동시에 하려 합니다. 그대로 가능한가요? 가능한 조건으로 바꾸려면 무엇을 바꿔야 하나요?")],
    "hd-condition-002": [("paraphrase", "MFC-L2805DW로 120 g/m² Legal 용지에 자동 양면 인쇄가 되나요? 안 되면 자동 양면 인쇄가 가능한 용지 크기와 무게 조건을 알려 주세요."),
                         ("keyword", "MFC-L2805DW Legal 120 g/m² 자동 양면 인쇄 가능 여부와 자동 양면 용지 크기·무게 조건")],
    "hd-condition-003": [("paraphrase", "MFC-T930DW에 exFAT으로 포맷한 USB 메모리를 꽂아 Progressive JPEG 사진을 바로 인쇄하려고 해요. USB 저장장치와 사진 파일이 각각 지원되는지 따로 알려 주세요."),
                         ("ordering", "exFAT USB 메모리를 MFC-T930DW에 꽂고 Progressive JPEG 사진을 직접 인쇄하려 합니다. 저장장치와 사진 파일이 각각 지원되는지 구분해 주세요.")],
    "hd-condition-004": [("paraphrase", "DCP-T830DW 제어판에서 스캔한 문서를 Gmail 같은 웹메일에 곧바로 첨부하고 싶습니다. [전자 메일] 스캔 버튼만 누르면 되나요? 대신 쓸 방법과 미리 준비할 조건을 알려 주세요."),
                         ("typo", "DCP-T830DW의 제어판에서 스캔한 문서를 Gmail 웹메일에 바로 첨부 하려고 합니다. [전자 메일] 스캔만 누르면 되나요? 필요한 대안과 사전조건을 알려주세요.")],
    "hd-false-001": [("paraphrase", "DCP-L2640DW에서 수신한 팩스를 FTP 서버나 클라우드로 자동으로 넘기려면 메모리 수신 옵션 중 무엇을 켜야 하나요?"),
                     ("model_form", "L2640으로 받은 팩스를 FTP나 클라우드로 자동 전달하려면 어떤 메모리 수신 옵션을 켜야 하나요?")],
    "hd-false-002": [("paraphrase", "MFC-L2805DW의 Secure Function Lock 3.0을 이용해 사용자마다 인쇄·스캔 권한과 페이지 제한을 거는 방법을 알려 주세요."),
                     ("keyword", "MFC-L2805DW Secure Function Lock 3.0 사용자별 인쇄 스캔 권한 페이지 한도 설정 방법")],
    "hd-false-003": [("paraphrase", "MFC-T930DW의 ADF에 양면 원고를 올려 자동 양면 스캔한 뒤 USB 메모리에 한 번에 저장하고 싶어요. 어떤 메뉴를 사용하나요?"),
                     ("ordering", "양면 원고를 MFC-T930DW의 ADF에 넣고 자동 양면 스캔해서 USB 메모리에 한 번에 저장하려면 어떤 메뉴를 쓰나요?")],
    "hd-false-004": [("paraphrase", "HL-L2464DW에서 Windows용 PC-FAX로 컬러 팩스를 전송할 때 어떤 프린터를 고르면 되나요?"),
                     ("typo", "HL-L2464DW에서 Windows PC-FAX로 컬러 팩스를 보내려면 어떤 프린터를 선택 해야 하나요?")],
    "hd-procedure-001": [("paraphrase", "MFC-L2805DW의 수동 급지 슬롯으로 봉투 여러 장을 이어서 인쇄하려고 해요. 봉투를 넣기 전부터 인쇄가 끝날 때까지 용지 걸림을 막는 중요한 순서를 알려 주세요."),
                         ("model_form", "L2805 수동 급지 슬롯으로 봉투를 여러 장 연속 인쇄하려고 합니다. 봉투를 넣기 전부터 인쇄가 끝난 뒤까지 걸림을 피하는 핵심 순서를 알려 주세요.")],
    "hd-procedure-002": [("paraphrase", "MFC-L2805DW가 수신한 팩스를 다른 팩스 번호로 자동 전달하면서 기기에도 사본을 남기고 싶습니다. 제어판 설정 방법과 전달 대상 번호의 제한을 알려 주세요."),
                         ("keyword", "MFC-L2805DW 팩스 자동 전달 사본 보관 제어판 설정 대상 번호 제한")],
    "hd-procedure-003": [("paraphrase", "DCP-T830DW를 Windows 11 PC에 웹 서비스로 등록하고 제품 제어판에서 스캔하려 합니다. 네트워크 사전 조건, 드라이버 등록, 제품에서 누르는 순서를 차례로 알려 주세요."),
                         ("ordering", "제품 제어판에서 스캔하려고 Windows 11 PC와 DCP-T830DW를 웹 서비스로 등록하려 합니다. 네트워크 사전 조건, 드라이버 등록, 제품 조작 순서를 이어서 설명해 주세요.")],
    "hd-procedure-004": [("paraphrase", "MFC-T930DW에서 팩스 감지가 켜져 있을 때와 꺼져 있을 때, 전화를 받았는데 팩스 신호가 들리면 각각 어떻게 해야 하나요? 같은 회선의 컴퓨터 팩스와 부딪힐 때의 조치도 알려 주세요."),
                         ("typo", "MFC-T930DW에서 팩스 감지를 켠 상태와 끈 상태에 각각 전화로 팩스 신호를 받으면 무엇을 해야하나요? 같은 전화선의 컴퓨터 팩스와 충돌할때 조치도 알려주세요.")],
    "hd-partial-001": [("paraphrase", "MFC-T930DW에 쓸 수 있는 USB 플래시 드라이브는 최대 몇 GB까지인가요? 설명서로 확인되는 파일 시스템과 사진·스캔 파일 형식만 나눠서 답해 주세요."),
                       ("model_form", "T930 USB 플래시 드라이브 최대 용량은 몇 GB인가요? 설명서에서 확인되는 파일 시스템과 사진·스캔 파일 형식까지만 구분해 답해 주세요.")],
    "hd-partial-002": [("paraphrase", "MFC-L2885DW Secure Function Lock 3.0에서 사용자마다 설정할 수 있는 최대 페이지 수는 숫자로 얼마까지인가요? 설명서에 나온 설정 방법과 나와 있지 않은 상한을 나눠서 답해 주세요."),
                       ("keyword", "MFC-L2885DW Secure Function Lock 3.0 사용자별 최대 페이지 수 상한 설정 방법")],
    "hd-partial-003": [("paraphrase", "MFC-T930DW에서 자동 축소를 켜 두면 큰 팩스를 받을 때 항상 몇 %로 줄여서 인쇄하나요? 설명서가 보장하는 동작과 확인할 수 없는 고정 비율을 나눠 주세요."),
                       ("ordering", "자동 축소를 MFC-T930DW에서 켜면 큰 수신 팩스를 항상 몇 퍼센트로 줄이나요? 설명서가 보장하는 동작과 알 수 없는 고정 비율을 구분해 주세요.")],
    "hd-partial-004": [("paraphrase", "MFC-L2805DW에서 밖에서 전화로 기기에 받은 팩스를 불러오는 기능은 하루 최대 몇 번까지 쓸 수 있나요? 설명서에 있는 원격 액세스 코드 형식과 기본 상태는 알려 주고, 횟수 제한은 근거가 있는 만큼만 답해 주세요."),
                       ("typo", "MFC-L2805DW의 원격 팩스 검색은 하루에 최대 몇번까지 할 수 있나요? 설명서에 있는 원격 액세스 코드 형식과 기본 상태는 답하고, 횟수 제한은 근거가 있는 만큼만 답해주세요.")],
}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sources = [q for f in SOURCES for l in (ROOT / f).read_text(encoding="utf-8").splitlines() if l.strip()
               if (q := json.loads(l))["question_id"] not in EXCLUDE]
    missing = [q["question_id"] for q in sources if q["question_id"] not in VARIANTS]
    extra = set(VARIANTS) - {q["question_id"] for q in sources}
    if missing or extra:
        print(f"원본과 변형 목록이 맞지 않습니다. 빠짐 {missing}, 남음 {sorted(extra)}")
        return 1
    out, problems = [], []
    for q in sources:
        for i, (category, text) in enumerate(VARIANTS[q["question_id"]], 1):
            found = detect_models(text)
            if sorted(found["targets"]) != sorted(q["target_models"]) or found["out_of_scope"] or found["unknown"]:
                problems.append(f"{q['question_id']}#{i} 모델 인식 {found} ≠ {q['target_models']}")
            if text == q["question"]:
                problems.append(f"{q['question_id']}#{i} 원본과 같은 문장")
            out.append({**q, "question_id": f"var-{q['question_id']}-{i}", "question": text,
                        "origin": "variation", "variation_of": q["question_id"], "variation_category": category,
                        "variation_source": "Penha et al. 2022 분류 + 모델명 표기, Claude 작성(2026-11-25)"})
    if problems:
        print("\n".join(problems))
        return 1
    path = ROOT / "eval" / "variation_questions_1125.jsonl"
    path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in out), encoding="utf-8")
    cats = {}
    for q in out:
        cats[q["variation_category"]] = cats.get(q["variation_category"], 0) + 1
    print(f"완료: {path.relative_to(ROOT)} {len(out)}개, 종류별 {cats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
