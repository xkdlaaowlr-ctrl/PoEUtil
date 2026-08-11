# -*- coding: utf-8 -*-
"""용어 통일 — 「화폐 교환소」 / 「웹 거래소」.

  인게임  화폐 교환소   (공식 표기는 「화폐 교환」. 장소로 부를 때 「소」를 붙인다)
  홈페이지 웹 거래소     (공식 문구에는 이 말이 없다. 「아이템 대량 교환」과 헷갈리지 않게 웹을 붙인다)

🔴 순서 때문에 자리표(placeholder)를 거친다.
   그냥 '거래소'→'웹 거래소' 로 바꾸면 이미 '웹 거래소' 인 것이 '웹 웹 거래소' 가 된다.
   긴 표현부터 자리표로 접어두고 마지막에 한 번에 편다.

  --dry 를 붙이면 바뀔 줄만 보여주고 파일은 안 건드린다.
"""
import io
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

EX, MK = "\x01EX\x01", "\x02MK\x02"

# 긴 것부터. 앞에서 걸리면 뒤 규칙은 그 자리에 다시 안 걸린다
FOLD = [
    ("인게임 화폐 교환소", EX),
    ("인게임 교환소", EX),
    ("화폐 교환소", EX),
    ("교환소", EX),
    ("홈페이지 공식 거래 사이트", MK),
    ("홈페이지 거래소", MK),
    ("공식 거래 사이트", MK),
    ("웹 거래소", MK),
    ("거래소", MK),
]
UNFOLD = [(EX, "화폐 교환소"), (MK, "웹 거래소")]

FILES = [
    os.path.join(SRC, r"poe_convert.py"),
    os.path.join(SRC, r"poe_convert_gui.py"),
    os.path.join(SRC, r"poe_convert_gui_v02.py"),
    os.path.join(SRC, r"poe_db.py"),
    os.path.join(SRC, r"poe_ninja.py"),
    os.path.join(SRC, r"poe_picker.py"),
    os.path.join(SRC, r"poe_picker2.py"),
    os.path.join(SRC, r"README.md"),
    os.path.join(SRC, "..", r"POE_화폐변환기_개발기록.md"),
]
# 🔴 저장소 밖 파일은 없을 수 있다 (ES장) — 있는 것만 손댄다
_D = os.path.join(SRC, "..", "poe1_data")
if os.path.isdir(_D):
    FILES += [os.path.join(_D, f) for f in sorted(os.listdir(_D))
              if (f.endswith(".py") or f == "README.md") and not f.endswith(".bak")]
FILES = [f for f in FILES if os.path.exists(f)]



def convert(s):
    for a, b in FOLD:
        s = s.replace(a, b)
    for a, b in UNFOLD:
        s = s.replace(a, b)
    return s


def main():
    dry = "--dry" in sys.argv
    total = 0
    for p in FILES:
        if not os.path.exists(p):
            print("  (없음) %s" % p)
            continue
        src = io.open(p, encoding="utf-8").read()
        out = convert(src)
        if out == src:
            continue
        n = sum(1 for a, b in zip(src.splitlines(), out.splitlines()) if a != b)
        total += n
        print("%-52s %d줄" % (os.path.basename(p), n))
        if dry:
            sa, sb = src.splitlines(), out.splitlines()
            shown = 0
            for a, b in zip(sa, sb):
                if a != b and shown < 3:
                    print("    - %s" % a.strip()[:96])
                    print("    + %s" % b.strip()[:96])
                    shown += 1
        else:
            io.open(p, "w", encoding="utf-8").write(out)
    print("\n바뀐 줄 %d" % total)
    # 되돌아간 것이 없는지
    if not dry:
        bad = []
        for p in FILES:
            if not os.path.exists(p):
                continue
            s = io.open(p, encoding="utf-8").read()
            for w in ("웹 웹", "화폐 화폐", "인게임 화폐 교환소", "홈페이지 웹 거래소", EX, MK):
                if w in s:
                    bad.append((os.path.basename(p), w))
        print("겹친 자국: %s" % (bad or "없음"))


if __name__ == "__main__":
    main()
