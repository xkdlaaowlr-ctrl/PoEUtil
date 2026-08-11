# -*- coding: utf-8 -*-
"""🔴 보유량은 **줄마다** 따로다 (EQ장 · 사용자 지적).

「환율 탭에서 혈기 생기 결정 : 카오스는 만들 수 있는데 **: 디바인은 만들 수가 없네?**」

막아 놓은 자리였다 — 「화폐 추가」가 **이름만 보고** 중복을 걸렀다.
그런데 그냥 풀면 안 됐다. 보유량이 **이름 하나**로 묶여 있어서 두 줄이 똑같은
5,900개를 각자 다 팔았다고 치기 때문이다 (「전부 팔면」이 거짓이 된다).

그래서 보유량을 **(품목, 기준)마다** 따로 세게 고쳤다. 여기서 지키는 것 —

    ① 옛 자료(품목→숫자)가 겹꼴로 올라오나 · 쓰던 기준에 얹히나
    ② 기준이 다르면 **넣을 수 있나** · 같으면 여전히 막나
    ③ 두 줄의 보유량이 **서로 안 섞이나**
    ④ 저장했다 다시 읽어도 그대로인가
    ⑤ 🔴 「전부 팔면」이 **두 번 안 세나**

⚠ 임시 폴더 사본에서 돈다.
"""
import io
import json
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_held_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import tkinter.messagebox as mb                                       # noqa: E402
warned = []
mb.showwarning = lambda t, m, **k: warned.append((t, (m or "").replace("\n", " ")))
mb.showinfo = lambda *a, **k: None

import poe_convert as C                                               # noqa: E402
import poe_convert_gui_v02 as G                                       # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


NAME = "혈기 생기 결정"

print("── ① 옛 자료를 겹꼴로 올린다 ──")
old = {"가": 100, "나": 5}
rates = [{"name": "가", "base": G.BASE_CHAOS, "chaos": 1, "rate": 2},
         {"name": "나", "base": G.BASE_DIV, "chaos": 1, "rate": 3}]
up = C.migrate_held(old, rates)
chk("숫자 → 기준별 사전", up == {"가": {"카오스": 100}, "나": {"디바인": 5}}, up)
chk("  🔴 **쓰던 기준**에 얹는다 (카오스로 몰지 않는다)", up["나"] == {"디바인": 5})
chk("  0 은 아예 안 남긴다", C.migrate_held({"가": 0}, rates) == {})
chk("  이미 겹꼴이면 그대로", C.migrate_held(up, rates) == up)

print()
print("── ② 도우미 셋 ──")
h = dict(up)
chk("held_get — 그 줄 것만 준다", C.held_get(h, rates[0]) == 100)
r_div = {"name": "가", "base": G.BASE_DIV, "chaos": 1, "rate": 9}
chk("  같은 품목 다른 기준은 0", C.held_get(h, r_div) == 0)
C.held_set(h, r_div, 7)
chk("held_set — 딴 기준에 따로 붙는다", h["가"] == {"카오스": 100, "디바인": 7}, h["가"])
C.held_set(h, rates[0], 0)
chk("  0 을 넣으면 그 기준만 지운다", h["가"] == {"디바인": 7}, h["가"])
C.held_pop(h, r_div)
chk("  다 지우면 품목도 사라진다", "가" not in h, h)

print()
print("── ③ 화면 — 기준이 다르면 넣을 수 있다 ──")
app = G.App()
app.update()
chk("옛 자료가 겹꼴로 올라왔다", isinstance(app.held.get(NAME), dict), app.held.get(NAME))
row_c = [r for r in app.rows if r["name"] == NAME
         and r.get("base") == G.BASE_CHAOS][0]
n_c = C.held_get(app.held, row_c)
chk("  카오스 줄 보유량", n_c > 0, n_c)


def add(base, rate, held):
    app.e_name.delete(0, "end"); app.e_name.insert(0, NAME)
    app.add_base.set(base)
    app.e_chaos.delete(0, "end"); app.e_chaos.insert(0, "1")
    app.e_rate.delete(0, "end"); app.e_rate.insert(0, str(rate))
    app.e_held.delete(0, "end"); app.e_held.insert(0, str(held))
    n = len(app.rows)
    app.add()
    app.update()
    return len(app.rows) - n


warned.clear()
chk("🔴 기준이 다르면 줄이 늘어난다 (사용자가 짚은 그 자리)",
    add(G.BASE_DIV, 4000, 2900) == 1, warned)
row_d = [r for r in app.rows if r["name"] == NAME
         and r.get("base") == G.BASE_DIV][0]
warned.clear()
chk("  같은 기준으로 또 넣으면 여전히 막는다", add(G.BASE_DIV, 4100, 0) == 0)
chk("    경고에 기준까지 적는다", warned and "디바인" in warned[-1][1], warned[-1] if warned else None)
chk("    길도 알려 준다", warned and "기준 화폐가 다르면" in warned[-1][1])

print()
print("── ④ 두 줄의 보유량이 안 섞인다 ──")
chk("카오스 줄은 그대로", C.held_get(app.held, row_c) == n_c, C.held_get(app.held, row_c))
chk("디바인 줄은 2,900", C.held_get(app.held, row_d) == 2900,
    C.held_get(app.held, row_d))
C.held_set(app.held, row_c, 3000)
app.refresh()
app.update()
chk("  한쪽을 고쳐도 다른 쪽이 안 바뀐다",
    C.held_get(app.held, row_c) == 3000 and C.held_get(app.held, row_d) == 2900,
    (C.held_get(app.held, row_c), C.held_get(app.held, row_d)))

print()
print("── ⑤ 🔴 「전부 팔면」이 두 번 세지 않는다 ──")
# ⚠ 디바인 줄의 비율을 **보유량이 값에 반영되는 값**으로 둔다 —
#   1 : 4000 이면 2,900개로도 0 디바인이라 아래 못이 무르다
row_d["rate"] = 1000
# 🔴 계산 탭에는 **기준 열이 없다.** 그래서 겹칠 때는 이름 뒤에 기준을 적는다
app.calc_q.set(NAME)
app.refresh(); app.update()
names = [app.calc.item(x, "values")[0] for x in app.calc.get_children()]
chk("겹치는 품목은 이름에 기준을 적는다",
    sorted(names) == sorted(["%s (%s)" % (NAME, G.BASE_CHAOS),
                             "%s (%s)" % (NAME, G.BASE_DIV)]), names)
other = [app.calc.item(x, "values")[0] for x in app.calc.get_children()]
app.calc_q.set("카오스 오브")
app.refresh(); app.update()
solo = [app.calc.item(x, "values")[0] for x in app.calc.get_children()]
chk("  안 겹치는 품목은 그대로다 (군더더기를 안 붙인다)",
    all("(" not in x for x in solo), solo[:3])
app.calc_q.set("")
app.refresh(); app.update()

# 🔴 **한 줄의 보유량이 다른 줄의 값을 안 바꾼다** — 이것이 두 번 세기의 정체다
def got_of(base):
    app.calc_q.set(NAME)
    app.refresh(); app.update()
    for x in app.calc.get_children():
        v = app.calc.item(x, "values")
        if v[0].endswith("(%s)" % base):
            app.calc_q.set("")
            return v[4]
    app.calc_q.set("")
    return None


before_c = got_of(G.BASE_CHAOS)
C.held_set(app.held, row_d, 1)          # 디바인 줄만 확 줄인다
after_c = got_of(G.BASE_CHAOS)
chk("🔴 디바인 줄을 고쳐도 카오스 줄의 받는 값이 그대로다",
    before_c == after_c, "%s → %s" % (before_c, after_c))
C.held_set(app.held, row_c, 1)          # 이번엔 카오스 줄만
after_d = got_of(G.BASE_DIV)
C.held_set(app.held, row_d, 2900)
before_d = got_of(G.BASE_DIV)
chk("  거꾸로도 그렇다 (두 줄이 같은 뭉치를 안 나눠 쓴다)",
    after_d != before_d, "%s vs %s" % (after_d, before_d))
C.held_set(app.held, row_c, 3000)

print()
print("── ⑥ 저장했다 다시 읽어도 그대로 ──")
C.held_set(app.held, row_d, 2900)
G.save(app.rows, app.held)
d = json.load(io.open(os.path.join(tmp, "poe_currency.json"), encoding="utf-8"))
chk("json 이 겹꼴이다", isinstance(d["held"].get(NAME), dict), d["held"].get(NAME))
_r, _h = G.load()
chk("  다시 읽어도 둘 다 있다",
    C.held_get(_h, row_c) == 3000 and C.held_get(_h, row_d) == 2900,
    _h.get(NAME))
app.destroy()

print("\n실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
