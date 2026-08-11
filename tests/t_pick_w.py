# -*- coding: utf-8 -*-
"""피커 버튼 글씨가 칸에 들어가나 — 창을 띄우지 않고 폭만 계산한다.

  창을 실제로 매핑해서 재려 했더니 grab_set 때문에 멈춘다.
  모달 크기는 고정(1120)이라 캔버스 폭은 계산으로 구할 수 있다.
"""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_pw_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
from tkinter import font as tkfont
import poe_db as DB
from poe_picker2 import CurrencyPicker

WIN = 1120                      # geometry 로 고정
CANVAS = WIN - (10 + 215 + 17) - (8 + 10 + 17)     # 왼쪽 트리·여백·스크롤바를 뺀 나머지
CHROME = 48 + 6 * 2 + 12 * 2    # 아이콘 + grid padx + 버튼 padding
MINW = 900                      # minsize. 창을 줄여도 이 폭까지는 버텨야 한다
CANVAS_MIN = MINW - 242 - 35

root = tk.Tk(); root.withdraw()
f = tkfont.Font(family="맑은 고딕", size=10)
con = DB.connect()


def label(r):
    v = r["venue"] if "venue" in r.keys() else None
    return ("★ " if False else "  ") + r["name"] + ("   〔웹 거래소〕" if v == "market" else "")


bad = 0
for name, rows in (("야수(페룰)", DB.items(con, q="페룰")), ("모두", DB.items(con)),
                   ("지도", DB.items(con, q="지도")), ("화폐", DB.items(con, cid=1)),
                   ("강탈", DB.items(con, q="계약"))):
    labs = [label(r) for r in rows[:CurrencyPicker.PAGE]]
    if not labs:
        continue
    c = None
    worst = max(f.measure(x) for x in labs)
    txt = max(labs, key=f.measure)
    for cw, tag in ((CANVAS, "기본 1120"), (CANVAS_MIN, "최소 900")):
        c = CurrencyPicker.cols_for(labs, cw)
        room = cw / c - CHROME
        ok = worst <= room
        bad += 0 if ok else 1
        print("  %-10s %d열 · %-9s 칸 %4dpx · 글씨 %4dpx  %-7s %s"
              % (name, c, tag, room, worst, "OK" if ok else "★넘침★", txt.strip()[:30]))
print()
print("넘치는 경우 %d개" % bad)
con.close(); root.destroy()
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if bad else 0)
