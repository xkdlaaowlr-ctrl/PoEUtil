# -*- coding: utf-8 -*-
"""실제로 창을 띄우고 바닥까지 스크롤을 반복해 어디서 멈추나 본다."""
import io, os, shutil, sys, tempfile, traceback
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_rp_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
import poe_db as DB
import poe_picker2 as PP

# grab_set 이 걸리면 창이 안 뜨고 멈춘다 — 재현용으로만 막는다
PP.CurrencyPicker.grab_set = lambda self: None

root = tk.Tk()
root.geometry("200x100+0+0"); root.update()
p = PP.CurrencyPicker(root)
p.geometry("1120x700+40+40")
p.update_idletasks()
for _ in range(40):
    root.update(); p.update()
print("캔버스 %dx%d · 창 %dx%d"
      % (p.canvas.winfo_width(), p.canvas.winfo_height(), p.winfo_width(), p.winfo_height()), flush=True)

# 예외를 삼키지 않게
def report(exc, val, tb):
    print("★ 예외:", "".join(traceback.format_exception(exc, val, tb))[-600:])
p.report_callback_exception = report
root.report_callback_exception = report

rows = DB.items(p.con)
p._render(rows)
for _ in range(60):
    root.update(); p.update()
print("첫 쪽 후 loaded=%d · yview=%s · scrollregion=%s"
      % (p._loaded, p.canvas.yview(), p.canvas.cget("scrollregion")))

# 휠처럼 조금씩 내린다 (yview_scroll units) — 실제 사용과 같은 경로
last_loaded, stuck = p._loaded, 0
for step in range(1, 4001):
    for _ in range(5):                       # 한 번에 여러 칸 — 사람이 빠르게 굴리는 것
        p.canvas.yview_scroll(3, "units")
    root.update()
    if step % 200 == 0 or p._loaded != last_loaded:
        if p._loaded != last_loaded:
            print("  %4d휠 → loaded=%d (yview 끝 %.4f)" % (step, p._loaded, p.canvas.yview()[1]))
        last_loaded = p._loaded
    if p._loaded >= len(p._all):
        print("  %4d휠 만에 전부" % step)
        break
    # 바닥에 붙었는데 더 안 늘면 멈춘 것
    if p.canvas.yview()[1] >= 0.9999:
        stuck += 1
        if stuck > 60:
            print("  ★ %d휠에서 멈춤 — loaded=%d · yview=%s · 버튼 %d"
                  % (step, p._loaded, p.canvas.yview(), len(p._btns)))
            break
    else:
        stuck = 0
print()
print("최종 loaded=%d / %d" % (p._loaded, len(p._all)))
p.destroy(); root.destroy()
shutil.rmtree(tmp, ignore_errors=True)
