"""문서끼리 어긋난 곳을 잡는다. 표준 라이브러리만 쓴다.

  py scripts/check_repo.py

검사: 끊긴 상대 링크, 없는 제목 앵커, README 에서 연결되지 않은 문서,
"공식 서식과 대조" 줄이 없는 서식, 대입표가 없는 사례 파일.
문제가 있으면 종료 코드 1.
조문·판례 인용은 verify_citations.py 가 따로 검사한다.
"""
import glob
import os
import re
import sys

FENCE = re.compile(r"```.*?```", re.S)
LINK = re.compile(r"\]\(([^)\s]+)\)")


def anchors(text):
    # GitHub 방식: 소문자, 문장부호 제거, 공백은 하이픈
    out = set()
    for h in re.findall(r"^#{1,6}\s+(.+?)\s*$", FENCE.sub("", text), re.M):
        h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h)
        a = re.sub(r"[^\w\- ]", "", h.lower().replace("`", "")).replace(" ", "-")
        out.add(a)
    return out


def main():
    files = [f.replace("\\", "/") for f in glob.glob("**/*.md", recursive=True)]
    text = {f: open(f, encoding="utf-8").read() for f in files}
    bad = []
    for f, s in text.items():
        for target in LINK.findall(FENCE.sub("", s)):
            if re.match(r"[a-z]+:", target):
                continue
            path, _, frag = target.partition("#")
            dest = os.path.normpath(os.path.join(os.path.dirname(f), path)).replace("\\", "/") if path else f
            if dest not in text:
                if not os.path.exists(dest):
                    bad.append(f"끊긴 링크: {f} -> {target}")
                continue
            if frag and frag.lower() not in anchors(text[dest]):
                bad.append(f"없는 앵커: {f} -> {target}")
    readme = text.get("README.md", "")
    linked = {os.path.normpath(p).replace("\\", "/") for p in re.findall(r"\]\(([^)#\s]+\.md)", readme)}
    for f in files:
        if f.startswith(("docs/", "cases/", "templates/")) and f not in linked:
            bad.append(f"README 에 없음: {f}")
        if f.startswith("templates/") and "공식 서식과 대조" not in text[f]:
            bad.append(f"대조 줄 없음: {f}")
        if f.startswith("cases/") and "내 사실 대입표" not in text[f]:
            bad.append(f"대입표 없음: {f}")
    print("\n".join(bad))
    print(f"문서 {len(files)}개, 문제 {len(bad)}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
