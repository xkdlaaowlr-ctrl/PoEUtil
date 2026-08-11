# -*- coding: utf-8 -*-
"""
PoE 화폐 → 기준 화폐 변환기

■ 데이터 구조 (2026-08-06 개편)
  환율과 보유량을 **분리해서** 들고 있다.

    {
      "rates": [ {"name": "혈기생기", "base": "카오스", "chaos": 1, "rate": 20.9}, ... ],
      "held":  { "혈기생기": {"카오스": 1000}, "원시생기": {"카오스": 8800}, ... }
    }

  · rates 는 A:B 비율만 가진다.  보유량이 섞여 있지 않다.
  · held 는 **품목 → 기준 화폐 → 보유량** 겹사전이다 (EQ장).
    같은 품목을 기준별로 여러 줄 둘 수 있어서 **줄마다 따로** 센다.
    ⚠ 옛 꼴(품목 → 숫자)도 그대로 읽는다 (`migrate_held`).

  이렇게 나눈 이유 — 예전에는 한 줄에 환율과 보유량이 같이 있어서,
  「요청↔보유 뒤집기」로 품목과 기준이 바뀔 때 보유량이 옛 품목 기준으로 남아
  「혈기생기 1,000개」가 「카오스 1,000개」로 읽혔다. 구조를 나누면 그 일이 없다.

■ 계산
    환산값   = 보유량 ÷ 보유비 × 요청비              (소수점 포함 이론값)
    정수 정산 = 보유비:요청비 를 기약분수로 줄여 최소 거래 단위를 구하고,
                그 배수만큼만 거래해서 받는 값이 정수로 떨어지게 한다

■ 사용법
  python poe_convert.py                          표 출력
  python poe_convert.py -s                       더 유리한 환율까지 같이 제안
  python poe_convert.py set 야생생기 -r 52.5      환율 수정
  python poe_convert.py hold 야생생기 8961        보유량 수정
  python poe_convert.py add 신성생기 -r 31.2
  python poe_convert.py add 디바인 -p 193              (개당 카오스로 넣을 때)
  python poe_convert.py rm 신성생기
"""
import argparse
import json
import os
import sys
import unicodedata
from fractions import Fraction

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# exe(PyInstaller)로 묶이면 __file__ 은 삭제되는 임시 폴더를 가리킨다.
# 그래서 데이터는 항상 exe(또는 .py) 가 놓인 실제 폴더에 저장한다.
if getattr(sys, "frozen", False):
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "poe_currency.json")

BASE_CHAOS = "카오스"

DEFAULT_RATES = [
    {"name": "야생생기", "base": BASE_CHAOS, "chaos": 1, "rate": 52.44},
    {"name": "혈기생기", "base": BASE_CHAOS, "chaos": 1, "rate": 20.9},
    {"name": "원시생기", "base": BASE_CHAOS, "chaos": 1, "rate": 27.6},
    {"name": "카오스", "base": "디바인", "chaos": 1, "rate": 195},
]
DEFAULT_HELD = {}


# ── 표시 폭 (한글은 2칸) ────────────────────────────────────────────────
def w(s):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in str(s))


def pad(s, n, right=True):
    s = str(s)
    gap = " " * max(0, n - w(s))
    return gap + s if right else s + gap


# ── 핵심 계산 ──────────────────────────────────────────────────────────
def unit_of(chaos_ratio, rate):
    """보유비:요청비 를 기약분수로 → (팔 단위, 받을 단위)

    예) 요청비 1 · 보유비 20.9  →  209 팔고 : 10 받는다
        요청비 193 · 보유비 1   →    1 팔고 : 193 받는다
    """
    f = Fraction(str(rate)) / Fraction(str(chaos_ratio))
    return f.numerator, f.denominator


def settle(row, held=0):
    """환율 한 줄 + 보유량 → 정산 결과.

    ⚠ 화폐 교환소는 유저 호가라 화폐마다 기준 단위가 다르다.
       `base`(기본 "카오스")가 그 줄이 실제로 무엇과 거래되는지를 가리킨다.
       chaos 는 「요청 base 수량」, rate 는 「보유 화폐 수량」이다.

    held 는 이제 인자로 받는다. 환율 데이터에는 들어 있지 않다.
    """
    chaos_ratio, rate = row["chaos"], row["rate"]
    if rate <= 0 or chaos_ratio <= 0:
        return None
    held = max(0, int(held or 0))
    u_cur, u_chaos = unit_of(chaos_ratio, rate)
    units = held // u_cur
    sell = units * u_cur
    return {
        "name": row["name"],
        "base": row.get("base", BASE_CHAOS),   # 이 줄이 거래되는 기준 화폐
        "chaos_ratio": chaos_ratio,
        "rate": rate,
        "held": held,
        "per": chaos_ratio / rate,          # 화폐 1개가 기준 화폐 몇 개인가
        "raw": held / rate * chaos_ratio,   # 소수점 포함 이론값 (기준 화폐 단위)
        "u_cur": u_cur,
        "u_chaos": u_chaos,
        "units": units,
        "sell": sell,
        "get": units * u_chaos,             # 받을 값 (정수)
        "left": held - sell,
    }


def best_bundle(row, held=0):
    """보유량으로 가장 많이 받는 「걸어야 할 묶음」을 직접 찾는다.

    화폐 교환소는 `팔 개수 a : 받을 개수 b` 를 내가 정해서 건다.
    a/b 가 시장 비율 r 이상이면 사는 쪽에 손해가 없으므로 체결된다.
    그래서 **a/b ≥ r 인 정수쌍 중 b × (보유량 // a) 가 최대인 것**을 고르면 된다.

    ⚠ 예전 방식(환율을 0.01 씩 올려 훑기)은 이걸 놓쳤다.
       예) 혈기생기 20.83 · 1,000개
           기약분수 2083/100 → 최소 묶음 2,083개 → 0 카오스
           0.01 훑기      → 21.0 (묶음 21:1) → 47 카오스
           이 함수        → 묶음 125:6 (실효 20.8333, 시세 대비 +0.016%)
                            → 1,000개 전부 팔고 48 카오스

    ⚠ 속도 — 예전에는 받을 개수 b 를 1 부터 훑으면서 Fraction 을 곱했다.
       기준보다 싼 화폐를 많이 들고 있으면 b 가 200만까지 가서 최악 4.6초.
       refresh() 가 편집할 때마다 전 줄을 도니 그대로 창이 멈춘다.
       지금은 거래 횟수로 훑어 √보유량 번이면 끝난다 (같은 답, 1ms 미만).
    """
    chaos_ratio, rate = row["chaos"], row["rate"]
    if rate <= 0 or chaos_ratio <= 0:
        return None
    held = max(0, int(held or 0))
    if held <= 0:
        return None

    r = Fraction(str(rate)) / Fraction(str(chaos_ratio))   # 팔 화폐 개수 / 기준 1개
    p, q = r.numerator, r.denominator        # r = p/q. 루프 안에서는 정수만 쓴다

    # 받을 개수 b 를 1 부터 훑으면 b 가 수백만까지 간다 (기준보다 싼 화폐일수록 커진다).
    # 대신 **거래 횟수 t** 로 훑는다. 횟수를 정하면 나머지가 전부 따라 나온다.
    #
    #   t 번 채우려면   한 번에 파는 양 a ≤ 보유량 // t
    #   그 a 로 받을 수 있는 최대   b = floor(a / r)
    #
    # 그리고 보유량 // t 는 서로 다른 값이 √보유량 개밖에 없으므로,
    # 같은 값을 주는 t 구간은 통째로 건너뛴다. 8,961개면 190번이면 끝난다.
    best = None
    t = 1
    while t <= held:
        a_cap = held // t                    # 이 횟수로 채우려면 한 번에 이만큼까지
        b = a_cap * q // p                   # 그 양으로 받을 수 있는 최대 (floor(a_cap / r))
        if b > 0:
            a = (p * b + q - 1) // q         # ceil(r*b) — 시장 비율 이상이 되는 최소 판매량
            times = held // a                # a 를 줄인 만큼 횟수가 늘 수 있다
            got = b * times
            sell = a * times
            # 🔴 같은 값을 받는다면 **묶음이 작은** 쪽을 고른다.
            #    묶음은 한 번에 넘겨야 하는 최소 단위라, 크면 상대를 못 만나 아예 안 팔린다.
            #    예) 혈기생기 1,000개 · 둘 다 47 카오스
            #          21 : 1   ← 47회로 잘게 채워진다. 이쪽을 고른다
            #         984 : 47  ← 누군가 984개를 한 번에 받아야 성립
            #    총 판매량은 987 vs 984 로 3개 더 나가지만, 안 팔리는 것보다 낫다.
            if best is None or (got, -a, -sell) > (best[0], -best[2], -best[1]):
                best = (got, sell, a, b, times)
        t = held // a_cap + 1                # 같은 a_cap 을 주는 t 를 건너뛴다

    if not best:
        return None
    got, sell, a, b, times = best
    used = a / b                             # 실제로 걸게 되는 비율
    return {
        "a": a, "b": b, "times": times, "sell": sell, "get": got,
        "left": held - sell,
        "used_rate": used,
        "worse_pct": (used / float(r) - 1) * 100,   # 시세보다 얼마나 손해 보고 거는가
    }


def better_rates(row, held=0, span=0.6, step=0.01):
    """환율을 조금 손해 보면 단위가 잘게 쪼개져 오히려 더 받는 경우를 찾는다.

    (구식 — 지금은 best_bundle 이 더 정확하다. 비교용으로 남겨둔다.)"""
    base = settle(row, held)
    if not base or held <= 0:
        return []
    found = []
    n = int(round(span / step))
    for i in range(1, n + 1):
        r = round(row["rate"] + i * step, 4)     # 파는 쪽에 불리한 방향
        cand = settle({**row, "rate": r}, held)
        if cand and cand["get"] > base["get"]:
            found.append(cand)
    # 받는 값 내림차순 → 환율 손해가 적은 순
    found.sort(key=lambda x: (-x["get"], x["rate"]))
    return found[:3]


# ══ 🔴 보유량은 **줄마다** 따로다 (EQ장 · 2026-08-09 · 사용자 지시) ══════════
#
# 예전에는 `held` 가 **품목 이름 하나**로 묶여 있었다 (`{"혈기 생기 결정": 5900}`).
# 그래서 같은 품목을 **기준 화폐별로 두 줄** 둘 수가 없었다 —
# 두 줄이 똑같은 5,900개를 각자 다 팔았다고 쳐서 「전부 팔면」이 거짓이 되기 때문이다.
# (그 자리를 「중복」 경고로 막아 두고 있었다.)
#
# 🔴 이제 **(품목, 기준)마다 따로** 센다. 그래서 이렇게 적을 수 있다 —
#
#     혈기 생기 결정 : 카오스   3,000개
#     혈기 생기 결정 : 디바인   2,900개
#
# ⚠ **가진 것을 손으로 나눠 적어야 한다** (사용자가 그렇게 고른 것이다).
#   두 줄에 5,900 씩 적으면 11,800 개를 가진 것으로 친다 — 그건 적은 사람 몫이다.
#
# 자료 꼴은 **겹사전**이다. 읽을 수 있어야 해서 열쇠를 이어 붙이지 않았다 —
#
#     "held": { "혈기 생기 결정": { "카오스": 3000, "디바인": 2900 } }
#
# ⚠ 옛 꼴(`{"혈기 생기 결정": 5900}`)도 그대로 읽는다. 그 줄이 쓰던 기준에 얹는다
#   (`migrate_held`). 기준을 모르면 카오스로 본다.
def held_get(held, row):
    """그 줄의 보유량. `held` 는 겹사전이고 옛 꼴(숫자)도 받아 준다."""
    v = (held or {}).get(row["name"])
    if isinstance(v, dict):
        return int(v.get(row.get("base", BASE_CHAOS), 0) or 0)
    return int(v or 0)                       # 옛 꼴 — 기준을 안 가린다


def held_set(held, row, n):
    """그 줄의 보유량을 적는다. 0 이면 지운다 (빈 칸이 남지 않게)."""
    nm, base = row["name"], row.get("base", BASE_CHAOS)
    cur = held.get(nm)
    if not isinstance(cur, dict):
        cur = {} if cur in (None, 0) else {base: int(cur)}
    n = max(0, int(n or 0))
    if n:
        cur[base] = n
    else:
        cur.pop(base, None)
    if cur:
        held[nm] = cur
    else:
        held.pop(nm, None)


def held_pop(held, row):
    """그 줄의 보유량만 지운다 (같은 품목의 다른 기준은 남긴다)."""
    held_set(held, row, 0)


def migrate_held(held, rates):
    """옛 꼴(품목→숫자)을 겹꼴(품목→기준→숫자)로 올린다.

    🔴 **그 품목이 쓰던 기준**에 얹는다. 카오스로 몰아넣으면 거울·천벌처럼
       디바인 기준으로 쓰던 줄의 보유량이 엉뚱한 자리에 붙는다.
    """
    base_of = {}
    for r in rates or ():
        base_of.setdefault(r["name"], r.get("base", BASE_CHAOS))
    out = {}
    for nm, v in (held or {}).items():
        if isinstance(v, dict):
            d = {b: int(n) for b, n in v.items() if int(n or 0) > 0}
        else:
            d = {base_of.get(nm, BASE_CHAOS): int(v)} if int(v or 0) > 0 else {}
        if d:
            out[nm] = d
    return out


# ── 입출력 ─────────────────────────────────────────────────────────────
def load():
    """→ (rates, held)   옛 형식(리스트)도 읽어서 자동으로 나눈다."""
    if not os.path.exists(DB):
        save(DEFAULT_RATES, DEFAULT_HELD)
        return list(DEFAULT_RATES), dict(DEFAULT_HELD)

    with open(DB, encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict) and "rates" in data:
        rates = data.get("rates") or []
        held = data.get("held") or {}
    else:
        # 옛 형식: [{name, base, chaos, rate, held}, ...] → 분리 후 다시 저장
        rates, held = [], {}
        for r in data:
            nm = r["name"]
            rates.append({"name": nm, "base": r.get("base", BASE_CHAOS),
                          "chaos": r["chaos"], "rate": r["rate"]})
            if r.get("held"):
                held[nm] = max(held.get(nm, 0), int(r["held"]))
        save(rates, held)

    for r in rates:
        r.setdefault("base", BASE_CHAOS)
    # 🔴 옛 꼴(품목→숫자)이면 여기서 겹꼴로 올린다 (EQ장)
    return rates, migrate_held(held, rates)


def save(rates, held):
    def one(r):
        d = {"name": r["name"], "base": r.get("base", BASE_CHAOS),
             "chaos": r["chaos"], "rate": r["rate"]}
        if r.get("id"):
            d["id"] = r["id"]      # 웹 거래소 id — poe.ninja 시세를 붙일 때 쓴다
        return d
    clean = [one(r) for r in rates]
    with open(DB, "w", encoding="utf-8") as f:
        # 🔴 보유량은 **겹사전**이다 (품목 → 기준 → 개수 · EQ장). 0 은 안 적는다
        h = {}
        for nm, v in (held or {}).items():
            d = ({b: int(n) for b, n in v.items() if int(n or 0) > 0}
                 if isinstance(v, dict) else ({BASE_CHAOS: int(v)} if int(v or 0) else {}))
            if d:
                h[nm] = d
        json.dump({"rates": clean, "held": h}, f, ensure_ascii=False, indent=2)


COLS = [("품목", 10, False), ("기준", 9, False), ("요청비", 8, True), ("보유비", 8, True),
        ("환산값", 11, True), ("보유량", 9, True), ("팔 단위", 8, True),
        ("받을 단위", 10, True), ("횟수", 6, True), ("팔 화폐", 9, True),
        ("받을 값", 10, True), ("남는 화폐", 10, True)]


def show(rates, held, suggest=False):
    print()
    print("  " + "".join(pad(h, n, r) for h, n, r in COLS))
    print("  " + "-" * sum(n for _, n, _ in COLS))

    # 🔴 기준 화폐가 줄마다 다르므로 합계는 반드시 기준별로 따로 낸다.
    #    예전에는 전부 더해서 「카오스 21,497」 같은 뜻 없는 수가 나왔다.
    got, raw = {}, {}
    t_left = 0
    for row in rates:
        c = settle(row, held.get(row["name"], 0))
        if not c:
            print("  " + pad(row["name"], 10, False) + "  (환율·요청비가 0 이하)")
            continue
        vals = [c["name"], c["base"], f"{c['chaos_ratio']:g}", f"{c['rate']:g}",
                f"{c['raw']:,.2f}", f"{c['held']:,}", f"{c['u_cur']:,}",
                f"{c['u_chaos']:,}", f"{c['units']:,}", f"{c['sell']:,}",
                f"{c['get']:,}", f"{c['left']:,}"]
        print("  " + "".join(pad(v, n, r) for v, (_, n, r) in zip(vals, COLS)))
        got[c["base"]] = got.get(c["base"], 0) + c["get"]
        raw[c["base"]] = raw.get(c["base"], 0.0) + c["raw"]
        t_left += c["left"]

    print("  " + "-" * sum(n for _, n, _ in COLS))
    print()
    for b in got:
        print(f"  {b} 합계 {got[b]:,}"
              f"   (이론값 {raw[b]:,.2f} · 반올림 손실 {raw[b] - got[b]:,.2f})")
    print(f"  남는 화폐 합계 {t_left:,}")

    # ── 실제로 인게임에 걸어야 할 묶음 ──────────────────────────────
    print()
    print("  ── 이렇게 걸면 가장 많이 받습니다 (요청 : 보유) ──")
    for row in rates:
        h = held.get(row["name"], 0)
        c = settle(row, h)
        bb = best_bundle(row, h)
        if not bb or not c:
            continue
        mark = "  ★" if bb["get"] > c["get"] else "    "
        print(f"{mark}{pad(row['name'], 9, False)} "
              f"{bb['b']:,} {row.get('base', BASE_CHAOS)} : {bb['a']:,} {row['name']}"
              f"   → {bb['times']:,}회 · {bb['sell']:,}개 팔고 "
              f"{bb['get']:,} {row.get('base', BASE_CHAOS)}"
              f"   (남 {bb['left']:,} · 시세 대비 {bb['worse_pct']:+.3f}%)")
        if bb["get"] > c["get"]:
            print(f"      지금 비율 {row['rate']:g} 그대로면 {c['get']:,}뿐 "
                  f"— 최소 묶음이 {c['u_cur']:,}개라서")

    if suggest:
        print()
        print("  ── (구식) 환율을 0.01씩 올려 훑은 결과 ──")
        any_found = False
        for row in rates:
            h = held.get(row["name"], 0)
            for c in better_rates(row, h):
                b = settle(row, h)
                print(f"  {pad(row['name'], 10, False)} {row['rate']:g} → {c['rate']:g} "
                      f": 단위 {b['u_cur']:,} → {c['u_cur']:,}, "
                      f"받을 값 {b['get']:,} → {c['get']:,} (+{c['get'] - b['get']:,})")
                any_found = True
        if not any_found:
            print("  없음")
    print()


def find(rates, name):
    for r in rates:
        if r["name"] == name:
            return r
    return None


def main():
    p = argparse.ArgumentParser(description="PoE 화폐 → 기준 화폐 변환기")
    p.add_argument("-s", "--suggest", action="store_true", help="더 유리한 환율 제안")
    sub = p.add_subparsers(dest="cmd")

    a = sub.add_parser("add", help="환율 추가")
    a.add_argument("name")
    a.add_argument("-b", "--base", default=BASE_CHAOS, help="기준 화폐 (기본 카오스)")
    a.add_argument("-c", "--chaos", type=float, default=1, help="요청비 (기본 1)")
    a.add_argument("-r", "--rate", type=float, help="보유비  (기준 1 = N개)")
    a.add_argument("-p", "--per", type=float,
                   help="개당 기준 (1개 = N기준). 기준보다 비싼 화폐는 이걸 쓸 것")

    s = sub.add_parser("set", help="환율 수정")
    s.add_argument("name")
    s.add_argument("-b", "--base")
    s.add_argument("-c", "--chaos", type=float)
    s.add_argument("-r", "--rate", type=float, help="보유비  (기준 1 = N개)")
    s.add_argument("-p", "--per", type=float, help="개당 기준 (1개 = N기준)")

    h = sub.add_parser("hold", help="보유량 수정 (환율과 별개로 저장된다)")
    h.add_argument("name")
    h.add_argument("qty", type=int)

    d = sub.add_parser("rm", help="환율 삭제")
    d.add_argument("name")

    args = p.parse_args()
    rates, held = load()

    if args.cmd == "add":
        if find(rates, args.name):
            print(f"  이미 있습니다: {args.name}  (set 으로 수정하십시오)")
            return
        if args.per is not None:            # 1개 = N기준
            chaos, rate = args.per, 1
        elif args.rate is not None:         # 기준 1 = N개
            chaos, rate = args.chaos, args.rate
        else:
            print("  -r(보유비) 또는 -p(개당 기준) 중 하나는 있어야 합니다.")
            return
        rates.append({"name": args.name, "base": args.base,
                      "chaos": chaos, "rate": rate})
        save(rates, held)
        print(f"  추가: {args.name}  ({chaos:g} {args.base} : {rate:g} {args.name})")

    elif args.cmd == "set":
        row = find(rates, args.name)
        if not row:
            print(f"  없습니다: {args.name}")
            return
        if args.per is not None:
            row["chaos"], row["rate"] = args.per, 1
        for k, v in (("base", args.base), ("chaos", args.chaos), ("rate", args.rate)):
            if v is not None:
                row[k] = v
        save(rates, held)
        print(f"  수정: {args.name}")

    elif args.cmd == "hold":
        if not find(rates, args.name):
            print(f"  환율에 없는 품목입니다: {args.name}  (add 로 먼저 넣으십시오)")
            return
        held[args.name] = max(0, args.qty)
        save(rates, held)
        print(f"  보유량: {args.name} {held[args.name]:,}개")

    elif args.cmd == "rm":
        if not find(rates, args.name):
            print(f"  없습니다: {args.name}")
            return
        rates = [r for r in rates if r["name"] != args.name]
        held.pop(args.name, None)
        save(rates, held)
        print(f"  삭제: {args.name}")

    show(rates, held, suggest=args.suggest)


if __name__ == "__main__":
    main()
