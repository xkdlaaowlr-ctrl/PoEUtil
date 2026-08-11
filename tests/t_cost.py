# -*- coding: utf-8 -*-
"""🔴 **제작 화면에 시세 값이 안 나온다** (개발기록 DD장 · 2026-08-08 · 사용자 지적).

예전에는 이 파일이 **6단계 비용**(BK장)을 지켰다 — 「쓴 값 1,234 카오스」·재료의
카오스 단가·제작 순서의 「하나 얻는 데 드는 값」. 그것을 통째로 걷어냈다.

    「해당 화폐들의 카오스 값과 디바인 값은 **실시간으로 계속 변하는 시세**라
      의미 없어 — 시즌 초, 시즌 중반 계속 바뀌는 값이라」

환율표는 **poe.ninja 를 받은 그 시점**의 값이다. 제작 화면에 숫자로 박아 두면
시즌 초에 맞던 값이 중반에는 조용히 거짓이 된다 — 그래서 **횟수와 개수만** 남겼다.

이 검사는 그것이 **다시 새어 들어오지 않게** 못을 박는다.

  ① 시뮬레이터 상태줄·확률 줄에 「카오스」·「디바인」이 안 적힌다
  ② 재료 옆칸에 카오스 값 열이 없다 (작업대의 「신성한 오브 1개」는 **남는다** —
     인게임에 정해진 제작 비용이지 시세가 아니다)
  ③ 제작 순서 탭 표는 **개수**만 적는다
  ④ 값을 세던 함수·상태가 아예 없다 (`sim_cost_of`·`sim_price`·`sim_spent` …)
  ⑤ ⚠ **계산·환율 탭은 그대로다** — 거기가 시세를 다루는 자리다 (이 앱의 본업)

⚠ 임시 폴더 사본에서 돈다 (다른 검사와 같은 규칙).
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_cost_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402

fail = []
MONEY = ("카오스", "디바인", "값 모름")


def chk(name, ok, note=""):
    print("  %-58s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


app = G.App()
app.update()
app.pick_tab("시뮬레이터")
app.on_tab()
app.update()
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()

print("── ① 시뮬레이터 화면 ──")
app.sim_do("alchemy")
app.sim_do("chaos")
app.update()
st = app.sm_state.cget("text")
chk("상태줄에 굴린 횟수는 있다", "번 굴림" in st, st)
chk("  🔴 상태줄에 값이 없다", not any(w in st for w in MONEY), st)
app.sm_want.set("생명력")
app.sim_chance()
app.update()
ch = app.sm_chance.cget("text")
chk("확률 줄에 확률·평균 횟수는 있다", "%" in ch and "평균" in ch, ch)
chk("  🔴 확률 줄에 값이 없다", not any(w in ch for w in MONEY[1:])
    and "카오스 오브 재굴림" in ch or "재굴림" not in ch, ch)

print()
print("── ② 재료 옆칸 ──")
for meth, want_cols in (("essence", ["에센스", "반드시 붙는 속성"]),
                        ("fossil", ["화석", "더 잘 나오게 하는 것", "막는 것"]),
                        ("catalyst", ["기폭제", "키우는 갈래", "무슨 일을 하나"])):
    if meth == "catalyst":
        app.sm_cls.set("반지")
        app.sim_fill_attrs()
        app.sim_do("alchemy")
        app.update()
    app.sim_do(meth)
    app.update()
    tv = app._mat_tv[meth]
    cols = [tv.heading(c)["text"] for c in tv["columns"]]
    chk("%s 옆칸에 값 열이 없다" % app.sim_ko.get(meth, meth), cols == want_cols, cols)
    vals = [" ".join(map(str, tv.item(i, "values"))) for i in tv.get_children()]
    chk("  줄에도 카오스가 안 적힌다",
        not any("카오스 (" in v or "디바인" in v or "값 모름" in v for v in vals),
        next((v for v in vals if "디바인" in v or "값 모름" in v), "")[:40])
    app._mat_close()

# 🔴 작업대만은 **남긴다** — 「신성한 오브 1개」는 인게임에 정해진 제작 비용이다
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
app.sim_do("bench")
app.update()
tb = app._mat_tv["bench"]
chk("🔴 작업대의 「값」 열은 남는다 (인게임 제작 비용이지 시세가 아니다)",
    [tb.heading(c)["text"] for c in tb["columns"]] == ["제조법", "효과", "값"],
    [tb.heading(c)["text"] for c in tb["columns"]])
_v = tb.item(tb.get_children()[0], "values")
chk("  그 값은 **개수 + 화폐 이름**이다 (환산값이 아니다)",
    any(x.isdigit() for x in str(_v[2])) and "오브" in str(_v[2]), _v[2])
app._mat_close()

print()
print("── ③ 제작 순서 탭 ──")
app.pick_tab("제작 순서")
app.on_tab()
app.update()
cols = [app.sq_tv_cost.heading(c)["text"] for c in app.sq_tv_cost["columns"]]
chk("표가 **개수**만 적는다 (카오스·디바인 열이 없다)",
    cols == ["쓴 것", "하나 얻는 데 (평균 개수)", "전체에서 쓴 개수"], cols)

print()
print("── ④ 값을 세던 것들이 아예 없다 ──")
for at in ("sim_price", "sim_price_load", "sim_price_of", "sim_cost_of",
           "sim_money", "sim_spent", "sim_unknown", "seq_cost_of",
           "_seq_run_costs", "_mat_price"):
    chk("  %s 가 없다" % at, not hasattr(app, at))

print()
print("── ⑤ 계산·환율 탭은 그대로다 (거기가 시세를 다루는 자리다) ──")
app.pick_tab("계산")
app.on_tab()
app.update()
chk("계산 탭 합계가 여전히 나온다", bool(app.big.cget("text")), app.big.cget("text")[:40])
chk("  환율표를 그대로 들고 있다", len(app.rows) > 10, len(app.rows))
chk("  디바인 환산도 살아 있다", app.divine_rate() > 0, app.divine_rate())

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
