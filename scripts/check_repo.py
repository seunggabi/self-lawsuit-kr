"""문서끼리 어긋난 곳을 잡는다. 표준 라이브러리만 쓴다.

  py scripts/check_repo.py

검사: 끊긴 상대 링크, 없는 제목 앵커, README 에서 연결되지 않은 문서,
"공식 서식과 대조" 줄이 없는 서식, 대입표가 없는 사례 파일,
맨 위 "급하면 이것만" 표에 칸이 빠진 사례 파일,
600줄이 넘는 문서와 500자가 넘는 줄(examples 제외),
"법률 자문이 아닙니다" 문구가 없는 문서.
문제가 있으면 종료 코드 1.
조문·판례 인용은 verify_citations.py 가 따로 검사한다.
"""
import glob
import os
import re
import sys

# 사례 파일 맨 위 표에 반드시 있어야 하는 칸. 해당 없으면 "해당 없음"이라고 적는다.
QUICK = ["첫 행동", "가장 급한 기한", "사라지는 증거", "금액 계산", "낼 곳", "유리한 제도", "상대의 흔한 반박", "흔한 함정"]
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
        if f != "CONTRIBUTING.md" and "법률 자문이 아닙" not in text[f] and "법률 자문이 아니" not in text[f]:
            bad.append(f"'법률 자문이 아닙니다' 문구 없음: {f}")
        if f.startswith(("docs/", "cases/", "templates/", "examples/")) and not re.search(r"참고용으로만 쓰고, 내기 전에 직접 여러 번 검토해 주세요\*\*\(\[면책과 이용 조건\]", text[f][:1500]):
            bad.append(f"맨 위에 참고용 문구와 면책 링크 없음: {f}")
        if not f.startswith("examples/"):
            # 길이 상한. 내용을 넣기만 하면 찾기 어려워진다. 넘으면 나누거나 링크로 줄인다.
            lines = text[f].split("\n")
            if len(lines) > 600:
                bad.append(f"600줄 넘음({len(lines)}줄): {f}")
            for i, line in enumerate(lines, 1):
                if len(line) > 500:
                    bad.append(f"500자 넘는 줄: {f}:{i}")
        if f.startswith("cases/"):
            for k in QUICK:
                if f"| **{k}" not in text[f]:
                    bad.append(f"급하면 표에 '{k}' 칸 없음: {f}")
    print("\n".join(bad))
    print(f"문서 {len(files)}개, 문제 {len(bad)}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
