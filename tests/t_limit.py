# -*- coding: utf-8 -*-
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_lim_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
import poe_db as DB
import poe_picker2 as PP
PP.CurrencyPicker.grab_set = lambda self: None

root = tk.Tk(); root.geometry("200x100+0+0"); root.update()
p = PP.CurrencyPicker(root); p.geometry("1120x700+40+40")
for _ in range(40):
    root.update(); p.update()

rows = DB.items(p.con)
p._render(rows)
for _ in range(400):
    p._more()
    root.update(); p.update()
    if p._loaded >= len(p._all) and not p._drawing:
        break
sr = p.canvas.cget("scrollregion").split()
print("그린 개수 %d / %d · 열 %d · 한 줄 %d px" % (p._loaded, len(p._all), p._cols, p.ROWH))
print("scrollregion = %s (높이 %s px)" % (p.canvas.cget("scrollregion"), sr[3] if len(sr) > 3 else "?"))
print("캔버스 항목 %d개 · 버튼 %d개" % (len(p._winids), len(p._btns)))
# 마지막 항목이 실제로 어디에 앉아 있나
last = p._winids[-1]
print("마지막 항목 좌표 %s · 32,767 px 넘는가: %s"
      % (p.canvas.coords(last), "예 (예전이면 안 보였을 위치)" if p.canvas.coords(last)[1] > 32767 else "아니오"))
# 경계 근처 항목을 실제로 화면에 띄워 본다
y = 33000
p.canvas.yview_moveto(y / float(sr[3]))
for _ in range(20):
    root.update(); p.update()
vis = [w for w in p._btns.values() if w.winfo_ismapped()]
print("y≈33,000 으로 내렸을 때 화면에 실제로 그려진 버튼 %d개" % len(vis))
for w in vis[:4]:
    print("   %s" % w.cget("text").strip()[:30])
p.destroy(); root.destroy()
shutil.rmtree(tmp, ignore_errors=True)
