# -*- coding: utf-8 -*-
"""**제작 순서** — craftofexile 의 Simulator 와 같은 화면 (BM장).

우리 「시뮬레이터」 탭은 저쪽 **Emulator**(하나를 굴려 본다)였다. 이쪽은 다른 것이다 —
**순서를 짜 놓고 수천 번 돌려 통계를 낸다.**

여기서 보는 것
  ① 로직 — 조건(`Cond`) · 흐름(`run_sequence` 의 계속·되풀이·처음부터·몇 단계로)
     🔴 **안 끝나는 순서를 잘라 내나** (안 자르면 창이 얼어붙는다)
     🔴 **못 쓰는 화폐를 만나면 멈추나** (조용히 건너뛰면 성공률이 부풀어 오른다)
  ② 화면 — 본보기 · 단계별 결과 · 비용 · 만들어진 아이템 · 사람이 읽는 차례
     🔴 **같은 화폐를 쓰는 단계가 둘일 때 값을 두 번 세지 않나** (한 번 그랬다)
  ③ 창을 안 끌고 가나 (AP장)

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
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
tmp = tempfile.mkdtemp(prefix="poe_seqsim_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402
import poe_craft as C                                                 # noqa: E402
import poe_db as PDB                                                  # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-58s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


# ══ ① 로직 ═════════════════════════════════════════════════════════════
print("── ① 로직 (poe_craft) ──")
con = PDB.connect()
rules = C.load_rules(con)
item = C.make_item(con, "Prismatic Ring", rules, ilvl=100, rarity=C.NORMAL)
pool = C.Pool(con, item, influence=None)
con.close()
chk("모드 풀이 찼다", len(pool.mods) > 100, len(pool.mods))

# ── 세는 조건 ──
chk("세는 조건이 18가지", len(C.COUNTERS) == 18, len(C.COUNTERS))
chk("  화면의 한글 표와 하나씩 짝이다",
    sorted(C.COUNTERS) == sorted(k for k, _ko in G.SEQ_COUNT_KO),
    set(C.COUNTERS) ^ set(k for k, _ko in G.SEQ_COUNT_KO))
rng = random.Random(1)
C.apply("alchemy", item, pool, rng)
n_pre, n_suf = len(item.prefixes), len(item.suffixes)
chk("빈 접두 자리를 센다",
    C.COUNTERS["open_prefix"](item) == item.cap(C.PREFIX) - n_pre)
chk("모드 수 = 접두 + 접미",
    C.COUNTERS["n_affix"](item) == n_pre + n_suf, (n_pre, n_suf))
chk("공격 + 공격 아닌 것 = 모드 수",
    C.COUNTERS["n_attack"](item) + C.COUNTERS["n_non_attack"](item) == n_pre + n_suf)

c = C.Cond(kind="count", key="n_affix", cmin=n_pre + n_suf)
chk("세는 조건 — 최소를 채웠다", c.test(item))
chk("  최소를 안 채우면 거짓",
    not C.Cond(kind="count", key="n_affix", cmin=n_pre + n_suf + 1).test(item))
chk("  최대를 넘으면 거짓",
    not C.Cond(kind="count", key="n_affix", cmax=n_pre + n_suf - 1).test(item))

m0 = item.prefixes[0]
chk("모드 조건 — 계열로 찾는다",
    C.Cond(kind="mod", key=m0["family"], gen=C.PREFIX).test(item), m0["family"])
chk("  접미로 물으면 못 찾는다",
    not C.Cond(kind="mod", key=m0["family"], gen=C.SUFFIX).test(item))
chk("  🔴 티어는 **작을수록 좋다** (T3 은 「T1 이상」이 아니다)",
    C.Cond(kind="mod", key=m0["family"], gen=C.PREFIX,
           tier=m0["tier"]).test(item)
    and not C.Cond(kind="mod", key=m0["family"], gen=C.PREFIX,
                   tier=m0["tier"] - 1).test(item) if m0["tier"] > 1 else True,
    "T%d" % (m0.get("tier") or 0))

# ── 조건 묶음 (BN장) ──────────────────────────────────────────────────
# 🔴 묶음이 있어야 **괄호**를 적을 수 있다. 평평한 목록 + 「몇 개」로는
#    「A 이면서 (B 이거나 C)」를 못 적는다 — 셋 중 둘이면 「A+B」도 「B+C」도 통과한다
YES = C.Cond(kind="count", key="n_affix", cmin=0)                   # 늘 참
NO = C.Cond(kind="count", key="n_affix", cmin=99)                   # 늘 거짓
chk("묶음 — 1개면 「이거나」", C.Cond(kind="group", count=1, conds=[YES, NO]).test(item))
chk("  둘 다 거짓이면 거짓",
    not C.Cond(kind="group", count=1, conds=[NO, NO]).test(item))
chk("  비우면 「전부」다 (하나가 거짓이면 거짓)",
    C.Cond(kind="group", conds=[YES, YES]).test(item)
    and not C.Cond(kind="group", conds=[YES, NO]).test(item))
chk("🔴 빈 묶음은 **거짓**이다 (참이면 단계를 조용히 늘 통과시킨다)",
    not C.Cond(kind="group", conds=[]).test(item))
chk("  묶음 안의 묶음도 된다 (로직은 깊이 제한이 없다)",
    C.Cond(kind="group", count=1,
           conds=[NO, C.Cond(kind="group", count=1, conds=[NO, YES])]).test(item))
# 🔴 겹친 괄호가 실제로 뜻대로 도나 — 「A 이거나 (B 이면서 C)」
deep_t = C.Cond(kind="group", count=1,
                conds=[NO, C.Cond(kind="group", conds=[YES, YES])])
deep_f = C.Cond(kind="group", count=1,
                conds=[NO, C.Cond(kind="group", conds=[YES, NO])])
chk("  🔴 겹친 괄호 — 「A 이거나 (B 이면서 C)」",
    deep_t.test(item) and not deep_f.test(item),
    "%s / %s" % (deep_t.test(item), deep_f.test(item)))
deep5 = YES
for _k in range(5):
    deep5 = C.Cond(kind="group", conds=[deep5])
chk("  다섯 겹까지 되짚어 내려간다", deep5.test(item))
chk("    안쪽이 거짓이면 다섯 겹을 거슬러 거짓이 된다",
    not [C.Cond(kind="group", conds=[c]) for c in [NO]][0].test(item))
# 🔴 여기가 묶음을 만든 까닭이다 — 평평한 목록으로는 갈라낼 수 없는 자리.
#    A=거짓 · B=참 · C=참 일 때
#      뜻한 것 「A 이면서 (B 이거나 C)」 → **거짓** (A 가 없으니까)
#      평평한 목록 「셋 중 둘」          → 참   ← 틀린 답이다
flat = C.Step(auto=False, count=2, conds=[NO, YES, YES])
grouped = C.Step(auto=False, conds=[NO, C.Cond(kind="group", count=1, conds=[YES, YES])])
chk("🔴 평평한 목록은 「A이면서 (B이거나C)」를 못 적는다 (묶음은 적는다)",
    flat.check(item) and not grouped.check(item),
    "평평 %s · 묶음 %s" % (flat.check(item), grouped.check(item)))

# ── 퀄리티와 촉매 (BP장) ────────────────────────────────────────────────
# 🔴 공식 문구 (poedb /kr/Catalysts) — 「퀄리티를 추가하여 **반지나 목걸이, 허리띠**에
#    부여된 … 속성을 향상합니다. **기존 퀄리티 유형을 대체합니다.**」 · 「중첩 개수 1 / **20**」
print("── 퀄리티·촉매 ──")
_c = PDB.connect()
ring = C.make_item(_c, "Prismatic Ring", rules, ilvl=100, quality=5)
axe = C.make_item(_c, "Etched Hatchet", rules, ilvl=100)
_c.close()
chk("시작 퀄리티를 들고 있는다", ring.quality == 5 and not ring.qual_kind, ring.quality)
chk("  🔴 퀄리티는 조건으로 물어볼 수 있다 (저쪽 「Item Quality」)",
    C.Cond(kind="count", key="quality", cmin=5).test(ring)
    and not C.Cond(kind="count", key="quality", cmin=6).test(ring))
rq = random.Random(0)
ok1, _w = C.apply("catalyst", ring, None, rq, {"kind": "Abrasive Catalyst"})
chk("촉매를 바른다", ok1 and ring.qual_kind == "Abrasive Catalyst")
chk("  🔴 갈래가 다르면 **0 부터 다시** 센다 (「기존 퀄리티 유형을 대체합니다」)",
    ring.quality == 1, ring.quality)
for _k in range(5):
    C.apply("catalyst", ring, None, rq, {"kind": "Abrasive Catalyst"})
chk("  같은 갈래면 1씩 쌓인다", ring.quality == 6, ring.quality)
C.apply("catalyst", ring, None, rq, {"kind": "Prismatic Catalyst"})
chk("  갈래를 바꾸면 다시 1", ring.quality == 1 and ring.qual_kind == "Prismatic Catalyst",
    (ring.quality, ring.qual_kind))
for _k in range(40):
    C.apply("catalyst", ring, None, rq, {"kind": "Prismatic Catalyst"})
chk("  🔴 20 에서 멈춘다 (「중첩 개수 1 / 20」)",
    ring.quality == 20
    and C.apply("catalyst", ring, None, rq,
                {"kind": "Prismatic Catalyst"})[1] == "quality_full", ring.quality)
chk("  🔴 반지·목걸이·허리띠에만 붙는다 (도끼는 막힌다)",
    C.apply("catalyst", axe, None, rq,
            {"kind": "Abrasive Catalyst"})[1] == "catalyst_needs_jewellery")
chk("  촉매를 안 고르면 막는다",
    C.apply("catalyst", ring, None, rq, None)[1] == "no_catalyst")
chk("  타락한 아이템에는 못 쓴다 (`can()` 이 이미 막는다)",
    (lambda it: (setattr(it, "corrupted", True),
                 C.can("catalyst", it)[1])[1])(
        C.Item(tags=["ring"], rules=rules)) == "corrupted")

# ── 흐름 ──
def fresh():
    return C.Item(base=item.base, cls_en=item.cls_en, tags=list(item.tags),
                  ilvl=100, rarity=C.NORMAL, rules=rules,
                  implicits=list(item.implicits))


st = [C.Step(method="transmute", auto=True, on_ok="continue"),
      C.Step(method="alteration", auto=True, on_ok="end")]
ok, why, used, tried, _p, n = C.run_sequence(st, fresh(), pool, random.Random(2))
chk("두 단계를 차례로 돈다", ok and why == "end" and n == 2, (ok, why, n))
chk("  쓴 것을 센다", used == {"transmute": 1, "alteration": 1}, used)

# 마지막 단계를 지나면 끝난다 (「끝낸다」가 없어도)
st = [C.Step(method="transmute", auto=True, on_ok="continue")]
ok, why, _u, _t, _p, _n = C.run_sequence(st, fresh(), pool, random.Random(2))
chk("마지막 단계를 지나면 끝난다", ok and why == "done", why)

# 🔴 안 끝나는 순서 — 안 자르면 창이 얼어붙는다
st = [C.Step(method="", auto=False,
             conds=[C.Cond(kind="count", key="n_affix", cmin=99)],
             on_fail="loop")]
ok, why, _u, _t, _p, n = C.run_sequence(st, fresh(), pool, random.Random(2),
                                        max_actions=50)
chk("🔴 안 끝나는 순서를 자른다", (not ok) and why == "capped" and n == 50, (why, n))

# 🔴 못 쓰는 화폐 — 조용히 건너뛰면 성공률이 부풀어 오른다
st = [C.Step(method="alteration", auto=True, on_ok="end")]     # 일반 아이템이다
ok, why, used, _t, _p, _n = C.run_sequence(st, fresh(), pool, random.Random(2))
chk("🔴 못 쓰는 화폐를 만나면 멈춘다",
    (not ok) and why == "need_rarity_magic" and not used, (ok, why))

# 되풀이 · 처음부터 · 몇 단계로
st = [C.Step(method="transmute", auto=True, on_ok="goto", ok_step=2),
      C.Step(method="scour", auto=True, on_ok="end"),           # 건너뛴다
      C.Step(method="alteration", auto=True, on_ok="end")]
ok, _w, used, _t, _p, _n = C.run_sequence(st, fresh(), pool, random.Random(2))
chk("「몇 단계로」가 중간을 건너뛴다", ok and "scour" not in used, used)

# 여러 번 돌려 통계
res = C.run_many([C.Step(method="transmute", auto=True, on_ok="end")],
                 fresh, pool, random.Random(3), runs=50, keep=5)
chk("여러 번 돌린다", res["runs"] == 50 and res["ok"] == 50, (res["runs"], res["ok"]))
chk("  들고 있는 아이템은 `keep` 까지", len(res["items"]) == 5, len(res["items"]))
chk("  한 판마다 쓴 것을 따로 남긴다 (제일 싼·비싼 제작이 여기서 나온다)",
    len(res["per_run"]) == 50)
stop = []
res = C.run_many([C.Step(method="transmute", auto=True, on_ok="end")],
                 fresh, pool, random.Random(3), runs=500,
                 on_step=lambda n, t: (stop.append(n), n < 10)[1])
chk("  거짓을 돌려주면 멈춘다 (화면의 「멈춘다」)", res["runs"] == 10, res["runs"])

# ══ ② 화면 ═════════════════════════════════════════════════════════════
print("── ② 화면 (제작 순서 탭) ──")
app = G.App()
app.update_idletasks()
tabs = [app.nbw.tab(i, "text") for i in range(app.nbw.index("end"))]
chk("탭이 여덟 · 마지막이 제작 순서",
    tabs[-1] == "제작 순서" and len(tabs) == 8, tabs)
app.pick_tab("제작 순서")
app.update()
app.sq_cls.set("반지")
app.seq_fill_attrs()
app.update()
chk("기본형을 골랐다", bool(app.sq_base.get()), app.sq_base.get())
chk("조건에 놓을 모드가 찼다", len(app.sq_mods) > 20, len(app.sq_mods))
# 🔴 값을 지운 이름이라야 계열 하나에 한 줄이다.
#    ⚠ 「#~# 추가」의 `~` 는 값이 아니라 **「얼마에서 얼마까지」의 그 말**이다 —
#      저쪽도 「Adds # to # Cold Damage」라 적는다. 지우는 것은 **숫자**뿐이다
chk("  🔴 값(숫자)을 「#」로 지운다 (안 지우면 계열 하나가 열 줄이 된다)",
    all(not any(ch.isdigit() for ch in m["text"]) for m in app.sq_mods),
    next((m["text"] for m in app.sq_mods
          if any(ch.isdigit() for ch in m["text"])), ""))
chk("    같은 계열이 두 줄로 안 나온다",
    len({(m["gen"], m["family"]) for m in app.sq_mods}) == len(app.sq_mods))
chk("  조건 콤보 = 세는 것 18 + 모드", len(app._seq_cond_values())
    == len(G.SEQ_COUNT_KO) + len(app.sq_mods))

# ── 화면에서 퀄리티·촉매 (BP장) ──────────────────────────────────────
app.sq_qual.set("7")
app.seq_new()
app.update()
chk("시작 퀄리티가 견본 아이템에 들어간다", app.sq_item0.quality == 7, app.sq_item0.quality)
chk("  촉매 목록이 찼다 (「더럽혀진」은 뺐다)",
    len(app.sq_cat_all) == 12
    and all(c["en"] != "Tainted Catalyst" for c in app.sq_cat_all), len(app.sq_cat_all))
chk("  갈래 열 개가 앞에 온다 (환율표에 있는 것들)",
    app.sq_cat_all[0]["kind"] == "tag", app.sq_cat_all[0]["ko"])
_keep = list(app.sq_steps)
app.seq_clear()
app.seq_add(None)
app.sq_steps[0].update(cat="catalyst", method="catalyst", mat=0, auto=False,
                       conds=[{"kind": "count", "key": "quality", "cmin": 8, "cmax": None}],
                       on_ok="end", on_fail="loop")
app.seq_redraw()
app.update()
chk("  단계 이름이 고른 촉매다", app._seq_label(app.sq_steps[0])
    == (app.sq_cat_all[0]["ko"] or app.sq_cat_all[0]["en"]),
    app._seq_label(app.sq_steps[0]))
built3, why4 = app._seq_build()
chk("  로직에 **갈래**를 넘긴다 (모드가 아니다)",
    built3 and built3[0].opt == {"kind": app.sq_cat_all[0]["en"]},
    built3[0].opt if built3 else why4)
app.sq_runs.set("40")
app.seq_start()
app.update()
r2 = app.sq_res
chk("  촉매만으로 돌아간다 (퀄리티 8 까지 되풀이)",
    r2["ok"] == r2["runs"] and r2["runs"] == 40, (r2["ok"], r2["runs"]))
chk("    여덟 번씩 발랐다 (0 → 8)",
    r2["used"].get(app._seq_label(app.sq_steps[0])) == 8 * r2["runs"],
    r2["used"])
cost2 = [app.sq_tv_cost.item(i, "values") for i in app.sq_tv_cost.get_children()]
# 🔴 **카오스 값은 이제 안 적는다** (DD장 · 사용자 지적 — 시세는 계속 바뀐다).
#    「하나 얻는 데 평균 몇 개」와 「전체에서 쓴 개수」만 남았다
chk("    쓴 개수가 잡힌다 (여덟 번씩 발랐다)",
    cost2 and abs(float(cost2[0][1]) - 8.0) < 0.01, cost2[:1])
# 🔴 만들어진 아이템에도 **퀄리티가 적혀야** 한다 — 스무 번 발라 놓고 표시가 없으면
#    발라졌는지 알 수가 없다 (상태줄과 같은 처리)
app.sq_mode.set("아이템")
app.seq_mode()
app.update()
_iv = [app.sq_tv_item.item(i, "values") for i in app.sq_tv_item.get_children()]
_head = [v[4] for v in _iv if v[1] == "아이템"]
chk("    🔴 아이템 카드에 퀄리티와 갈래가 적힌다",
    _head and all("퀄리티 8%" in h for h in _head)      # 위 단계의 조건이 「8 이상」이다
    and all("기폭제" in h for h in _head), _head[:1])
app.sq_mode.set("순서")
app.seq_mode()
app.update()
app.sq_steps = _keep
app.sq_qual.set("0")
app.seq_new()
app.seq_preset()
app.update()

app.seq_preset()
app.update()
chk("본보기가 일곱 단계다 (변화·확장·제왕)", len(app.sq_steps) == 7, len(app.sq_steps))
chk("  🔴 일반 아이템에서 시작하므로 맨 앞이 진화의 오브다",
    app.sq_steps[0]["method"] == "transmute", app.sq_steps[0]["method"])
steps, why = app._seq_build()
chk("  로직 꼴로 옮겨진다", steps is not None and len(steps) == 7, why)
chk("  조건 확인 단계는 화폐를 안 쓴다", steps[2].method == "", steps[2].method)
chk("  줄이 화면에 그려졌다", len(app.sq_inner.winfo_children()) == 7,
    len(app.sq_inner.winfo_children()))
# 🔴 화면 콤보에 없는 행동이 자료에 남아 있으면 「적힌 것과 도는 것」이 어긋난다
chk("  🔴 모든 단계의 행동이 콤보에 있는 것뿐이다",
    all(s["on_ok"] in [a for a, _k in G.SEQ_OK_KO]
        and s["on_fail"] in [a for a, _k in G.SEQ_FAIL_KO] for s in app.sq_steps),
    [(s["on_ok"], s["on_fail"]) for s in app.sq_steps])
# 줄이 창 밖으로 안 나가나 (AP장)
app.update()
right = max(c.winfo_rootx() - app.sq_inner.winfo_rootx() + c.winfo_width()
            for f2 in app.sq_inner.winfo_children() for w2 in f2.winfo_children()
            for c in [w2] + list(w2.winfo_children()))
chk("  줄이 안쪽 폭 안에 담긴다", right <= app.sq_inner.winfo_width(),
    "%d / %d" % (right, app.sq_inner.winfo_width()))

# ── 조건 묶음을 화면에서 만들어 본다 ────────────────────────────────
n_rows0 = len(app.sq_inner.winfo_children()[1].winfo_children())
app._seq_group_add(1)
app.update()
g = app.sq_steps[1]["conds"][-1]
chk("「묶음 추가」가 묶음을 넣는다", g["kind"] == "group" and len(g["conds"]) == 1,
    g["kind"])
chk("  줄이 늘어난다 (머리줄 + 안의 조건)",
    len(app.sq_inner.winfo_children()[1].winfo_children()) > n_rows0)
suf = [m for m in app.sq_mods if m["gen"] == "suffix"][:2]
app._seq_cond_pick(1, (1,), 0, app._seq_mod_label(suf[0]))
app._seq_cond_add(1, (1,))
app._seq_cond_pick(1, (1,), 1, app._seq_mod_label(suf[1]))
app.update()
g = app.sq_steps[1]["conds"][1]
chk("  🔴 자취(path)로 묶음 **안의** 조건을 바꾼다",
    [x["kind"] for x in g["conds"]] == ["mod", "mod"]
    and [x["key"] for x in g["conds"]] == [suf[0]["family"], suf[1]["family"]],
    [x["kind"] for x in g["conds"]])
g["count"] = 1
chk("  글이 괄호로 묶인다 — 1개면 「이거나」",
    app._seq_cond_ko(g).startswith("(") and " 이거나 " in app._seq_cond_ko(g),
    app._seq_cond_ko(g))
g["count"] = None
chk("    비우면 「이면서」", " 이면서 " in app._seq_cond_ko(g), app._seq_cond_ko(g))
g["count"] = 1
app.seq_redraw()
app.update()
right = max(c.winfo_rootx() - app.sq_inner.winfo_rootx() + c.winfo_width()
            for f2 in app.sq_inner.winfo_children() for w2 in f2.winfo_children()
            for c in [w2] + list(w2.winfo_children()))
chk("  ⚠ 들여써도 줄이 안쪽 폭 안에 담긴다",
    right <= app.sq_inner.winfo_width(),
    "%d / %d" % (right, app.sq_inner.winfo_width()))
built, _w = app._seq_build()
chk("  로직 꼴로 옮겨진다 (묶음째)",
    built[1].conds[1].kind == "group" and len(built[1].conds[1].conds) == 2
    and built[1].conds[1].count == 1)
# 🔴 빈 묶음은 늘 거짓이라 단계가 영영 실패한다 — 돌리기 전에 막아야 한다
g["conds"] = []
none, why2 = app._seq_build()
chk("🔴 빈 묶음이면 돌리기를 막는다", none is None and "빈 묶음" in why2, why2)
g["conds"] = [{"kind": "mod", "key": suf[0]["family"], "gen": "suffix", "tier": None}]

# ── 묶음 안의 묶음 ──────────────────────────────────────────────────
app._seq_group_add(1, (1,))
app.update()
inner = app.sq_steps[1]["conds"][1]["conds"][-1]
chk("묶음 **안에** 묶음을 넣는다", inner["kind"] == "group", inner["kind"])
chk("  글이 괄호 안 괄호가 된다", app._seq_cond_ko(app.sq_steps[1]["conds"][1]).count("(") >= 2,
    app._seq_cond_ko(app.sq_steps[1]["conds"][1]))
built2, _w2 = app._seq_build()
chk("  로직도 겹쳐 옮겨진다",
    built2[1].conds[1].conds[-1].kind == "group")
# 🔴 깊이 제한은 **화면 쪽 사정**이다 — 제일 깊은 곳에는 「묶음 추가」를 안 낸다
path = (1,)
while True:
    lst = app._seq_holder(1, path)
    k = next((n for n, x in enumerate(lst) if x["kind"] == "group"), None)
    if k is None:
        break
    path = path + (k,)
    if len(path) > 8:
        break
for _k in range(G.SEQ_MAX_DEPTH):          # 더 깊이 밀어 넣어 본다
    app._seq_group_add(1, path)
    lst = app._seq_holder(1, path)
    path = path + (len(lst) - 1,)
app.seq_redraw()
app.update()


def _btn(w, name):
    """그 줄 아래에 있는 그 이름의 단추 개수."""
    n = 0
    for c in w.winfo_children():
        try:
            if c.cget("text") == name:
                n += 1
        except Exception:
            pass
        n += _btn(c, name)
    return n


step_box = app.sq_inner.winfo_children()[1]
deepest = len(path)
chk("  🔴 깊어져도 줄이 안쪽 폭 안에 담긴다 (들여쓴 만큼 콤보를 줄인다)",
    max(c.winfo_rootx() - app.sq_inner.winfo_rootx() + c.winfo_width()
        for f2 in app.sq_inner.winfo_children() for w2 in f2.winfo_children()
        for c in [w2] + list(w2.winfo_children())) <= app.sq_inner.winfo_width(),
    "깊이 %d" % deepest)
chk("  🔴 제일 깊은 묶음에는 「묶음 추가」를 안 낸다 (읽을 수 없어진다)",
    _btn(step_box, "묶음 추가") == G.SEQ_MAX_DEPTH,
    "%d개 · 최대 깊이 %d" % (_btn(step_box, "묶음 추가"), G.SEQ_MAX_DEPTH))
# 🔴 안쪽 빈 묶음도 막아야 한다 (겉만 보면 안 걸린다)
app._seq_holder(1, path[:-1])[path[-1]]["conds"] = []
none2, why3 = app._seq_build()
chk("  🔴 **안쪽** 빈 묶음도 돌리기를 막는다", none2 is None and "빈 묶음" in why3, why3)
# 제일 안쪽을 지우면 빈 묶음이 거슬러 사라진다
app._seq_holder(1, path[:-1])[path[-1]]["conds"] = [
    {"kind": "count", "key": "open_prefix", "cmin": 1, "cmax": None}]
n_before = len(app._seq_holder(1, path[:-1]))
app._seq_cond_del(1, path, 0)
chk("  안쪽을 다 지우면 빈 묶음이 거슬러 사라진다",
    len(app._seq_holder(1, path[:-1])) == n_before - 1,
    "%d → %d" % (n_before, len(app._seq_holder(1, path[:-1]))))

# ── 추가 설정 (저쪽 ADDITIONAL OPTIONS) ─────────────────────────────
# 🔴 저쪽에서 눌러 보고 확인한 것 — 이 토글 안에는 **딱 둘**뿐이다.
#      Copy conditions ▾  그 단계의 조건을 **이 단계로** 가져온다
#      Reset              이 단계의 조건을 비운다
app.sq_steps[1]["conds"] = [app.sq_steps[1]["conds"][0], {
    "kind": "group", "count": 1,
    "conds": [{"kind": "mod", "key": suf[0]["family"], "gen": "suffix", "tier": None},
              {"kind": "mod", "key": suf[1]["family"], "gen": "suffix", "tier": None}]}]
app.seq_redraw()
app.update()
chk("추가 설정은 접혀 있다 (자주 안 쓴다)", not app.sq_steps[3].get("adv"))
app._seq_adv(3)
app.update()


def _row_texts(w, out=None):
    out = [] if out is None else out
    for c in w.winfo_children():
        try:
            if c.cget("text"):
                out.append(c.cget("text"))
        except Exception:
            pass
        if c.winfo_class() == "TCombobox":
            out.append(c.get())          # 콤보는 **적혀 있는 값**이 곧 이름이다
        _row_texts(c, out)
    return out


t4 = _row_texts(app.sq_inner.winfo_children()[3])
chk("  펴면 「조건 가져오기」와 「조건 비우기」 둘이 나온다",
    "조건 비우기" in t4 and "조건 가져오기" in " ".join(t4),
    [x for x in t4 if "조건" in x])
app._seq_cond_copy(3, 1)
app.update()
chk("  다른 단계의 조건을 가져온다 (묶음째)",
    [c["kind"] for c in app.sq_steps[3]["conds"]] == ["mod", "group"],
    [c["kind"] for c in app.sq_steps[3]["conds"]])
chk("    「몇 개 채우면 성공」도 같이 온다",
    app.sq_steps[3]["count"] == app.sq_steps[1]["count"])
chk("    조건이 생겼으니 「늘 성공」을 끈다", not app.sq_steps[3]["auto"])
# 🔴 얕게 이으면 두 단계가 같은 dict 를 나눠 갖는다 — 한 쪽을 고치면 다른 쪽도 바뀐다
g4 = app.sq_steps[3]["conds"][1]
g2 = app.sq_steps[1]["conds"][1]
g4["count"] = 99
g4["conds"][0]["tier"] = 7
chk("🔴 **깊이** 베낀다 (얕게 이으면 한 쪽을 고칠 때 다른 쪽도 바뀐다)",
    g2["count"] != 99 and g2["conds"][0].get("tier") != 7,
    "베낀 쪽 %s/%s · 원본 %s/%s"
    % (g4["count"], g4["conds"][0].get("tier"), g2["count"], g2["conds"][0].get("tier")))
app._seq_cond_reset(3)
app.update()
chk("  「조건 비우기」가 다 지우고 「늘 성공」으로 되돌린다",
    not app.sq_steps[3]["conds"] and app.sq_steps[3]["auto"]
    and app.sq_steps[3]["count"] is None)
chk("  자기 단계는 가져오기 목록에 없다 (자기를 베낄 일이 없다)",
    (lambda before: (app._seq_cond_copy(3, 3), app.sq_steps[3]["conds"] == before)[1])(
        list(app.sq_steps[3]["conds"])))
app.seq_redraw()
app.update()
chk("  ⚠ 펴 놓아도 줄이 안쪽 폭 안에 담긴다",
    max(c.winfo_rootx() - app.sq_inner.winfo_rootx() + c.winfo_width()
        for f2 in app.sq_inner.winfo_children() for w2 in f2.winfo_children()
        for c in [w2] + list(w2.winfo_children())) <= app.sq_inner.winfo_width())

# 되돌려 놓고 이어 간다
app.sq_steps[1]["conds"] = [app.sq_steps[1]["conds"][0]]
app.seq_redraw()
app.update()
chk("  묶음을 다 지우면 모드 조건만 남는다",
    all(c["kind"] != "group" for c in app.sq_steps[1]["conds"]),
    [c["kind"] for c in app.sq_steps[1]["conds"]])

app.sq_runs.set("400")
app.seq_start()
app.update()
r = app.sq_res
chk("돌아간다", r and r["runs"] == 400, r and r["runs"])
chk("  더러 성공한다", r["ok"] > 0, "%d / %d" % (r["ok"], r["runs"]))
chk("  결과 화면으로 옮겨 간다", app.sq_mode.get() == "결과", app.sq_mode.get())
# 🔴 **단계별 표가 남는 자리를 다 갖는다** — 줄 수가 단계 수만큼 늘어나는 쪽이라
#    잘리면 곧바로 아쉽다 (여덟 단계짜리에서 마지막 줄이 접혔던 자리다)
app.update()
chk("  단계별 표가 재료 표보다 크다 (남는 자리를 갖는다)",
    app.sq_tv_step.winfo_height() > app.sq_tv_cost.winfo_height() * 1.5,
    "%d / %d" % (app.sq_tv_step.winfo_height(), app.sq_tv_cost.winfo_height()))
chk("    일곱 단계는 한눈에 다 보인다", app.sq_tv_step.yview() == (0.0, 1.0),
    app.sq_tv_step.yview())
# 재료 표는 자리를 줄여 놓았다 — **합계 줄이 늘 보여야** 뜻이 있다
_cn = app.sq_tv_cost.get_children()
_v = app.sq_tv_cost.yview()
_shown = [app.sq_tv_cost.item(i, "values")[0]
          for i in _cn][int(_v[0] * len(_cn) + 0.5):]
chk("  🔴 재료 표는 줄여 놓았으니 **합계 줄이 늘 보이게** 맞춘다",
    "하나 얻는 데 (평균)" in _shown, _shown)
rows = [app.sq_tv_step.item(i, "values") for i in app.sq_tv_step.get_children()]
chk("  단계별 표가 일곱 줄", len(rows) == 7, len(rows))
chk("    1단계는 판마다 꼭 한 번 돈다",
    rows[0][2] == format(r["runs"], ","), rows[0][2])
chk("    조건은 한글로 적힌다", "빈 접두 자리" in rows[2][6], rows[2][6])
# 🔴 **「몇 개 채우면 성공」이 조건 열에도 보여야 한다** (DG장 · 사용자 지적) —
#    조건 둘을 ` · ` 로만 이어 놓으면 **둘 다 맞아야 하는 것처럼 읽힌다.**
#    실제로는 그 칸이 1이면 하나만 맞아도 성공이라, 흔한 쪽만 계속 걸린다
#    (사용자는 그래서 「성공했다는데 원하는 모드가 하나도 없다」로 봤다)
_ci = 2                                   # 조건이 걸린 단계 (빈 접두 자리)
_keep_conds = list(app.sq_steps[_ci]["conds"])
app.sq_steps[_ci]["conds"] = _keep_conds + [
    {"kind": "count", "key": "open_suffix", "cmin": 1, "cmax": None}]
app.sq_steps[_ci]["auto"] = False
app.sq_steps[_ci]["count"] = 1
app.seq_fill_result()
_t = app.sq_tv_step.item(str(_ci), "values")[6]
chk("🔴 조건이 둘이면 「중 1개」인지 「전부」인지 적는다", _t.endswith("중 1개"), _t[:64])
app.sq_steps[_ci]["count"] = None
app.seq_fill_result()
_t = app.sq_tv_step.item(str(_ci), "values")[6]
chk("  칸을 비우면 「전부」다 (= 다 맞아야 성공)", _t.endswith("전부"), _t[:64])
app.sq_steps[_ci]["conds"] = _keep_conds
app.seq_fill_result()
cost = [app.sq_tv_cost.item(i, "values") for i in app.sq_tv_cost.get_children()]
names = [c[0] for c in cost]
# ⛔ 「제일 싼 제작·제일 비싼 제작」은 없앴다 (DD장) — 카오스 값이라 곧 거짓이 된다
chk("  재료 표에 합계 줄이 있다", "하나 얻는 데 (평균)" in names, names)
chk("    카오스·디바인 열이 없다",
    [app.sq_tv_cost.heading(c)["text"] for c in app.sq_tv_cost["columns"]]
    == ["쓴 것", "하나 얻는 데 (평균 개수)", "전체에서 쓴 개수"],
    [app.sq_tv_cost.heading(c)["text"] for c in app.sq_tv_cost["columns"]])
# 🔴 본보기에는 진화의 오브가 **두 단계**에 있다. 이름으로 세면 합계가 두 배가 된다
chk("🔴 같은 화폐를 쓰는 단계가 둘이어도 값을 한 번만 센다",
    names.count("진화의 오브") == 1, names)
body = [c for c in cost if c[0] != "하나 얻는 데 (평균)"]
tot = next(c for c in cost if c[0] == "하나 얻는 데 (평균)")
chk("  합계 = 낱줄의 합 (개수)",
    abs(sum(float(c[1]) for c in body) - float(tot[1])) < 0.01,
    "%s vs %.3f" % (tot[1], sum(float(c[1]) for c in body)))
chk("  안내줄이 성공 수와 평균 개수를 적는다",
    "번 성공" in app.sq_note.cget("text")
    and "재료 평균" in app.sq_note.cget("text"), app.sq_note.cget("text")[:70])

app.sq_mode.set("아이템")
app.seq_mode()
app.update()
iv = [app.sq_tv_item.item(i, "values") for i in app.sq_tv_item.get_children()]
chk("만들어진 아이템을 보여준다", len(iv) > 0, len(iv))
chk("  암시 줄도 같이 붙는다 (자리를 안 차지한다)",
    any(v[1] == "고정 속성" for v in iv))
chk("  레어라서 접두·접미가 다 있다",
    any(v[1] == "접두" for v in iv) and any(v[1] == "접미" for v in iv))
# 촉매를 바른 순서라면 **만들어진 아이템에도 퀄리티가 적혀야** 한다 (안 적으면
# 스무 번 발라 놓고 발라졌는지 알 수가 없다)
_qs = app.sq_res["items"]
if _qs and any(x.quality for x in _qs):
    chk("  퀄리티도 적는다", any("퀄리티" in v[4] for v in iv if v[1] == "아이템"),
        [v[4] for v in iv if v[1] == "아이템"][:2])

app.sq_mode.set("차례")
app.seq_mode()
app.update()
txt = app.sq_txt.get("1.0", "end")
chk("사람이 읽는 차례를 적는다", "1. 진화의 오브를 쓴다" in txt, txt[:40])
# ⚠ 조사를 받침에 맞춘다 — 「오브를」·「장막을」. 이름 끝이 괄호여도 뒤에서 첫 한글을 본다
chk("  받침에 맞는 조사를 붙인다",
    app._josa("진화의 오브", "을", "를") == "를"
    and app._josa("장막", "을", "를") == "을"
    and app._josa("에센스 (비탄의 에센스)", "을", "를") == "를"
    and app._josa("", "을", "를") == "를")
chk("  「채웠으면 / 못 채웠으면」이 적힌다",
    "채웠으면" in txt and "못 채웠으면" in txt)
chk("  🔴 영문 id 가 안 샌다",
    not any(w.isascii() and w.isalpha() and len(w) > 3 for w in txt.split()),
    next((w for w in txt.split() if w.isascii() and w.isalpha() and len(w) > 3), ""))

app.sq_mode.set("순서")
app.seq_mode()
app.update()
n0 = len(app.sq_steps)
app.seq_add(0)
chk("단계를 사이에 끼운다", len(app.sq_steps) == n0 + 1)
app.seq_del(1)
chk("  지운다", len(app.sq_steps) == n0)
app.seq_clear()
chk("  비운다", not app.sq_steps and len(app.sq_inner.winfo_children()) == 1)

# ══ ③ 창 ═══════════════════════════════════════════════════════════════
print("── ③ 창 ──")
app.pick_tab("계산")
app.update()
chk("메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024, "%dpx" % app.winfo_reqwidth())
chk("  제작 순서 탭이 제일 넓은 탭이 아니다",
    app.tab_seq.winfo_reqwidth() <= app.tab_uniq.winfo_reqwidth(),
    "%d / %d" % (app.tab_seq.winfo_reqwidth(), app.tab_uniq.winfo_reqwidth()))
chk("  제일 높은 탭도 아니다",
    app.tab_seq.winfo_reqheight() <= app.tab_sim.winfo_reqheight(),
    "%d / %d" % (app.tab_seq.winfo_reqheight(), app.tab_sim.winfo_reqheight()))
w0 = app.winfo_width()
app.pick_tab("제작 순서")
app.update()
chk("  들어가면 창이 넓어진다 (제작 탭과 같은 처리)", app.winfo_width() > w0,
    "%d → %d" % (w0, app.winfo_width()))
app.pick_tab("계산")
app.update()
chk("  나오면 되돌아온다", app.winfo_width() == w0, app.winfo_width())

# ══ 🔴 지배의 오브 · 각인도 순서에 쓸 수 있다 (CY장) ═══════════════════
# ⚠ CX장에서 만들어 놓고 **이 탭 목록에는 안 올렸다** — 사용자가 여기서 찾다가 못 찾았다.
print()
print("── 지배의 오브 · 각인 (CY장) ──")
_ids = [m for _k, _ko, ids in G.SEQ_CATS for m in ids]
chk("지배의 오브가 목록에 있다", "maven" in _ids)
chk("각인 갈래가 생겼다", any(k == "imprint" for k, _ko, _i in G.SEQ_CATS))
chk("  각인·각인 복구 둘 다 있다",
    "imprint" in _ids and "restimprint" in _ids)
# 🔴 **골라 놓고 못 돌면 그게 거짓말이다** — 목록의 모든 방법이 실제로 굴러가야 한다
chk("🔴 목록에 있는 방법은 **전부 `apply()` 가 아는 것**이다",
    all(m in C.IMPLEMENTED for m in _ids), [m for m in _ids if m not in C.IMPLEMENTED])
# ⛔ 아이템 둘짜리는 여전히 안 올린다 (창에서 짝을 골라야 한다)
chk("⛔ 각성자의 오브·재조합은 **안 올린다** (아이템이 둘 필요하다)",
    "woke" not in _ids and "recomb" not in _ids)

# 실제로 순서를 돌려 본다 — 각인 뜨고 굴리고 되돌리기
# ⚠ 위에서 쓴 `con` 은 이미 닫혔고 기본형도 **반지**다. 지배의 오브는 갑옷·장화·장갑·투구
#   에만 쓰므로 **갑옷**으로 새로 연다
_con = PDB.connect()
_EN = "Astral Plate"
_pool = C.Pool(_con, C.make_item(_con, _EN, rules, ilvl=100),
               influence=["shaper", "elder"])


def _fresh():
    x = C.make_item(_con, _EN, rules, ilvl=100)
    x.influences = ["shaper", "elder"]
    return x


_o = C.run_many([C.Step(method="transmute"), C.Step(method="imprint"),
                 C.Step(method="alteration"), C.Step(method="restimprint")],
                _fresh, _pool, random.Random(1), runs=100)
chk("🔴 「각인 → 굴리기 → 되돌리기」 순서가 실제로 돈다", _o["ok"] == 100,
    "%d/100 · 쓴 것 %s" % (_o["ok"], sorted(_o["used"])))
_o2 = C.run_many([C.Step(method="alchemy"), C.Step(method="maven")],
                 _fresh, _pool, random.Random(2), runs=200)
chk("🔴 지배의 오브가 든 순서도 돈다", _o2["used"].get("maven", 0) > 0,
    "지배 %d번 · 성공 %d/200" % (_o2["used"].get("maven", 0), _o2["ok"]))
chk("  못 쓴 까닭이 정직하게 남는다 (영향받은 속성이 둘이 아니었다)",
    _o2["why"].get("need_inf_affixes_2", 0) > 0, dict(list(_o2["why"].items())[:3]))

# ══ 🔴 「처음부터」는 **시작 아이템으로** 되돌린다 (DH장 · 저쪽 툴팁이 근거) ═══
# craftofexile 의 그 단추 툴팁 — "Restart process from step one **using starting item**"
# 예전에는 굴리던 아이템을 그대로 들고 1단계로 가서, 1단계가 진화의 오브(일반 전용)면
# **매직이 된 아이템**을 다시 대다 늘 막혔다 (사용자가 10만 번 돌려 0번 성공했다).
print()
print("── 「처음부터」가 시작 아이템으로 되돌리나 (DH장) ──")
app.sq_steps = [dict(app._seq_blank()) for _ in range(2)]
app.sq_steps[0].update(cat="basic", method="transmute", auto=True, on_ok="continue",
                       on_fail="restart")
# 2단계 — 변화의 오브를 걸고 **늘 실패**하게 두면 계속 「처음부터」로 돈다
app.sq_steps[1].update(cat="basic", method="alteration", auto=False, count=None,
                       on_ok="end", on_fail="restart",
                       conds=[{"kind": "count", "key": "n_affix",
                               "cmin": 99, "cmax": None}])
app.seq_redraw()
app.sq_runs.set("50")
app.seq_start()
app.update()
_r = app.sq_res
_stuck = sum(v for k, v in _r["why"].items() if k not in ("done", "end", "capped"))
chk("🔴 처음부터로 돌아가도 **1단계가 안 막힌다** (일반으로 되돌아간다)",
    _stuck == 0, "막힌 판 %d · why %s" % (_stuck, _r["why"]))
chk("  그래서 자를 때까지 돈다 (막혀서 멈추는 게 아니다)",
    _r["why"].get("capped", 0) == _r["runs"], _r["why"])
_tried = _r["tried"].get(0, 0)
chk("  1단계를 여러 번 다시 밟는다", _tried > _r["runs"], "%d번 / %d판"
    % (_tried, _r["runs"]))

# 🔴 막히면 **까닭까지** 적어 준다 (사용자는 그것을 못 봐서 「조합이 안 나온다」로 읽었다)
app.sq_steps = [dict(app._seq_blank()) for _ in range(2)]
app.sq_steps[0].update(cat="basic", method="transmute", auto=True, on_ok="continue")
app.sq_steps[1].update(cat="basic", method="transmute", auto=True, on_ok="end")
app.seq_redraw()
app.sq_runs.set("50")
app.seq_start()
app.update()
_note = app.sq_note.cget("text")
chk("🔴 막히면 **까닭**을 안내줄에 적는다",
    "못 쓰는 화폐" in _note and "일반 아이템에만" in _note, _note[:80])

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
