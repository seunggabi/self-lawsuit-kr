"""고소장·소장·신청서 초안의 형식과 앞뒤를 내기 전에 점검한다. 표준 라이브러리만 쓴다.

  py scripts/check_draft.py 내서류.md
  py scripts/check_draft.py 내서류.txt --today 2026-12-25
  py scripts/check_draft.py - < 내서류.txt
  py scripts/check_draft.py --self-test

파일 하나에 서류 하나만 넣는다. 결과는 "멈춤"(꼭 고칠 것)과 "확인"(직접 볼 것)으로 나온다.
멈춤이 있으면 종료 코드 1. 파일을 읽지 못하면 2.
이길지, 죄가 되는지는 판단하지 않는다. 초안을 저장하거나 밖으로 보내지 않는다.
개인정보가 새지 않게 초안의 글자는 출력하지 않고 줄 번호만 알린다.
"""
import argparse
import re
import sys
import unicodedata
from datetime import date

LAST = "형식 점검일 뿐이며 접수나 결과를 보증하지 않습니다"
STOP, LOOK = "멈춤", "확인"
DATE = re.compile(r"(?<![\d-])((?:19|20)\d\d)[ \t]*[년.\-/][ \t]*(\d{1,2})[ \t]*[월.\-/][ \t]*(\d{1,2})(?!\d|[,-]\d)")
# 작성일 줄: 날짜만 있거나, 날짜 뒤에 서명 자리가 있는 줄. 빈칸([ ]) 날짜도 자리는 있는 것으로 본다.
SLOT = r"(?:\[[^\]]*\]|[_○\d]+)"
DATED = re.compile(rf"\[날짜\].*(?:서명|날인)|(?:작성일:?)?(?:20)?{SLOT}(?:\([^)]*\))?[년.\-]{SLOT}[월.\-]{SLOT}[일.]*(?:$|.*(?:서명|날인|도장|\(인\)|㊞))")
# 앞날이 맞는 문맥: 날짜 바로 앞 25자와 바로 뒤 15자(줄이 바뀌어도 이어서 본다)
FUTURE_OK = re.compile(r"(변제기|기일|기한|기간|갚을|갚기로|만료|종료|끝나|예정|까지|약속)[^@]*@|@[일.\s\]]*(부터|까지|이후|이전|이? ?지나|만료|종료|끝나|예정|갚기로|갚겠)")
RRN = re.compile(r"(?<!\d)(\d\d)(\d\d)(\d\d)[ \t]*[-–]?[ \t]*([1-8])\d{6}(?!\d)")
QUOTE = re.compile(r"\"(?:[^\"\n]|\n(?!\s*\n)){0,300}\"|“[^”]{0,300}”|‘[^’\n]{0,300}’|'[^'\n]{0,300}'")
NUM = "[일이삼사오육칠팔구십백천만억조]"
HAN = rf"(?<![가-힣\d,])(?:금[ \t]*)?((?:\d[\d,]*[ \t]*)?{NUM}+(?:[ \t]{NUM}+)*)[ \t]*원정?"
DIGIT = r"(?:금|₩|￦)?[ \t]*(\d[\d,]*)[ \t]*원?정?"
AMOUNTS = [re.compile(rf"{HAN}[ \t]*\([ \t]*{DIGIT}[ \t]*\)"),
           re.compile(rf"(?<![\d,])(\d[\d,]*)[ \t]*원정?[ \t]*\([ \t]*{HAN}[ \t]*\)")]
EXHIBIT = re.compile(r"(?<![가-힣])([갑을병])\s*제?\s*(\d+(?:\s*,\s*\d+)*)\s*호증(?:\s*의\s*(\d+))?")
RANGE = re.compile(r"([갑을병])\s*제?\s*(\d+)\s*호증\s*(?:내지|부터|~)\s*[갑을병]?\s*제?\s*(\d+)\s*호증")

# (단계, 찾을 모양, 안내). 한 줄씩 본다. 인용문 속 말은 빼고 보는 것은 QUIET 에 둔다.
SIMPLE = [
    (STOP, r"[○〇◯]{2,}|_{2,}|\[(?!별지|도로명주소)|[갑을]\s*제\s*호증", "아직 채우지 않은 자리가 있습니다. 채우거나 필요 없으면 지워 주세요."),
    (STOP, r"확인 ?필요", "\"확인 필요\"라고 적힌 곳이 남아 있습니다. 확인한 뒤 고쳐 주세요."),
    (STOP, r"김갑동|이을순|010-0000-0000", "예시 이름이나 예시 전화번호가 남아 있습니다. 실제 내용으로 바꿔 주세요."),
    (LOOK, r"(?:법|법률|령|규칙|규정)[」』]?\s*제\s*\d+\s*조|(?:선고|자|대법원|헌법재판소)\s*\d{2,4}[가-힣]{1,3}\d+",
     "조문이나 판례를 인용했습니다. 번호와 내용을 https://www.law.go.kr 원문에서 확인해 주세요."),
]
QUIET = [
    (LOOK, r"씨발|(?<!다)시발(?!점|역|택시)|병신(?!년)|개새끼|지랄|좆|미친\s?(?:놈|년|새끼|인간)|사기꾼|양아치|또라이|쓰레기\s?같|파렴치",
     "욕설이나 깎아내리는 말이 있습니다. 상대가 한 말이면 따옴표로 묶고, 내 표현이면 있었던 일로 바꿔 주세요."),
    (LOOK, r"(?:것|거)\s?같(?:습니다|아요|다|음)|(?<![가-힣])아마도?(?![가-힣])|듯\s?(?:합니다|싶)|[을일할될갈올줄]지도 모[르릅]",
     "추측하는 말이 있습니다. 직접 겪은 일과 짐작을 나누고, 짐작이면 근거를 함께 적어 주세요."),
]


def head(words, tail=r"(?=\s|[(:：\]】>|*]|$)"):
    # 띄어 쓴 제목(청 구 취 지)도 잡는다
    return "(?:" + "|".join(r"\s*".join(w) for w in words.split("|")) + ")" + tail


CLAIM = [("청구취지", head("청구취지|청구의취지")),
         ("청구원인", rf"(?:{head('청구취지', '')}\s*및\s*)?" + head("청구원인|청구의원인|원인"))]
NEED = {  # 서류 이름: (내는 사람, 받는 곳, [(항목, 줄 첫머리 모양)])
    "소장": ("원고", r"(?:법원|지원)\S*(?:귀중|귀하)", [
        ("원고", head("원고")), ("피고", head("피고") + r"|피\s*고\s*\d"), *CLAIM,
        ("증거(입증방법)", head("입증방법|증거방법|증거목록|입증서류|증거"))]),
    "지급명령신청서": ("채권자", r"(?:법원|지원)\S*(?:귀중|귀하)", [
        ("채권자", head("채권자")), ("채무자", head("채무자") + r"|채\s*무\s*자\s*\d"), *CLAIM,
        ("증거(첨부서류)", head("입증방법|증거방법|증거목록|소명방법|소명자료|첨부서류|증거"))]),
    "고소장": ("고소인", r"\S(?:귀중|귀하)", [
        ("고소인", head("고소인")), ("피고소인(모르면 \"성명불상\")", head("피고소인") + r"|피\s*고\s*소\s*인\s*\d"),
        ("범죄사실", head("범죄사실|고소사실|고소내용")),
        ("증거", head("증거|증거자료|증거목록|증거방법|증거서류|입증방법|입증자료|첨부서류|첨부자료"))]),
}
DECOR = re.compile(r"^[\s#>*|\-•【\[<]*(?:(?:\d{1,2}|[가-하]|[ⅠⅡⅢⅣⅤⅥIVX]+)[.)]\s*)?[\s*【\[<]*")
SIGN = re.compile(r"서명|날인|도장|\(인\)|㊞")


def won(s):
    # 삼백만 -> 3000000, 2,000만 -> 20000000
    total = part = n = 0
    for t in re.findall(r"\d[\d,]*|\S", s):
        if t[0].isdigit():
            n = int(t.replace(",", ""))
        elif t in "일이삼사오육칠팔구":
            n = "일이삼사오육칠팔구".index(t) + 1
        elif t in "십백천":
            part, n = part + (n or 1) * 10 ** ("십백천".index(t) + 1), 0
        else:
            total, part, n = total + (part + n or 1) * 10000 ** ("만억조".index(t) + 1), 0, 0
    return total + part + n


def real_date(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def check(text, today):
    """(서류 이름, [(단계, 줄 번호 또는 0, 안내)])"""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n")
    lines = text.split("\n")
    tight = [re.sub(r"[\s#*]", "", s) for s in lines]
    heads = [DECOR.sub("", s) for s in lines]
    out = []
    kind = next((m[1] for t in tight if (m := re.fullmatch(r"(소장|고소장|지급명령신청서)(?:\(.*\))?", t))), None)
    unquoted = QUOTE.sub(lambda m: "\n" * m[0].count("\n"), text).split("\n")
    dated = [i for i, t in enumerate(tight) if DATED.match(t)]

    for i, s in enumerate(lines):
        before = " ".join(lines[max(0, i - 1):i]).rstrip() + " "
        no_link = re.sub(r"\[[^\]]*\]\([^)]*\)", "", s)
        out += [(lv, i + 1, msg) for lv, pat, msg in SIMPLE if re.search(pat, no_link)]
        out += [(lv, i + 1, msg) for lv, pat, msg in QUIET if re.search(pat, unquoted[i])]
        for y, m, d, c in RRN.findall(s):
            if "법인" not in s and real_date(("19" if c in "1256" else "20") + y, m, d):
                out.append((LOOK, i + 1, "주민등록번호로 보이는 숫자가 있습니다. 서류에 꼭 필요한 칸인지 보고, AI나 남에게 보여 줄 파일에서는 지워 주세요."))
        for m in DATE.finditer(s):
            day = real_date(*m.groups())
            if not day:
                out.append((STOP, i + 1, "달력에 없는 날짜가 있습니다. 날짜를 고쳐 주세요."))
            elif day > today and i not in dated and not FUTURE_OK.search(
                    re.sub(r"\s+", " ", before + s[:m.start()])[-25:] + "@" + s[m.end():m.end() + 15]):
                out.append((LOOK, i + 1, "오늘보다 뒤인 날짜가 있습니다. 이미 있었던 일이면 연도와 날짜를 고쳐 주세요."))
        for k, pat in enumerate(AMOUNTS):
            for m in pat.finditer(s):
                han, num = (m[1], m[2]) if k == 0 else (m[2], m[1])
                words = han.split()  # 앞말("이 삼백만원")이 붙었을 수 있어 뒤쪽만으로도 맞춰 본다
                if int(num.replace(",", "")) not in [won("".join(words[j:])) for j in range(len(words))]:
                    out.append((STOP, i + 1, "한글로 쓴 금액과 숫자로 쓴 금액이 서로 다릅니다. 하나로 맞춰 주세요."))

    if not dated:
        out.append((STOP if kind else LOOK, 0, "작성일이 보이지 않습니다. 서명 위에 날짜를 한 줄로 적어 주세요."))
    if kind:
        who, office, need = NEED[kind]
        after = [h for i in dated for h in heads[i + 1:i + 5]]
        # 서명 줄의 이름은 당사자 칸으로 치지 않는다
        tail = dated[-1] if dated and dated[-1] > len(lines) / 2 else len(lines)
        for name, pat in need:
            if not any(re.match(pat, h) and not SIGN.search(h) for h in heads[:tail]):
                out.append((STOP, 0, f"{name} 항목이 보이지 않습니다. 빠졌으면 넣어 주세요."))
        if kind == "고소장" and not re.search(r"고소이유|고소취지|처벌(?:을원|하여|해주|의사)", "".join(tight)):
            out.append((STOP, 0, "고소이유나 처벌을 원한다는 말이 보이지 않습니다. 넣어 주세요."))
        if not any(who in t and SIGN.search(t) and (t.startswith(who) or DATED.match(t)) for t in tight) \
                and not any(re.match(head(who), h) for h in after):
            out.append((STOP, 0, f"서명 자리가 보이지 않습니다. 날짜 아래에 \"{who} 이름 (서명 또는 날인)\"을 적어 주세요."))
        if not any(re.search(office, t) for t in tight):
            out.append((STOP, 0, ("낼 기관" if kind == "고소장" else "낼 법원") + " 이름이 보이지 않습니다. 맨 아래에 \"○○ 귀중\" 꼴로 적어 주세요."))
    out += exhibits(lines, heads, dated, kind)
    return kind, out


def exhibits(lines, heads, dated, kind):
    start = next((i for i, h in enumerate(heads) if re.match(head("입증방법|증거방법|증거목록|소명방법"), h)), None)
    if start is None:
        return []
    end = next((i for i in range(start + 1, len(lines)) if i in dated or re.match(head("첨부서류|첨부자료|별지"), heads[i])), len(lines))
    out, listed = [], {}
    for i in range(start, end):
        # 줄 첫 번호와 "/"나 쉼표 뒤의 번호만 목록으로 본다. 설명 속 번호("갑 제1호증의 번역문")는 뺀다.
        ms = [m for k, m in enumerate(EXHIBIT.finditer(lines[i])) if k == 0 or lines[i][:m.start()].rstrip().endswith(("/", ",", ";"))]
        r = RANGE.search(lines[i])
        keys = [(r[1], n, None) for n in range(int(r[2]), int(r[3]) + 1)] if r else [(m[1], int(n), m[3]) for m in ms for n in m[2].split(",")]
        for key in keys:
            if key in listed:
                out.append((STOP, i + 1, "증거 목록에 같은 번호가 두 번 있습니다. 번호를 다시 매겨 주세요."))
            listed[key] = i
    have = {k[:2] for k in listed}
    # 소장은 첫 서류라 갑 제1호증부터 모두 있어야 한다. 다른 서류는 앞서 낸 증거일 수 있어 "확인"에 둔다.
    level, note = (STOP, "") if kind == "소장" else (LOOK, " 앞서 낸 증거면 그대로 두셔도 됩니다.")
    for a in sorted({a for a, _ in have}):
        ns = {n for b, n in have if a == b}
        gap = [n for n in range(1 if kind == "소장" else min(ns), max(ns)) if n not in ns]
        if gap:
            out.append((level, start + 1, f"증거 목록에서 {a} 제{', '.join(map(str, gap))}호증이 빠져 있습니다. 번호를 확인해 주세요.{note}"))
    body = "\n".join("" if start <= i < end else s for i, s in enumerate(lines))
    letters = {a for a, _ in have} | ({"갑"} if kind == "소장" else set())
    for m in EXHIBIT.finditer(body):
        for n in map(int, m[2].split(",")):
            if m[1] in letters and (m[1], n) not in have:
                out.append((level, body.count("\n", 0, m.start()) + 1, f"본문에 쓴 {m[1]} 제{n}호증이 증거 목록에 없습니다. 목록에 넣거나 번호를 고쳐 주세요.{note}"))
    return out


def report(kind, found):
    rows = [f"서류 종류: {kind}" if kind else "서류 종류를 알아보지 못해 빠진 항목은 보지 않았습니다(소장, 고소장, 지급명령신청서만 봅니다)."]
    for level, title in ((STOP, "멈춤: 내기 전에 꼭 고쳐 주세요"), (LOOK, "확인: 직접 보고 판단해 주세요")):
        group = {}
        for lv, n, msg in found:
            if lv == level:
                group.setdefault(msg, set()).add(n)
        rows += ["", title] + [f"- {', '.join(map(str, sorted(ns))) + '번째 줄: ' if ns != {0} else ''}{msg}" for msg, ns in group.items()]
        rows += [] if group else ["- 찾은 것이 없습니다."]
    return "\n".join(rows + ["", LAST])


def read(path):
    if path != "-" and not path.lower().endswith((".md", ".txt")):
        raise ValueError("md 나 txt 파일만 읽습니다")
    raw = sys.stdin.buffer.read() if path == "-" else open(path, "rb").read()
    for enc in ("utf-8-sig", "cp949", "utf-16"):  # 메모장이 저장하는 꼴들
        try:
            return re.sub(r"(?m)^(\s*\d+)\\\.", r"\1.", raw.decode(enc))  # 문서 변환용으로 적은 "1\."
        except UnicodeError:
            pass
    raise ValueError("글자를 읽지 못했습니다. UTF-8 로 저장해 주세요")


GOOD = """소  장
원고  박하늘
      서울 어느 길 1
피고  최바다
청 구 취 지
1. 피고는 원고에게 금 삼백만원(3,000,000원)을 지급하라.
청 구 원 인
1. 원고는 2026. 3. 10. 돈을 빌려주었습니다(갑 제1호증). 변제기는
   2027. 3. 31.입니다. 영향을 미친 말은 "이 사기꾼아, 아마 못 받을 것 같다"입니다(갑 제2호증의 1, 2).
2. 이 사건 소장 부본 송달 다음 날부터 월 2,000만원(20,000,000원), 계좌 1234-56-78.
입 증 방 법
1. 갑 제1호증      이체 확인증
2. 갑 제2호증의 1  내용증명
             2  배달증명
첨 부 서 류
1. 소장 부본
2026. 12. 28.
원고  박하늘  (서명 또는 날인)
서울중앙지방법원  귀중
"""


def self_test():
    today = date(2026, 12, 25)
    assert check(GOOD, today) == ("소장", []), check(GOOD, today)
    assert [won(s) for s in ("삼백만", "천이백만", "일억오천만", "2,000만", "만")] == [3000000, 12000000, 150000000, 20000000, 10000]

    def hit(old, new, level, word, base=GOOD):
        assert old in base, old
        got = check(base.replace(old, new), today)[1]
        assert any(lv == level and word in msg for lv, _, msg in got), (new, got)

    for new in ("○○시", "[주소]", "____"):
        hit("서울 어느 길 1", new, STOP, "채우지 않은")
    hit("최바다", "이을순", STOP, "예시 이름")
    hit("서울 어느 길 1", "확인 필요", STOP, "확인 필요")
    hit("2026. 3. 10.", "2026. 2. 30.", STOP, "달력에 없는")
    hit("2026. 3. 10.", "2027. 3. 10.", LOOK, "오늘보다 뒤")
    hit("(3,000,000원)", "(30,000,000원)", STOP, "금액")
    hit("금 삼백만원(3,000,000원)", "3,000,000원(금 삼천만원)", STOP, "금액")
    hit("돈을 빌려주었습니다", "사기꾼에게 빌려주었습니다", LOOK, "깎아내리는")
    hit("돈을 빌려주었습니다", "빌려준 것 같습니다", LOOK, "추측")
    hit("돈을 빌려주었습니다", "민법 제598조에 따라 빌려주었습니다", LOOK, "law.go.kr")
    hit("돈을 빌려주었습니다", "빌려주었습니다(대법원 2000. 1. 1. 선고 99다1234 판결)", LOOK, "law.go.kr")
    hit("2026. 12. 28.\n", "", STOP, "작성일")
    hit("(갑 제1호증)", "(갑 제3호증)", STOP, "갑 제3호증이 증거 목록에 없")
    hit("2. 갑 제2호증의 1", "2. 갑 제1호증", STOP, "두 번")
    hit("2. 갑 제2호증의 1", "2. 갑 제3호증", STOP, "제2호증이 빠져")
    for old, word in (("원고  박하늘\n      ", "원고 항목"), ("피고  최바다", "피고 항목"), ("청 구 취 지", "청구취지"), ("청 구 원 인", "청구원인"),
                      ("입 증 방 법", "입증방법"), ("원고  박하늘  (서명 또는 날인)", "서명 자리"), ("서울중앙지방법원  귀중", "낼 법원")):
        hit(old, "", STOP, word)

    joined = GOOD.replace("확인증\n2. 갑", "확인증 / 갑")
    assert joined != GOOD and check(joined, today) == ("소장", []), check(joined, today)
    fake = "900101-" + "1234567"  # 시험용으로 지어낸 번호
    kind, got = check(GOOD.replace("서울 어느 길 1", fake), today)
    text = report(kind, got)
    assert "3번째 줄: 주민등록번호" in text and "900101" not in text and "1234567" not in text
    assert text.split("\n")[-1] == LAST

    crime = ("# 고 소 장\n## 1. 고소인\n- 성명: 박하늘\n## 2. 피고소인\n- 성명불상\n## 3. 고소취지\n처벌하여 주시기 바랍니다.\n"
             "## 4. 범죄사실\n2026년 10월 1일 때렸습니다.\n## 6. 증거자료\n- 사진\n2026년 12월 1일\n고소인 박하늘\n서울강남경찰서 귀중\n")
    assert check(crime, today) == ("고소장", []), check(crime, today)
    for old, word in (("## 1. 고소인", "고소인 항목"), ("## 2. 피고소인", "피고소인"), ("## 4. 범죄사실", "범죄사실"), ("## 6. 증거자료", "증거 항목"),
                      ("## 3. 고소취지\n처벌하여 주시기 바랍니다.", "고소이유"), ("서울강남경찰서 귀중", "낼 기관")):
        hit(old, "", STOP, word, crime)
    order = GOOD.replace("소  장\n", "지급명령신청서\n").replace("원고", "채권자").replace("피고", "채무자").replace("입 증 방 법", "")
    assert check(order, today) == ("지급명령신청서", []), check(order, today)
    print("자체 점검을 통과했습니다.")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="서류 초안의 형식을 점검합니다. " + LAST)
    p.add_argument("file", nargs="?", help="점검할 md 나 txt 파일. 표준입력은 -")
    p.add_argument("--today", type=date.fromisoformat, default=date.today(), help="오늘 날짜(예: 2026-12-25)")
    p.add_argument("--self-test", action="store_true", help="이 스크립트가 제대로 도는지 봅니다")
    a = p.parse_args()
    if a.self_test:
        return self_test()
    if not a.file:
        p.error("점검할 파일을 적어 주세요")
    try:
        text = read(a.file)
    except (OSError, ValueError) as e:
        print(f"파일을 읽지 못했습니다: {e}", file=sys.stderr)
        return 2
    kind, found = check(text, a.today)
    print(report(kind, found))
    return 1 if any(lv == STOP for lv, _, _ in found) else 0


if __name__ == "__main__":
    sys.exit(main())
