"""
Gemini API 클라이언트 모듈
실제 크롤링된 기사를 바탕으로 주제 추천 및 콘텐츠 생성을 담당합니다.
Google Search 툴을 사용하지 않아 환각을 방지합니다.
"""

import json
import re
import requests
from google import genai
from google.genai import types
from prompts import get_topic_suggestion_prompt, get_content_generation_prompt
from news_crawler import format_articles_for_prompt


class GeminiClient:
    def __init__(self, api_key: str, model_name: str = "gemini-3-flash-preview"):
        """Gemini API 클라이언트 초기화"""
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name
        print(f" Gemini 모델 로드 완료: {model_name}")

    def _extract_json(self, text: str) -> dict:
        """응답 텍스트에서 JSON을 추출하고 파싱"""
        text = text.strip()
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            match = re.search(r"\{[\s\S]*\}", text)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            raise ValueError(f"JSON 파싱 실패: {e}\n응답 내용:\n{text[:500]}")

    def _validate_urls(self, content: dict) -> dict:
        """reference_links의 URL 접근 가능 여부를 검증합니다."""
        print("\n URL 유효성 검증 중...")
        headers = {"User-Agent": "Mozilla/5.0"}
        invalid_count = 0

        for section in content.get("sections", []):
            valid_links = []
            for link in section.get("reference_links", []):
                url = link.get("url", "")
                if not url or not url.startswith("http"):
                    continue
                try:
                    resp = requests.head(url, headers=headers, timeout=5, allow_redirects=True)
                    if resp.status_code < 400:
                        valid_links.append(link)
                    else:
                        print(f"   [경고]  접근 불가 (HTTP {resp.status_code}): {url}")
                        invalid_count += 1
                except requests.RequestException:
                    print(f"   [경고]  연결 실패 (제거됨): {url}")
                    invalid_count += 1
            section["reference_links"] = valid_links

        if invalid_count:
            print(f"   -> {invalid_count}개 URL 제거됨")
        else:
            print("   -> 모든 URL 유효")
        return content

    def suggest_topics(self, articles: list[dict]) -> list[dict]:
        """
        크롤링된 기사를 바탕으로 이번 주 FICC 핫 이슈 3개를 추천받습니다.
        Google Search 툴을 사용하지 않고 제공된 기사만 사용합니다.
        """
        print("\n 수집된 기사를 분석하여 주제 선정 중...")

        articles_text = format_articles_for_prompt(articles)
        prompt = get_topic_suggestion_prompt(articles_text)

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,  # 낮은 temperature로 일관성 확보
                max_output_tokens=4096,
                # Google Search 툴 사용 안 함 — 실제 기사만 사용
            ),
        )

        result = self._extract_json(response.text)
        return result["topics"]

    def verify_with_search(self, unverified_figures: list[str], topic_context: str) -> list[dict]:
        """
        원본 기사에서 확인되지 않은 수치를 Google Search로 여러 언론사 교차 확인합니다.
        단건씩 호출하지 않고 배치로 한 번에 처리합니다.

        Returns:
            [{"figure": "원본수치", "status": "confirmed/corrected/not_found",
              "corrected_to": str|None, "note": str}]
        """
        print(f"\n[검색] Google Search 교차 확인 중 ({len(unverified_figures)}건)...")

        numbered = "\n".join(f"{i+1}. {f}" for i, f in enumerate(unverified_figures))
        prompt = f"""한국 금융 보고서에서 추출된 수치들입니다.
주제 맥락: {topic_context}

Google Search를 통해 각 수치가 실제 한국 금융·경제 뉴스에서 보도된 값인지 여러 언론사에서 교차 확인해주세요.
(연합뉴스, 한국경제, 매일경제, Reuters, Bloomberg 등 공신력 있는 매체 기준)

확인할 수치:
{numbered}

다음 JSON 배열 형식으로만 응답하세요 (다른 텍스트 없이):
[
  {{
    "figure": "원본 수치 그대로",
    "status": "confirmed 또는 corrected 또는 not_found",
    "corrected_to": null,
    "note": "확인 결과 한 줄 요약 (예: '연합뉴스·한국경제 보도 일치' 또는 '실제 수치는 X임')"
  }}
]

- confirmed: 여러 언론사에서 동일한 수치 확인됨
- corrected: 수치가 틀렸고 올바른 값을 corrected_to에 기입
- not_found: 어느 매체에서도 확인 불가"""

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=2048,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
            result = self._extract_json(response.text)
            # 배열로 반환된 경우 처리
            if isinstance(result, list):
                return result
            # 혹시 {"results": [...]} 형태로 오는 경우
            if isinstance(result, dict):
                for key in ("results", "figures", "data"):
                    if key in result and isinstance(result[key], list):
                        return result[key]
        except Exception as e:
            print(f"   [경고]  Google Search 검증 실패: {e}")

        # 실패 시 전체 not_found 처리
        return [{"figure": f, "status": "not_found", "corrected_to": None, "note": "검색 오류"} for f in unverified_figures]

    def generate_content(self, topic_title: str, topic_summary: str, articles: list[dict]) -> dict:
        """
        크롤링된 기사를 바탕으로 선택된 주제의 보고서를 생성합니다.
        제공된 기사 내용만 사용하고 임의 사실을 생성하지 않습니다.
        """
        print(f"\n '{topic_title}' 주제로 보고서 작성 중...")

        articles_text = format_articles_for_prompt(articles)
        prompt = get_content_generation_prompt(topic_title, topic_summary, articles_text)

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                # Google Search 툴 사용 안 함 — 실제 기사만 사용
            ),
        )

        result = self._extract_json(response.text)
        result = self._validate_urls(result)
        return result
