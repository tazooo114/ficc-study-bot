# 포트폴리오 — 프로젝트 섹션

## FICC 시사 스터디 보고서 자동 생성 파이프라인

### 문제

- 금융 학회 시사 스터디에서 매주 FICC(채권·외환·원자재) 이슈 보고서를 지정 Word 양식으로 작성해 제출해야 했습니다.
- 주제 선정, 기사 리서치, 보고서 작성, 양식 서식 맞추기까지 매주 반복되는 수작업이었습니다.
- LLM에 작성을 맡길 경우 존재하지 않는 수치·URL을 생성하는 환각 문제가 있어, 그대로 제출용 문서에 쓸 수 없었습니다.

### 접근

- LLM이 자유롭게 지식을 생성하게 두지 않고, 실제 크롤링한 기사 본문만을 근거 자료로 프롬프트에 주입하는 grounding 방식을 택했습니다.
- 주제 추천과 본문 생성 단계에서는 Google Search 툴을 의도적으로 비활성화하여 제공된 기사 외 정보 사용을 차단했습니다.
- 생성 결과를 신뢰하지 않는다는 전제로, 보고서의 모든 수치와 URL을 사후 검증하는 단계를 파이프라인에 넣었습니다.
- 최종 사실 확인과 주제 선택은 사람이 하도록 CLI에서 주제 3개 중 1개를 선택하는 human-in-the-loop 구조로 설계했습니다.

### 아키텍처 및 해결 방법

```mermaid
flowchart TB
    subgraph B1["① 데이터 수집"]
        A1["RSS 피드 4개 수집<br/>(연합뉴스 · 한국경제×2 · 매일경제)<br/>최근 7일"] --> A2["FICC 키워드 필터링<br/>(약 50개: 금리 · 환율 · WTI 등)"]
        A2 --> A3["trafilatura 본문 추출<br/>(실패 시 RSS 요약 대체)"]
    end

    subgraph B2["② LLM 생성 — 기사 grounding"]
        C1["Gemini 주제 3개 추천<br/>기사 본문만 주입 · Search 툴 OFF<br/>temp 0.3"]
        HUMAN(["👤 사용자 주제 선택<br/>(human-in-the-loop, CLI)"])
        C2["Gemini 보고서 생성<br/>기사 본문만 주입 · Search 툴 OFF<br/>JSON 구조화 출력"]
        C1 --> HUMAN --> C2
    end

    subgraph B3["③ 검증 레이어"]
        V1["1단계: 수치 검증<br/>regex 6패턴 추출 → 정규화<br/>→ 원본 기사 문자열 대조 (LLM 미사용)"]
        Q{"원본 기사에서<br/>확인됨?"}
        V2["2단계: Google Search grounding<br/>미확인 수치만 배치 교차 확인"]
        V3["결과 분류 및 반영<br/>confirmed / search_confirmed /<br/>corrected(자동 수정) / unverified"]
        V4["URL 검증<br/>HTTP HEAD (timeout 5s)<br/>→ 깨진 링크 제거"]
        V1 --> Q
        Q -- "확인됨 (confirmed)" --> V3
        Q -. "미확인분만" .-> V2
        V2 --> V3
        V3 --> V4
    end

    subgraph B4["④ 문서 출력"]
        D1["python-docx 양식 재현<br/>A4 · 2열 테이블 · Pretendard<br/>좌: Keywords / 우: 본문"]
        D2[".docx 저장<br/>output/YYMMDD_제목.docx"]
        D1 --> D2
    end

    A3 --> C1
    C2 --> V1
    V4 --> D1
```

- **뉴스 수집**: 연합뉴스·한국경제·매일경제의 RSS 피드 4개에서 최근 7일간 기사를 수집하고, 약 50개의 FICC 키워드(금리, 환율, WTI 등)로 필터링했습니다. `trafilatura`로 기사 전문을 추출하고, 실패 시 RSS 요약으로 대체하며 전문/요약 여부를 메타데이터로 구분했습니다.
- **환각 억제**: 프롬프트에 "제공된 기사에 명시된 내용만 사용, 기사에 없는 수치는 생략, URL 임의 생성 금지" 규칙을 명시하고 temperature를 0.3으로 낮췄습니다.
- **2단계 수치 검증**: 6종의 regex 패턴(환율, %, %p, bp, 조/억 단위 등)으로 보고서 내 수치를 추출한 뒤, 콤마·공백·전각문자를 정규화해 원본 기사 텍스트와 문자열 대조했습니다. 1단계에서 확인되지 않은 수치만 Google Search grounding을 켠 Gemini 호출로 배치 교차 확인하고, 결과를 confirmed / search_confirmed / corrected / unverified 4단계로 분류해 리포트했습니다. corrected 수치는 본문에 자동 반영하고 "(수정됨)" 표기를 남겼습니다.
- **URL 검증**: 참고 링크 전체에 HTTP HEAD 요청(timeout 5초)을 보내 4xx/5xx 및 연결 실패 링크를 문서에서 제거했습니다.
- **양식 재현**: python-docx의 low-level OXML API로 스터디 지정 양식(A4, 2열 테이블 레이아웃, 좌측 Keywords 칼럼, Pretendard 3종 폰트, 네이비 컬러 규칙)을 코드로 재현했습니다.
- **기술 스택**: Python, Gemini API(google-genai, gemini-3-flash-preview), feedparser, trafilatura, python-docx, requests

### 결과

- 2026년 3월~5월, 8주분의 스터디 보고서를 이 파이프라인으로 생성해 실제 제출했습니다.
- 주제 리서치부터 양식 완성본까지의 수작업을 CLI 실행 1회 + 주제 선택 입력 1회로 대체했습니다.
- 생성 문서는 별도 서식 조정 없이 제출 양식과 동일한 레이아웃으로 출력됐습니다.
- 검증 파이프라인이 수치별 확인 상태(원본 확인/검색 확인/수정/미확인)를 실행 시마다 출력해, 제출 전 검토 범위를 미확인 수치로 좁혔습니다.
