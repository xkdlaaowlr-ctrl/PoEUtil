# -*- coding: utf-8 -*-
"""화폐 선택창의 이어 붙이기(무한 스크롤) 검증."""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_pg_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
import poe_db as DB
from poe_picker2 import CurrencyPicker

fail = []
def chk(name, ok, note=""):
    print("  %-44s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)

root = tk.Tk(); root.withdraw()
p = CurrencyPicker(root); root.update()

def settle(n=2000):
    """비동기 청크 그리기가 끝날 때까지 기다린다.

    `_drawing` 만 보면 안 된다 — 청크 사이 짧은 틈에 False 로 보일 수 있다.
    **버튼 개수가 _loaded 를 따라잡을 때까지** 기다린다.
    """
    for _ in range(n):
        root.update()
        if not p._drawing and p._job is None and len(p._btns) >= p._loaded:
            break



allrows = DB.items(p.con)
tot = len(allrows)
p._render(allrows); settle()
chk("전체 목록을 들고 있다", len(p._all) == tot, "%d" % tot)
chk("처음엔 PAGE(300)만 그린다", p._loaded == 300, p._loaded)
chk("버튼도 300개", len(p._btns) == 300, len(p._btns))
chk("남은 게 있으면 안내가 붙는다", "아래로 내리면 더" in p.count.cget("text"),
    p.count.cget("text"))

pages = 1
while p._loaded < tot and pages < 20:
    p._more(); settle()
    pages += 1
chk("끝까지 이어 붙는다", p._loaded == tot, "%d / %d (%d쪽)" % (p._loaded, tot, pages))
chk("버튼이 전체 개수", len(p._btns) == tot, len(p._btns))
chk("다 그리면 안내가 사라진다", "아래로 내리면 더" not in p.count.cget("text"),
    p.count.cget("text"))
chk("더 불러도 안 늘어난다", (p._more(), p._loaded)[1] == tot, p._loaded)

# 스크롤이 바닥에 닿았을 때 실제로 불리는 경로
p._render(allrows); settle()
before = p._loaded
p._on_yscroll("0.0", "0.5"); settle()
chk("중간 스크롤로는 안 늘어난다", p._loaded == before, p._loaded)
p._on_yscroll("0.7", "1.0"); settle()
chk("바닥에 닿으면 다음 쪽이 붙는다", p._loaded > before, "%d → %d" % (before, p._loaded))

# 목록을 바꾸면 처음부터
p._render(DB.items(p.con, q="갑충석"), searching=True); settle()
chk("목록 교체 시 다시 처음부터", p._loaded <= 300 and len(p._btns) == p._loaded,
    "%d" % p._loaded)
n_small = len(p._all)
chk("300개 이하면 한 번에 다", p._loaded == n_small if n_small <= 300 else True,
    "%d / %d" % (p._loaded, n_small))

# 즐겨찾기처럼 짧은 목록
p._render(DB.items(p.con, fav=True)); settle()
chk("짧은 목록도 안 죽는다", p._loaded == len(p._all), "%d" % p._loaded)

# ── 멈춘 상태에서 스스로 풀리나 ──────────────────────────────
p._render(allrows); settle()
p._drawing = True; p._job = None          # 그리다 끊긴 상태를 흉내
before = p._loaded
p._more(); settle()
chk("굳은 상태에서는 _more 가 막힌다", p._loaded == before, p._loaded)
p._poll(); settle()                  # 폴링이 풀어 준다
chk("폴링이 굳은 상태를 푼다", p._drawing is False or p._loaded > before,
    "drawing=%s loaded=%d" % (p._drawing, p._loaded))
# 폴링은 **바닥 근처일 때만** 이어 붙인다 (위쪽을 보고 있으면 안 불러온다)
p.canvas.yview_moveto(0.0); root.update()
n0 = p._loaded
p._poll(); settle()
chk("위쪽을 보고 있으면 폴링해도 안 늘어난다", p._loaded == n0, p._loaded)
for _ in range(30):
    p.canvas.yview_moveto(1.0)
    p._poll(); settle()
    if p._loaded >= len(p._all):
        break
chk("바닥에 있으면 폴링만으로 끝까지 채운다", p._loaded == len(p._all),
    "%d / %d" % (p._loaded, len(p._all)))

# 휠에서 직접도 걸리나 (바닥에 붙어 뷰가 안 움직이는 경우)
p._render(allrows); settle()
before = p._loaded
class E: delta = -120
p.canvas.yview_moveto(1.0); root.update()
p._wheel(E()); settle()
chk("바닥에서 휠을 굴리면 이어 붙는다", p._loaded > before, "%d → %d" % (before, p._loaded))

p.destroy(); root.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
