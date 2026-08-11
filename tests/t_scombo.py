# -*- coding: utf-8 -*-
"""🔴 **치면 걸러지는 콤보**(`SearchCombo`) — 제작·시뮬레이터·제작 순서의 긴 목록.

급소는 **`current()`** 다. 바깥 코드가 그 값을 **자료 목록의 첨자**로 쓴다
(`self.sm_ess_all[i]` · `_seq_set(ii, "mat", c.current())` …). 걸러 놓은 목록 기준으로
돌려주면 엉뚱한 에센스·제조법이 골라지는데 **화면에는 멀쩡해 보인다.**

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
tmp = tempfile.mkdtemp(prefix="poe_sc_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import tkinter as tk                                                    # noqa: E402
import poe_convert_gui_v02 as G                                         # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-54s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


def typed(cb, s):
    """사람이 친 것처럼 — 글자를 넣고 걸러지게 한다.

    ⚠ `event_generate("<KeyRelease>")` 는 **포커스가 없으면 안 온다.** 그래서 창을
      띄우지 않고 재는 이 검사에서는 손잡이(`_on_key`)를 직접 부른다.
    """
    cb.delete(0, "end")
    cb.insert(0, s)

    class _E:
        keysym = "a"
        state = 0
    cb._on_key(_E())
    cb.update()


app = G.App()
app.update()

# ── 어느 콤보가 SearchCombo 인가 ──────────────────────────────────────
print("── 바꾼 자리 ──")
# ⛔ 시뮬레이터의 **화석·에센스·작업대·촉매 콤보는 없어졌다** (DA장) — 재료 줄을 통째로
#    없애고 창 넷으로 옮겼는데, 창은 콤보가 아니라 **표**로 고른다 (이름 옆에 효과 글을
#    같이 보여 줘야 해서다 · 사용자 지적 ⑥). 그 자리를 지키는 검사는 `t_simui` 로 갔다.
#    ⚠ **첨자를 잘못 주면 엉뚱한 에센스로 굴린다**는 이 파일의 급소는 그대로다 —
#      제작 순서 편집기의 재료 콤보가 아직 `current()` 를 첨자로 쓰기 때문이다 (아래)
WANT = [("제작 부위", "cr_cls_cb"), ("제작 기본형", "cr_base_cb"),
        ("시뮬 부위", "sm_cls_cb"), ("시뮬 기본형", "sm_base_cb"),
        ("순서 부위", "sq_cls_cb"), ("순서 기본형", "sq_base_cb")]
for lab, at in WANT:
    chk("%s 가 검색 콤보다" % lab, isinstance(getattr(app, at, None), G.SearchCombo))
# 짧은 것은 **안 바꾼다** — 오타로 엉뚱한 값이 들어갈 자리만 는다
for lab, at in (("제작 계열", "cr_attr_cb"), ("시뮬 영향력", "sm_inf_cb"),
                ("순서 계열", "sq_attr_cb")):
    chk("  %s 는 그대로 둔다 (짧다)" % lab,
        not isinstance(getattr(app, at, None), G.SearchCombo))
for lab, at in (("시뮬 화석", "sm_fossil_cb"), ("시뮬 에센스", "sm_ess_cb"),
                ("시뮬 작업대", "sm_bench_cb"), ("시뮬 촉매", "sm_cat_cb")):
    chk("  %s 칸은 아예 없다 (창으로 갔다)" % lab, getattr(app, at, None) is None)

# ── 시뮬레이터에서 실제로 쳐 본다 ─────────────────────────────────────
print()
print("── 쳐서 거르기 (시뮬레이터 · 갑옷) ──")
app.pick_tab("시뮬레이터")
app.update()
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
cb = app.sm_base_cb
n_all = len(cb["values"])
chk("기본형이 많다", n_all > 100, "%d개" % n_all)
typed(cb, "판금")
chk("  「판금」을 치면 줄어든다", 0 < len(cb["values"]) < n_all,
    "%d → %d" % (n_all, len(cb["values"])))
chk("  걸러진 것이 다 「판금」을 갖는다", all("판금" in v for v in cb["values"]))
chk("  🔴 원본은 안 잃는다 (지우면 돌아온다)", len(cb._all) == n_all, len(cb._all))
typed(cb, "")
chk("  비우면 통째로 돌아온다", len(cb["values"]) == n_all, len(cb["values"]))

# 🔴 current() 는 **원래 목록 자리**를 줘야 한다
full = list(cb._all)
target = full[-1]
typed(cb, target[:2])
cb.set(target)
chk("🔴 current() 가 원래 목록 자리를 준다 (걸러진 목록 자리가 아니라)",
    cb.current() == len(full) - 1, "%d / 마지막 %d" % (cb.current(), len(full) - 1))

# ── 에센스는 이제 **창의 표**다 — 고른 자리를 `sm_ess_i` 가 든다 ─────
print()
print("── 에센스 (창의 표가 첨자를 든다) ──")
app.sm_base.set(full[0])
app.sim_new()
app.update()
rows = app.sm_ess_all
if rows:
    chk("에센스가 많다", len(rows) > 100, "%d개" % len(rows))
    win = app.sim_mat_win("essence")
    app.update()
    tv = app._mat_tv["essence"]
    pick = len(rows) - 3
    tv.selection_set(str(pick))
    app.update()
    chk("  🔴 표에서 고른 자리가 곧 자료의 그 줄이다", app.sm_ess_i == pick,
        "%d ↔ %d" % (app.sm_ess_i, pick))
    chk("  고른 글이 자료의 그 줄과 같다",
        rows[pick]["essence_ko"] in tv.item(str(pick), "values")[0],
        tv.item(str(pick), "values")[0])
    app._mat_close()
    app.update()
    chk("  창을 닫아도 고른 자리는 남는다", app.sm_ess_i == pick, app.sm_ess_i)

# ══ 🔴 **쳐서 고른 것도 「고른 것」으로 친다** (DI장 · 사용자 지적) ═══════
# 「부위 칸에 목걸이라고 치면 기본형이 바뀌어야 하는데 안 바뀐다」 —
# 값은 남는데 `<<ComboboxSelected>>` 가 안 나서 **딸린 칸이 안 따라왔다.**
print()
print("── 쳐서 남기고 떠나면 (DI장) ──")
app.pick_tab("시뮬레이터")
app.update()


def typed_leave(cb, txt):
    cb._on_focus()
    cb.delete(0, "end")
    cb.insert(0, txt)
    cb._on_key(type("E", (), {"keysym": "a", "state": 0})())
    cb.update()
    cb._on_leave()
    app.update()


_b0 = app.sm_base.get()
typed_leave(app.sm_cls_cb, "목걸이")
chk("🔴 부위를 **쳐서** 넣고 떠나면 기본형이 따라 바뀐다",
    app.sm_cls.get() == "목걸이" and app.sm_base.get() != _b0
    and ("부적" in app.sm_base.get() or "목걸이" in app.sm_base.get()),
    "%s → %s" % (app.sm_cls.get(), app.sm_base.get()))
app.pick_tab("제작 순서")
app.update()
_sb0 = app.sq_base.get()
typed_leave(app.sq_cls_cb, "장화")
chk("  제작 순서 탭도 같다", app.sq_cls.get() == "장화" and app.sq_base.get() != _sb0,
    "%s → %s" % (app.sq_cls.get(), app.sq_base.get()))
# ⚠ **밖에서 값만 갈아 끼우고 손잡이를 직접 부르는 길**은 두 번 돌면 안 된다
app.pick_tab("시뮬레이터")
app.update()
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
_keep = app.sm_base.get()
app.sm_cls_cb._on_leave()
app.update()
chk("  🔴 밖에서 넣은 값은 떠나도 **다시 안 돈다** (두 번 돌면 고른 기본형이 날아간다)",
    app.sm_base.get() == _keep, app.sm_base.get())

# 🔴 **엔터로도 먹혀야 한다** (DJ장 · 사용자 지시 — 「focus out 이 아니고 엔터」)
print()
print("── 쳐서 엔터 (DJ장) ──")
app.pick_tab("시뮬레이터")
app.update()


def type_only(cb, txt):
    cb._on_focus()
    cb.delete(0, "end")
    cb.insert(0, txt)
    cb._on_key(type("E", (), {"keysym": "a", "state": 0})())
    cb.update()


app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
_b1 = app.sm_base.get()
type_only(app.sm_cls_cb, "목걸이")
chk("  치기만 해서는 안 바뀐다 (거르기만 한다)", app.sm_base.get() == _b1, app.sm_base.get())
app.sm_cls_cb._on_enter()
app.update()
chk("🔴 **엔터**를 누르면 기본형이 바뀐다",
    app.sm_cls.get() == "목걸이" and app.sm_base.get() != _b1
    and ("부적" in app.sm_base.get() or "목걸이" in app.sm_base.get()),
    "%s → %s" % (app.sm_cls.get(), app.sm_base.get()))
# ⚠ **친 글이 이미 그 하나와 같아도** 쳐야 한다 (예전에는 그때 아무 일도 안 났다)
chk("  친 글이 목록의 그것과 같아도 먹힌다 (예전에는 안 먹혔다)",
    app.sm_cls.get() == "목걸이")
# ⚠ 그냥 엔터만 누르면 **안 바뀐다** (골라 둔 기본형이 되돌아가면 안 된다)
_pick = app.sm_base_cb["values"][3]
app.sm_base.set(_pick)
app.sim_new()
app.update()
app.sm_cls_cb._on_focus()
app.sm_cls_cb._on_enter()
app.update()
chk("  🔴 그냥 엔터만 누르면 골라 둔 기본형이 그대로다",
    app.sm_base.get() == _pick, app.sm_base.get())

# ── 아무 글이나 남기고 떠나면 되돌린다 ────────────────────────────────
print()
print("── 엉뚱한 글을 남기면 ──")
cb2 = app.sm_base_cb
cb2.set(cb2._all[5])
good = cb2.get()
typed(cb2, "없는기본형ㅁㄴㅇㄹ")
cb2._on_leave()
cb2.update()
chk("🔴 목록에 없는 글은 직전 값으로 되돌린다", cb2.get() == good,
    "%r → %r" % (good, cb2.get()))
chk("  목록도 통째로 돌아온다", len(cb2["values"]) == len(cb2._all))

# 🔴 **목록을 펼치는 것도 FocusOut 이다** — 그때 되돌리면 거른 목록이 그 자리에서
#    통째로 되살아난다. 펼쳐져 있으면 손대지 않아야 한다
print()
print("── 펼쳤을 때 거른 목록이 살아 있나 ──")
typed(cb2, "판금")
n_f = len(cb2["values"])
popped = []
cb2._popped = lambda: True          # 펼친 척한다 (창을 안 띄우고 재는 검사라서)
cb2._on_leave()
cb2.update()
chk("🔴 펼쳐져 있으면 거른 목록을 안 되돌린다", len(cb2["values"]) == n_f,
    "%d → %d" % (n_f, len(cb2["values"])))
del cb2._popped
cb2.set(cb2._all[0])

# ── Enter 로 하나뿐인 것 고르기 ───────────────────────────────────────
print()
print("── Enter ──")
uniq = cb2._all[7]
typed(cb2, uniq)
if len(cb2["values"]) == 1:
    cb2.delete(0, "end")
    cb2.insert(0, uniq[:-1])
    cb2._on_key(type("E", (), {"keysym": "a", "state": 0})())
    if len(cb2["values"]) == 1:
        cb2._on_enter()
        chk("걸러진 것이 하나뿐이면 Enter 로 정해진다", cb2.get() == uniq,
            "%r" % cb2.get())
    else:
        chk("걸러진 것이 하나뿐이면 Enter 로 정해진다 (건너뜀 · 후보가 여럿)", True,
            "%d개" % len(cb2["values"]))
else:
    chk("걸러진 것이 하나뿐이면 Enter 로 정해진다 (건너뜀 · 이름이 겹친다)", True)

# ── 제작 순서 편집기의 **재료·조건** 콤보 (제일 위험한 자리) ──────────
# `rb.current()` 가 곧 `mat`(자료 첨자)다. 걸러 놓고 자리를 잘못 주면 **엉뚱한 에센스**로
# 몇천 번을 굴리고도 화면은 멀쩡해 보인다.
print()
print("── 제작 순서 편집기 ──")
app.pick_tab("제작 순서")
app.update()
app.sq_cls.set("갑옷")
app.seq_fill_attrs()
app.update()
_keep = list(app.sq_steps)
app.seq_add(None)
app.sq_steps[0].update(cat="essence", method="essence", mat=0, auto=False)
app.seq_redraw()
app.update()


def find_combos(w, out):
    for c in w.winfo_children():
        if isinstance(c, G.SearchCombo):
            out.append(c)
        find_combos(c, out)
    return out


combos = find_combos(app.sq_inner, [])
chk("재료 콤보가 검색 콤보다", bool(combos), "%d개" % len(combos))
if combos and app.sq_ess_all:
    rb = max(combos, key=lambda c: len(c._all))
    chk("  에센스 재료가 많다", len(rb._all) > 100, "%d개" % len(rb._all))
    pick = 40
    rb.current(pick)
    chk("  current(i) 가 그대로 돌아온다", rb.current() == pick,
        "%d ↔ %d" % (rb.current(), pick))
    txt = rb._all[pick]
    key = txt.split(" → ")[0][:6]
    typed(rb, key)
    # 치는 중에는 아직 고른 것이 아니다 → -1 이 맞다
    chk("  치는 중에는 아직 -1", rb.current() == -1, rb.current())
    # 🔴 **걸러진 목록에서 고른 뒤**가 급소다 — 그 자리가 자료 첨자로 쓰인다
    got = list(rb["values"])
    chk("  걸러진다", 0 < len(got) < len(rb._all), "%d개" % len(got))
    if txt in got:
        rb.set(txt)
        rb._on_pick()
        chk("  🔴 걸러진 목록에서 골라도 current() 는 **원래 자리**를 준다",
            rb.current() == pick, "%d ↔ %d" % (rb.current(), pick))
        # 걸러진 목록 기준이면 이 값이 나왔을 것이다 — 그 함정을 못 박는다
        chk("    (걸러진 목록 자리 %d 가 아니다)" % got.index(txt),
            rb.current() != got.index(txt) or pick == got.index(txt))
app.sq_steps = _keep
app.seq_redraw()
app.update()

# ── 창 크기가 안 커졌나 (AP장) ────────────────────────────────────────
print()
app.update_idletasks()
w = app.winfo_reqwidth()
chk("메인창 요구 폭이 1024 안", w <= 1024, "%dpx" % w)

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
