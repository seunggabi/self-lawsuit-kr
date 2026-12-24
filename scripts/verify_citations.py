"""문서의 law.go.kr 조문 링크를 현행 법령 본문과 대조한다.

law.go.kr 은 없는 조문 주소에도 HTTP 200 을 준다. 그래서 링크가 열리는지만 봐서는
검증이 안 된다. 이 스크립트는 법령 본문을 직접 받아서 다음 두 가지를 본다.

1. 인용한 조문이 현행 법령에 실제로 있는가 (없으면 MISSING)
2. 링크가 있는 줄에 적힌 수치(3개월, 20년, 5천만원 등)가 그 조문 본문에 나오는가
   (안 나오면 CHECK: 사람이 읽어 볼 줄. 다른 조문의 수치를 같이 적은 줄도 걸린다)

실행: py scripts/verify_citations.py   (저장소 루트에서, 표준 라이브러리만 사용)
"""
import html
import pathlib
import re
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0"}
LINK = re.compile(r"https://www\.law\.go\.kr/법령/([^/)\s]+)(?:/(제\d+조(?:의\d+)?))?")
# 줄에서 뽑을 수치: 기간과 금액
NUM = re.compile(r"\d[\d,]*\s?(?:년|개월|주|일|만원|천만원|억원|원)|[일이삼사오육칠팔구십백천]+(?:천만|백만|만)원")
_cache = {}


def fetch(url, data=None):
    req = urllib.request.Request(url, data=data, headers=UA)
    return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "ignore")


def law_text(name):
    """법령 전체 본문을 평문으로 돌려준다. 못 받으면 빈 문자열."""
    if name not in _cache:
        try:
            page = fetch("https://www.law.go.kr/" + urllib.parse.quote("법령/" + name))
            seq = re.search(r'id="frm_lsiSeq"[^>]*value="(\d+)"', page)
            ef = re.search(r'id="frm_efYd"[^>]*value="(\d+)"', page)
            if not seq:
                _cache[name] = ""
                return ""
            body = urllib.parse.urlencode({
                "lsiSeq": seq.group(1), "efYd": ef.group(1) if ef else "",
                "urlMode": "lsInfoR", "nwJoYnInfo": "Y", "ancYnChk": "0",
            }).encode()
            raw = fetch("https://www.law.go.kr/LSW/lsInfoR.do", body)
            raw = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
            _cache[name] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))
        except Exception as exc:  # 네트워크 오류는 검증 실패로 센다
            print(f"FETCH-FAIL {name}: {exc}")
            _cache[name] = ""
    return _cache[name]


def article(text, jo):
    """'제347조' 조문 본문만 잘라 낸다. 없으면 None."""
    m = re.search(re.escape(jo) + r"\(", text)
    if not m:
        return None
    nxt = re.search(r"제\d+조(?:의\d+)?\(", text[m.end():])
    return text[m.start(): m.end() + nxt.start()] if nxt else text[m.start(): m.start() + 6000]


def norm(s):
    return re.sub(r"[\s,]", "", s)


# 모든 마크다운 링크. 판례로 볼지는 check_precedents 에서 고른다.
PREC = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
PREC_URL = re.compile(r"law\.go\.kr/(?:LSW/(?:prec|detc)InfoP\.do|판례/)")  # detc = 헌법재판소 결정
# 사건번호: 2012도14516, 2010다18829, 2019헌바1 등. "402조의2" 같은 조문은 걸리지 않게 사건부호를 한정한다.
CASENO = re.compile(r"\d{2,4}(?:가단|가합|가소|드단|드합|고단|고합|고정|도|다|므|두|누|마|그|모|스|후|허|나|노|르|헌가|헌바|헌마|다카|도합)\d+")
DATE = re.compile(r"(\d{4})[.\-]\s?(\d{1,2})[.\-]\s?(\d{1,2})")


def prec_text(url):
    """판례 페이지를 평문으로 돌려준다."""
    if url not in _cache:
        try:
            scheme, rest = url.split("://", 1)
            raw = fetch(scheme + "://" + urllib.parse.quote(rest, safe="/?=&%"))
            raw = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
            _cache[url] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))
        except Exception as exc:
            print(f"FETCH-FAIL {url}: {exc}")
            _cache[url] = ""
    return _cache[url]


def check_precedents(path, no, line):
    """판례 링크마다 링크 글자의 사건번호와 줄의 선고일이 판례 원문에 있는지 본다."""
    bad = good = 0
    links = [(lab, url) for lab, url in PREC.findall(line)
             if PREC_URL.search(urllib.parse.unquote(url)) or CASENO.search(lab)]
    for label, url in links:
        where = f"{path.relative_to(ROOT)}:{no}"
        page = norm(prec_text(url))
        cases = CASENO.findall(label)
        if not page:
            print(f"MISSING {where} 판례 페이지를 못 읽음: {url}")
            bad += 1
            continue
        wrong = [c for c in cases if c not in page]
        if not cases:
            print(f"CHECK   {where} 링크 글자에 사건번호가 없음: {label}")
        if wrong:
            print(f"MISSING {where} 판례 원문에 없는 사건번호: {', '.join(wrong)} ({url})")
            bad += 1
            continue
        if len(links) == 1:
            dates = [f"{y}.{int(m)}.{int(d)}." for y, m, d in DATE.findall(line.replace(url, ""))]
            off = [d for d in dates if d not in page]
            if off:
                print(f"CHECK   {where} 판례 원문에 없는 날짜: {', '.join(off)} ({label})")
        good += 1
    return good, bad


def main():
    missing = check = ok = 0
    prec_ok = 0
    for path in sorted(ROOT.rglob("*.md")):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            g, b = check_precedents(path, no, line)
            prec_ok += g
            missing += b
            for name, jo in LINK.findall(line):
                name = urllib.parse.unquote(name)
                text = law_text(name)
                where = f"{path.relative_to(ROOT)}:{no}"
                if not text:
                    print(f"MISSING {where} 법령을 못 찾음: {name}")
                    missing += 1
                    continue
                if not jo:
                    ok += 1
                    continue
                art = article(text, jo)
                if art is None:
                    print(f"MISSING {where} {name} {jo} 가 현행 본문에 없음")
                    missing += 1
                    continue
                ok += 1
                # 링크가 하나뿐인 줄만 수치를 대조한다. 여러 조문을 섞은 줄은 오탐이 많다.
                if len(LINK.findall(line)) == 1:
                    plain = re.sub(r"\[[^\]]*\]\([^)]*\)", "", line)
                    bad = [n for n in NUM.findall(plain) if norm(n) not in norm(art)]
                    if bad:
                        print(f"CHECK   {where} {name} {jo} 본문에 없는 수치: {', '.join(bad)}")
                        check += 1
    print(f"\n조문 확인 {ok}건, 판례 확인 {prec_ok}건, 없음 {missing}건, 수치 재확인 {check}건")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
