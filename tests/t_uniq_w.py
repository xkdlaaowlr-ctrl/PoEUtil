# -*- coding: utf-8 -*-
"""유니크 탭 열 폭이 실제 값을 담나 — **글자 폭을 재서** 본다.

스크린샷은 창을 못 잡고 바탕화면을 찍는 일이 잦다 (개발기록 6장). 폰트로 measure 한다.
「추가」 열을 넣으면서 만든 것 — 나머지 네 열은 예전부터 넘쳤고 정보 창이 전체를 보여준다.
"""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_uw_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
from tkinter import font as tkfont
import poe_convert_gui_v02 as G

# 「추가」만 검사한다. 나머지는 길어도 정보 창에서 다 보이므로 잘려도 된다
STRICT = {"added"}

app = G.App(); app.update()
app.pick_tab("유니크"); app.update()
f = tkfont.Font(font=(G.FONT, 10))
fail = []
for key, label, w, _a in G.UNIQ_COLS:
    vals = [str(r.get(key) or "") for r in app.uniq_rows]
    widest = max(vals, key=lambda s: f.measure(s)) if vals else ""
    need = f.measure(widest) + 12
    ok = need <= w or key not in STRICT
    mark = "OK" if need <= w else ("넘침(허용)" if key not in STRICT else "★넘침")
    print("  %-8s 폭 %3d · 필요 %3d  %-10s %s" % (label, w, need, mark, widest[:38]))
    if not ok:
        fail.append(label)

n_lg = sum(1 for r in app.uniq_rows if r.get("league_ko"))
print("\n리그명이 붙은 줄 %d / %d" % (n_lg, len(app.uniq_rows)))
print("실패 %d개 %s" % (len(fail), fail or ""))
app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
