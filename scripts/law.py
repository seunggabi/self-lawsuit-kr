"""law.go.kr 원문을 읽는다. 문서를 고치거나 채점할 때 조문과 판례를 직접 확인하는 용도.

py scripts/law.py 민법 제544조 제548조
py scripts/law.py 판례 2020도6085          요지, 주문, 이유의 앞과 끝
py scripts/law.py 판례 2020도6085 --전문
"""
import re
import sys

import verify_citations as v

HEAD, TAIL = 5000, 2500


def squeeze(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def prec(number, full=False):
    text = squeeze(v.prec_text("https://www.law.go.kr/LSW/precInfoP.do?evtNo=" + number))
    start = text.find("【판시사항】")
    if start < 0:
        return "원문을 찾지 못했습니다. 사건번호를 확인하세요."
    # 본문 뒤에는 화면 단추 글자만 이어진다
    body = re.split(r" 저장 취소 저장 닫기", text[start:])[0]
    if full or len(body) <= HEAD + TAIL:
        return body
    order = re.search(r"【주\s*문】.*?(?=【이\s*유】)", body)
    return "\n".join([body[:HEAD], "", "[주문] " + (order.group(0) if order else "찾지 못함"), "",
                      f"[가운데 {len(body) - HEAD - TAIL}자 생략, 모두 보려면 --전문]", "", body[-TAIL:]])


def main(args):
    full = "--전문" in args
    args = [a for a in args if a != "--전문"]
    if len(args) < 2:
        print(__doc__)
        return 2
    if args[0] == "판례":
        for number in args[1:]:
            print(f"== {number}\n{prec(number, full)}\n")
        return 0
    law = v.law_text(args[0])
    for number in args[1:]:
        print(f"== {args[0]} {number}\n{squeeze(v.article(law, number)) or '없는 조문입니다.'}\n")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
