"""blog_bot 발행 어댑터: 정적 사이트(Astro) 저장소에 markdown을 쓰고 git push한다.

기존 WordPress/Ghost 발행 단계를 이 모듈의 publish()로 교체한다.
push가 곧 배포(Cloudflare Pages가 main 브랜치를 빌드).

환경변수
  LEAVE_LAB_REPO    로컬 클론 경로 (필수)
  LEAVE_LAB_BRANCH  기본 main
  LEAVE_LAB_NO_PUSH 1이면 커밋까지만 (로컬 확인용)
"""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Literal

Lang = Literal["ko", "th"]
Series = Literal["검증일지", "실험로그", "가이드"]
Verdict = Literal["GO", "NO-GO", "HOLD"]


@dataclass
class Source:
    title: str
    url: str


@dataclass
class Post:
    title: str
    description: str          # 20~160자. 검색 결과 스니펫
    body_md: str              # frontmatter 제외 본문
    lang: Lang = "ko"
    series: Series = "실험로그"
    date: date = field(default_factory=date.today)
    tags: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    verdict: Verdict | None = None
    slug: str | None = None   # 없으면 제목에서 생성
    draft: bool = False
    # 선택 항목 (content.config.ts의 분류·실험 카드). 없으면 frontmatter에 쓰지 않는다
    category: str | None = None    # 개발 | 자동화 | 수익 | 육아
    project: str | None = None     # 글감 메모의 project. 사이트가 연재(시리즈)로 묶는다 (src/series.ts)
    hypothesis: str | None = None  # EXPERIMENT CARD 한 줄씩
    method: str | None = None
    result: str | None = None


CATEGORIES = ("개발", "자동화", "수익", "육아")


class PublishError(RuntimeError):
    pass


def _slugify(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    return text[:80].strip("-") or "post"


def _yaml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_frontmatter(p: Post) -> str:
    if not (20 <= len(p.description) <= 160):
        raise PublishError("description은 20~160자")
    if p.series == "검증일지" and (not p.verdict or not p.sources):
        raise PublishError("검증일지는 verdict와 sources가 필수")
    lines = [
        "---",
        f"title: {_yaml_str(p.title)}",
        f"description: {_yaml_str(p.description)}",
        f"date: {p.date.isoformat()}",
        f"lang: {p.lang}",
        f"series: {p.series}",
    ]
    if p.verdict:
        lines.append(f"verdict: {p.verdict}")
    if p.category in CATEGORIES:
        lines.append(f"category: {p.category}")
    if (p.project or "").strip():
        lines.append(f"project: {_yaml_str(p.project.strip())}")
    lines.append("tags: [" + ", ".join(_yaml_str(t) for t in p.tags) + "]")
    if p.sources:
        lines.append("sources:")
        for s in p.sources:
            lines.append(f"  - {{ title: {_yaml_str(s.title)}, url: {_yaml_str(s.url)} }}")
    else:
        lines.append("sources: []")
    for key in ("hypothesis", "method", "result"):
        val = (getattr(p, key) or "").strip()
        if val:
            lines.append(f"{key}: {_yaml_str(val)}")
    lines.append(f"draft: {'true' if p.draft else 'false'}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


# 실측 2026-11-14·11-18: 새 PC(데스크탑)에서 첫 push가 자격 증명 창을 기다리며 멈췄다.
# 예약 실행이라 아무도 창을 못 보고, 프로세스가 죽을 때까지 발행 기록(meta)이 저장되지 않아
# 다음 실행마다 같은 글을 날짜만 바꿔 다시 커밋했다 — 한 메모가 3편으로 공개됐다.
# 창을 띄우지 말고 실패시키고, 끝없이 기다리지 않는다.
GIT_TIMEOUT = 180  # 초
_GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}


def _git(repo: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True,
                           env=_GIT_ENV, timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise PublishError(f"git {' '.join(args)} {GIT_TIMEOUT}초 안에 끝나지 않음 (자격 증명 확인)")
    if r.returncode != 0:
        raise PublishError(f"git {' '.join(args)} 실패: {r.stderr.strip()}")
    return r.stdout


def publish(post: Post) -> Path:
    """markdown 파일을 쓰고 커밋·푸시한다. 성공 시 파일 경로 반환.

    실패해도 파일은 남긴다(재시도 가능). 같은 slug가 있으면 덮어쓴다(수정 발행).
    """
    repo = Path(os.environ.get("LEAVE_LAB_REPO", "")).expanduser()
    if not repo.is_dir() or not (repo / ".git").exists():
        raise PublishError("LEAVE_LAB_REPO가 git 저장소가 아닙니다")
    branch = os.environ.get("LEAVE_LAB_BRANCH", "main")

    slug = post.slug or _slugify(post.title)
    # 같은 slug가 다른 날짜로 이미 있으면 그 파일을 고친다(주소·날짜 유지). 앞 실행이 커밋 뒤
    # 기록을 못 남기고 죽으면 다음 실행이 날짜만 바뀐 새 글을 또 만든다 — 위 GIT_TIMEOUT 주석.
    existing = sorted((repo / "src/content/log" / post.lang).glob(f"????-??-??-{slug}.md"))
    if existing:
        post = replace(post, date=date.fromisoformat(existing[0].name[:10]))
    rel = Path("src/content/log") / post.lang / f"{post.date.isoformat()}-{slug}.md"
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_frontmatter(post) + post.body_md.strip() + "\n", encoding="utf-8")

    _git(repo, "checkout", branch)
    _git(repo, "pull", "--ff-only", "origin", branch)
    _git(repo, "add", str(rel))
    status = _git(repo, "status", "--porcelain", str(rel))
    if not status.strip():
        return target  # 변경 없음
    _git(repo, "commit", "-m", f"post({post.lang}): {post.title}")
    if os.environ.get("LEAVE_LAB_NO_PUSH") != "1":
        _git(repo, "push", "origin", branch)
    return target


if __name__ == "__main__":
    # 로컬 확인: LEAVE_LAB_REPO=~/leave-lab LEAVE_LAB_NO_PUSH=1 python static_site.py
    demo = Post(
        title="발행 어댑터 동작 확인",
        description="blog_bot에서 정적 사이트로 발행되는지 확인하는 테스트 글입니다. 발행 후 삭제합니다.",
        body_md="## 확인\n\n이 글이 보이면 어댑터가 동작합니다.",
        series="실험로그",
        tags=["테스트"],
        draft=True,
    )
    print(publish(demo))
