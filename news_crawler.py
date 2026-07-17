"""
뉴스 크롤러 모듈
공신력 있는 매체의 RSS 피드를 파싱하고 기사 본문을 수집합니다.
Gemini가 실제 기사 내용을 바탕으로만 보고서를 작성하도록 근거 데이터를 제공합니다.
"""

import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser
import trafilatura


# ── 수집 대상 RSS 피드 ──────────────────────────────────────────────────────────
RSS_FEEDS = {
    "연합뉴스_경제": "https://www.yna.co.kr/rss/economy.xml",
    "한국경제_경제": "https://www.hankyung.com/feed/economy",
    "한국경제_금융": "https://www.hankyung.com/feed/finance",
    "매일경제_경제": "https://www.mk.co.kr/rss/30100041/",
}

# ── FICC 관련 키워드 ────────────────────────────────────────────────────────────
FICC_KEYWORDS = [
    # Fixed Income
    "금리", "국채", "채권", "fomc", "기준금리", "연준", "fed", "통화정책",
    "인플레이션", "물가", "cpi", "국고채", "회사채", "스프레드", "yield",
    "quantitative", "한국은행", "bok", "treasury", "bond", "rate",
    # FX / Currency
    "환율", "달러", "원달러", "원/달러", "외환", "fx", "위안", "엔화",
    "자본유출", "경상수지", "wgbi", "currency", "forex", "exchange rate",
    # Commodities
    "원유", "wti", "브렌트", "brent", "구리", "금값", "원자재", "천연가스",
    "lme", "opec", "commodity", "crude", "copper", "gold", "natural gas",
]


def _parse_date(entry) -> datetime | None:
    """RSS 항목에서 발행일 파싱"""
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    for attr in ("published", "updated"):
        raw = getattr(entry, attr, None)
        if raw:
            try:
                return parsedate_to_datetime(raw).astimezone(timezone.utc)
            except Exception:
                pass
    return None


def _is_ficc_related(text: str) -> bool:
    """FICC 관련 키워드 포함 여부 확인"""
    lower = text.lower()
    return any(kw in lower for kw in FICC_KEYWORDS)


def _fetch_body(url: str) -> str | None:
    """trafilatura로 기사 본문 추출 (실패 시 None 반환)"""
    try:
        downloaded = trafilatura.fetch_url(url)
        if downloaded:
            text = trafilatura.extract(
                downloaded,
                include_comments=False,
                include_tables=False,
                no_fallback=False,
            )
            if text and len(text) > 150:
                return text[:3000]  # 3000자 상한
    except Exception:
        pass
    return None


def fetch_articles(days: int = 7, max_per_source: int = 20) -> list[dict]:
    """
    RSS 피드에서 최근 N일간의 FICC 관련 기사를 수집합니다.

    Args:
        days: 수집 기간 (기본 7일)
        max_per_source: 소스별 최대 수집 건수

    Returns:
        list of {title, source, url, published, body, is_full_body}
    """
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
    articles = []

    for source_name, feed_url in RSS_FEEDS.items():
        print(f"   [{source_name}] 피드 수집 중...")
        try:
            feed = feedparser.parse(feed_url)
        except Exception as e:
            print(f"   [{source_name}] RSS 파싱 실패: {e}")
            continue

        count = 0
        for entry in feed.entries:
            if count >= max_per_source:
                break

            # 날짜 필터
            pub_date = _parse_date(entry)
            if pub_date and pub_date < cutoff:
                continue

            title = getattr(entry, "title", "").strip()
            summary = (getattr(entry, "summary", "") or getattr(entry, "description", "")).strip()
            url = getattr(entry, "link", "").strip()

            # FICC 관련성 확인
            if not _is_ficc_related(f"{title} {summary}"):
                continue

            # 본문 크롤링 시도
            body = _fetch_body(url) if url else None
            is_full_body = body is not None
            if not body:
                # 전문 취득 실패 → RSS 요약으로 대체
                body = summary if summary else title

            articles.append({
                "title": title,
                "source": source_name,
                "url": url,
                "published": pub_date.strftime("%Y-%m-%d") if pub_date else "날짜 미상",
                "body": body,
                "is_full_body": is_full_body,
            })
            count += 1
            time.sleep(0.3)  # 서버 부하 방지

    print(f"   총 {len(articles)}건 수집 완료 "
          f"(전문 {sum(a['is_full_body'] for a in articles)}건 / "
          f"요약 {sum(not a['is_full_body'] for a in articles)}건)")
    return articles


def format_articles_for_prompt(articles: list[dict], max_chars_per_article: int = 1500) -> str:
    """
    기사 목록을 프롬프트에 삽입할 텍스트 형식으로 변환합니다.
    총 토큰을 줄이기 위해 기사당 최대 글자 수를 제한합니다.
    """
    lines = []
    for i, a in enumerate(articles, 1):
        body_preview = a["body"][:max_chars_per_article]
        label = "(전문)" if a["is_full_body"] else "(RSS 요약)"
        lines.append(
            f"[기사 {i}] {a['source']} | {a['published']}\n"
            f"제목: {a['title']}\n"
            f"내용 {label}: {body_preview}\n"
            f"출처 URL: {a['url']}"
        )
    return "\n\n---\n\n".join(lines)
