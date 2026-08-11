# -*- coding: utf-8 -*-
"""장인의 작업대 — 제조법에 비용이 붙나 · 표의 열이 제대로 갈아 끼워지나.

자료는 `poe1_data/build_bench.py` 가 `CraftingBenchOptions` 에서 만든다.

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_bench_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import sqlite3                                                         # noqa: E402
import tkinter.font as tkfont                                          # noqa: E402
import poe_db as PDB                                                   # noqa: E402
import poe_convert_gui_v02 as G                                        # noqa: E402

n_fail = 0


def chk(name, cond, got=""):
    global n_fail
    if not cond:
        n_fail += 1
    print("  %-48s %s %s" % (name, "OK" if cond else "**실패**", got))


con = sqlite3.connect(os.path.join(tmp, "poe_items.db"))
con.row_factory = sqlite3.Row

# ── ① 표 ──────────────────────────────────────────────────────────────
n = con.execute("SELECT COUNT(*) FROM bench_recipe").fetchone()[0]
chk("제조법이 있다", n > 600, "%d줄" % n)
chk("  비용이 빈 줄이 없다",
    con.execute("SELECT COUNT(*) FROM bench_recipe WHERE coalesce(cost,'')=''").fetchone()[0] == 0)
chk("  모드 글이 빈 줄이 없다",
    con.execute("SELECT COUNT(*) FROM bench_recipe WHERE coalesce(text_ko,'')=''").fetchone()[0] == 0)
# 🔴 「어느 등급에 쓰나」는 CraftingBenchOptions.ItemClasses 가 아니라 **분류**에 있다.
#    ItemClasses 를 그대로 믿으면 732줄이 전부 「등급을 안 가림」이 된다.
chk("  적용 등급이 빈 줄이 없다",
    con.execute("SELECT COUNT(*) FROM bench_recipe WHERE coalesce(cls_ko,'')=''").fetchone()[0] == 0)

# 등급 이름이 서로의 부분 문자열이다 — 「한손 검」 ⊂ 「날카로운 한손 검」
a = PDB.bench_recipes(con, "한손 검")
b = PDB.bench_recipes(con, "날카로운 한손 검")
chk("등급 이름이 겹쳐도 안 새어 나온다", len(a) > 0 and len(b) > 0,
    "한손 검 %d · 날카로운 한손 검 %d" % (len(a), len(b)))
armour = PDB.bench_recipes(con, "갑옷")
chk("  갑옷으로 거른다", 100 < len(armour) < 300, "%d줄" % len(armour))
chk("  거른 줄은 전부 그 등급을 담는다",
    all("갑옷" in (r["cls_ko"] or "").split(", ") for r in armour))
chk("검색이 비용에도 걸린다",
    all("오브" in (r["cost"] or "") for r in PDB.bench_recipes(con, None, q="오브")))

# ── ② 화면 ────────────────────────────────────────────────────────────
app = G.App()
app.update()
app.pick_tab("제작")
app.update()
normal_cols = [app.craft.heading(c)["text"] for c in app.craft["columns"]]
# 접두·접미 화면은 이제 **나무**다 (BI장) — 열이 티어·요구·가중치·접두%·전체%·무리
chk("평소엔 접두·접미 열", "티어" in normal_cols and "가중치" in normal_cols, normal_cols)

app.cr_gen.set(G.BENCH)
app.craft_mode()
app.update()
cols = [app.craft.heading(c)["text"] for c in app.craft["columns"]]
chk("작업대는 열이 갈린다", cols == ["이름", "효과", "비용"], cols)
chk("  티어·확률이 사라진다", "티어" not in cols and "확률" not in cols)
# 작업대는 등급 단위다 — 기본형·아이템 레벨은 뜻이 없으므로 잠근다
chk("  기본형 칸이 잠긴다", str(app.cr_base_cb.cget("state")) == "disabled")
chk("  아이템 레벨 칸이 잠긴다", str(app.cr_ilvl_e.cget("state")) == "disabled")
rows = app.craft.get_children()
chk("  줄이 나온다", len(rows) == len(armour), "%d / %d" % (len(rows), len(armour)))
first = app.craft.item(rows[0])["values"] if rows else []
chk("  비용 칸이 채워진다", len(first) == 3 and str(first[2]).strip() != "", first[2:] if first else "")

# 🔴 열 폭이 값을 담나 (창을 넓히지 않는 선에서)
f = tkfont.Font(family=G.FONT, size=9)
over = []
for key, label, wd, _a in G.BENCH_COLS:
    for r in PDB.bench_recipes(con, None):
        v = (r["text_ko"] if key == "text_1" else r.get(key)) or ""
        if f.measure(str(v).replace("\n", " · ")) > wd - 8:
            over.append((label, str(v)[:24]))
            break
chk("열 폭이 값을 다 담는다", not over, over[:2])
chk("  열 폭 합이 한 표의 상한을 안 넘는다",
    sum(c[2] for c in G.BENCH_COLS) <= G.FULL_W,
    "%d / %d" % (sum(c[2] for c in G.BENCH_COLS), G.FULL_W))

# 되돌리면 원래대로 — 「구분」 콤보의 전체·접두·접미 셋은 **제작법 격자의 한 칸**이 됐다
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
back = [app.craft.heading(c)["text"] for c in app.craft["columns"]]
chk("되돌리면 원래 열", back == normal_cols, back)
chk("  기본형 칸이 다시 열린다", str(app.cr_base_cb.cget("state")) == "readonly")
chk("  줄이 다시 나온다", len(app.craft.get_children()) > 0,
    "%d줄" % len(app.craft.get_children()))

app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
print("\n실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
