#!/usr/bin/env python3
"""
FICC 시사 스터디 자동화 봇
공신력 있는 매체의 기사를 실제로 수집한 후 Gemini로 보고서를 생성합니다.

사용법: python main.py
"""

import json
import sys
import os
from dotenv import load_dotenv
from gemini_client import GeminiClient
from docx_builder import build_docx
from news_crawler import fetch_articles
from verifier import FactVerifier


def load_config() -> dict:
    """config.json에서 설정을 로드합니다."""
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        print("[오류] config.json 파일을 찾을 수 없습니다.")
        print("   config.json을 생성하고 API 키, 기수, 이름을 설정해주세요.")
        sys.exit(1)

    required = ["name", "generation"]
    for field in required:
        if not config.get(field):
            print(f"[오류] config.json에 '{field}' 값이 비어있습니다.")
            sys.exit(1)

    config.setdefault("model", "gemini-3-flash-preview")
    config.setdefault("output_dir", "./output")
    config.setdefault("crawl_days", 7)

    return config


def load_api_key() -> str:
    """환경변수(또는 .env 파일)에서 Gemini API 키를 로드합니다."""
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("[오류] GEMINI_API_KEY 환경변수가 설정되지 않았습니다.")
        print("   .env 파일에 GEMINI_API_KEY=<발급받은 키> 를 추가하거나")
        print("   export GEMINI_API_KEY=<발급받은 키> 로 환경변수를 설정해주세요.")
        sys.exit(1)
    return api_key


def display_topics(topics: list[dict]) -> int:
    
    """주제 후보를 표시하고 사용자 선택을 받습니다."""
    print("\n" + "=" * 60)
    print(" 이번 주 FICC 핫 이슈 후보")
    print("=" * 60)

    for i, topic in enumerate(topics, 1):
        category = topic.get("category", "")
        title = topic.get("title", "")
        summary = topic.get("summary", "")
        sources = topic.get("source_articles", [])
        print(f"\n  [{i}] [{category}] {title}")
        print(f"      {summary}")
        if sources:
            print(f"      근거 기사: {', '.join(sources)}")

    print("\n" + "-" * 60)

    while True:
        try:
            choice = input("\n 주제 번호를 선택하세요 (1-3): ").strip()
            choice_num = int(choice)
            if 1 <= choice_num <= len(topics):
                return choice_num - 1
            else:
                print(f"   1~{len(topics)} 사이의 번호를 입력해주세요.")
        except ValueError:
            print("   숫자를 입력해주세요.")
        except KeyboardInterrupt:
            print("\n\n종료합니다.")
            sys.exit(0)


def main():
    """메인 실행 함수"""
    print("\n" + "=" * 60)
    print(" FICC 시사 스터디 자동화 봇")
    print("=" * 60)

    # 1. 설정 로드 (API 키는 환경변수/.env에서)
    config = load_config()
    api_key = load_api_key()
    print(f"\n {config['generation']} {config['name']}")
    print(f" 모델: {config['model']}")

    # 2. 뉴스 크롤링
    print(f"\n 최근 {config['crawl_days']}일간 FICC 기사 수집 중...")
    articles = fetch_articles(days=config["crawl_days"])

    if not articles:
        print("\n[오류] 수집된 기사가 없습니다. 네트워크 연결 및 RSS 피드를 확인해주세요.")
        sys.exit(1)

    # 3. Gemini 클라이언트 초기화
    client = GeminiClient(
        api_key=api_key,
        model_name=config["model"],
    )

    # 4. 기사 기반 주제 추천
    try:
        topics = client.suggest_topics(articles)
    except Exception as e:
        print(f"\n[오류] 주제 추천 중 오류 발생: {e}")
        sys.exit(1)

    if not topics:
        print("\n[오류] 추천된 주제가 없습니다.")
        sys.exit(1)

    # 5. 사용자 주제 선택
    selected_idx = display_topics(topics)
    selected_topic = topics[selected_idx]
    print(f"\n 선택: {selected_topic['title']}")

    # 6. 기사 기반 콘텐츠 생성
    try:
        content = client.generate_content(
            topic_title=selected_topic["title"],
            topic_summary=selected_topic["summary"],
            articles=articles,
        )
    except Exception as e:
        print(f"\n[오류] 콘텐츠 생성 중 오류 발생: {e}")
        sys.exit(1)

    # 6.5 수치 검증
    print("\n 수치 검증 중...")
    verifier = FactVerifier(articles)

    # 1단계: 원본 기사 대조
    verified_list, unverified_list = verifier.verify_figures(content)
    all_results = verified_list[:]

    # 2단계: Google Search 교차 확인 (미검증 수치에 한해 보조 실행)
    if unverified_list:
        search_raw = client.verify_with_search(
            unverified_figures=[r.raw_figure for r in unverified_list],
            topic_context=selected_topic["title"],
        )
        # search 결과를 unverified_list에 병합
        search_map = {item["figure"]: item for item in search_raw}
        for result in unverified_list:
            sr = search_map.get(result.raw_figure, {})
            s_status = sr.get("status", "not_found")
            if s_status == "confirmed":
                result.status = "search_confirmed"
                result.search_note = sr.get("note", "")
            elif s_status == "corrected":
                result.status = "corrected"
                result.corrected_to = sr.get("corrected_to")
                result.search_note = sr.get("note", "")
            else:
                result.status = "unverified"
                result.search_note = sr.get("note", "")
        all_results.extend(unverified_list)

    # 수정 사항 반영 + 결과 출력
    content = verifier.apply_corrections(content, all_results)
    FactVerifier.print_summary(all_results)

    # 7. DOCX 생성
    print("\n 문서 생성 중...")
    try:
        output_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            config.get("output_dir", "./output")
        )
        filepath = build_docx(
            content=content,
            generation=config["generation"],
            name=config["name"],
            output_dir=output_dir,
        )
        print(f"\n 문서 생성 완료!")
        print(f" 저장 위치: {filepath}")
    except Exception as e:
        print(f"\n[오류] 문서 생성 중 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    print("\n" + "=" * 60)
    print(" 완료! 생성된 문서를 확인해주세요.")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
