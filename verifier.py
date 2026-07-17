"""
수치 검증 모듈

2단계 검증:
  1단계: 보고서 수치를 원본 기사 본문과 문자열 대조 (LLM 없이, 순수 regex + string matching)
  2단계: 원본 기사에서 확인되지 않은 수치를 Google Search로 여러 언론사 교차 확인 (보조)
"""

import re
import unicodedata
from dataclasses import dataclass, field


# ── 수치 추출 패턴 ──────────────────────────────────────────────────────────────
# 추출 후 정규화해서 비교하므로, 최대한 넓게 잡아도 됨
_FIGURE_PATTERNS = [
    # 콤마 포함 환율/가격 (1,511.40원 / 160.12엔 / 7.24위안)
    r'\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*(?:원|엔|위안|달러)',
    # 소수점 포함 달러/원 (112.57달러 / 1511.40원)
    r'\d+\.\d+\s*(?:원|엔|위안|달러|%p?)',
    # 순수 퍼센트/퍼센트포인트 (3.582% / 0.25%p / -1.5%)
    r'[-+]?\d+(?:\.\d+)?\s*%p?',
    # 한국식 대단위 (5조원 / 15조 원 / 100억원 / 3,000억원)
    r'\d{1,3}(?:,\d{3})*\s*(?:조|억)\s*\d*\s*(?:억|만|원)?',
    # 배럴당 가격 (배럴당 112달러)
    r'배럴당\s*\d+(?:\.\d+)?\s*달러',
    # bp (25bp / 50bps)
    r'\d+\s*bps?',
]

_FIGURE_RE = re.compile('|'.join(_FIGURE_PATTERNS), re.IGNORECASE)

# 핵심 숫자만 추출 (단위/콤마/공백 제거)
_DIGITS_RE = re.compile(r'[\d.]+')


@dataclass
class VerificationResult:
    raw_figure: str                      # 보고서 원문 수치
    normalized: str                      # 핵심 숫자값 (콤마·공백 제거)
    context_sentence: str                # 수치가 포함된 보고서 문장
    status: str = "unverified"           # confirmed / search_confirmed / corrected / unverified
    found_in: list[str] = field(default_factory=list)   # 확인된 기사 소스명
    corrected_to: str | None = None      # 수정값 (status=="corrected"일 때)
    search_note: str = ""                # Google Search 확인 메모


# ── 내부 유틸 ──────────────────────────────────────────────────────────────────

def _to_halfwidth(text: str) -> str:
    """전각 숫자/문자를 반각으로 변환"""
    return unicodedata.normalize("NFKC", text)


def _normalize(figure: str) -> str:
    """수치 문자열에서 핵심 숫자값만 추출 (비교용)"""
    s = _to_halfwidth(figure)
    s = s.replace(",", "").replace(" ", "")
    nums = _DIGITS_RE.findall(s)
    return "".join(nums)


def _is_meaningful(normalized: str) -> bool:
    """오탐 방지: 숫자가 너무 짧거나 평범하면 건너뜀"""
    # 소수점 포함이면 허용 (0.25 같은 값), 아니면 3자리 이상 요구
    if "." in normalized:
        return len(normalized.replace(".", "")) >= 2
    return len(normalized) >= 3


# ── FactVerifier ───────────────────────────────────────────────────────────────

class FactVerifier:
    def __init__(self, articles: list[dict]):
        self.articles = articles
        # 전체 기사 텍스트 풀 (정규화된 버전도 미리 생성)
        self._corpus_raw = " ".join(
            f"{a.get('title', '')} {a.get('body', '')}" for a in articles
        )
        self._corpus_norm = _normalize(self._corpus_raw)

    # ── 수치 추출 ──────────────────────────────────────────────────────────────

    def _extract_from_text(self, text: str) -> list[tuple[str, str]]:
        """(raw_figure, context_sentence) 리스트 반환"""
        results = []
        # 문장 분리 없이 전체 텍스트에서 직접 탐색 (소수점 절단 방지)
        for match in _FIGURE_RE.finditer(text):
            raw = match.group().strip()
            norm = _normalize(raw)
            if _is_meaningful(norm):
                # 전후 50자를 context로 사용
                s = max(0, match.start() - 50)
                e = min(len(text), match.end() + 50)
                context = text[s:e].strip()
                results.append((raw, context))
        return results

    def extract_report_figures(self, content: dict) -> list[tuple[str, str]]:
        """보고서 content_paragraphs + insight 전체에서 수치 추출"""
        pairs = []
        for section in content.get("sections", []):
            for para in section.get("content_paragraphs", []):
                pairs.extend(self._extract_from_text(para))
        insight = content.get("insight", "")
        if insight:
            pairs.extend(self._extract_from_text(insight))
        # 중복 제거 (같은 수치)
        seen: set[str] = set()
        unique = []
        for raw, ctx in pairs:
            norm = _normalize(raw)
            if norm not in seen:
                seen.add(norm)
                unique.append((raw, ctx))
        return unique

    # ── 1단계: 원본 기사 대조 ──────────────────────────────────────────────────

    def _find_in_articles(self, normalized: str) -> list[str]:
        """정규화된 수치를 각 기사에서 검색 -> 소스명 목록 반환"""
        found = []
        for a in self.articles:
            article_norm = _normalize(f"{a.get('title','')} {a.get('body','')}")
            if normalized in article_norm:
                found.append(a["source"])
        return found

    def verify_figures(self, content: dict) -> tuple[list[VerificationResult], list[VerificationResult]]:
        """
        1단계 검증: 보고서 수치를 원본 기사와 대조

        Returns:
            (verified_list, unverified_list)
        """
        pairs = self.extract_report_figures(content)
        if not pairs:
            return [], []

        print(f"    추출된 수치: {len(pairs)}건")

        verified, unverified = [], []
        for raw, ctx in pairs:
            norm = _normalize(raw)
            found = self._find_in_articles(norm)
            result = VerificationResult(
                raw_figure=raw,
                normalized=norm,
                context_sentence=ctx,
            )
            if found:
                result.status = "confirmed"
                result.found_in = list(set(found))
                verified.append(result)
            else:
                unverified.append(result)

        print(f"    원본 기사 확인: {len(verified)}건")
        if unverified:
            print(f"   [경고]  원본 기사 미확인: {len(unverified)}건 -> Google Search 교차 확인 예정")

        return verified, unverified

    # ── 수정 적용 ──────────────────────────────────────────────────────────────

    def apply_corrections(self, content: dict, all_results: list[VerificationResult]) -> dict:
        """corrected 상태인 수치를 보고서에 반영"""
        corrections = {r.raw_figure: r.corrected_to for r in all_results if r.status == "corrected" and r.corrected_to}
        if not corrections:
            return content

        def replace_in_text(text: str) -> str:
            for old, new in corrections.items():
                text = text.replace(old, f"{new}(수정됨)")
            return text

        for section in content.get("sections", []):
            section["content_paragraphs"] = [
                replace_in_text(p) for p in section.get("content_paragraphs", [])
            ]
        if "insight" in content:
            content["insight"] = replace_in_text(content["insight"])

        return content

    # ── 결과 출력 ──────────────────────────────────────────────────────────────

    @staticmethod
    def print_summary(all_results: list[VerificationResult]):
        """검증 결과 요약 출력"""
        confirmed   = [r for r in all_results if r.status == "confirmed"]
        s_confirmed = [r for r in all_results if r.status == "search_confirmed"]
        corrected   = [r for r in all_results if r.status == "corrected"]
        unverified  = [r for r in all_results if r.status == "unverified"]

        print("\n" + "=" * 60)
        print(" 수치 검증 결과")
        print("=" * 60)
        print(f"총 수치: {len(all_results)}건")

        if confirmed:
            print(f"\n 원본 기사 확인됨 ({len(confirmed)}건)")
            for r in confirmed:
                sources = " | ".join(r.found_in)
                print(f"   {r.raw_figure:<18}  ← {sources}")

        if s_confirmed:
            print(f"\n[검색] Google Search 교차 확인됨 ({len(s_confirmed)}건)")
            for r in s_confirmed:
                print(f"   {r.raw_figure:<18}  ← {r.search_note}")

        if corrected:
            print(f"\n[경고]  수치 수정됨 ({len(corrected)}건)")
            for r in corrected:
                print(f"   {r.raw_figure:<18} -> {r.corrected_to}  ({r.search_note})")

        if unverified:
            print(f"\n[오류] 확인 불가 ({len(unverified)}건)  ← 보고서 검토 권장")
            for r in unverified:
                note = f"  ({r.search_note})" if r.search_note else ""
                print(f"   {r.raw_figure:<18}{note}")

        print("=" * 60)
