"""인지액과 지연손해금을 계산한다. 표준 라이브러리만 쓴다.

  py scripts/calc.py 인지 20000000
  py scripts/calc.py 이자 3000000 2026-01-10 2026-12-25 5

인지액: 민사소송 등 인지법 제2조(소장), 제3조(항소 1.5배, 상고 2배),
제7조(지급명령 10분의 1), 제16조(전자 제출 10분의 9).
송달료와 인도·등기 사건의 소송목적의 값은 계산하지 않는다. 납부 화면의 금액을 따른다.
결과는 참고용이다. 내기 전에 법원 납부 화면과 대조한다.
"""
import sys
from datetime import date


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


def demo():
    assert stamps(950_000)["소장"] == (4700, 4200)
    assert stamps(20_000_000)["소장"] == (95000, 85500)
    assert stamps(100_000)["소장"] == (1000, 900)
    assert stamps(950_000)["지급명령"] == (1000, 900)
    assert interest(2_500_000, date(2019, 7, 1), date(2019, 12, 20), 5) == (173, 59246)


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
    else:
        print(__doc__)
