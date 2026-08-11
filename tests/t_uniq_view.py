# -*- coding: utf-8 -*-
"""정보 창을 글자로 그려 본다 — 순서·색·구분선이 인게임 순서와 같은지."""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_uv_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
import poe_convert_gui_v02 as G

NAME = {G.App.UI_NAME: "이름", G.App.UI_BASE: "기본형/요구", G.App.UI_MOD: "모드",
        G.App.UI_IMP: "암시", G.App.UI_GREY: "회색"}

app = G.App(); app.update(); app.pick_tab("유니크")
for want in ("바다 물집", "헤드헌터"):
    app.uniq_q.set(want); app.uniq_refresh(); app.update()
    k = app.uniq.get_children()
    b = app.uniq.bbox(k[0])
    class E: y = b[1] + b[3] // 2
    app.uniq_info(E()); app.update()
    win = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    print("┌─ 창 제목: %s" % win.title())
    for c in win.winfo_children():
        cl = c.winfo_class()
        if cl == "Label":
            fg = str(c.cget("fg"))
            print("│  %-9s %s" % (NAME.get(fg, fg), c.cget("text")))
        elif cl == "Frame" and int(c.cget("height") or 0) == 1:
            print("│  " + "─" * 44)
        elif cl == "Frame":
            btns = [x.cget("text") for x in c.winfo_children()]
            print("│  [단추] %s" % " ".join(btns))
    print("└" + "─" * 46)
    print()
app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
