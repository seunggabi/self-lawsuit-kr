"""인지액, 지연손해금, 일부 갚은 뒤 남은 원금, 기한을 계산한다. 표준 라이브러리만 쓴다.

  py scripts/calc.py 인지 20000000
  py scripts/calc.py 이자 3000000 2026-01-10 2026-12-25 5
  py scripts/calc.py 충당 5000000 2019-07-01 2019-12-31 5 갚음 2019-12-20 3000000
  py scripts/calc.py 충당 5000000 2026-01-10 2026-12-25 5 이율 2026-11-02 12
  py scripts/calc.py 기한 2026-12-14 2주 기한.ics

충당: 갚은 돈을 이자에 먼저, 남으면 원금에 채운다(민법 제479조). 갚음과 이율은 여러 번 쓸 수 있다.
  이율 뒤의 날짜는 새 이율을 처음 쓰는 날이다(소장을 송달받은 날의 다음 날 등).
  빚이 여럿이거나, 순서를 따로 합의했거나, 물어 줄 비용이 있으면 맞지 않는다.
기한: 받은 날은 빼고 센다(민법 제157조, 제160조). 7일, 2주, 3개월처럼 적는다. 공휴일은 모른다.
  끝에 파일 이름을 적으면 휴대전화 달력에 넣을 파일을 만든다.

인지액: 민사소송 등 인지법 제2조(소장), 제3조(항소 1.5배, 상고 2배),
제7조(지급명령 10분의 1), 제16조(전자 제출 10분의 9).
송달료와 인도·등기 사건의 소송목적의 값은 계산하지 않는다. 납부 화면의 금액을 따른다.
결과는 참고용이다. 내기 전에 법원 납부 화면과 대조한다.
"""
import re
import sys
from datetime import date, timedelta
from fractions import Fraction


def floor100(x):
    # 제2조 제2항: 1천원 미만이면 1천원, 1천원 이상이면 100원 미만 버림
    return 1000 if x < 1000 else int(x) // 100 * 100


def stamp_raw(v):
    if v < 10_000_000:
        return v * 50 / 10000
    if v < 100_000_000:
        return v * 45 / 10000 + 5_000
    if v < 1_000_000_000:
        return v * 40 / 10000 + 55_000
    return v * 35 / 10000 + 555_000


def stamps(v):
    base = stamp_raw(v)
    # ponytail: 배수 적용 뒤 끝수 처리 순서는 조문에 명시가 없다. 납부 화면과 다르면 화면이 맞다.
    rows = {"소장": base, "지급명령": base / 10, "항소장": base * 1.5, "상고장": base * 2}
    # 전자 제출은 종이 인지액의 9/10, 100원 미만 버림(1,000원이면 900원). docs/civil/01 의 표와 같은 방법.
    return {k: (floor100(x), int(floor100(x) * 0.9) // 100 * 100) for k, x in rows.items()}


def interest(principal, start, end, rate):
    # 시작일과 끝 날을 모두 넣어 센다. 연 365일 기준(윤년 처리는 법원마다 다를 수 있다).
    days = (end - start).days + 1
    return days, int(principal * rate / 100 * days / 365)


def ledger(principal, start, end, rate, paid=(), rates=()):
    """기간마다 이율을 달리해 이자를 쌓고, 갚은 날까지의 이자부터 채운다. (줄들, 남은 이자, 남은 원금)"""
    if start > end or any(not start <= d <= end for d, _ in [*paid, *rates]):
        raise SystemExit("날짜를 확인하세요. 갚은 날과 이율이 바뀌는 날은 시작일과 끝 날 사이여야 합니다.")
    if principal <= 0 or rate < 0 or any(won <= 0 for _, won in paid) or any(r < 0 for _, r in rates):
        raise SystemExit("금액은 0보다 커야 하고 이율은 0 이상이어야 합니다.")
    rows, owed, day, rate = [], Fraction(0), start, Fraction(str(rate))
    # 갚은 날까지는 옛 원금으로 센다. 이율은 바뀌는 날의 전날까지 옛 이율로 센다
    events = sorted([(d, 1, won) for d, won in paid] + [(d - timedelta(1), 0, Fraction(str(r))) for d, r in rates] + [(end, 2, 0)])
    for last, kind, value in events:
        days = (last - day).days + 1
        if days > 0:
            owed += principal * rate / 100 * days / 365
            rows.append(f"{day} ~ {last} {days}일, 원금 {principal:,}원, 연 {float(rate):g}%")
            day = last + timedelta(1)
        if kind == 0:
            rate = value
        elif kind == 1:
            due = int(owed)
            to_interest = min(value, due)
            to_principal = min(value - to_interest, principal)
            principal -= to_principal
            owed = Fraction(due - to_interest)
            rows.append(f"  {last} 갚은 돈 {value:,}원: 이자 {to_interest:,}원, 원금 {to_principal:,}원에 채움. 남은 원금 {principal:,}원")
            if value > to_interest + to_principal:
                rows.append(f"  더 낸 돈 {value - to_interest - to_principal:,}원")
    return rows, int(owed), principal


def deadline(received, period):
    """받은 날은 빼고 센 마지막 날. 달은 달력대로 센다(민법 제160조)."""
    m = re.fullmatch(r"([1-9]\d*)(일|주|개월)", period)
    if not m:
        raise SystemExit("기간은 7일, 2주, 3개월처럼 적으세요.")
    n = int(m[1])
    if m[2] != "개월":
        return received + timedelta(n * (7 if m[2] == "주" else 1))
    first = received + timedelta(1)
    y, month = divmod(first.year * 12 + first.month - 1 + n, 12)
    try:
        return date(y, month + 1, first.day) - timedelta(1)
    except ValueError:  # 그 달에 해당하는 날이 없으면 그 달의 마지막 날
        return date(y + (month == 11), (month + 1) % 12 + 1, 1) - timedelta(1)


def weekday_before(d):
    return d - timedelta(max(0, d.weekday() - 4))


def calendar_file(day):
    # 사건 내용은 넣지 않는다. 달력은 다른 기기나 사람과 공유될 수 있다
    alarms = "".join(f"BEGIN:VALARM\nACTION:DISPLAY\nDESCRIPTION:서류 내는 날 확인\nTRIGGER:-P{n}D\nEND:VALARM\n" for n in (7, 3, 1))
    text = ("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//self-lawsuit-kr//calc//KO\nBEGIN:VEVENT\n"
            f"UID:{day:%Y%m%d}@self-lawsuit-kr\nDTSTAMP:{day:%Y%m%d}T000000Z\nDTSTART;VALUE=DATE:{day:%Y%m%d}\n"
            f"DTEND;VALUE=DATE:{day + timedelta(1):%Y%m%d}\nSUMMARY:서류 내는 날(늦어도 오늘)\n{alarms}END:VEVENT\nEND:VCALENDAR\n")
    return text.replace("\n", "\r\n")


def demo():
    assert stamps(950_000)["소장"] == (4700, 4200)
    assert stamps(20_000_000)["소장"] == (95000, 85500)
    assert stamps(100_000)["소장"] == (1000, 900)
    assert stamps(950_000)["지급명령"] == (1000, 900)
    assert interest(2_500_000, date(2019, 7, 1), date(2019, 12, 20), 5) == (173, 59246)
    # cases/civil/대여금.md 의 손 계산: 남은 원금 2,118,493원
    pay = [(date(2019, 12, 20), 3_000_000)]
    assert ledger(5_000_000, date(2019, 7, 1), date(2019, 12, 20), 5, pay)[1:] == (0, 2_118_493)
    # 이자보다 적게 갚으면 원금은 그대로: 118,493 - 100,000
    assert ledger(5_000_000, date(2019, 7, 1), date(2019, 12, 20), 5, [(date(2019, 12, 20), 100_000)])[1:] == (18_493, 5_000_000)
    # 365만원이면 연 5%는 하루 500원, 연 12%는 하루 1,200원: 10일 + 10일
    assert ledger(3_650_000, date(2026, 1, 1), date(2026, 1, 20), 5, rates=[(date(2026, 1, 11), 12)])[1:] == (17_000, 3_650_000)
    assert deadline(date(2026, 12, 14), "60일") == date(2027, 2, 12)
    assert deadline(date(2026, 12, 14), "2주") == date(2026, 12, 28)
    assert deadline(date(2026, 1, 31), "3개월") == date(2026, 4, 30)
    assert deadline(date(2026, 11, 29), "3개월") == date(2027, 2, 28)
    assert deadline(date(2026, 9, 30), "3개월") == date(2026, 12, 31)
    assert weekday_before(date(2027, 3, 14)) == date(2027, 3, 12)


if __name__ == "__main__":
    demo()
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "인지":
        print("서류        종이      전자")
        for k, (paper, elec) in stamps(int(a[1])).items():
            print(f"{k:<8}{paper:>10,}{elec:>10,}")
    elif len(a) == 5 and a[0] == "이자":
        d, won = interest(int(a[1]), date.fromisoformat(a[2]), date.fromisoformat(a[3]), float(a[4]))
        print(f"{d}일, 연 {a[4]}%: {won:,}원")
    elif len(a) >= 5 and len(a) % 3 == 2 and a[0] == "충당" and all(k in ("갚음", "이율") for k in a[5::3]):
        extra = list(zip(a[5::3], map(date.fromisoformat, a[6::3]), a[7::3]))
        rows, left, principal = ledger(int(a[1]), date.fromisoformat(a[2]), date.fromisoformat(a[3]), Fraction(a[4]),
                                       [(d, int(v)) for k, d, v in extra if k == "갚음"], [(d, Fraction(v)) for k, d, v in extra if k == "이율"])
        print("\n".join(rows))
        print(f"{a[3]}까지 남은 이자 {left:,}원, 남은 원금 {principal:,}원")
        print("빚이 여럿이거나 갚는 순서를 따로 합의했거나 물어 줄 비용이 있으면 이 계산이 맞지 않습니다.")
    elif len(a) in (3, 4) and a[0] == "기한":
        last = deadline(date.fromisoformat(a[1]), a[2])
        safe = weekday_before(last)
        print(f"세어 본 마지막 날: {last} ({'월화수목금토일'[last.weekday()]})")
        print(f"늦어도 이날까지 내세요: {safe} ({'월화수목금토일'[safe.weekday()]}). 공휴일이면 그 전 평일입니다.")
        print("받은 날부터 세는 기한만 맞습니다. 형사 항소처럼 선고한 날부터 세는 기한은 선고한 날을 넣으세요.")
        print("서류가 그날까지 도착해야 합니다. 통지서를 보고 담당 기관에 마지막 날을 확인하세요.")
        if len(a) == 4:
            with open(a[3], "x", encoding="utf-8", newline="") as f:
                f.write(calendar_file(safe))
            print("달력 파일:", a[3])
    else:
        print(__doc__)
