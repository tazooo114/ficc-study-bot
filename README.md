# FICC 시사 스터디 자동화 봇

매주 토요일, FICC(Fixed Income, Currency, Commodities) 관련 주제를 자동으로 리서치하고 스터디 양식에 맞는 Word 문서를 생성합니다.

> **저장소 안내** — 이 레포에는 파이프라인 **코드**와 프로젝트 설명만 공개되어 있습니다.
> 실제 생성된 보고서(`.docx`/`.pdf`), 입력 참고자료, 비밀 키(`.env`, `config.json`)는
> `.gitignore`로 제외되어 커밋되지 않습니다. 프로젝트 개요는 [`PORTFOLIO_ficc.md`](./PORTFOLIO_ficc.md)를 참고하세요.

## 🚀 설치 및 설정

### 1. 의존성 설치
```bash
pip install -r requirements.txt
```

### 2. API 키 설정 (환경변수)
`.env.example`을 복사해 `.env`를 만들고 API 키를 입력하세요:
```bash
cp .env.example .env
```
```
GEMINI_API_KEY=발급받은_키
```
- 키 발급: [Google AI Studio](https://aistudio.google.com/apikey)
- `.env` 대신 셸 환경변수(`export GEMINI_API_KEY=...`)로 설정해도 됩니다
- `.env`와 `config.json`은 `.gitignore`에 포함되어 있어 커밋되지 않습니다

### 3. 설정 파일 수정
`config.json.example`을 `config.json`으로 복사한 뒤 자신의 정보로 수정하세요:
```bash
cp config.json.example config.json
```
```json
{
    "model": "gemini-3-flash-preview",
    "name": "본인 이름",
    "generation": "38기",
    "output_dir": "./output"
}
```

- **model**: 기본 `gemini-3-flash-preview`. 품질 향상이 필요하면 `gemini-3.1-pro-preview`로 변경
- **name / generation**: 보고서 상단에 표시될 기수와 이름
- **output_dir**: 생성된 docx 파일 저장 경로

### 4. Pretendard 폰트 설치
문서가 정상 표시되려면 PC에 [Pretendard 폰트](https://github.com/orioncactus/pretendard)가 설치되어 있어야 합니다.

## 📋 사용법

```bash
cd ficc-study-bot
python main.py
```

### 실행 흐름
1. Gemini가 이번 주 FICC 핫 이슈 3개를 추천
2. 터미널에서 번호를 입력하여 주제 선택
3. 선택된 주제로 구조화된 콘텐츠 자동 생성
4. 양식에 맞는 `.docx` 파일이 `./output/` 폴더에 저장

### 출력 예시
```
./output/250315_미국_기준금리_동결과_시장_영향.docx
```

## 📁 파일 구조

```
ficc-study-bot/
├── .env                 # GEMINI_API_KEY (커밋 금지)
├── config.json          # 기수, 이름, 모델 설정
├── main.py              # 메인 실행 (CLI 인터페이스)
├── gemini_client.py     # Gemini API 호출
├── docx_builder.py      # docx 생성 (양식 재현)
├── prompts.py           # 프롬프트 템플릿
├── requirements.txt     # 의존성
├── output/              # 생성된 docx 저장
└── README.md            # 이 파일
```

## ⚙️ 모델 변경
`config.json`에서 `model` 값만 변경하면 됩니다:
- `gemini-3-flash-preview`: 빠르고 저렴 (기본, 추천)
- `gemini-3.1-pro-preview`: 더 높은 품질 (비용 4배)

## 💡 팁
- 매주 토요일 자동 실행하려면 OS의 cron (Mac/Linux) 또는 작업 스케줄러 (Windows)를 설정하세요
- 생성된 문서는 직접 검토 후 수정/보완하는 것을 권장합니다
- 참고 차트 링크를 통해 직접 데이터를 확인하고 필요시 문서에 이미지를 추가하세요
