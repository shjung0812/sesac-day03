# 3일차 바이브코딩 기초 실습 저장소

Codex에 요청해 자기소개 웹 페이지를 만들고, 공개된 매장 정보를 모으는 수집 스크립트를 만든 뒤, 페이지를 Vercel로 배포합니다. 그다음 할 일 앱 과제와 뉴스 목록 수집 과제를 합니다. 실습 순서는 강의 사이트의 "3일차 함께 따라 하기 실습"과 "3일차 과제형 실습" 문서에 있습니다.

## 어디서 시작하나

| 구분 | 파일 또는 폴더 | 하는 일 |
|---|---|---|
| 함께 따라 하기 실습 | `index.html`, `requirements.md`, `AGENTS.md` (만들 파일) | 문서 "3일차 함께 따라 하기 실습"을 따라 Codex로 만듭니다 |
| 함께 따라 하기 실습 | `interview/chat.py` | Solar Mini 4 API를 호출하는 멀티턴 터미널 면접 챗봇입니다 |
| 함께 따라 하기 실습 | `error-practice/broken.py` | 일부러 오류를 넣은 연습용 파일입니다. 오류 메시지를 읽고 Codex에 다시 요청합니다 |
| 함께 따라 하기 실습 | `.vercelignore` | 페이지를 배포할 때 뺄 파일의 이름을 적는 목록입니다. 새 폴더를 만들면 이 목록에 폴더 이름을 추가합니다 |
| 함께 따라 하기 실습 | `collect/hollys_stores.py`, `hollys_stores.csv` | 할리스 매장 전체 목록을 페이지별로 수집합니다. CSV는 페이지마다 저장하고, 재실행하면 매장 ID가 이미 있는 행은 건너뜁니다 |
| 함께 따라 하기 실습 | `collect/` (만들 폴더) | 데이터 수집 스크립트와 요구사항 파일을 둡니다. 모은 CSV는 `.gitignore`에 `collect/*.csv` 줄을 더해 GitHub에 올리지 않습니다 |
| 과제형 실습 | `todo/requirements.md`, `todo/check-inputs.md`, `todo/design.webp` | 할 일 앱의 3줄 요구사항과 요구사항 체크리스트, 확인용 입력, 화면 시안입니다 |
| 과제형 실습 | `todo/app.py` (만들 파일) | 문서 "3일차 과제형 실습"을 따라 Codex로 만드는 할 일 앱입니다 |
| 과제형 실습 | `collect/aitimes.py`, `collect/requirements-aitimes.md` (만들 파일) | 과제 2의 AI타임스 뉴스 목록 수집 스크립트와 요구사항입니다 |
| 실습 자료 | `docs/flexible-work-manual-2024.pdf`, `docs/student-scores.csv` | PDF 문서 분석 실습에 쓰는 정부 문서(고용노동부 「일·생활 균형을 위한 유연근무 활용 매뉴얼」, 2024.10.)와 구글 시트 실습에 쓰는 가상 학생 20명의 점수입니다 |
| 시간이 남으면 | `resume/samples/` | 과제 3의 자소서 첨삭 에이전트를 시험할 때 쓰는 예시 자소서, 채용 공고, 회사 정보 파일입니다. 앱은 `resume` 폴더에 직접 만듭니다 |

## 할리스 매장 목록 수집

프로젝트 루트에서 실행합니다. 페이지마다 `hollys_stores.csv`에 체크포인트를 저장하며, 중단되면 같은 명령을 다시 실행해 이어서 수집할 수 있습니다.

```bash
python3 collect/hollys_stores.py
```

## 제출할 내용

오늘 배운 핵심 개념 두 가지(MCP와 스킬)에 관한 질문에 내 말로 답합니다. 제출 절차와 마감은 문서 "3일차 과제형 실습"의 08절을 따릅니다.

## 면접 챗봇 실행

프로젝트 루트에서 다음 명령을 실행합니다. 별도 패키지 설치 없이 Python 표준 라이브러리만 사용합니다.

```bash
python3 interview/chat.py
```

API 키는 `UPSTAGE_API_KEY` 환경 변수 또는 형제 폴더 `../sesac-day02/.env`에서 읽습니다. 면접 중 `종료`를 입력하면 지금까지의 답변에 대한 최종 피드백을 받습니다.

1. MCP는 Codex에게 무엇을 할 수 있게 해 주고, 오늘 실습에서 MCP로 한 일은?
   - 답:
2. 스킬은 무엇인가요?
   - 답:

## 제출 전 확인

마친 항목은 `[ ]` 안에 알파벳 `v`를 적어 `[v]`로 바꿉니다.

- [ ] `todo/requirements.md`와 화면 시안대로 `todo/app.py`를 만들었습니다
- [ ] 앱을 다시 켜도 할 일이 남는 것을 확인했습니다
- [ ] 데이터 수집(과제 2): `collect/requirements-aitimes.md`를 직접 썼고, `collect/aitimes.py`로 `collect/news_aitimes.csv`에 목록 10쪽을 모았으며, 같은 링크와 기사 본문이 없는 것을 확인했습니다
- [ ] MCP와 스킬 두 질문의 답을 적었습니다
