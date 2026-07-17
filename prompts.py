"""
프롬프트 템플릿 관리 모듈
실제 기사 본문을 주입하여 Gemini의 환각을 방지합니다.
"""

from datetime import datetime


def get_topic_suggestion_prompt(articles_text: str) -> str:
    """실제 수집된 기사를 바탕으로 이번 주 FICC 이슈 3개를 추천하는 프롬프트"""
    today = datetime.now().strftime("%Y년 %m월 %d일")
    return f"""당신은 한국의 FICC(Fixed Income, Currency, Commodities) 시장 전문 애널리스트입니다.
오늘 날짜는 {today}입니다.

아래는 최근 7일간 공신력 있는 매체에서 실제로 보도된 기사 목록입니다.

[중요 규칙]
- 반드시 아래 기사에 실제로 언급된 내용만을 근거로 주제를 선정하세요.
- 기사에 없는 사실, 수치, 이벤트를 추가하거나 만들어내지 마세요.
- 각 주제는 서로 다른 기사(또는 기사 묶음)를 근거로 해야 합니다.
- FI(채권/금리), FX(환율), Commodities(원자재) 각 카테고리에서 가능한 한 균형 있게 선정하세요.
- 설명 시 모든 문장의 종결 어미는 개조식 보고서 어투('~~함.', '~~임.', '~~됨.')로 작성하세요.

=== 수집된 기사 ===
{articles_text}
===================

위 기사들을 분석하여 이번 주 가장 중요한 FICC 이슈 3가지를 선정해주세요.
다음 JSON 형식으로만 응답해주세요 (다른 텍스트 없이 순수 JSON만):
{{
    "topics": [
        {{
            "title": "이슈 제목 (간결하게, 15자 내외)",
            "summary": "왜 이 이슈가 중요한지 2-3문장 설명 ('~~함.' 어투 사용)",
            "category": "FI/FX/Commodities 중 하나",
            "source_articles": ["기사 1", "기사 3"]
        }},
        {{
            "title": "이슈 제목",
            "summary": "설명",
            "category": "카테고리",
            "source_articles": ["기사 번호"]
        }},
        {{
            "title": "이슈 제목",
            "summary": "설명",
            "category": "카테고리",
            "source_articles": ["기사 번호"]
        }}
    ]
}}"""


def get_content_generation_prompt(topic_title: str, topic_summary: str, articles_text: str) -> str:
    """선택된 주제와 실제 기사를 바탕으로 보고서를 작성하는 프롬프트"""
    today = datetime.now().strftime("%Y년 %m월 %d일")
    return f"""당신은 한국의 FICC(Fixed Income, Currency, Commodities) 시장 전문 애널리스트입니다.
오늘 날짜는 {today}입니다.

아래는 이번 주 실제로 보도된 기사 목록입니다. 이를 바탕으로 대학 금융 스터디 그룹을 위한 심층 분석 보고서를 작성해주세요.

[핵심 규칙 - 반드시 준수]
1. 아래 제공된 기사에 명시된 내용만 사용하세요. 기사에 없는 수치, 날짜, 사실을 추가하지 마세요.
2. 수치(금리, 환율, 가격 등)는 기사에 명시된 값만 사용하세요. 기사에 없으면 해당 수치 언급을 생략하세요.
3. 출처 URL은 기사에 제공된 URL만 사용하세요. 임의로 URL을 생성하지 마세요.
4. 모든 문장 종결 어미는 개조식 보고서 어투('~~함.', '~~임.', '~~됨.')로 작성하세요.
5. 내용에 확실하지 않은 부분이 있으면 "기사에 따르면" 또는 "보도에 따르면"으로 출처를 명시하세요.

주제: {topic_title}
배경: {topic_summary}

=== 참고 기사 ===
{articles_text}
=================

다음 JSON 형식으로만 응답해주세요 (다른 텍스트 없이 순수 JSON만):
{{
    "title": "보고서 제목 (모든 섹션의 핵심 이슈를 아우르는 종합 제목. 신문 헤드라인처럼 전체 맥락을 한 줄로. 25자 내외)",
    "sections": [
        {{
            "keyword_name": "핵심 키워드/개념 이름 (예: FOMC, CPI, 국고채 등)",
            "keyword_description": "키워드 전체 명칭 + 한 줄 정의. 형식: '전체 명칭. 설명 (1문장)' 예시1: 'Federal Open Market Committee. 미국 연방준비제도의 통화정책을 결정하는 기구.' 예시2: '국제에너지기구. 글로벌 에너지 수급 현황을 분석하고 정책 방향을 제시하는 국제 기구.'",
            "subtitle": "소주제 제목 (1-2줄 요약 형태, 핵심 메시지를 담아서)",
            "content_paragraphs": [
                "세부 내용 첫 번째 단락. 제공된 기사에 근거한 구체적 내용. '~~함.' 어투 사용.",
                "세부 내용 두 번째 단락. 분석적 서술. '~~함.' 어투 사용."
            ],
            "reference_links": [
                {{
                    "source_name": "참고 매체명 및 기사 제목",
                    "url": "위 기사 목록에 있는 URL만 사용 (임의 생성 금지)",
                    "description": "해당 기사에서 참고한 내용 간단 설명"
                }}
            ]
        }}
    ],
    "insight": "전체 내용을 종합한 인사이트. 기사에 근거한 시장 전망, 투자 시사점 등을 3-5문장으로 작성. '~~함.' 어투 사용.",
    "sources": [
        "출처1: 매체명 - 기사 제목 (날짜) URL"
    ],
    "chart_references": [
        {{
            "description": "참고할 만한 차트/데이터 설명",
            "suggested_source": "FRED, 한국은행 경제통계시스템 등 공개 데이터 출처",
            "url": "공개 접근 가능한 데이터 URL (불확실하면 생략)"
        }}
    ]
}}

작성 지침:
- sections는 주제에 따라 2~4개로 구성하세요.
- 각 section의 content_paragraphs는 2~4개 단락으로 작성하세요.
- 한국과 미국 시장 양쪽의 시각을 기사에 근거하여 다뤄주세요.
- 인사이트는 단순 요약이 아니라 기사를 바탕으로 한 분석적 관점을 담아주세요.
- 모든 내용은 한국어로 작성하세요.
"""
