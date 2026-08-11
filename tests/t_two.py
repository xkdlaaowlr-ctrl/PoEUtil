# -*- coding: utf-8 -*-
"""🔴 **아이템 둘** 화면 — 각성자의 오브 창 · 재조합 창 (CS장 · 2026-08-08).

로직은 CO·CQ장에서 다 만들어 놓고 **놓을 자리가 없어** 여태 못 쓰던 것들이다.
이 검사는 「그 자리가 제대로 생겼나」를 본다 —

    ① 단추가 살아나나 (각성자는 `can()` · 재조합은 `can_recomb()`)
    ② 창이 뜨고 **차례가 저쪽과 같나** (제목 → 안내 → 둘째 아이템 → 초록/빨강 두 단추)
    ③ 눌러서 고르기 · 한도(접두 3 · 접미 3) · **잠긴 줄**(분열·작업대)
    ④ 성공 확률이 나오나 · 예측 불가능은 100% 인가
    ⑤ 재조합한 뒤 — 넣은 둘이 **사라지고** 시뮬레이터가 결과를 이어받나
    ⑥ 🔴 **창 크기** (AP장) — 새 단추가 시뮬레이터 탭을 안 넓히나 · 창이 화면 안인가

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
⚠ 메인창 **폭**은 여기서 안 잰다 — 지금 1,625px 인데 그것은 계산 탭 안내 라벨이
  끄는 것이고 (`t_mainw` 가 잡고 있다) 이 화면과 상관이 없다. 여기서는
  **시뮬레이터 탭 자체**와 새 창 둘의 크기만 본다.
"""
import io
import os
import random
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_two_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                         # noqa: E402
import poe_craft as C                                                   # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


class _Ev(object):
    """`_recomb_click` 은 `event.y` 로 어느 줄인지 찾는다 — 그 자리만 흉내 낸다."""
    y = 0


def click(app_, side, key):
    """그 줄을 **실제로 누른다.**

    ⚠ `bbox()` 는 줄이 **화면 밖으로 밀려 있으면 None** 을 준다. 그때 y 를 아무 값으로
      두면 엉뚱한 줄을 눌러 놓고 검사가 지나가 버린다 — `see()` 로 끌어와서 누른다.
    """
    tv = app_.rc_ltv if side == "a" else app_.rc_rtv
    iid = "%s|%s|%s" % key
    tv.see(iid)
    tv.update_idletasks()
    bb = tv.bbox(iid)
    assert bb, "줄을 화면에 못 올렸다: %s" % iid
    ev = _Ev()
    ev.y = bb[1] + bb[3] // 2
    app_._recomb_click(ev, side)


def texts(w, out=None):
    """이 창에 실제로 **찍혀 있는 글** 전부 (라벨·단추·체크)."""
    out = [] if out is None else out
    try:
        t = w.cget("text")
        if t:
            out.append(str(t))
    except Exception:
        pass
    for c in w.winfo_children():
        texts(c, out)
    return out


app = G.App()
app.update_idletasks()

# ── 갑옷(민첩)을 골라 레어로 굴려 둔다 ─────────────────────────────────
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("민첩")
app.sim_fill_bases()
C.apply("alchemy", app.sim_item, app.sim_pool, random.Random(4))
app.sim_do("shaper")                       # 영향력 하나 (각성자의 오브가 그것을 본다)
it = app.sim_item

print("── ① 단추 ──")
chk("각성자의 오브 단추가 있다", "woke" in app.sim_btn)
chk("🔴 **재조합 단추가 새로 생겼다** (재료 줄)", "recomb" in app.sim_btn)
chk("  이름이 인게임 글자다 (「재조합」)", app.sim_ko.get("recomb") == "재조합",
    app.sim_ko.get("recomb"))
chk("영향력이 하나 붙었으니 각성자가 살아난다",
    str(app.sim_btn["woke"].cget("state")) == "normal", it.influences)
chk("갑옷이니 재조합도 살아난다",
    str(app.sim_btn["recomb"].cget("state")) == "normal")

# 🔴 플라스크로 옮기면 **재조합이 잠겨야** 한다 (클라이언트가 정한 26등급 밖이다)
app.sm_cls.set("생명력 플라스크")
app.sim_fill_attrs()
app.update_idletasks()
chk("🔴 플라스크에서는 재조합이 잠긴다 (26등급 밖)",
    str(app.sim_btn["recomb"].cget("state")) == "disabled",
    (app.sim_item.base or {}).get("ko"))
# 갑옷으로 되돌린다
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("민첩")
app.sim_fill_bases()
C.apply("alchemy", app.sim_item, app.sim_pool, random.Random(4))
app.sim_do("shaper")
it = app.sim_item

print()
print("── ② 각성자의 오브 창 ──")
app.sim_woke()
wk = app._wk_win
wk.update_idletasks()
tx = " / ".join(texts(wk))
chk("창이 떴다", bool(wk.winfo_exists()))
chk("제목이 「각성자의 오브」다", "각성자의 오브" in tx)
chk("🔴 클라이언트 문구를 그대로 적는다 (지어낸 글이 아니다)",
    "두 종류의 영향력과 신규 속성 부여가 적용된 희귀 아이템으로 재련됩니다" in tx)
chk("초록 [각성] · 빨강 [취소] 두 단추 (저쪽 차례 그대로)",
    "각성" in tx and "취소" in tx)
chk("🔴 **이미 걸린 영향력은 목록에서 뺐다**",
    all(dict(G.INFLUENCES).get(x) not in [ko for _t, ko in app.wk_inf_left]
        for x in it.influences),
    [ko for _t, ko in app.wk_inf_left])
chk("제물 기본형이 **같은 부위**뿐이다",
    all(b["cls_ko"] == (app._sim_base() or {}).get("cls_ko") for b in app.wk_bases),
    "%d종" % len(app.wk_bases))
chk("🔴 창이 화면 안이다 (1024 x 768)",
    wk.winfo_reqwidth() <= 1024 and wk.winfo_reqheight() <= 768,
    "%d x %d" % (wk.winfo_reqwidth(), wk.winfo_reqheight()))

_inf0 = list(it.influences)
_mods0 = [m["id"] for m in it.mods()]
app.wk_inf.set(app.wk_inf_left[0][1])
app._sim_woke_go()
app.update_idletasks()
chk("🔴 [각성] — 영향력이 **둘**이 됐다", len(app.sim_item.influences) == 2,
    app.sim_item.influences)
chk("  옛 영향력은 그대로 있다", _inf0[0] in app.sim_item.influences)
chk("  레어로 **다시 굴렸다** (모드가 새로 붙었다)",
    app.sim_item.rarity == C.RARE
    and [m["id"] for m in app.sim_item.mods()] != _mods0)
chk("🔴 풀도 **영향력 둘짜리**로 갈아 끼웠다 (안 그러면 새 영향력 모드가 안 굴러간다)",
    all(app.sim_pool.has_influence(x) for x in app.sim_item.influences))
chk("  화면 콤보도 둘을 가리킨다",
    app.sm_inf.get() != G.INF_NONE and app.sm_inf2.get() != G.INF_NONE,
    "%s + %s" % (app.sm_inf.get(), app.sm_inf2.get()))
chk("  창은 닫혔다", not wk.winfo_exists())

print()
print("── ③ 재조합 창 — 고르기 ──")
app.sim_recomb()
rc = app._rc["win"]
rc.update_idletasks()
tx = " / ".join(texts(rc))
chk("창이 떴다", bool(rc.winfo_exists()))
for want in ("재조합", "예측 불가능한 재조합 사용", "재조합하기"):
    chk("인게임 문구 「%s」가 찍힌다" % want, want in tx)
chk("🔴 「항상 성공하지만 … 선택할 수는 없습니다」 문구 그대로",
    "예측 불가능한 재조합은 항상 성공하지만" in tx)
chk("🔴 **비용은 세지 않는다고 밝힌다** (수식이 어디에도 없다)",
    "수식이 아직 어디에도 없어 세지 않습니다" in tx)
chk("🔴 **무게 식은 저쪽도 모른다**고 밝힌다",
    "poewiki 도 모른다고 적어 두었습니다" in tx)
chk("오른쪽 아이템이 굴려져 있다",
    app._rc["b"] is not None and app._rc["b"].rarity == C.RARE)
chk("오른쪽 기본형이 **같은 부위**뿐이다",
    all(b["cls_ko"] == (app._sim_base() or {}).get("cls_ko") for b in app.rc_bases))
chk("🔴 창이 화면 안이다 (1024 x 768)",
    rc.winfo_reqwidth() <= 1024 and rc.winfo_reqheight() <= 768,
    "%d x %d" % (rc.winfo_reqwidth(), rc.winfo_reqheight()))

rows_a = app._recomb_rows(app._rc["a"], "a")
rows_b = app._recomb_rows(app._rc["b"], "b")
chk("표에 넣은 줄 수 = 붙은 모드 수",
    len(app.rc_ltv.get_children()) == len(app._rc["a"].mods())
    and len(app.rc_rtv.get_children()) == len(app._rc["b"].mods()))

# 아무것도 안 골랐을 때
app._rc["pick"] = set()
app._recomb_fill()
chk("아무것도 안 고르면 100% 라고 적는다",
    "100%" in app.rc_prob.cget("text"), app.rc_prob.cget("text"))

# 접두 하나
_pre_a = [k for k, m, lk in rows_a if k[1] == C.PREFIX and not lk]
_suf_a = [k for k, m, lk in rows_a if k[1] == C.SUFFIX and not lk]
app._rc["pick"] = {_pre_a[0]}
app._recomb_fill()
chk("하나 고르면 확률이 0~100% 사이다",
    "성공 확률" in app.rc_prob.cget("text")
    and "100%" not in app.rc_prob.cget("text"), app.rc_prob.cget("text"))
chk("고른 줄이 **밝게** 찍힌다 (인게임과 같다)",
    "pick" in app.rc_ltv.item("%s|%s|%s" % _pre_a[0], "tags"))
chk("고른 개수를 적는다 (접두 1/3)", "접두 1/3" in app.rc_pick_lab.cget("text"),
    app.rc_pick_lab.cget("text"))

# 🔴 한도 — 접두는 셋까지
# ⚠ 넷이 있어야 「넷째를 눌러 본다」가 성립하는데, 굴림에 맡기면 **절반쯤 건너뛴다**
#   (각성자의 오브가 앞에서 아이템을 다시 굴리므로 개수가 들쭉날쭉하다).
#   모자라면 오른쪽에 접두를 **풀에서 꺼내 채워** 넣어 늘 밟게 한다
_pool_pre = [k for k, m, lk in (rows_a + rows_b) if k[1] == C.PREFIX and not lk]
if len(_pool_pre) < 4:
    _have = {m.get("id") for m in app._rc["b"].mods()}
    for _m in app.sim_pool.by_gen[C.PREFIX]:
        if len(_pool_pre) >= 4:
            break
        if _m.get("id") in _have:
            continue
        app._rc["b"].prefixes.append(_m)
        _have.add(_m.get("id"))
        _pool_pre.append(("b", C.PREFIX, len(app._rc["b"].prefixes) - 1))
    app._recomb_fill()
    rows_b = app._recomb_rows(app._rc["b"], "b")
    _pool_pre = [k for k, m, lk in (rows_a + rows_b) if k[1] == C.PREFIX and not lk]
if len(_pool_pre) >= 4:
    app._rc["pick"] = set(_pool_pre[:3])
    app._recomb_fill()
    _n0 = len(app._rc["pick"])
    click(app, _pool_pre[3][0], _pool_pre[3])       # 넷째 — 한도에 걸려야 한다
    chk("🔴 접두는 **셋까지만** 골라진다 (아이템 자리 한도)",
        len(app._rc["pick"]) == _n0, "%d개" % len(app._rc["pick"]))
    chk("  까닭을 창 안에 적는다", "셋까지만" in app._rc["say"].cget("text"),
        app._rc["say"].cget("text"))
    # 이미 고른 것을 다시 누르면 **풀린다**
    click(app, _pool_pre[0][0], _pool_pre[0])
    chk("  이미 고른 줄을 다시 누르면 풀린다",
        _pool_pre[0] not in app._rc["pick"], "%d개" % len(app._rc["pick"]))
else:
    print("  (접두가 넷 미만이라 한도 검사를 건너뛴다)")

# 🔴 분열된 줄은 **못 고른다** (인게임 문구 그대로)
app._rc["pick"] = set()
_frac_id = app._rc["a"].mods(C.PREFIX)[0]["id"]
app._rc["a"].fractured.add(_frac_id)
app._recomb_fill()
_fk = [k for k, m, lk in app._recomb_rows(app._rc["a"], "a") if lk == "fractured"]
chk("분열된 줄이 잠긴다", bool(_fk)
    and "lock" in app.rc_ltv.item("%s|%s|%s" % _fk[0], "tags"))
if _fk:
    click(app, "a", _fk[0])
    chk("🔴 눌러도 안 골라지고 **인게임 문구**가 뜬다",
        _fk[0] not in app._rc["pick"]
        # 인게임 문구는 그대로 두고 **뒤에 우리 말을 덧붙인다** (CW장) —
        # 「못 고른다」와 「안 넘어간다」가 다르다는 것을 화면에서도 갈라 준다
        and app._rc["say"].cget("text").startswith("분열된 속성은 선택할 수 없습니다")
        and "바탕으로 뽑히면" in app._rc["say"].cget("text"),
        app._rc["say"].cget("text"))
app._rc["a"].fractured.discard(_frac_id)

print()
print("── ③-2 전용(exclusive) 속성 (CU장) ──")
# 🔴 장막을 걸고 개봉하면 **전용 모드가 붙는다** — 그 상태로 창을 다시 연다
rc.destroy()
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("민첩")
app.sim_fill_bases()
C.apply("alchemy", app.sim_item, app.sim_pool, random.Random(3))
_rng = random.Random(11)
if C.apply("veiled", app.sim_item, app.sim_pool, _rng)[0]:
    _ch = C.veiled_choices(app.sim_pool, app.sim_item, _rng)
    if _ch:
        C.apply("unveil", app.sim_item, app.sim_pool, _rng, {"mod": _ch[0]})
app.sim_refresh()
_n_ex = sum(1 for m in app.sim_item.mods() if C.is_exclusive(m))
chk("장막을 개봉하니 전용 속성이 붙었다", _n_ex >= 1, "%d줄" % _n_ex)
app.sim_recomb()
rc = app._rc["win"]
# 오른쪽에도 전용을 하나 붙여 둔다 — 「전용 둘」 자리를 꼭 밟아 보기 위해서다
_rng = random.Random(23)
if C.apply("veiled", app._rc["b"], app.sim_pool, _rng)[0]:
    _ch = C.veiled_choices(app.sim_pool, app._rc["b"], _rng)
    if _ch:
        C.apply("unveil", app._rc["b"], app.sim_pool, _rng, {"mod": _ch[0]})
# ⚠ 자리가 꽉 차 있으면 장막이 안 걸린다 → 그때는 **접미 하나를 전용으로 갈아** 끼운다.
#   안 그러면 「전용 둘」 검사를 절반쯤 건너뛴다 (굴림에 맡기면 들쭉날쭉하다)
if not any(C.is_exclusive(m) for m in app._rc["b"].mods()):
    _vm = next((m for m in app.sim_pool.veiled if m["gen"] == C.SUFFIX), None)
    if _vm is not None:
        app._rc["b"].suffixes = app._rc["b"].suffixes[:2] + [_vm]
app._recomb_fill()
rc.update_idletasks()
_ex_rows = [k for k, m, lk in app._recomb_rows(app._rc["a"], "a") if C.is_exclusive(m)]
chk("🔴 전용 줄의 「구분」에 **전용**이라고 적힌다", bool(_ex_rows)
    and "전용" in str(app.rc_ltv.item("%s|%s|%s" % _ex_rows[0], "values")[0]),
    app.rc_ltv.item("%s|%s|%s" % _ex_rows[0], "values")[0] if _ex_rows else "")
_note = app.rc_excl.cget("text")
chk("전용 안내줄이 뜬다", "전용 속성" in _note, _note[:40])
chk("  갈래 이름을 우리 말로 적는다 (장막 …)", "장막" in _note)
chk("🔴 **못 가리는 갈래가 있다고 밝힌다** (지어내지 않는다)",
    "전부는 아니다" in _note and "기습" in _note)
# 전용 둘을 고르면 **절대 성공 못 한다**고 말해 준다
_ex_all = ([("a", k) for k, m, lk in app._recomb_rows(app._rc["a"], "a")
            if C.is_exclusive(m) and not lk]
           + [("b", k) for k, m, lk in app._recomb_rows(app._rc["b"], "b")
              if C.is_exclusive(m) and not lk])
if len(_ex_all) >= 2:
    app._rc["pick"] = {k for _s, k in _ex_all[:2]}
    app._recomb_fill()
    chk("🔴 전용을 둘 고르면 **절대 성공 못 한다**고 적는다",
        "절대 성공하지 못합니다" in app.rc_excl.cget("text"),
        app.rc_excl.cget("text")[:44])
    chk("  확률도 0% 다", "0%" in app.rc_prob.cget("text"), app.rc_prob.cget("text"))
    app._rc["pick"] = set()
    app._recomb_fill()
else:
    print("  (전용이 하나뿐이라 「둘 고르기」 검사를 건너뛴다)")
chk("🔴 창이 아직 화면 안이다 (구분 열을 넓혔다)",
    rc.winfo_reqwidth() <= 1024 and rc.winfo_reqheight() <= 768,
    "%d x %d" % (rc.winfo_reqwidth(), rc.winfo_reqheight()))

print()
print("── ④ 예측 불가능 ──")
app.rc_blind.set(True)
app._recomb_mode()
chk("고른 것이 지워진다 (아무 결과나 받는다)", not app._rc["pick"])
chk("성공 확률이 100% 다 (「항상 성공」)", "100%" in app.rc_prob.cget("text"),
    app.rc_prob.cget("text"))

print()
print("── ⑤ 재조합한 뒤 ──")
_base_a = (app._rc["a"].base or {}).get("en")
_base_b = (app._rc["b"].base or {}).get("en")
_n_before = app.sim_n
app._recomb_go()
app.update_idletasks()
chk("🔴 **넣은 둘이 사라진다** (성공해도 그렇다)",
    app._rc["a"] is None and app._rc["b"] is None)
chk("  두 칸에 「사라졌습니다」라고 적힌다",
    app.rc_ltitle.cget("text") == "사라졌습니다"
    and app.rc_rtitle.cget("text") == "사라졌습니다")
chk("  [재조합하기]·[굴리기]가 잠긴다",
    str(app.rc_go.cget("state")) == "disabled"
    and str(app.rc_roll_btn.cget("state")) == "disabled")
chk("  [취소]가 [닫기]로 바뀐다 (되돌릴 것이 없다)",
    rc._cancel_btn.cget("text") == "닫기")
chk("예측 불가능은 **늘 성공한다**", "재조합 실패" not in app.rc_otitle.cget("text"),
    app.rc_otitle.cget("text"))
chk("결과 표에 결과 모드가 들어간다",
    len(app.rc_otv.get_children()) == len(app.sim_item.mods()),
    "%d줄" % len(app.rc_otv.get_children()))
chk("🔴 시뮬레이터가 **결과를 이어받는다**", app.sim_item.rarity == C.RARE)
chk("  굴린 횟수가 하나 는다", app.sim_n == _n_before + 1,
    "%d → %d" % (_n_before, app.sim_n))
# ⛔ 「값 모름」을 세던 자리다 — 제작 화면에서 시세 값을 다 걷어냈다 (DD장)
# 🔴 바탕은 50 : 50 이라 **기본형이 바뀔 수 있다.** 그때 콤보·풀이 따라와야 한다
_out_en = (app.sim_item.base or {}).get("en")
chk("결과 기본형이 넣은 둘 중 하나다", _out_en in (_base_a, _base_b),
    "%s (넣은 것 %s · %s)" % (_out_en, _base_a, _base_b))
chk("🔴 기본형 콤보가 **결과를 가리킨다** (안 그러면 제목·수치가 어긋난다)",
    (app._sim_base() or {}).get("en") == _out_en,
    "%s vs %s" % ((app._sim_base() or {}).get("en"), _out_en))
chk("  풀도 결과 기본형으로 다시 지었다",
    app.sim_pool is not None and app.sim_pool.by_gen[C.PREFIX])
rc.destroy()

# 🔴 **계열이 다른 기본형**으로 뽑혔을 때 — 콤보 목록에 아예 없는 자리다.
#    (갑옷(민첩) 을 보고 있는데 결과가 갑옷(힘) 으로 나오는 경우. 재조합은 등급만
#     같으면 되므로 실제로 난다.) `_sim_point_at` 이 계열을 「전체」로 넓혀야 한다
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("민첩")
app.sim_fill_bases()
_dex = [b["en"] for b in app.sm_bases]
_all_armour = app._load_bases("갑옷")
_str = next((b for b in _all_armour if b["en"] not in _dex), None)
if _str is not None:
    chk("  (딴 계열 기본형은 처음엔 콤보에 없다)", _str["en"] not in _dex, _str["en"])
    # ⚠ `sim_fill_bases()` 가 끝에 `sim_new()` 를 부르므로 아이템이 방금 일반으로
    #   돌아갔다. 여기서 다시 굴려 둬야 「안 날린다」를 실제로 재는 것이 된다
    C.apply("alchemy", app.sim_item, app.sim_pool, random.Random(9))
    _got = app._sim_point_at(_str["en"])
    app.update_idletasks()
    chk("🔴 계열이 달라도 콤보가 **그 기본형을 가리킨다** (계열을 「전체」로 넓힌다)",
        _got and (app._sim_base() or {}).get("en") == _str["en"],
        "%s → %s" % (_str["en"], (app._sim_base() or {}).get("en")))
    chk("  옮기면서 **굴리던 아이템을 안 날린다** (`sim_new` 를 안 부른다)",
        app.sim_item is not None and app.sim_item.rarity == C.RARE,
        app.sim_item.rarity if app.sim_item else None)
else:
    print("  (갑옷에 딴 계열 기본형이 없어 건너뛴다)")

print()
print("── ⑤-2 재조합 **실패** (인게임 「재조합 실패」) ──")
# 🔴 실패해도 아이템 둘은 사라진다 — 그것이 이 제작의 값이다 (CQ장).
#    여섯을 다 지정하면 성공 확률이 아주 낮다. 그래도 성공할 수 있으니 몇 번 열어 본다
_failed = None
for _try in range(20):
    app.sm_cls.set("갑옷")
    app.sim_fill_attrs()
    app.sm_attr.set("민첩")
    app.sim_fill_bases()
    C.apply("alchemy", app.sim_item, app.sim_pool, random.Random(100 + _try))
    app.sim_refresh()
    app.sim_recomb()
    _w = app._rc["win"]
    _rows = (app._recomb_rows(app._rc["a"], "a")
             + app._recomb_rows(app._rc["b"], "b"))
    _pk = set()
    for _g in (C.PREFIX, C.SUFFIX):
        _pk |= set([k for k, m, lk in _rows if k[1] == _g and not lk][:3])
    app._rc["pick"] = _pk
    app._recomb_go()
    if "재조합 실패" in app.rc_otitle.cget("text"):
        _failed = _w
        break
    _w.destroy()
if _failed is not None:
    chk("🔴 실패하면 「재조합 실패」라고 적는다",
        "재조합 실패" in app.rc_otitle.cget("text"), app.rc_otitle.cget("text"))
    chk("  **넣은 둘이 다 사라진다** (결과도 없다)",
        app._rc["a"] is None and app._rc["b"] is None
        and not app.rc_otv.get_children())
    chk("  시뮬레이터도 빈 아이템으로 되돌아간다",
        app.sim_item is not None and app.sim_item.rarity == C.NORMAL,
        app.sim_item.rarity)
    chk("🔴 그래도 **굴린 횟수는 지킨다** (없어진 것은 아이템이지 굴린 일이 아니다)",
        app.sim_n > 0, "%d번" % app.sim_n)
    _failed.destroy()
else:
    print("  (스무 번 다 성공해서 실패 화면을 못 봤다 — 로직 쪽은 t_sim 이 본다)")

print()
print("── ⑥ 창 크기 (AP장) ──")
app.update_idletasks()
w_sim = app.tab_sim.winfo_reqwidth()
h_sim = app.tab_sim.winfo_reqheight()
chk("🔴 새 단추가 시뮬레이터 탭을 **안 넓혔다** (946 그대로)", w_sim <= 946,
    "%dpx" % w_sim)
chk("🔴 시뮬레이터 탭 높이가 511 그대로다 (창을 안 끌었다)", h_sim <= 511,
    "%dpx" % h_sim)
chk("  시뮬레이터가 제일 넓은 탭이 아니다 (유니크 967)",
    w_sim <= app.tab_uniq.winfo_reqwidth(),
    "%d / %d" % (w_sim, app.tab_uniq.winfo_reqwidth()))
rows = app.tab_sim.winfo_children()
# 🔴 **못을 다시 박았다** (DY장) — 예전에는 「재료 줄 ≤ 맨 위 조작 줄」이었는데, 그건
#    조작 줄이 제일 넓다고 **가정한** 문구였다. 수확 단추가 붙어 재료 줄이 902 → 918 이
#    되면서 그 가정이 깨졌다. **정말 지켜야 하는 것은 탭 폭(946)**이고 그건 그대로다 —
#    재료 줄은 탭을 안 끈다. 그래서 재는 것을 탭 폭으로 바꿔 적는다
chk("  재료 줄이 시뮬레이터 탭(946)을 안 끈다",
    rows[3].winfo_reqwidth() <= w_sim,
    "재료 %d · 탭 %d · 조작 %d"
    % (rows[3].winfo_reqwidth(), w_sim, rows[0].winfo_reqwidth()))

print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
