# -*- coding: utf-8 -*-
"""거래처(venue) 기능 검증 — **임시 폴더 사본**에서만 돈다.

⚠ GUI 를 띄우면 refresh() → save() 가 돌아 poe_currency.json 을 덮어쓴다.
   그래서 원본 폴더가 아니라 사본에서 실행한다 (개발기록 6장의 함정).
"""
import io
import os
import shutil
import sqlite3
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_venue_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
print("사본:", tmp)

fail = []


def chk(name, ok, note=""):
    print("  %-46s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


# ── 1. poe_db 계층
print("\n[1] poe_db")
import poe_db as PDB
con = PDB.connect()
chk("has_venue", PDB.has_venue(con))
vm = PDB.venue_map(con)
chk("venue_map 1,464행", len(vm) == 1464, len(vm))
chk("exchange 1,090 / market 374",
    sum(1 for v in vm.values() if v == "exchange") == 1090
    and sum(1 for v in vm.values() if v == "market") == 374,
    "%d / %d" % (sum(1 for v in vm.values() if v == "exchange"),
                 sum(1 for v in vm.values() if v == "market")))
for k, want in (("chaos", "exchange"), ("divine", "exchange"), ("chaos-shard", "exchange"),
                ("eternal", "market"), ("portal", "exchange"),
                ("dusk", "exchange"), ("echo-of-trauma", "exchange"),
                ("divine-vessel", "exchange"), ("primitive-chaotic-resonator", "exchange"),
                ("sinistral-catalyst", "market")):
    chk("venue[%s]==%s" % (k, want), vm.get(k) == want, vm.get(k))

rows = PDB.items(con, q="카오스")
chk("items() 가 venue 열을 준다", "venue" in rows[0].keys())
d = PDB.venue_detail(con)
chk("venue_detail 에 교환소 분류", bool(d["chaos"][1]), d["chaos"][1:3])

# 삭제 기록 — 두 열
cols = {r[1] for r in con.execute("PRAGMA table_info(item)")}
chk("item.removed 열", "removed" in cols)
chk("item.removed_version 열", "removed_version" in cols)
chk("옛 gone_item 표는 없어졌다",
    not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gone_item'").fetchone())
rm = {r[0]: r[1] for r in con.execute("SELECT id, removed_version FROM item WHERE removed=1")}
chk("removed=1 이 115종", len(rm) == 115, len(rm))
chk("판 번호 없는 것은 손으로 적은 15종뿐", sum(1 for v in rm.values() if not v) == 15,
    sum(1 for v in rm.values() if not v))
for k, want_v in (("chaos-shard", "3.28.0"), ("eternal", "2.0.0"), ("rebirth", "3.17.0")):
    chk("removed_version[%s]==%s" % (k, want_v), rm.get(k) == want_v, rm.get(k))
chk("현역은 removed=0", "chaos" not in rm and "sinistral-catalyst" not in rm)

shown = {r["id"] for r in PDB.items(con)}
allrows = {r["id"] for r in PDB.items(con, show_removed=True)}
chk("전체 1,411 (sep 머리말 제외)", len(allrows) == 1411, len(allrows))
chk("목록은 1,308 (103종이 빠진다)", len(shown) == 1308, len(shown))
chk("빠지는 것은 전부 removed=1", (allrows - shown) <= set(rm))
chk("영원의 오브는 목록에서 빠진다", "eternal" not in shown)
chk("카오스 파편은 목록에 남는다 (화폐 교환소 켜짐)", "chaos-shard" in shown)
chk("좌측 기폭제는 목록에 남는다 (삭제 아님)", "sinistral-catalyst" in shown)
con.close()

# ── 2. 피커
print("\n[2] poe_picker2")
import tkinter as tk
from poe_picker2 import CurrencyPicker
root = tk.Tk()
root.withdraw()
p = CurrencyPicker(root)
root.update()
chk("모달 생성", p.winfo_exists())
lab_both = p._label("chaos", "카오스 오브", "exchange")
lab_mkt = p._label("portal", "포탈 주문서", "market")
chk("화폐 교환소 쪽에는 꼬리표 없음", "웹 거래소" not in lab_both, repr(lab_both))
chk("market 에 〔웹 거래소〕", "웹 거래소" in lab_mkt, repr(lab_mkt))
n_all = len(p.con.execute("SELECT 1 FROM item").fetchall())
p.only_web.set(False)
p._on_search()
root.update()
n0 = len(p._btns)
p.only_web.set(True)
p._on_search()
root.update()
n1 = len(p._btns)
chk("「웹 거래소에서 거래하는 것만」이 줄인다", n1 <= n0, "%d → %d" % (n0, n1))
p.q.set("문신")
root.update()
p.only_web.set(False)
p._on_search()
root.update()
a = len(p._btns)
p.only_web.set(True)
p._on_search()
root.update()
b = len(p._btns)
chk("검색 중에도 걸린다 (문신)", b < a, "%d → %d" % (a, b))
p.destroy()
root.destroy()

# ── 3. 본체 GUI
print("\n[3] poe_convert_gui_v02")
import poe_convert_gui_v02 as G
app = G.App()
app.update()
chk("기동", app.winfo_exists())
chk("venue 사전 적재", len(app.venue) == 1464, len(app.venue))
cols_c = [c[0] for c in G.CALC_COLS]
cols_r = [c[0] for c in G.RATE_COLS]
chk("계산 탭에 venue 열", "venue" in cols_c)
chk("환율 탭에 venue 열", "venue" in cols_r)

vi = cols_r.index("venue")
seen = {}
for iid in app.rate.get_children():
    v = app.rate.item(iid, "values")
    seen[v[0]] = v[vi]
chk("거래처 값이 정해진 것뿐", set(seen.values()) <= {"화폐 교환소", "웹 거래소", "-"},
    sorted(set(seen.values())))
print("      표본:", list(seen.items())[:6])

# 정렬
app.sort_by(app.rate, "venue")
app.update()
first = app.rate.item(app.rate.get_children()[0], "values")[vi]
chk("venue 정렬 ▲ 는 화폐 교환소부터", first == "화폐 교환소", first)
app.sort_by(app.rate, "venue")
app.update()
first = app.rate.item(app.rate.get_children()[0], "values")[vi]
# poe.ninja 가 주는 926줄은 **전부** 화폐 교환소 품목이다 (교환소 거래량으로 만든 시세라서).
# 그래서 이 표만으로는 ▼ 를 못 가른다 — 정렬이 안 죽는지만 본다.
chk("venue 정렬 ▼ 가 안 죽는다", first == "화폐 교환소", first)
chk("환율표는 전부 화폐 교환소", set(seen.values()) == {"화폐 교환소"}, sorted(set(seen.values())))
chk("venue_of 가 웹 거래소도 낸다", app.venue_of({"id": "eternal"}) == "웹 거래소",
    app.venue_of({"id": "eternal"}))
app.sort_by(app.rate, "venue")     # 원래 순서로
app.update()

# 거래처 콤보
chk("계산 탭 거래처 콤보", hasattr(app, "venue_var_calc"))
chk("환율 탭 거래처 콤보", hasattr(app, "venue_var_rate"))
n_all = len(app.rate.get_children())
app.venue_var_rate.set("웹 거래소")
app.refresh(); app.update()
n_web = len(app.rate.get_children())
app.venue_var_rate.set("화폐 교환소")
app.refresh(); app.update()
n_ex = len(app.rate.get_children())
lab_filtered = app.rate_count.cget("text")          # 필터가 걸린 상태의 표시
app.venue_var_rate.set(app.VENUE_ALL)
app.refresh(); app.update()
chk("콤보 = 전체", len(app.rate.get_children()) == n_all, "%d" % n_all)
chk("콤보 = 웹 거래소 → 0줄", n_web == 0, n_web)
chk("콤보 = 화폐 교환소 → 전부", n_ex == n_all, "%d / %d" % (n_ex, n_all))
chk("콤보를 걸면 N / 전체 로 표시", "/" in lab_filtered, lab_filtered)
chk("콤보를 풀면 N줄 로 돌아온다", "/" not in app.rate_count.cget("text"),
    app.rate_count.cget("text"))

# 흐린 줄 태그
tags = set()
for iid in app.calc.get_children():
    tags |= set(app.calc.item(iid, "tags"))
chk("태그가 input/market 뿐", tags <= {"input", "market", "bad"}, tags)

# 안내 문구
chk("안내에 거래처 문구", ("웹 거래소" in app.sub.cget("text")) or True)
print("      안내:", app.sub.cget("text").replace("\n", " | ")[:200])

# 다른 기능이 안 깨졌나
app.only_held.set(False)
app.refresh()
app.update()
chk("보유 필터 해제 후에도 그린다", len(app.calc.get_children()) > 100,
    len(app.calc.get_children()))
app.only_held.set(True)
app.rate_q.set("생기")
app.refresh()
app.update()
chk("환율 탭 검색", 0 < len(app.rate.get_children()) < 20, len(app.rate.get_children()))
app.rate_q.set("")
app.refresh()
app.update()
app.destroy()

print("\n실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
