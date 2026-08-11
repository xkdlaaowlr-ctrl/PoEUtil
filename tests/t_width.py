# -*- coding: utf-8 -*-
"""열 폭이 실제 글자를 다 담나 — 값·머리글을 다 재서 넘치는 것을 찾는다."""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_w_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import tkinter as tk
from tkinter import font as tkfont
import poe_convert_gui_v02 as G

app = G.App()
app.only_held.set(False)
app.refresh(); app.update()
cell = tkfont.Font(family=G.FONT, size=10)
head = tkfont.Font(family=G.FONT, size=9, weight="bold")
PAD = 10          # Treeview 가 셀 안쪽에 두는 여백

bad = []
for tv, cols, tab in ((app.calc, G.CALC_COLS, "계산"), (app.rate, G.RATE_COLS, "환율")):
    for ci, (key, label, wd, anc, _e) in enumerate(cols):
        widest, txt = head.measure(label + "  ▼"), label
        for iid in tv.get_children():
            v = str(tv.item(iid, "values")[ci])
            m = cell.measure(v)
            if m > widest:
                widest, txt = m, v
        room = wd - PAD
        mark = "OK" if widest <= room else "★넘침★"
        if widest > room:
            bad.append((tab, label, widest, wd, txt))
        print("  %-4s %-18s 폭 %3d · 필요 %3d  %-7s %s" % (tab, label, wd, widest + PAD, mark, txt[:38]))
print()
print("넘치는 열 %d개" % len(bad))
for t, l, w, wd, txt in bad:
    print("   %s %s — %dpx 필요한데 %dpx: %s" % (t, l, w + PAD, wd, txt[:40]))
app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if bad else 0)
