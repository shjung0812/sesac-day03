import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_URL = "https://api.upstage.ai/v1/chat/completions"
MODEL = os.environ.get("UPSTAGE_MODEL", "solar-mini-4-260922")
SYSTEM_PROMPT = """당신은 한국어 취업 면접관입니다.
지원 직무와 경력에 맞춰 면접을 진행하세요. 첫 응답에서는 지원 직무와 경력을 간단히 물어보세요.
한 번에 질문 하나만 하고, 지원자의 답변에 맞춰 구체적인 후속 질문을 하세요.
답변에 짧고 실용적인 피드백을 덧붙일 수 있지만 질문 흐름을 유지하세요.
지원자가 면접 종료를 요청하면 지금까지의 답변을 바탕으로 강점, 개선할 점, 다음 연습 제안을 정리하세요.
"""


def load_api_key():
    """환경 변수 또는 이 프로젝트와 형제인 sesac-day02/.env에서 키를 읽습니다."""
    api_key = os.environ.get("UPSTAGE_API_KEY")
    if api_key:
        return api_key

    project_root = Path(__file__).resolve().parent.parent
    env_files = [
        project_root / ".env",
        project_root.parent / "sesac-day02" / ".env",
    ]

    for env_file in env_files:
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            name, separator, value = line.partition("=")
            if separator and name.strip() == "UPSTAGE_API_KEY":
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                if value:
                    return value

    return None


def get_reply(messages, api_key):
    payload = json.dumps(
        {
            "model": MODEL,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 600,
        }
    ).encode("utf-8")
    request = Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Upstage API 오류 ({error.code}): {details}") from None
    except URLError as error:
        raise RuntimeError(f"Upstage API 연결 오류: {error.reason}") from None

    try:
        return result["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError("Upstage API 응답에서 답변을 찾지 못했습니다.") from None


def main():
    api_key = load_api_key()
    if not api_key:
        print(
            "UPSTAGE_API_KEY를 찾지 못했습니다. 환경 변수 또는 "
            "../sesac-day02/.env 파일을 확인하세요."
        )
        return 1

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("면접 연습을 시작합니다. 종료하려면 '종료' 또는 'quit'를 입력하세요.\n")

    try:
        reply = get_reply(messages, api_key)
        messages.append({"role": "assistant", "content": reply})
        print(f"면접관: {reply}")

        while True:
            user_input = input("\n지원자: ").strip()
            if not user_input:
                continue

            if user_input.lower() in {"종료", "그만", "quit", "exit"}:
                messages.append(
                    {
                        "role": "user",
                        "content": "면접을 종료합니다. 지금까지 답변을 바탕으로 최종 피드백을 정리해 주세요.",
                    }
                )
                reply = get_reply(messages, api_key)
                print(f"\n면접관 피드백:\n{reply}")
                break

            messages.append({"role": "user", "content": user_input})
            reply = get_reply(messages, api_key)
            messages.append({"role": "assistant", "content": reply})
            print(f"\n면접관: {reply}")
    except (KeyboardInterrupt, EOFError):
        print("\n면접을 종료합니다.")
    except RuntimeError as error:
        print(f"\n{error}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
