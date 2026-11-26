window.DEMO_EXAMPLES = [
  {
    "kind": "정답형 · 사양 조회",
    "question": "HL-L2464DW의 기본 메모리 용량은 얼마인가요?",
    "abstained": false,
    "answer": "HL-L2464DW의 표준 메모리는 128 MB입니다.",
    "evidence": [
      {
        "document": "흑백 레이저 사용자 설명서",
        "page": 622
      }
    ],
    "latency_ms": 1438,
    "input_tokens": 276,
    "output_tokens": 40
  },
  {
    "kind": "미지원 기능 질문",
    "question": "MFC-L2805DW에 NFC(카드 인증) 기능이 있나요?",
    "abstained": false,
    "answer": "MFC-L2805DW 모델은 NFC 기능의 적용 대상 목록에 없어 해당 기능을 지원하지 않습니다.",
    "evidence": [
      {
        "document": "흑백 레이저 사용자 설명서",
        "page": 628
      }
    ],
    "latency_ms": 2328,
    "input_tokens": 2715,
    "output_tokens": 99
  },
  {
    "kind": "미지원 기능 질문",
    "question": "DCP-L2605DW에서 스캔한 문서를 FTP 서버로 바로 보낼 수 있나요?",
    "abstained": false,
    "answer": "DCP-L2605DW 모델은 FTP로 스캔 기능의 적용 대상 목록에 없어 해당 기능을 지원하지 않습니다.",
    "evidence": [
      {
        "document": "흑백 레이저 사용자 설명서",
        "page": 99
      }
    ],
    "latency_ms": 2828,
    "input_tokens": 3476,
    "output_tokens": 97
  },
  {
    "kind": "두 기종 비교",
    "question": "HL-L2464DW와 MFC-L2885DW의 A4 단면 인쇄 속도를 비교해 주세요. 무선 LAN으로 연결하면 속도가 달라지나요?",
    "abstained": false,
    "answer": "A4 단면 인쇄 속도는 HL-L2464DW가 분당 최대 28페이지, MFC-L2885DW가 분당 최대 34페이지로, MFC-L2885DW가 최대 6페이지/분 더 빠릅니다. 실제 속도는 문서 종류에 따라 달라질 수 있습니다. 무선 LAN으로 연결하면 인쇄 속도가 느려질 수 있으므로, 연결 방식에 따라 속도가 달라질 수 있습니다.",
    "evidence": [
      {
        "document": "흑백 레이저 사용자 설명서",
        "page": 627
      }
    ],
    "latency_ms": 2391,
    "input_tokens": 2998,
    "output_tokens": 123
  },
  {
    "kind": "절차 질문",
    "question": "HL-L2464DW에서 [양면 비활성화]라는 메시지가 나오며 양면 인쇄가 안 됩니다. 원인과 조치 방법은?",
    "abstained": false,
    "answer": "HL-L2464DW에서 [양면 비활성화]는 뒷면 커버가 제대로 닫히지 않았거나 양면 용지함이 완전히 장착되지 않았을 때 표시됩니다. 뒷면 커버를 딸깍 소리가 나며 고정될 때까지 닫고, 양면 용지함도 제품에 단단히 장착하십시오.",
    "evidence": [
      {
        "document": "흑백 레이저 사용자 설명서",
        "page": 444
      }
    ],
    "latency_ms": 2093,
    "input_tokens": 3632,
    "output_tokens": 109
  },
  {
    "kind": "근거 없는 질문",
    "question": "DCP-T830DW의 무상 보증 기간은 몇 년인가요?",
    "abstained": true,
    "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
    "evidence": [],
    "latency_ms": 1250,
    "input_tokens": 3805,
    "output_tokens": 25
  }
];
