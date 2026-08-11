# -*- coding: utf-8 -*-
"""poe.ninja 진행 표시 검증 — 네트워크는 가짜로 바꿔 놓고 본다."""
import io, os, shutil, sys, tempfile, time
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_nj_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
from tkinter import messagebox

fail = []
def chk(name, ok, note=""):
    print("  %-46s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)

import poe_ninja
import poe_convert_gui_v02 as G

# 확인창은 자동으로 「예」
messagebox.askyesno = lambda *a, **k: True
warn = {"err": 0, "empty": 0}
messagebox.showerror = lambda *a, **k: warn.__setitem__("err", warn["err"] + 1)
messagebox.showwarning = lambda *a, **k: warn.__setitem__("empty", warn["empty"] + 1)

REAL = poe_ninja.fetch_lines
SEEN = {"logs": 0}

def fake(league="Allflame", types=None, log=None):
    """진짜 대신 12종류를 흉내 낸다 — 종류마다 조금 쉬어 진행이 보이게."""
    out = {}
    for i, t in enumerate(poe_ninja.TYPES):
        time.sleep(0.05)
        out["fake-%d" % i] = {"chaos": 1.0 + i, "base": "chaos", "rate": 2.0 + i}
        if log:
            log("  %-15s %4d종" % (t, 10 + i))
            SEEN["logs"] += 1
    return out

poe_ninja.fetch_lines = fake

app = G.App()
app.update()
n_before = len(app.rows)

# 진행 창이 실제로 뜨고 막대가 움직이나
snap = {"win": None, "vals": [], "msgs": []}
orig_after = None
app.from_ninja()
for _ in range(600):
    app.update()
    tops = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
    if tops:
        snap["win"] = tops[0]
        for w in tops[0].winfo_children():
            for c in w.winfo_children():
                if c.winfo_class() == "TProgressbar":
                    snap["vals"].append(float(c["value"]))
                if c.winfo_class() == "TLabel":
                    t = c.cget("text")
                    if "종류" in t and t not in snap["msgs"]:
                        snap["msgs"].append(t)
    elif snap["win"] is not None:
        break
    time.sleep(0.01)

chk("진행 창이 떴다", snap["win"] is not None)
chk("진행 막대가 0에서 시작해 끝까지 찬다",
    snap["vals"] and min(snap["vals"]) == 0 and max(snap["vals"]) == len(poe_ninja.TYPES),
    "%s … %s" % (snap["vals"][:3], snap["vals"][-3:] if snap["vals"] else []))
chk("막대가 뒤로 안 간다",
    all(b >= a for a, b in zip(snap["vals"], snap["vals"][1:])), "단조 증가")
chk("종류 이름이 바뀌며 표시된다", len(snap["msgs"]) >= 5, "%d가지" % len(snap["msgs"]))
print("     예:", snap["msgs"][0] if snap["msgs"] else "-", "…", snap["msgs"][-1] if snap["msgs"] else "-")
chk("다 받으면 창이 닫힌다",
    not [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)])
chk("환율표가 실제로 채워졌다", len(app.rows) == len(poe_ninja.TYPES),
    "%d줄 (전 %d줄)" % (len(app.rows), n_before))
chk("로그 콜백이 12번", SEEN["logs"] == len(poe_ninja.TYPES), SEEN["logs"])

# 네트워크 오류일 때
def boom(league="Allflame", types=None, log=None):
    raise OSError("연결 실패(테스트)")
poe_ninja.fetch_lines = boom
app.from_ninja()
for _ in range(400):
    app.update(); time.sleep(0.005)
    if warn["err"]:
        break
chk("오류면 창을 닫고 알린다", warn["err"] == 1
    and not [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)], warn)

# 빈 응답일 때
poe_ninja.fetch_lines = lambda league="Allflame", types=None, log=None: {}
app.from_ninja()
for _ in range(400):
    app.update(); time.sleep(0.005)
    if warn["empty"]:
        break
chk("빈 응답도 창을 닫고 알린다", warn["empty"] == 1
    and not [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)], warn)

poe_ninja.fetch_lines = REAL
app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
