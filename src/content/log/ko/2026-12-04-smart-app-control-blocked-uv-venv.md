---
title: "uv가 내려받은 Python 가상환경이 Windows에서 차단됐다"
description: "Windows 11에서 uv가 내려받은 Python 3.12로 만든 가상환경의 python.exe가 애플리케이션 제어 정책에 차단됐다. python.org 설치본 3.14.7로 바꾼 뒤 테스트 47개가 통과했다."
date: 2026-12-04
lang: ko
series: 실험로그
project: "JB_AI"
tags: ["uv", "파이썬", "Smart App Control", "Windows", "개인 AI 에이전트"]
sources:
  - { title: "uv 문서: Installing uv", url: "https://docs.astral.sh/uv/getting-started/installation/" }
  - { title: "uv 문서: Python versions", url: "https://docs.astral.sh/uv/concepts/python-versions/" }
hypothesis: "uv가 내려받은 Python 3.12 가상환경이 Smart App Control이 켜진 PC에서 실행될까?"
method: "uv 0.13.9로 가상환경을 만들고 실행 파일의 크기·서명·이벤트 로그를 비교했다."
result: "uv 관리 Python 가상환경은 차단 1건, python.org 3.14.7로 바꿔 테스트 47개 통과."
draft: false
---

| 매출 | 비용 | 시간 | 실패 |
|---|---|---|---|
| - | 0원 | - | 1건 |

## 무엇을 했나

텔레그램으로 지시하는 개인 AI 에이전트를 파이썬으로 직접 만들기로 했고, 2026년 11월 19일이 그 첫 단계였다. 계획은 패키지 관리 도구 uv를 쓰고, Python 3.12도 uv가 내려받게 하는 것이었다. PC에는 python.org 설치본 3.14.7만 있었고 uv는 없었다. 계획을 세울 때 여기까지는 확인했지만 Smart App Control 상태는 확인하지 않았다.

uv 0.13.9는 [공식 문서](https://docs.astral.sh/uv/getting-started/installation/)의 Windows 설치 명령으로 설치했다. 첫 `uv add`는 Python 3.12.16을 내려받아 가상환경(프로젝트 전용 파이썬 실행 환경)을 만들고 패키지 24개를 설치했다. 그런데 바로 다음 명령인 `uv add --dev ...`부터 uv 명령이 전부 실패했다.

```
error: Failed to query Python interpreter at C:\JB_AI\.venv\Scripts\python.exe
cause: 애플리케이션 제어 정책에서 이 파일을 차단했습니다. (os error 4551)
```

## 결과

Windows의 Code Integrity 이벤트 로그에는 19일 새벽 0시 17분과 0시 21분에 이벤트 3077과 3033이 남아 있었다. uv.exe가 `.venv\Scripts\python.exe`를 로드하려 했으나 Enterprise signing level 요구사항을 충족하지 못했다는 내용이었다. 그래서 실행 파일별로 크기와 서명을 비교했다.

| 실행 파일 | 크기 | 서명 | 실행 |
|---|---|---|---|
| uv가 내려받은 원본 python.exe (3.12.16) | - | 없음 | 실행됨 |
| 그 원본으로 만든 가상환경의 python.exe | 46,592바이트 | 없음 | 차단 |
| python.org 3.14.7로 만든 가상환경의 python.exe | 255,200바이트 | 유효 (Python Software Foundation) | 실행됨 |
| uv가 만든 pytest.exe | - | 없음 | 이번 확인에서는 실행됨 |

같은 원본으로 다른 폴더에 가상환경을 새로 만들어도 그 안의 python.exe는 똑같이 차단됐다. uv.exe 0.13.9와 ruff.exe 0.17.5는 서명이 유효했다.

레지스트리의 `VerifiedAndReputablePolicyState` 값은 1이었다. 이 값이 Smart App Control이 켜진 상태를 뜻한다고 봤지만, 공식 문서로 확인하지 않은 추측이다. uv가 내려받은 Python으로 가상환경을 만들 때는 python.exe 자리에 자체 실행 파일을 만들어 넣고, python.org 설치본일 때는 서명된 파일을 복사한다는 것도 파일 크기와 서명 차이로 미루어 본 추측이다. uv 소스로 확인하지 않았다.

uv가 내려받은 Python으로 만든 가상환경은 이 PC에서 쓸 수 없었다. 선택지는 python.org의 3.12를 winget으로 설치하는 것(`winget show`가 보여 준 버전은 3.12.10)과 이미 있는 3.14.7을 쓰는 것이었고, 3.14를 골랐다. Smart App Control 설정은 바꾸지 않았다.

[uv 문서](https://docs.astral.sh/uv/concepts/python-versions/)에 따르면 uv는 기본적으로 필요할 때 Python을 자동으로 내려받고, `python-preference` 설정으로 uv 관리 Python과 시스템 Python 중 무엇을 쓸지 정한다. `pyproject.toml`에 `python-preference = "only-system"`을 넣고 `.python-version`을 3.14로 바꿨다. 코드는 3.12에서도 돌도록 `requires-python = ">=3.12"`를 유지한다.

3.14 가상환경에서는 anthropic 2.10.0, python-telegram-bot 22.8, pytest 9.2.0 등 의존성이 설치되고 import됐다. 그 뒤 작성한 테스트 47개가 통과했다. uv가 만드는 실행 파일에는 서명이 없어서, 명령은 `uv run python -m pytest`처럼 `python -m` 형태로 실행하기로 했다. 쓰지 않게 된 uv 관리 Python 3.12.16은 `uv python uninstall 3.12`로 지웠다.

## 다음 행동

1단계인 텔레그램 에코를 실제 봇 토큰으로 확인한다. uv가 만든 실행 파일이 차단되는 경우가 생기는지도 계속 기록한다.

## 정리

**측정한 것**
- 비용: 0원 (무료 도구만 썼다)
- 시간: 재지 않았다. 첫 차단 기록은 0시 17분, 해결 확인은 2시 53분이지만 그 사이에 결정을 기다린 시간이 들어 있다
- 결과: 가상환경 python.exe 차단 1건. python.org 3.14.7로 바꾼 뒤 테스트 47개 통과

**확실한 것**
- uv가 내려받은 Python 3.12.16으로 만든 가상환경의 python.exe(46,592바이트, 서명 없음)는 폴더를 바꿔도 차단됐다.
- python.org 설치본 3.14.7로 만든 가상환경의 python.exe(255,200바이트, 서명 유효)는 실행됐다.
- 서명이 없는 원본 python.exe와 pytest.exe는 이번 확인에서 차단되지 않았다.

**아직 모르는 것**
- 레지스트리 값 1이 Smart App Control이 켜진 상태를 뜻하는지는 공식 문서로 확인하지 않았다. 그때까지는 가설로 둔다.
- 서명이 없어도 통과하는 파일이 있는 이유, 곧 무엇을 기준으로 통과시키는지는 확인하지 못했다. 차단 사례가 더 생기면 기록해 비교한다.
- uv가 가상환경의 python.exe를 만드는 방식은 uv 소스로 확인하지 않았다.
