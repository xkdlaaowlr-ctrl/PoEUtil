# -*- coding: utf-8 -*-
"""제작 시뮬레이터 **4단계 — 화면**.

로직은 `t_sim` 이 지킨다. 여기서는 **화면이 로직을 제대로 부르나**를 본다.
  · 버튼이 쓸 수 있는 것만 살아 있나 (`can()` · `IMPLEMENTED`)
  · 눌렀을 때 실제로 굴러가나 · 상태 줄이 따라오나
  · 🔴 **이유 코드가 한글로 옮겨지나** (영어 코드가 화면에 새면 안 된다)
  · 창을 안 끌고 가나 (AP장)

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
tmp = tempfile.mkdtemp(prefix="poe_simui_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import tkinter as _tk                                                  # noqa: E402
import poe_convert_gui_v02 as G                                       # noqa: E402
import poe_craft as C                                                 # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


app = G.App()
app.update_idletasks()

# ── 탭이 붙었나 ────────────────────────────────────────────────────────
tabs = [app.nbw.tab(i, "text") for i in range(app.nbw.index("end"))]
chk("탭이 여덟 · 시뮬레이터 다음이 제작 순서",
    tabs[-2:] == ["시뮬레이터", "제작 순서"] and len(tabs) == 8, tabs)

app.pick_tab("시뮬레이터")
app.update()

# ── 한글 이름을 **클라이언트에서** 읽었나 ───────────────────────────────
# 작업대·개봉은 아이템이 아니라 장치·동작이라 표에 없다 — 손으로 적은 둘이 더 붙는다
chk("방법 이름이 다 있다",
    len(app.sim_ko) == len(G.SIM_ITEM_EN) + len(G.SIM_KO_FIXED), len(app.sim_ko))
chk("  작업대·개봉도 한글이다", app.sim_ko["bench"] == "작업대"
    and app.sim_ko["unveil"] == "개봉")
chk("  진화의 오브 (클라이언트 표기)", app.sim_ko["transmute"] == "진화의 오브",
    app.sim_ko["transmute"])
chk("  정제의 오브 (「정화」가 아니다)", app.sim_ko["scour"] == "정제의 오브",
    app.sim_ko["scour"])
chk("  제왕의 오브", app.sim_ko["regal"] == "제왕의 오브", app.sim_ko["regal"])
chk("  지배의 오브 — 클라이언트에 없어 웹 거래소 표에서",
    app.sim_ko["maven"] == "지배의 오브", app.sim_ko["maven"])
chk("  영향력 엑잘은 짧은 이름", app.sim_ko["basilisk"] == "사냥꾼", app.sim_ko["basilisk"])
en = set(G.SIM_ITEM_EN.values())
chk("  영문 이름이 안 새어 나온다", not (set(app.sim_ko.values()) & en),
    sorted(set(app.sim_ko.values()) & en)[:3])

# ── 처음 상태 ─────────────────────────────────────────────────────────
# 갑옷 하나를 골라 놓고 본다 (등급마다 되는 방법이 다르다)
for i, b in enumerate(app.sm_bases):
    if b["ko"] == "전신 사슬 갑옷":
        app.sm_base_cb.current(i)
        break
app.sim_new()
app.update()
it = app.sim_item
chk("빈 일반 아이템으로 시작한다", it is not None and it.rarity == C.NORMAL
    and it.n_affixes() == 0, it and it.rarity)
chk("  모드 풀이 만들어졌다", app.sim_pool is not None
    and len(app.sim_pool.by_gen[C.PREFIX]) > 40,
    app.sim_pool and len(app.sim_pool.by_gen[C.PREFIX]))
chk("  제목이 희귀도 색을 따른다",
    app.sm_title.cget("fg") == G.SIM_RARITY_FG["normal"], app.sm_title.cget("fg"))
chk("  상태줄에 접두 0/0", "접두 0/0" in app.sm_state.cget("text"), app.sm_state.cget("text"))


def on(mid):
    return str(app.sim_btn[mid].cget("state")) == "normal"


chk("🔴 일반에는 진화·연금술만 살아 있다",
    on("transmute") and on("alchemy") and not on("alteration") and not on("exalted"),
    [m for m in app.sim_btn if on(m)])
# 5단계에서 장막·분열을 만들었다 (BJ장). 아직 안 만든 것은 각성자·지배 둘뿐이다
chk("  아직 안 만든 것은 잠겨 있다 (각성자·지배)",
    not any(on(m) for m in ("woke", "maven")))
chk("  일반 아이템에는 장막·개봉·작업대도 잠겨 있다",
    not any(on(m) for m in ("veiled", "veiledchaos", "unveil", "bench")))

# ── 실제로 굴러가나 ───────────────────────────────────────────────────
app.sim_do("transmute")
app.update()
chk("진화 → 매직 · 모드 1~2개",
    app.sim_item.rarity == C.MAGIC and 1 <= app.sim_item.n_affixes() <= 2,
    "%s %d개" % (app.sim_item.rarity, app.sim_item.n_affixes()))
chk("  표에 그 개수만큼 줄이 있다",
    len(app.sim.get_children()) == app.sim_item.n_affixes(),
    len(app.sim.get_children()))
chk("  「1번 굴림」이 상태줄에", "1번 굴림" in app.sm_state.cget("text"),
    app.sm_state.cget("text"))
chk("  이제 변화·제왕이 살아 있다", on("alteration") and on("regal"))

app.sim_do("regal")
app.update()
chk("제왕 → 레어", app.sim_item.rarity == C.RARE, app.sim_item.rarity)
chk("  엑잘이 살아 있다", on("exalted"))
before = app.sim_item.n_affixes()
app.sim_do("exalted")
app.update()
chk("엑잘 → 모드가 하나 는다", app.sim_item.n_affixes() == before + 1,
    "%d → %d" % (before, app.sim_item.n_affixes()))

# 🔴 같은 무리가 두 번 안 붙는다 (화면으로 굴려도 지켜지나)
fams = [f for m in app.sim_item.mods() for f in (m["families"] or "").split(",") if f]
chk("🔴 같은 무리가 두 번 안 붙는다", len(fams) == len(set(fams)), sorted(fams))

# ── 이유 코드가 **한글로** 나오나 ──────────────────────────────────────
codes = ["need_rarity_magic", "bad_rarity_normal", "need_ilvl_68", "need_affixes_1",
         "class_cannot_influence", "no_open_any", "no_open_prefix", "is_influenced",
         "need_influenced", "no_rollable_implicits", "corrupted", "not_implemented",
         "pool_without_elder", "unique", "need_woke"]
bad = [c for c in codes if any("a" <= ch.lower() <= "z" for ch in app.sim_why(c))]
chk("🔴 이유 코드가 전부 한글로 옮겨진다", not bad, bad)
chk("  need_rarity_magic → 매직", app.sim_why("need_rarity_magic") == "매직 아이템에만 씁니다",
    app.sim_why("need_rarity_magic"))
chk("  no_open_prefix → 빈 접두 자리", "빈 접두 자리" in app.sim_why("no_open_prefix"),
    app.sim_why("no_open_prefix"))

# 못 쓰는 것을 누르면 안내줄에 한글 이유가 뜬다
app.sim_do("transmute")            # 레어에는 못 쓴다
app.update()
msg = app.msg.cget("text")
chk("못 쓰는 것을 누르면 한글 이유가 뜬다",
    "진화의 오브" in msg and not any("a" <= ch.lower() <= "z" for ch in msg), msg)

# ── 영향력 엑잘은 풀을 갈아 끼운다 ────────────────────────────────────
# 🔴 **굴리는 것은 진짜 난수다.** 연금술로 채운 뒤에 이어서 재면 어떤 날은 자리가 꽉 차
#    검사가 들쭉날쭉해진다 (실제로 한 번 그렇게 실패했다). 여기서는 **빈 레어**를
#    직접 만들어 놓고 잰다 — 보려는 것이 「풀이 갈리나」이지 「무엇이 굴러 나왔나」가 아니다.
app.sim_new()
app.sim_item.rarity = C.RARE
app.sim_refresh()
app.update()
chk("빈 레어를 세워 둔다", app.sim_item.rarity == C.RARE and app.sim_item.has_open())
if app.sim_item.has_open():
    app.sim_do("elder")
    app.update()
    chk("엘더 엑잘 → 영향력이 붙고 풀도 엘더로",
        "elder" in app.sim_item.influences and app.sim_pool.influence == "elder",
        "%s / %s" % (app.sim_item.influences, app.sim_pool.influence))
    chk("  영향력 콤보가 따라 움직인다", app.sm_inf.get() == "엘더", app.sm_inf.get())
    chk("  상태줄에 영향력이 뜬다", "영향력 엘더" in app.sm_state.cget("text"),
        app.sm_state.cget("text"))
    chk("  두 번째 영향력은 잠긴다", not on("shaper"))

# ── 확률 ──────────────────────────────────────────────────────────────
# 여기도 빈 레어로 잰다 (굴려서 채우면 그 모드가 이미 붙어 0% 가 나오는 날이 있다)
app.sim_new()
app.sim_item.rarity = C.RARE
app.sim_refresh()
app.sm_want.set("최대 생명력")
app.sim_chance()
app.update()
t = app.sm_chance.cget("text")
chk("확률이 나온다", "%" in t and "평균" in t, t)
app.sm_want.set("이런 모드는 없다")
app.sim_chance()
app.update()
chk("  없는 것은 0.00%", app.sm_chance.cget("text").startswith("0.00%"),
    app.sm_chance.cget("text"))

# 계산이 실제 굴림과 맞나 — 화면이 부르는 그 풀·그 아이템으로 잰다
import random                                                          # noqa: E402
app.sim_new()
app.sim_item.rarity = C.RARE
base_it = app.sim_item
pool = app.sim_pool
want_f = lambda m: (m.get("families") or "") == "IncreasedLife"          # noqa: E731
calc = C.chance_add(pool, base_it, want_f, C.PREFIX)


def _mk():
    import poe_db as PDB
    con = PDB.connect()
    x = C.make_item(con, app._sim_base()["en"], app.sim_rules, ilvl=100, rarity=C.RARE)
    con.close()
    return x


sim = C.simulate("exalted", base_it, pool,
                 lambda x: any(want_f(m) for m in x.prefixes),
                 n=3000, rng=random.Random(5), copy_item=_mk)
chk("🔴 화면이 쓰는 풀에서도 계산 = 굴림 (접두·접미 반반이라 절반)",
    abs(sim - calc / 2.0) < 0.02, "계산 %.4f · 굴림 %.4f" % (calc, sim))

# ── 5단계 갈래도 화면에서 도나 (BJ장) ────────────────────────────────
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("힘")
app.sim_fill_bases()
app.update()
chk("에센스 목록이 찼다", len(app.sm_ess_all) > 30, len(app.sm_ess_all))
chk("작업대 목록이 찼다", len(app.sm_bench_all) > 50, len(app.sm_bench_all))
# 🔴 재료 넷은 **창**에서 고른다 (DA장) — 검사는 창을 건너뛰고 바로 굴린다
app.sim_do("essence", force=True)
app.update()
chk("에센스를 눌러 굴린다", app.sim_item.rarity == C.RARE
    and 4 <= app.sim_item.n_affixes() <= 6, app.sim_item.n_affixes())
_m = app._sim_pick_mod("essence")
chk("  고른 에센스의 모드가 박혀 있다",
    _m is not None and any(x["id"] == _m["id"] for x in app.sim_item.mods()),
    _m and (_m["text_ko"] or "")[:30])
app.sim_do("fracturing")
app.update()
chk("분열 → 상태줄에 적힌다", "분열 1" in app.sm_state.cget("text"),
    app.sm_state.cget("text"))
_keep = set(app.sim_item.fractured)
app.sim_do("chaos")
app.update()
chk("  다시 굴려도 남고 표에 표시된다",
    _keep <= {x["id"] for x in app.sim_item.mods()}
    and any("분열" in str(app.sim.item(k, "values")[0])
            for k in app.sim.get_children()),
    [app.sim.item(k, "values")[0] for k in app.sim.get_children()])

# 장막 — 자리를 만들어 두고 붙인다
while not app.sim_item.has_open() and app.sim_item.n_affixes():
    app.sim_do("annul")
app.update()
if app.sim_item.has_open():
    app.sim_do("veiled")
    app.update()
    chk("장막 엑잘 → 가려진 자리가 생긴다", app.sim_item.veiled == 1,
        app.sm_state.cget("text"))
    chk("  표에 「가려진 모드」라고 적는다",
        any("가려진 모드" in str(app.sim.item(k, "values")[3])
            for k in app.sim.get_children()),
        [str(app.sim.item(k, "values")[3])[:20] for k in app.sim.get_children()])
    # 🔴 **구분에도 「장막」이라고 적는다** (DW장 · 사용자 지시) — 효과 칸이 안내글이라
    #    구분에 안 적으면 무엇 때문에 생긴 자리인지 알 길이 없다
    _vg = [str(app.sim.item(k, "values")[0]) for k in app.sim.get_children()
           if "가려진 모드" in str(app.sim.item(k, "values")[3])]
    chk("  🔴 구분이 「접두 장막」·「접미 장막」이다", _vg and all("장막" in x for x in _vg),
        _vg)
    chk("  개봉 버튼이 살아난다", on("unveil"))
    import random as _r
    _ch = C.veiled_choices(app.sim_pool, app.sim_item, _r.Random(1))
    if _ch:
        _w = tk_dummy = None
        app._sim_unveil_pick(_ch[0], type("W", (), {"destroy": lambda self: None})())
        app.update()
        chk("  개봉하면 고른 것으로 바뀐다", app.sim_item.veiled == 0
            and any(x["id"] == _ch[0]["id"] for x in app.sim_item.mods()),
            app.sm_state.cget("text"))

# ── 창을 안 끌고 가나 (AP장) ──────────────────────────────────────────
app.pick_tab("계산")
app.update()
W = app.winfo_reqwidth()
chk("메인창 요구 폭이 1024 안", W <= 1024, "%dpx" % W)
kids = app.tab_sim.winfo_children()
print("     시뮬레이터 탭 요구폭 %d" % app.tab_sim.winfo_reqwidth())
for k in kids[:4]:
    print("       줄 요구폭 %d" % k.winfo_reqwidth())
chk("  시뮬레이터 탭이 제일 넓은 탭이 아니다",
    app.tab_sim.winfo_reqwidth() <= max(app.tab_calc.winfo_reqwidth(),
                                        app.tab_rate.winfo_reqwidth(),
                                        app.tab_uniq.winfo_reqwidth(),
                                        app.tab_craft.winfo_reqwidth()),
    app.tab_sim.winfo_reqwidth())

# 넓히기 — 제작 탭과 같은 처리를 받나
app.pick_tab("계산")
app.update()
base_geo, base_w = app.geometry(), app.winfo_width()
app.pick_tab("시뮬레이터")
app.update()
chk("시뮬레이터 탭에 가면 창이 넓어진다", app.winfo_width() > base_w,
    "%d → %d" % (base_w, app.winfo_width()))
chk("  효과 열이 늘어난다", app.sim.column("text_1", "width") >= 430,
    app.sim.column("text_1", "width"))
app.pick_tab("계산")
app.update()
chk("나오면 원래 크기로 되돌아온다", app.geometry() == base_geo,
    "%s → %s" % (base_geo, app.geometry()))
chk("  「전부 팔면」 패널이 계산 탭에는 있다", app.box.winfo_ismapped())
app.pick_tab("시뮬레이터")
app.update()
chk("  시뮬레이터에서는 감춘다", not app.box.winfo_ismapped())

# ══ 🔴 지배의 오브 · 각인 — 화면 (CX장) ═══════════════════════════════
print()
print("── 지배의 오브 · 각인 (CX장) ──")
import poe_craft as C2                                                  # noqa: E402
import poe_db as PDB2                                                   # noqa: E402
import random as _rnd                                                   # noqa: E402

chk("단추 셋이 생겼다", all(k in app.sim_btn for k in
                       ("maven", "imprint", "restimprint")))
# 🔴 이름은 **클라이언트에서** 온다 (지어내지 않는다)
chk("  「지배의 오브」 — 클라이언트 이름이다 (`Orb of Dominance`)",
    app.sim_ko.get("maven") == "지배의 오브", app.sim_ko.get("maven"))
chk("  「각인」 — 클라이언트 이름이다 (`Imprint`)",
    app.sim_ko.get("imprint") == "각인", app.sim_ko.get("imprint"))
chk("  「각인 복구」 — 클라이언트 설명 글의 낱말이다 (「복구합니다」)",
    app.sim_ko.get("restimprint") == "각인 복구", app.sim_ko.get("restimprint"))

app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("힘")
app.sim_fill_bases()
app.update()


def _btn(mid):
    return str(app.sim_btn[mid].cget("state"))


chk("일반 아이템이면 셋 다 잠긴다",
    all(_btn(k) == "disabled" for k in ("maven", "imprint", "restimprint")))
C2.apply("transmute", app.sim_item, app.sim_pool, _rnd.Random(9))
app.sim_refresh()
chk("매직이 되면 **각인**만 살아난다",
    _btn("imprint") == "normal" and _btn("restimprint") == "disabled"
    and _btn("maven") == "disabled")
app.sim_do("imprint")
app.update()
chk("🔴 각인을 뜨면 **복구**가 살아난다", _btn("restimprint") == "normal")
chk("  상태줄에 「각인 있음」이 뜬다", "각인 있음" in app.sm_state.cget("text"),
    app.sm_state.cget("text"))
chk("🔴 인게임과 **다른 자리**임을 밝혀 적는다 (한 번 쓰면 없어지는 것이 아니다)",
    "인게임 각인은 한 번 쓰면 없어집니다" in app.msg.cget("text"),
    app.msg.cget("text")[:40])
_snap = [m["id"] for m in app.sim_item.mods()]
C2.apply("alteration", app.sim_item, app.sim_pool, _rnd.Random(3))
app.sim_do("restimprint")
app.update()
chk("  복구를 누르면 그 자리로 돌아온다",
    [m["id"] for m in app.sim_item.mods()] == _snap)

# ── 지배의 오브 ──
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("힘")
app.sim_fill_bases()
_con = PDB2.connect()
app.sim_item.influences = ["shaper", "elder"]
app.sim_pool = C2.Pool(_con, app.sim_item, influence=["shaper", "elder"])
_con.close()
for _s in range(300):
    C2.apply("alchemy", app.sim_item, app.sim_pool, _rnd.Random(_s))
    if len(C2.influenced_mods(app.sim_item)) >= 2:
        break
app.sim_refresh()
chk("영향받은 속성이 둘이면 **지배의 오브**가 살아난다",
    len(C2.influenced_mods(app.sim_item)) >= 2 and _btn("maven") == "normal",
    "%d개" % len(C2.influenced_mods(app.sim_item)))
_n0 = len(app.sim_item.mods())
app.sim_do("maven")
app.update()
chk("  눌러 보면 모드가 하나 줄어든다", len(app.sim_item.mods()) == _n0 - 1,
    "%d → %d" % (_n0, len(app.sim_item.mods())))
# 🔴 부위 제한 — 반지에서는 잠긴다
app.sm_cls.set("반지")
app.sim_fill_attrs()
app.update()
chk("🔴 반지에서는 잠긴다 (갑옷·장화·장갑·투구만)", _btn("maven") == "disabled")
chk("  까닭이 한글로 나온다",
    app.sim_why("class_not_allowed") == "갑옷·장화·장갑·투구에만 쓸 수 있습니다",
    app.sim_why("class_not_allowed"))
chk("  「영향받은 속성 둘」 까닭도 한글로 나온다",
    "2개 이상" in app.sim_why("need_inf_affixes_2"),
    app.sim_why("need_inf_affixes_2"))

# ══ 🔴 재료 창 넷 (DA장 · 사용자 지적 ①②③⑥⑦⑧) ══════════════════════
print()
print("── 재료 창 넷 (DA장) ──")
# 🔴 예전에는 탭 아래에 「화석/에센스/작업대/촉매/퀄리티」 줄이 있었다 (CY장은 그 줄의
#    촉매 칸을 감췄다 폈다 했다). 그 줄을 **통째로 없애고** 단추 넷이 창을 열게 했다
for _at in ("sm_fossil_cb", "sm_ess_cb", "sm_bench_cb", "sm_cat_cb",
            "sm_cat_box", "sm_qual_box"):
    chk("  재료 줄의 %s 가 없어졌다" % _at, getattr(app, _at, None) is None)
chk("  퀄리티 값 자체는 남는다 (기폭제 창에서 고친다)",
    app.sm_qual.get() == "0" and app._sim_quality() == 0)

app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
app.sim_do("alchemy")            # 공명기는 희귀 전용이다
app.update()
_w0_width = app.winfo_width()
_w = app.sim_do("fossil")        # 단추를 누르면 **옆칸이 열린다**
app.update()
# 🔴 **딴 창이 아니라 메인창 오른쪽에 붙는 옆칸이다** (DB장 · 사용자 지적)
chk("공명기 단추가 옆칸을 연다", _w is not None and _w.winfo_exists()
    and app.sm_mat_open == "fossil", app.sm_mat_open)
chk("  옆칸은 팝업이 아니다 (메인창 안이다)",
    not isinstance(_w, __import__("tkinter").Toplevel) and _w.winfo_toplevel() is app,
    type(_w).__name__)
chk("  메인창이 그만큼 넓어졌다", app.winfo_width() > _w0_width,
    "%d → %d" % (_w0_width, app.winfo_width()))
chk("  같은 단추를 또 눌러도 옆칸은 하나다", app.sim_do("fossil") is _w
    and app.sm_dock is _w)
_lab = [c.cget("text") for c in _w.winfo_children()
        for c in ([c] + list(c.winfo_children()))
        if isinstance(c, __import__("tkinter").Button)]
chk("  🔴 단추가 「적용」·「닫기」다 (「취소」가 아니다)",
    "적용" in _lab and "닫기" in _lab and "취소" not in _lab, _lab)
chk("  공명기 넷이 소켓 순으로 있다",
    [r["sockets"] for r in app.sm_reso_all] == [1, 2, 3, 4],
    [r["ko"] for r in app.sm_reso_all])
_tv = app._mat_tv["fossil"]
chk("  화석 스물다섯이 표에 있다", len(_tv.get_children()) == 25,
    len(_tv.get_children()))
# ⛔ 「값」 열은 뺐다 (DD장) — 시세라 곧 거짓이 된다
chk("  표가 이름·하는 일·막는 것을 갈라 놓는다",
    len(_tv.item("0", "values")) == 3 and _tv.item("0", "values")[1],
    " | ".join(_tv.item("0", "values"))[:70])
app._mat_reso_pick(app.sm_reso_all[1])          # 강화형 (소켓 둘)
app.update()
chk("  소켓 수만큼 빈 칸을 보여준다", app.sm_reso_list.size() == 2,
    app.sm_reso_list.get(0, "end"))
_tv.selection_set("0")
app._mat_fossil_add()
app.update()
chk("  담으면 목록에 뜬다", "1. " in app.sm_reso_list.get(0), app.sm_reso_list.get(0))
app._sim_mat_go("fossil")
app.update()
chk("  🔴 소켓을 다 안 채우면 안 굴린다 (인게임 규칙)",
    "다 채워야" in app._mat_say_lab["fossil"].cget("text"),
    app._mat_say_lab["fossil"].cget("text"))
_tv.selection_set("1")
app._mat_fossil_add()
_n0 = app.sim_n
app._sim_mat_go("fossil")
app.update()
chk("  다 채우면 굴러간다", app.sim_n == _n0 + 1 and app.sim_item.rarity == C.RARE,
    "%d → %d" % (_n0, app.sim_n))

# 🔴 **버그 ⑧** — 굳혀 놓고 「비우기」를 눌러도 아이템이 안 없어진다
app.sim_do("vaal")
app.update()
_same, _mods = app.sim_item, app.sim_item.n_affixes()
app.sim_fossil_clear()
app.update()
chk("🔴 화석을 비워도 아이템이 그대로다 (사용자가 짚은 버그)",
    app.sim_item is _same and app.sim_item.corrupted
    and app.sim_item.n_affixes() == _mods,
    "타락 %s · 모드 %d" % (app.sim_item.corrupted, app.sim_item.n_affixes()))
chk("  풀은 화석 없는 것으로 돌아왔다", not app.sim_pool.fossils)
# ⚠ 닫은 **뒤에 `update()`** 를 해야 창 크기가 실제로 바뀐다 (geometry 는 예약이다)
app._mat_close()
app.update()
chk("🔴 닫으면 옆칸이 통째로 없어지고 창이 되돌아온다",
    app.sm_dock is None and not _w.winfo_exists()
    and app.winfo_width() == _w0_width,
    "%d / 되돌린 폭 %d" % (app.winfo_width(), _w0_width))

# ── 🔴 「처음부터」와 바알 (DE장 · 사용자 지적) ────────────────────────
# ⚠ **앞 검사가 남긴 영향력을 먼저 턴다.** 안 털면 여기서 쉐이퍼를 발랐을 때
#   엘더+쉐이퍼 둘이 되어 「영향력이 하나 붙나」가 앞 검사 차례에 따라 흔들린다
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
app.sim_reset()
app.update()
app.sim_do("alchemy")
# 🔴 **자리를 비워 두고 바른다** (DY장에서 고친 흔들림) — 연금술은 4~6개를 굴리는데,
#    여섯이 나오면 쉐이퍼 엑잘이 들어갈 자리가 없어 **이 검사가 무작위로 걸렸다.**
#    앱은 `random.Random()`(씨앗 없음)으로 굴리므로 돌릴 때마다 결과가 다르다
while not app.sim_item.has_open():
    app.sim_do("annul")
app.update()
app.sim_do("shaper")
app.update()
chk("영향력을 바르면 칸이 따라 움직인다",
    app.sm_inf.get() == "쉐이퍼" and app.sim_item.influences == ["shaper"],
    app.sm_inf.get())
app.sim_do("vaal")
app.update()
chk("🔴 바알로 굳히면 **단추가 하나도 안 남는다** (인게임 · 바알 오브도 못 쓴다)",
    not [k for k, b in app.sim_btn.items() if str(b.cget("state")) == "normal"],
    [k for k, b in app.sim_btn.items() if str(b.cget("state")) == "normal"])
chk("  까닭이 한글로 나온다", app.sim_why("corrupted") == "타락한 아이템에는 못 씁니다",
    app.sim_why("corrupted"))
app.sim_reset()
app.update()
chk("🔴 「처음부터」가 **영향력 칸까지** 되돌린다 (사용자가 짚은 자리)",
    app.sm_inf.get() == G.INF_NONE and app.sm_inf2.get() == G.INF_NONE
    and str(app.sm_inf2_cb.cget("state")) == "disabled",
    "%s / %s" % (app.sm_inf.get(), app.sm_inf2.get()))
chk("  아이템도 빈 일반으로 돌아간다",
    app.sim_item.rarity == C.NORMAL and not app.sim_item.corrupted
    and not app.sim_item.influences and app.sim_n == 0,
    "%s · 타락 %s · %d번" % (app.sim_item.rarity, app.sim_item.corrupted, app.sim_n))
chk("  풀도 영향력 없는 것으로 돌아간다",
    "영향력 풀" not in app.sm_note.cget("text"), app.sm_note.cget("text")[:60])
# 🔴 **재료도 같이 비운다** (사용자 지시) — 담은 화석 · 공명기 · 고른 재료 자리
app.sim_do("alchemy")
_w = app.sim_do("fossil")
app.update()
app._mat_reso_pick(app.sm_reso_all[1])          # 강화형 (소켓 둘)
_tvf = app._mat_tv["fossil"]
_tvf.selection_set("3")
app._mat_fossil_add()
app.update()
chk("  (담아 둔다) 화석 하나 · 강화형",
    len(app.sm_fossils) == 1 and app.sm_reso["sockets"] == 2, app.sm_reso["ko"])
app.sim_reset()
app.update()
chk("🔴 「처음부터」가 **담은 화석도 비운다**",
    not app.sm_fossils and not app.sim_pool.fossils
    and "[화석" not in app.sm_note.cget("text"), app.sm_note.cget("text")[-40:])
chk("  공명기도 처음 값(최종형)으로 돌아간다",
    app.sm_reso["sockets"] == 4 and app.sm_reso_v.get().endswith("4"),
    app.sm_reso["ko"])
chk("  🔴 열려 있는 옆칸도 **다시 그린다** (빈 소켓 넷)",
    list(app.sm_reso_list.get(0, "end")) == ["%d. (빈 소켓)" % k for k in range(1, 5)],
    app.sm_reso_list.get(0, "end"))
app._mat_close()
app.sim_do("essence")
app.update()
app._mat_filter["tier"].set("귀를 찢는")
app._mat_refill("essence")
app.update()
_te0 = app._mat_tv["essence"]
_te0.selection_set(_te0.get_children()[0])
app.update()
_picked = app.sm_ess_i
app.sim_reset()
app.update()
chk("  고른 에센스와 걸러 보기도 처음으로 돌아간다",
    app.sm_ess_i == len(app.sm_ess_all) - 1 and app.sm_ess_i != _picked
    and app._mat_filter["tier"].get() == "모두"
    and len(_te0.get_children()) == len(app.sm_ess_all),
    "%d → %d · %s" % (_picked, app.sm_ess_i, app._mat_filter["tier"].get()))
app._mat_close()
# ⚠ 그러고도 **영향력을 다시 고를 수 있어야** 한다 (`sim_new` 안에서 풀면 못 고른다)
app.sm_inf.set("엘더")
app.sim_inf_changed()
app.update()
chk("  그래도 영향력은 다시 고를 수 있다",
    app.sm_inf.get() == "엘더" and "엘더" in app.sm_note.cget("text"),
    app.sm_note.cget("text")[:60])
app.sim_reset()
app.update()

# ── 🔴 에센스 걸러 보기 (DC장 · 사용자 지적 — 105줄에서 못 찾겠다) ──
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.update()
app.sim_do("essence")
app.update()
_te = app._mat_tv["essence"]
_f = app._mat_filter
chk("에센스 표에 105줄이 다 있다", len(_te.get_children()) == len(app.sm_ess_all),
    len(_te.get_children()))
chk("  🔴 콤보 둘이 **치면 걸러지는 콤보**다 (직접 입력 + 드롭다운)",
    isinstance(_f["tier_cb"], G.SearchCombo)
    and isinstance(_f["kind_cb"], G.SearchCombo))
chk("  🔴 등급 콤보가 **게임 차례**다 (이름 순이 아니다)",
    list(_f["tier_cb"]["values"])[:4] == ["모두", "속삭이는", "불평하는", "흐느끼는"]
    and list(_f["tier_cb"]["values"])[-2:] == ["귀를 찢는", "등급 없음"],
    list(_f["tier_cb"]["values"]))
chk("  갈래 콤보에 스물다섯이 다 있다", len(_f["kind_cb"]["values"]) == 26,
    len(_f["kind_cb"]["values"]))
_f["tier"].set("귀를 찢는")
app._mat_refill("essence")
app.update()
_n1 = len(_te.get_children())
chk("  등급으로 걸린다", 0 < _n1 < len(app.sm_ess_all)
    and all("귀를 찢는" in _te.item(i, "values")[0] for i in _te.get_children()), _n1)
_f["kind"].set("탐욕의")
app._mat_refill("essence")
app.update()
_ids = _te.get_children()
chk("  등급+갈래는 AND 로 걸린다 (하나만 남는다)",
    len(_ids) == 1 and _te.item(_ids[0], "values")[0] == "귀를 찢는 탐욕의 에센스",
    [_te.item(i, "values")[0] for i in _ids])
chk("  🔴 iid 가 여전히 **원래 자료 첨자**다 (t_scombo 의 그 급소)",
    all(app.sm_ess_all[int(i)]["essence_ko"] == _te.item(i, "values")[0] for i in _ids)
    and app.sm_ess_all[app.sm_ess_i]["essence_ko"] == "귀를 찢는 탐욕의 에센스",
    "%d → %s" % (app.sm_ess_i, app.sm_ess_all[app.sm_ess_i]["essence_ko"]))
# 🔴 **등급을 고르면 갈래 콤보도 그 등급 것만** 남는다 (DC장 · 사용자 지적)
_f["tier"].set("등급 없음")
app._mat_refill("essence")
app.update()
chk("  🔴 「등급 없음」을 고르면 갈래가 그 다섯뿐이다",
    list(_f["kind_cb"]["values"]) == ["모두", "경악의", "광기의", "발작의", "섬망의",
                                      "황량함의"],
    list(_f["kind_cb"]["values"]))
chk("    있던 갈래(탐욕의)가 없어졌으니 「모두」로 되돌린다", _f["kind"].get() == "모두",
    _f["kind"].get())
_f["tier"].set("속삭이는")
app._mat_refill("essence")
app.update()
chk("  등급을 바꾸면 갈래 목록도 따라 바뀐다",
    list(_f["kind_cb"]["values"]) == ["모두", "경멸의", "비애의", "증오의", "탐욕의"],
    list(_f["kind_cb"]["values"]))
_f["tier"].set("모두")
app._mat_refill("essence")
app.update()
chk("  「모두」로 되돌리면 스물다섯이 다 돌아온다",
    len(_f["kind_cb"]["values"]) == 26 and len(_te.get_children()) == len(app.sm_ess_all),
    len(_f["kind_cb"]["values"]))
_f["tier"].set("귀를 찢는")
_f["kind"].set("탐욕의")
app._mat_refill("essence")
app.update()
# ⚠ 치는 도중의 어중간한 글은 **「모두」로 친다** — 빈 표를 보여주면 고장 난 줄 안다
_f["tier"].set("귀를")
app._mat_refill("essence")
app.update()
# 등급은 안 걸리고 **갈래(탐욕의)만** 남는다 → 등급 일곱 + 등급 없음 것까지 여럿이다
chk("  치는 도중(목록에 없는 글)에는 그 칸을 안 거른다",
    len(_te.get_children()) > 1
    and all("탐욕" in _te.item(i, "values")[0] for i in _te.get_children()),
    [_te.item(i, "values")[0] for i in _te.get_children()][:3])
app._mat_filter_clear("essence")
app.update()
chk("  비우기를 누르면 다 돌아온다",
    len(_te.get_children()) == len(app.sm_ess_all)
    and _f["tier"].get() == "모두" and _f["kind"].get() == "모두",
    len(_te.get_children()))
_f["q"].set("생명력")
app._mat_refill("essence")
app.update()
_n2 = len(_te.get_children())
chk("  검색은 **효과 글에도** 걸린다", 0 < _n2 < len(app.sm_ess_all)
    and all("생명력" in " ".join(_te.item(i, "values")[:2])
            for i in _te.get_children()), _n2)
_f["q"].set("황량")
app._mat_refill("essence")
app.update()
chk("  이름으로도 걸린다",
    [_te.item(i, "values")[0] for i in _te.get_children()] == ["황량함의 에센스"],
    [_te.item(i, "values")[0] for i in _te.get_children()])
_f["q"].set("")
_f["tier"].set("등급 없음")
app._mat_refill("essence")
app.update()
chk("  🔴 등급 낱말이 없는 다섯도 걸러진다 (경악·광기·발작·섬망·황량함)",
    len(_te.get_children()) == 5
    and all((app.sm_ess_all[int(i)]["lvl"] or 0) == 8 for i in _te.get_children()),
    [_te.item(i, "values")[0] for i in _te.get_children()])
chk("  개수를 적어 준다", "/" in _f["count"].cget("text"), _f["count"].cget("text"))
app._mat_filter_clear("essence")
app._mat_close()

# 작업대에도 검색이 붙는다 (147줄이라 같은 문제다)
app.sim_do("bench")
app.update()
_tb, _fb = app._mat_tv["bench"], app._mat_filter
_all_b = len(_tb.get_children())
_fb["q"].set("냉기 저항")
app._mat_refill("bench")
app.update()
chk("작업대도 검색으로 걸린다", 0 < len(_tb.get_children()) < _all_b,
    "%d / %d" % (len(_tb.get_children()), _all_b))
chk("  작업대에는 등급·갈래 콤보가 없다 (에센스에만 있다)",
    "tier_cb" not in _fb and "kind_cb" not in _fb, sorted(_fb))
app._mat_close()

# ── 기폭제 창 (지적 ⑥ — 무슨 효과인지 보여 준다) ──────────────────────
app.sm_cls.set("반지")
app.sim_fill_attrs()
app.update()
_wc = app.sim_do("catalyst")
app.update()
_tc = app._mat_tv["catalyst"]
chk("기폭제 창이 열둘을 보여준다", len(_tc.get_children()) == 12,
    len(_tc.get_children()))
_v = _tc.item("0", "values")
chk("  이름 옆에 **키우는 갈래**와 **클라이언트 설명**이 있다",
    _v[1] and "퀄리티를 추가하여" in _v[2], " | ".join(_v[:3])[:80])
chk("  더럽혀진 기폭제는 목록에 없다 (무작위라 우리 모형에 없다)",
    not any("더럽혀진" in _tc.item(k, "values")[0] for k in _tc.get_children()))
_tc.selection_set("2")
app.update()
chk("  고른 것이 창 알림줄에 적힌다",
    app.sm_cat_all[2]["ko"] in app._mat_say_lab["catalyst"].cget("text"),
    app._mat_say_lab["catalyst"].cget("text")[:50])
app.sim_do("alchemy")
_q0 = app.sim_item.quality
app._sim_mat_go("catalyst")
app.update()
chk("  [적용]이 퀄리티를 올린다", app.sim_item.quality == _q0 + 1,
    "%d → %d" % (_q0, app.sim_item.quality))
chk("  지금 퀄리티 라벨이 따라온다",
    app._mat_qual_now.cget("text") == "%d%%" % app.sim_item.quality,
    app._mat_qual_now.cget("text"))
app._mat_close()

# 🔴 못 쓰는 부위에서는 **단추가 잠긴다** (CY장이 칸을 감추던 그 규칙 그대로)
for _cls, _want in (("반지", True), ("목걸이", True), ("허리띠", True),
                    ("갑옷", False), ("장화", False), ("활", False)):
    app.sm_cls.set(_cls)
    app.sim_fill_attrs()
    app.update()
    chk("  %s — 기폭제 단추가 %s" % (_cls, "살아 있다" if _want else "잠긴다"),
        (str(app.sim_btn["catalyst"].cget("state")) == "normal") == _want)

# 🔴 신성한·축복의 오브는 **잠근다** (지적 ⑤ — 눌러도 아무 일이 안 났다)
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sim_do("alchemy")
app.update()
for _m in C.NO_VALUE_ROLL:
    chk("  %s 는 잠겨 있다 (값을 안 굴린다)" % app.sim_ko.get(_m, _m),
        str(app.sim_btn[_m].cget("state")) == "disabled")

# 🔴 표 「구분」 열에 **출처**를 적는다 (지적 ⑦)
# ⚠ **빈 자리를 만들어 놓고** 발라야 한다 — 꽉 찬 아이템이면 엑잘이 안 붙어
#   「출처가 안 찍힌다」는 거짓 실패가 난다 (굴림 운에 따라 흔들렸다)
while not app.sim_item.has_open() and app.sim_item.n_affixes():
    app.sim_do("annul")
app.sim_do("shaper")
app.update()
_gen = [str(app.sim.item(k, "values")[0]) for k in app.sim.get_children()]
chk("표 구분 열이 영향력 출처를 적는다", any("쉐이퍼" in g for g in _gen), _gen)

# ── 오브 아이콘 ──
chk("오브 단추에 그림이 붙었다", len(getattr(app, "_sim_icon", {})) > 20,
    "%d개" % len(getattr(app, "_sim_icon", {})))
for _m in ("transmute", "chaos", "exalted", "vaal", "maven"):
    chk("  %s 에 그림이 있다" % app.sim_ko.get(_m, _m),
        bool(app.sim_btn[_m].cget("image")))
chk("  그림이 없는 것은 글자만 (동작이라 아이템이 없다)",
    not app.sim_btn["unveil"].cget("image")
    and app.sim_btn["unveil"].cget("text") == "개봉")
# 🔴 **폭** — 그림을 붙여도 줄이 탭을 안 넓혀야 한다 (AP장)
app.update_idletasks()
# ⚠ 재료 줄이 없어져 자리가 하나 당겨졌다 (DA장) — 단추 줄 넷은 여전히 1~4 번째다
_rows = app.tab_sim.winfo_children()[1:5]
for _i, _r in enumerate(_rows):
    chk("  %d번째 단추 줄이 탭(946)을 안 넘는다" % (_i + 1), _r.winfo_reqwidth() <= 946,
        "%dpx" % _r.winfo_reqwidth())
# 🔴 재료 줄을 창으로 옮겨 탭이 **511 → 480** 이 됐다 (DA장). 못을 다시 박는다
# ⚠ DR장에서 **요구 사항 줄이 붙어 499** 가 됐다 (알고 한 일 · 제작 탭 509 를 안 넘는다).
#   못은 여전히 **511** 이다 — 여기를 더 늘리면 그때는 메인창이 따라 큰다
chk("🔴 시뮬레이터 탭이 946 x 500 을 안 넘는다",
    app.tab_sim.winfo_reqwidth() <= 946 and app.tab_sim.winfo_reqheight() <= 500,
    "%d x %d" % (app.tab_sim.winfo_reqwidth(), app.tab_sim.winfo_reqheight()))
chk("  메인창 요구 높이가 680 안", app.winfo_reqheight() <= 680,
    "%dpx" % app.winfo_reqheight())

# ══ 🔴 수확 창 — 재련 열일곱 + 맞바꾸기 열둘 (ED장) ═════════════════════════
print()
print("── 수확 창 (ED장) ──")
_rows = app._harvest_rows()
chk("수확 창에 스물아홉 줄이 뜬다", len(_rows) == 29, len(_rows))
chk("  재련 열일곱 · 맞바꾸기 열둘",
    sum(1 for r in _rows if r.get("tag")) == 17
    and sum(1 for r in _rows if r.get("swap_from")) == 12,
    "%d / %d" % (sum(1 for r in _rows if r.get("tag")),
                 sum(1 for r in _rows if r.get("swap_from"))))
app.pick_tab("시뮬레이터")
app.on_tab()
app.update()
app.sim_harvest()
app.update()
_ws = [w for w in app.winfo_children()
       if isinstance(w, _tk.Toplevel) and w.winfo_viewable()]
chk("  창이 뜬다", len(_ws) == 1, [w.title() for w in _ws])
if _ws:
    _w = _ws[0]
    # 🔴 줄이 열일곱 → 스물아홉이 되면서 1,062px 이 됐던 자리다. 1080p 에 들어야 한다
    chk("  🔴 창 높이가 1000px 안이다 (1080p 화면에 든다)",
        _w.winfo_reqheight() <= 1000, "%dpx" % _w.winfo_reqheight())
    chk("  창이 메인창을 안 끈다 (딴 창이다)", app.winfo_reqwidth() <= 1024,
        app.winfo_reqwidth())
    _txt = []

    def _walk(x):
        for c in x.winfo_children():
            if isinstance(c, (_tk.Button, _tk.Label)):
                _txt.append(c.cget("text"))
            _walk(c)
    _walk(_w)
    chk("  맞바꾸기 줄이 실제로 그려진다",
        any("냉기 저항" in t and "화염 저항" in t for t in _txt),
        [t for t in _txt if "저항을 부여하는" in t][:1])
    _w.grab_release()
    _w.destroy()
    app.update()

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
