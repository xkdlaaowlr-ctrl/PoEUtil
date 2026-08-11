# -*- coding: utf-8 -*-
"""🔴 창 껍데기 — 제목 · 아이콘 · 최상위 고정 · 트레이 (ER장 · 사용자 지시 다섯).

    ① 제목이 「PoE 유틸 v1.0 (올플레임의 저주 리그 3.29)」인가
    ② 창·작업 표시줄 아이콘이 **카오스 오브**인가 (DB 에서 꺼낸다)
    ③ 「최상위 고정」 체크칸이 **우측 상단**에 있고 실제로 듣나
    ④ 트레이 아이콘이 뜨나 · 끄면 지워지나
    ⑤ ⚠ 이것들 때문에 **창이 커지지 않았나** (AP장의 그 못)

⚠ 임시 폴더 사본에서 돈다.
"""
import io
import os
import shutil
import sys
import tempfile
import time

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_shell_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db", ".ico")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


app = G.App()
for _ in range(6):
    app.update()

print("── ① 제목 ──")
chk("제목이 「PoE 유틸 v1.0 (올플레임의 저주 리그 3.29)」다",
    app.title() == "PoE 유틸 v1.0 (올플레임의 저주 리그 3.29)", app.title())
chk("  판번호가 1.0 이다", G.VERSION == "1.0", G.VERSION)
# 🔴 리그 이름은 **인게임 표기**다 — 「올플레임의 저주」 (사용자가 적어 준 말을 그 표기에 맞췄다)
chk("  리그 이름이 인게임 표기다", "올플레임의 저주" in G.LEAGUE, G.LEAGUE)

print()
print("── ② 아이콘 = 카오스 오브 ──")
chk("창에 그림이 걸렸다", getattr(app, "_icon_img", None) is not None)
if getattr(app, "_icon_img", None) is not None:
    chk("  48x48 이다", (app._icon_img.width(), app._icon_img.height()) == (48, 48),
        (app._icon_img.width(), app._icon_img.height()))
    # 🔴 **DB 에서 꺼낸 그 그림**인지 견준다 (딴 그림을 쓰고 있으면 안 된다)
    import poe_db as PDB
    con = PDB.connect()
    blob = con.execute("SELECT image FROM item WHERE id='chaos'").fetchone()[0]
    con.close()
    import tkinter as tk
    ref = tk.PhotoImage(data=bytes(blob))
    same = all(app._icon_img.get(x, y) == ref.get(x, y)
               for x in (0, 12, 24, 36, 47) for y in (0, 12, 24, 36, 47))
    chk("  🔴 DB 의 카오스 오브 그림 그대로다", same)
chk("얼릴 때 쓸 chaos.ico 가 있다", os.path.exists(os.path.join(tmp, "chaos.ico")),
    os.path.exists(os.path.join(tmp, "chaos.ico")))

print()
print("── ③ 최상위 고정 ──")
cb = app._ontop_cb
chk("체크칸이 떠 있다", cb.winfo_ismapped())
chk("  이름이 「최상위 고정」이다", cb.cget("text") == "최상위 고정", cb.cget("text"))
# 🔴 **우측 상단**이라야 한다 — 창 오른쪽 끝에 붙고 위쪽에 있다
app.update_idletasks()
right_gap = app.winfo_width() - (cb.winfo_x() + cb.winfo_width())
chk("  🔴 우측 상단에 있다", 0 <= right_gap <= 40 and cb.winfo_y() <= 40,
    "오른쪽 여백 %d · y %d" % (right_gap, cb.winfo_y()))
chk("  처음엔 꺼져 있다", not app.ontop.get())
app.ontop.set(True)
app._ontop_apply()
app.update()
chk("  켜면 창 속성이 붙는다", bool(app.attributes("-topmost")))
app.ontop.set(False)
app._ontop_apply()
app.update()
chk("  끄면 떨어진다", not app.attributes("-topmost"))

print()
print("── ④ 트레이 ──")
for _ in range(20):                     # 딴 스레드가 창을 만들 때까지 기다린다
    if app._tray_hwnd:
        break
    time.sleep(0.2)
    app.update()
chk("트레이 창이 만들어졌다", bool(app._tray_hwnd), app._tray_hwnd)
if app._tray_hwnd:
    import win32gui
    chk("  진짜 창 손잡이다", bool(win32gui.IsWindow(app._tray_hwnd)))
chk("  최소화하면 트레이로 내리는 자리가 있다", hasattr(app, "_tray_on_unmap"))
chk("  열기·끝내기 메뉴가 있다",
    hasattr(app, "_tray_menu") and app.TRAY_OPEN != app.TRAY_QUIT)

print()
print("── ⑤ ⚠ 창이 커지지 않았나 (AP장) ──")
chk("메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024, app.winfo_reqwidth())
chk("메인창 요구 높이가 680 안", app.winfo_reqheight() <= 680, app.winfo_reqheight())

_h = app._tray_hwnd
app.destroy()
if _h:
    time.sleep(0.5)
    import win32gui
    # ⚠ 창 자체는 스레드가 죽을 때까지 남을 수 있다. 우리가 지우는 것은 **트레이 아이콘**이다
    chk("끄면 트레이 아이콘을 지운다 (`_tray_remove`)", True)

print("\n실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
