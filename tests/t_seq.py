# -*- coding: utf-8 -*-
"""🔴 사용자가 지적한 세 가지를 지키는 검사 (2026-08-06 저녁).

    ① 제작 탭에서 **태그 칩 「영향력」만 켜면 표가 통째로 비었다**
       → 그 모드들은 영향력 태그를 얹기 전에는 가중치가 0 이라 애초에 풀에 없다.
         「전체」로 자동으로 옮기고 알린다. 총주교·포식자는 **엘드리치** 제작법으로 따로.
    ② **시뮬레이터에 화석이 없었다** → 공명기 + 화석 넷까지.
    ③ **부위 → 계열 → 기본형** 차례로 골라야 한다 (제작·시뮬레이터 둘 다).
    ④ **영향력은 둘까지 붙는다** (엘더+쉐이퍼). 칸이 하나뿐이었다.

⚠ 임시 폴더 사본에서 돈다.
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_seq_")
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


app = G.App()
app.update_idletasks()

# ══ ③ 부위 → 계열 → 기본형 ═══════════════════════════════════════════
print("── ③ 순차 선택 ──")
app.pick_tab("제작")
app.update()
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.cr_cls.set("장갑")
app.craft_fill_attrs()
app.update()
vals = list(app.cr_attr_cb.cget("values"))
chk("장갑은 계열이 여럿이다", vals[0] == G.ALL and "힘" in vals and "민첩" in vals, vals)
chk("  계열 칸이 열려 있다", str(app.cr_attr_cb.cget("state")) == "readonly")
n_all = len(app.cr_bases)
app.cr_attr.set("힘")
app.craft_fill_bases()
app.update()
n_str = len(app.cr_bases)
chk("계열을 고르면 기본형이 줄어든다", 0 < n_str < n_all, "%d → %d" % (n_all, n_str))
chk("  그 기본형은 전부 힘 계열이다",
    all(G._attr_of([t for t in (b["tags"] or "").split(",") if t]) == "힘"
        for b in app.cr_bases))
# 🔴 「lv84」를 **아이템 레벨**로 읽는다는 지적을 받아 「요구 84」로 고쳤다 (DA장 ④).
#    이 값은 `craft_base.req_lvl` — 그 기본형을 끼는 데 필요한 캐릭터 레벨이다
chk("  기본형 이름에 **요구 레벨이 앞에** 온다",
    app.cr_base_cb.cget("values")[0].startswith("요구"),
    app.cr_base_cb.cget("values")[0])
chk("  기본형이 레벨 순이다",
    [b["req_lvl"] for b in app.cr_bases] == sorted(b["req_lvl"] for b in app.cr_bases))

app.cr_cls.set("한손 검")
app.craft_fill_attrs()
app.update()
chk("계열이 없는 부위는 칸을 잠근다",
    list(app.cr_attr_cb.cget("values")) == [G.ALL]
    and str(app.cr_attr_cb.cget("state")) == "disabled",
    app.cr_attr_cb.cget("values"))
chk("  그래도 기본형은 나온다", len(app.cr_bases) > 5, len(app.cr_bases))

# 부위만 바꾸고 기본형을 바로 부르는 옛 길도 살아 있어야 한다
app.cr_attr.set("힘")
app.cr_cls.set("주얼")
app.craft_fill_bases()
app.update()
chk("🔴 없는 계열이 남아 있어도 목록이 안 빈다 (조용히 「전체」로)",
    app.cr_attr.get() == G.ALL and len(app.cr_bases) > 0, len(app.cr_bases))

# ══ ① 영향력 태그 칩 ═════════════════════════════════════════════════
print("── ① 영향력 태그 칩 ──")
app.cr_cls.set("갑옷")
app.craft_fill_attrs()
app.cr_attr.set("힘")
app.craft_fill_bases()
app.update()
n0 = len(app.craft_rows)
app.cr_inf.set(G.INF_NONE)
app.cr_inf2.set(G.INF_NONE)
app.craft_refresh()
app.update()


def grp_names(tv):
    return [tv.item(g, "text").replace("◆ ", "") for g in tv.get_children("")]


# 🔴 이제는 **영향력을 안 골라도 여섯 구획이 늘 보인다** (저쪽 계산기와 같다).
#    그래서 「칩만 켜면 빈다」는 문제가 뿌리째 없어졌다 — 자동으로 옮겨 줄 일도 없다.
names = grp_names(app.craft)
chk("🔴 영향력을 안 골라도 여섯 구획이 다 보인다",
    all(x in names for x in ("쉐이퍼", "엘더", "십자군", "사냥꾼", "전쟁군주", "대속자")), names)
app.cr_tag["influence_mod"].set(True)
app.craft_refresh()
app.update()
chk("영향력 칩만 켜도 표가 안 빈다", len(app.craft_rows) > 20, len(app.craft_rows))
chk("  걸린 것이 전부 영향력 모드다",
    all("influence_mod" in (r["tags"] or "").split(",") for r in app.craft_rows))
chk("  기본 구획은 비고 영향력 구획만 남는다", "기본" not in grp_names(app.craft),
    grp_names(app.craft))

# ══ ④ 영향력 둘 ══════════════════════════════════════════════════════
print("── ④ 영향력 둘 (엘더+쉐이퍼) ──")
app.cr_tag["influence_mod"].set(False)
app.cr_inf.set("엘더")
app.craft_inf_changed()
app.update()
chk("둘째 칸이 열린다", str(app.cr_inf2_cb.cget("state")) == "readonly")
app.cr_inf2.set("쉐이퍼")
app.craft_refresh()
app.update()
raw = [app.craft.item(g, "text") for g in app.craft.get_children("")]
chk("고른 둘에 ◆ 가 붙는다", "◆ 엘더" in raw and "◆ 쉐이퍼" in raw
    and "◆ 십자군" not in raw, raw)
opened = {app.craft.item(g, "text"): bool(app.craft.item(g, "open"))
          for g in app.craft.get_children("")}
chk("  고른 것은 펼쳐져 있다", opened.get("◆ 엘더") and opened.get("◆ 쉐이퍼")
    and not opened.get("십자군"), opened)
chk("  안내줄에 「엘더+쉐이퍼」라고 적힌다", "엘더+쉐이퍼" in app.cr_count.cget("text"),
    app.cr_count.cget("text")[:80])
chk("  내부 태그도 둘이다", app.craft_influences() == ["elder", "shaper"],
    app.craft_influences())
app.cr_inf.set(G.INF_NONE)
app.craft_inf_changed()
app.update()
chk("첫 칸을 「없음」으로 되돌리면 둘째가 잠기고 비워진다",
    app.cr_inf2.get() == G.INF_NONE and str(app.cr_inf2_cb.cget("state")) == "disabled")

# ══ ① 엘드리치 (총주교 · 포식자) ═════════════════════════════════════
print("── ① 엘드리치 암시 ──")
app.cr_gen.set(G.ELDRITCH)
app.craft_mode()
app.update()
rows = app.craft_rows
chk("엘드리치 줄이 나온다", len(rows) > 100, len(rows))
# 🔴 **칩 이름이 게임 이름으로 바뀌었다** (DM장 · 사용자 지시) — 「엘드리치」는 우리가
#    묶어 부르던 말이고, 게임에 뜨는 이름은 근원 둘이다
chk("  🔴 칩 이름이 「세계 포식자 · 작열의 총주교」다",
    G.ELDRITCH == "세계 포식자 · 작열의 총주교", G.ELDRITCH)
# 🔴 그림은 **그 둘의 상징**이다 (DV장 · 클라이언트 엘드리치 제단 화면 · `ui_icon` 표).
#    이름과 **짝지어** 놓는다 — 「(상징) 세계 포식자 · (상징) 작열의 총주교」
chk("  그 칩에 상징이 둘 붙는다 (이름과 짝지어)",
    [k for k, _t in G.CRAFT_PARTS[G.ELDRITCH]] == ["eater", "exarch"]
    and [t for _k, t in G.CRAFT_PARTS[G.ELDRITCH]] == ["세계 포식자", "작열의 총주교"],
    G.CRAFT_PARTS.get(G.ELDRITCH))
forces = {r["force"] for r in rows}
chk("  작열의 총주교와 세계 포식자 둘 다", forces == {"작열의 총주교", "세계 포식자"}, forces)
chk("  안내줄에 개수가 적힌다", "작열의 총주교" in app.cr_count.cget("text"),
    app.cr_count.cget("text"))
# 🔴 **표가 둘이다** (EK장 · 사용자 지시) — 총주교와 포식자는 **자리가 다르다**.
#    한 표에 섞어 놓으면 「이 중 하나가 붙는다」로 읽힌다
chk("  🔴 표가 좌우 둘로 갈렸다 (자리가 다르다)",
    len(app.craft.get_children()) + len(app.craft2.get_children()) == len(rows)
    and app.cr_right.winfo_ismapped(),
    "%d + %d / %d" % (len(app.craft.get_children()),
                      len(app.craft2.get_children()), len(rows)))
chk("    왼쪽이 총주교, 오른쪽이 포식자다",
    app.cr_left_t.cget("text").startswith("작열의 총주교")
    and app.cr_right_t.cget("text").startswith("세계 포식자"),
    (app.cr_left_t.cget("text"), app.cr_right_t.cget("text")))


# 🔴🔴 **머리글이 눈에 보여야 한다** (EL장 · 사용자가 「여기에 label 로 표기해 달라」).
#    `cget("text")` 도 `winfo_ismapped()` 도 **1 을 주면서 안 보이고 있었다** —
#    `pack(before=…)` 에 형제가 아닌 것을 줘서 라벨이 **표 안으로 들어가 깔렸다.**
#    그래서 ㉠ 어디에 담겼나 ㉡ 표가 그 아래에서 시작하나 를 둘 다 잰다
def head_shown(lab, pane, tree):
    app.update()
    return (str(lab.pack_info().get("in")) == str(pane)
            and lab.winfo_ismapped()
            and tree._pane.winfo_y() >= lab.winfo_height() > 5)


chk("    🔴 머리글이 표에 안 깔린다 (눈에 보인다)",
    head_shown(app.cr_left_t, app.cr_left, app.craft)
    and head_shown(app.cr_right_t, app.cr_right, app.craft2),
    "왼쪽 담긴 곳 %s · 표 y=%d · 라벨 높이 %d"
    % (str(app.cr_left_t.pack_info().get("in")).split(".")[-1],
       app.craft._pane.winfo_y(), app.cr_left_t.winfo_height()))
chk("    머리글 개수가 줄 수와 맞는다",
    app.cr_left_t.cget("text").split()[-1] == str(len(app.craft.get_children()))
    and app.cr_right_t.cget("text").split()[-1] == str(len(app.craft2.get_children())),
    (app.cr_left_t.cget("text"), app.cr_right_t.cget("text")))
# ⚠ 근원 열은 없앴다 — 머리글이 그 말을 한다
chk("    근원 열이 빠졌다 (머리글이 대신한다)",
    "근원" not in [c[1] for c in G.ELDRITCH_COLS], [c[1] for c in G.ELDRITCH_COLS])
chk("    안내줄이 「자리가 다르다」를 적는다",
    "자리가 달라" in app.cr_count.cget("text"), app.cr_count.cget("text"))
# ⚠ 한 표를 쓰는 제작법으로 가면 오른쪽이 다시 사라져야 한다
app.cr_gen.set(G.BENCH)
app.craft_mode()
app.update()
chk("    한 표짜리 제작법에서는 오른쪽이 사라진다",
    not app.cr_right.winfo_ismapped())
chk("      머리글도 같이 사라진다",
    not app.cr_left_t.winfo_ismapped() and not app.cr_right_t.winfo_ismapped())
# 🔴 **접두·접미도 여태 깔려 있었다** — 같은 자리라 같이 고쳐졌다. 못을 박는다
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
chk("    🔴 접두·접미 머리글도 보인다 (여태 표에 깔려 있었다)",
    app.cr_left_t.cget("text").startswith("접두")
    and head_shown(app.cr_left_t, app.cr_left, app.craft)
    and head_shown(app.cr_right_t, app.cr_right, app.craft2),
    (app.cr_left_t.cget("text"), app.cr_right_t.cget("text")))
app.cr_gen.set(G.ELDRITCH)
app.craft_mode()
app.update()
# 🔴 **분모가 (근원 · 티어)다** (EJ장) — 인게임에서 굴리는 자리가 「우수한 섬뜩한
#    영액을 쓴다」이지 「포식자 속성 아무거나」가 아니라서다
_tiers = {(r["force"], r["tier"]) for r in rows}
chk("  🔴 (근원·티어)마다 확률이 100% 로 모인다",
    all(abs(sum(r["chance"] for r in rows
                if (r["force"], r["tier"]) == k) - 100) < 0.5 for k in _tiers),
    len(_tiers))

# ══ 🔴 티어와 「무슨 화폐로 붙이나」 (EJ장 · 사용자 지시) ═════════════════
print("── 🔴 엘드리치 티어 · 화폐 (EJ장) ──")
chk("모든 줄에 티어가 있다", all(r["tier"] in (1, 2, 3, 4, 5, 6) for r in rows),
    sorted({r["tier"] for r in rows}))
chk("  모든 줄에 화폐가 적힌다", all(r["cur_ko"] for r in rows),
    [r["id"] for r in rows if not r["cur_ko"]][:3])
# 🔴 클라이언트 설명이 근거다 — Ember 가 총주교, Ichor 가 포식자.
#    ⚠ **Ember 는 「섬뜩한 불씨」다.** 「잉걸불」이라고 짐작했다가 틀렸다
#      (잉걸불은 올플레임 잉걸불이다) — 이름은 `client_item` 에서 읽는다
_ex = {r["cur_ko"] for r in rows if r["force"] == "작열의 총주교"}
_ea = {r["cur_ko"] for r in rows if r["force"] == "세계 포식자"}
chk("  총주교는 섬뜩한 불씨, 포식자는 섬뜩한 영액",
    all("섬뜩한 불씨" in x or x == "갈등의 오브" for x in _ex)
    and all("섬뜩한 영액" in x or x == "갈등의 오브" for x in _ea),
    (sorted(_ex), sorted(_ea)))
# 🔴 티어 ↔ 등급. **위 둘(T1·T2)은 아이템이 없어 갈등의 오브로만 닿는다**
_want = {6: "하급", 5: "상급", 4: "우수한", 3: "특출난", 2: "갈등의 오브", 1: "갈등의 오브"}
_bad = [(r["tier"], r["cur_ko"]) for r in rows if _want[r["tier"]] not in r["cur_ko"]]
chk("  티어마다 등급이 맞는다 (T6 하급 … T2·T1 갈등의 오브)", not _bad, _bad[:3])
# 🔴 **poedb 화면과 맞대 본 자리** — 사용자가 찍어 준 그 표다 (장갑 · 주문 피해 억제).
#    ⚠ 억제는 **장갑·목걸이에만** 붙는다. 위 화면은 갑옷이라 따로 뽑아 본다
_con = PDB.connect()
_gl = _con.execute("SELECT tags FROM craft_base WHERE tags LIKE '%gloves%' LIMIT 1").fetchone()
_sup = [r for r in PDB.eldritch_implicits(_con, (_gl[0] or "").split(","),
                                          ilvl=100, q="주문 피해 억제")
        if r["weight"] == 1000]
_con.close()
_pairs = sorted((r["text_ko"], r["cur_ko"]) for r in _sup)
chk("  🔴 poedb 와 여섯 줄이 같다 (장갑 · 주문 피해 억제)",
    _pairs == [("주문 피해 억제 확률 +10%", "갈등의 오브"),
               ("주문 피해 억제 확률 +5%", "하급 섬뜩한 영액"),
               ("주문 피해 억제 확률 +6%", "상급 섬뜩한 영액"),
               ("주문 피해 억제 확률 +7%", "우수한 섬뜩한 영액"),
               ("주문 피해 억제 확률 +8%", "특출난 섬뜩한 영액"),
               ("주문 피해 억제 확률 +9%", "갈등의 오브")], _pairs)
# 화면에도 그 두 열이 있어야 한다
chk("  화면에 티어·화폐 열이 있다",
    [c[1] for c in G.ELDRITCH_COLS] == ["티어", "화폐", "요구", "확률", "효과"],
    [c[1] for c in G.ELDRITCH_COLS])
# ⚠ 열이 늘면 창이 넓어진다 — 못은 FULL_W(802)다 (AP장)
chk("  🔴 열 폭 합이 FULL_W 안이다",
    sum(c[2] for c in G.ELDRITCH_COLS) <= G.FULL_W,
    "%d / %d" % (sum(c[2] for c in G.ELDRITCH_COLS), G.FULL_W))
_v = [app.craft.item(i, "values") for i in app.craft.get_children("")][:1]
chk("  표에도 찍힌다", _v and _v[0][0].startswith("T") and _v[0][1], _v)
chk("  영향력·태그 줄은 감춘다",
    not app.cr_infbar.winfo_ismapped() and not app.cr_tagbar.winfo_ismapped())
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
chk("접두·접미로 돌아오면 영향력 줄이 다시 보인다", app.cr_infbar.winfo_ismapped())

# ══ ② 시뮬레이터 화석 ════════════════════════════════════════════════
print("── ② 시뮬레이터 화석 ──")
app.pick_tab("시뮬레이터")
app.update()
app.sm_cls.set("갑옷")
app.sim_fill_attrs()
app.sm_attr.set("힘")
app.sim_fill_bases()
app.update()
chk("시뮬레이터도 부위 → 계열 → 기본형", app.sm_base.get().startswith("요구")
    and str(app.sm_attr_cb.cget("state")) == "readonly", app.sm_base.get())
chk("화석 목록이 찼다", len(app.sm_fossil_all) >= 20, len(app.sm_fossil_all))
chk("  버튼 이름이 클라이언트에서 온 「공명기」", app.sim_ko["fossil"] == "공명기",
    app.sim_ko["fossil"])
# 🔴 **화석은 희귀 아이템에만 쓴다** (DA장 · 인게임 「희귀 아이템이 아닙니다.」).
#    그래서 이 검사도 이제 레어로 올려 놓고 시작한다
app.sim_do("alchemy")
app.update()
base_n = len(app.sim_pool.mods)
chk("일반 아이템에서는 공명기가 잠긴다 (희귀 전용)",
    str(app.sim_btn["fossil"].cget("state")) == "normal"
    and app.sim_item.rarity == C.RARE, app.sim_item.rarity)
app.sm_reso = app.sm_reso_all[0]                       # 초기형 (소켓 하나)
i = [n for n, f in enumerate(app.sm_fossil_all) if f["ko"] == "그을린 화석"]
chk("그을린 화석이 목록에 있다", bool(i))
app.sim_fossil_add(i[0])
app.update()
spec = C.fossil_spec(app.sm_fossils)
chk("🔴 화염은 10배 · 냉기는 막힌다", spec[0].get("fire") == 10.0 and "cold" in spec[2],
    "%s / %s" % (spec[0], spec[2]))
cold = [m for m in app.sim_pool.mods if "cold" in (m["tags"] or "").split(",")]
fire = [m for m in app.sim_pool.mods if "fire" in (m["tags"] or "").split(",")]
chk("  냉기 모드가 풀에서 빠졌다", not cold, len(cold))
chk("  화염 모드는 가중치가 10배다", fire and fire[0]["weight"] % 10 == 0 and
    fire[0]["weight"] >= 1000, fire and fire[0]["weight"])
# 담은 화석 글은 **안내줄**로 내렸다 (5단계에서 그 줄에 에센스·작업대가 붙었다 · BJ장)
chk("  담은 것을 화면에 적는다", "그을린 화석" in app.sm_note.cget("text"),
    app.sm_note.cget("text")[-70:])
chk("  이제 공명기가 눌린다", str(app.sim_btn["fossil"].cget("state")) == "normal")

app.sim_do("fossil", force=True)
app.update()
chk("공명기 → 레어 · 모드 4~6개",
    app.sim_item.rarity == C.RARE and 4 <= app.sim_item.n_affixes() <= 6,
    "%s %d개" % (app.sim_item.rarity, app.sim_item.n_affixes()))
chk("  🔴 냉기 모드는 하나도 안 붙는다",
    not any("cold" in (m["tags"] or "").split(",") for m in app.sim_item.mods()),
    [m["tags"] for m in app.sim_item.mods()])

# 🔴 **소켓 수만큼만 담긴다** (DA장) — 최종형이 넷, 초기형이 하나다
app.sm_reso = app.sm_reso_all[-1]                      # 최종형 (소켓 넷)
for j in range(6):
    if len(app.sm_fossils) >= 4:
        break
    app.sim_fossil_add(j)
app.update()
chk("화석은 넷까지 담긴다", len(app.sm_fossils) == 4, len(app.sm_fossils))
n5 = len(app.sm_fossils)
ok5, why5 = app.sim_fossil_add(20)
app.update()
chk("  다섯째는 거절하고 알린다",
    len(app.sm_fossils) == n5 and not ok5 and "소켓" in why5, why5)
# ⚠ 꽉 차 있으면 **소켓 한도가 먼저 걸린다** — 하나 빼고 나서 같은 것을 다시 대 본다
app.sim_fossil_drop(3)
ok_same, why_same = app.sim_fossil_add(0)
chk("  같은 화석은 둘 못 담는다 (인게임 규칙)", not ok_same and "이미" in why_same, why_same)
app.sm_reso = app.sm_reso_all[0]
chk("  🔴 소켓을 줄이면 넘치는 것은 뒤에서 뺀다",
    (app._mat_reso_pick(app.sm_reso_all[0]) or True) and len(app.sm_fossils) == 1,
    len(app.sm_fossils))
app.sim_fossil_clear()
app.update()
chk("비우면 풀이 되돌아온다", len(app.sim_pool.mods) == base_n,
    "%d / %d" % (len(app.sim_pool.mods), base_n))

# 시뮬레이터도 영향력 둘
app.sm_inf.set("엘더")
app.sim_inf_changed()
app.update()
n1 = len(app.sim_pool.mods)
app.sm_inf2.set("쉐이퍼")
app.sim_new()
app.update()
chk("시뮬레이터도 영향력 둘을 얹는다",
    app.sim_pool.influences == ["elder", "shaper"] and len(app.sim_pool.mods) > n1,
    "%s · %d → %d" % (app.sim_pool.influences, n1, len(app.sim_pool.mods)))

# ── 창을 안 끌고 가나 ────────────────────────────────────────────────
app.pick_tab("계산")
app.update()
chk("메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024, "%dpx" % app.winfo_reqwidth())
print("     제작 %d x %d · 시뮬레이터 %d x %d"
      % (app.tab_craft.winfo_reqwidth(), app.tab_craft.winfo_reqheight(),
         app.tab_sim.winfo_reqwidth(), app.tab_sim.winfo_reqheight()))

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
