# -*- coding: utf-8 -*-
"""에센스 · 화석 · 성유 — `poe1_data/build_league_craft.py` 가 만든 세 표.

표가 제대로 찼나 + **화면 셋이 제대로 뜨나**를 본다.

⚠ 임시 폴더 사본에서 돈다.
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
tmp = tempfile.mkdtemp(prefix="poe_lg_")
shutil.copy2(os.path.join(SRC, "poe_items.db"), tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

n_fail = 0


def chk(name, cond, got=""):
    global n_fail
    if not cond:
        n_fail += 1
    print("  %-48s %s %s" % (name, "OK" if cond else "**실패**", got))


con = sqlite3.connect(os.path.join(tmp, "poe_items.db"))
con.row_factory = sqlite3.Row
q = lambda s: con.execute(s).fetchone()[0]

# ── 에센스 ────────────────────────────────────────────────────────────
n = q("SELECT COUNT(*) FROM essence_mod")
chk("에센스 줄이 있다", n > 600, "%d줄" % n)
chk("  에센스 105종", q("SELECT COUNT(DISTINCT essence_ko) FROM essence_mod") == 105,
    q("SELECT COUNT(DISTINCT essence_ko) FROM essence_mod"))
# 「타락의 유물」은 부위 모드가 없다 — 에센스가 아니라 타락용이라 빠지는 게 맞다
chk("  타락의 유물은 안 들어간다",
    q("SELECT COUNT(*) FROM essence_mod WHERE essence_ko='타락의 유물'") == 0)
# ⚠ 「광기의 에센스 · 반지」 한 줄만 글이 빈다. craft_mod 에도 빈 4줄 중 하나이고,
#   스탯(`%_of_your_and_your_minions_damage_cannot_be_reflected`)에 **클라이언트 설명이
#   아예 없다** — 설명 파일을 45개로 넓혀도 안 나온다. 확보 경로가 없어 허용한다.
n_empty = q("SELECT COUNT(*) FROM essence_mod WHERE coalesce(text_ko,'')=''")
chk("  글이 빈 줄은 알려진 1줄뿐", n_empty <= 1, "%d줄" % n_empty)
chk("  부위가 여럿이다", q("SELECT COUNT(DISTINCT slot_ko) FROM essence_mod") >= 12,
    q("SELECT COUNT(DISTINCT slot_ko) FROM essence_mod"))
r = con.execute("SELECT * FROM essence_mod WHERE slot_ko='투구' ORDER BY lvl DESC").fetchone()
chk("  표본: 투구 최고 등급", bool(r), r and "%s → %s" % (r["essence_ko"], (r["text_ko"] or "")[:30]))

# ── 화석 ──────────────────────────────────────────────────────────────
n = q("SELECT COUNT(*) FROM fossil")
# 🔴 DelveCraftingModifiers 445행 중 420행이 `RandomFossilOutcome*` 채움 행이다.
#    이름으로 안 거르면 445줄이 그대로 들어와 「화석 445종」이라는 거짓말이 된다.
chk("화석은 채움 행을 뺀 것만", 20 <= n <= 40, "%d줄" % n)
chk("  이름이 빈 줄이 없다", q("SELECT COUNT(*) FROM fossil WHERE coalesce(ko,'')=''") == 0)
chk("  전부 「화석」이다", q("SELECT COUNT(*) FROM fossil WHERE ko NOT LIKE '%화석%'") == 0,
    [r[0] for r in con.execute("SELECT ko FROM fossil WHERE ko NOT LIKE '%화석%'")])
chk("  하는 일이 적혀 있다", q("SELECT COUNT(*) FROM fossil WHERE coalesce(desc_ko,'')=''") == 0)

# ── 성유 ──────────────────────────────────────────────────────────────
n = q("SELECT COUNT(*) FROM oil_recipe")
chk("성유 제조법이 다 들어왔다", n == 576, "%d줄" % n)
# 🔴 **모든 줄에 효과 글이 있다** — 이름만으로는 「역전 용사」가 뭘 하는지 알 수 없다.
#    노터블은 `PassiveSkills.Stats` 를 렌더한 것이고, 반지·지도는 부여 글 그대로다
chk("  🔴 효과 글이 빈 줄이 없다",
    q("SELECT COUNT(*) FROM oil_recipe WHERE coalesce(effect_ko,'')=''") == 0,
    q("SELECT COUNT(*) FROM oil_recipe WHERE coalesce(effect_ko,'')=''"))
chk("  노터블 줄은 **이름과 효과가 둘 다** 있다",
    q("SELECT COUNT(*) FROM oil_recipe WHERE result_kind='passive'"
      " AND (coalesce(result_ko,'')='' OR coalesce(effect_ko,'')='')") == 0)
# ⚠ 반지·지도 성유는 노터블이 아니라 **부여**다 — 이름 칸이 비는 것이 맞다
chk("  반지·지도는 이름이 비고 효과만 있다",
    q("SELECT COUNT(*) FROM oil_recipe WHERE result_kind='mod'"
      " AND coalesce(result_ko,'')<>''") == 0)
r = con.execute("SELECT * FROM oil_recipe WHERE result_ko='역전 용사'").fetchone()
chk("  🔴 표본: 역전 용사", bool(r) and "생명력 최대치" in (r["effect_ko"] or ""),
    r and (r["effect_ko"] or "")[:52])
# 🔴 반지·지도 성유의 결과는 `BlightEnchantment*` 라 craft_mod 에 없다.
#    거기서 멈추면 104줄(반지 91 · 지도 13)이 통째로 빠진다 — 직접 글을 만든다.
kinds = dict(con.execute("SELECT kind, COUNT(*) FROM oil_recipe GROUP BY kind"))
chk("  반지·지도 성유도 들어왔다",
    kinds.get("반지", 0) == 91 and kinds.get("역병 걸린 지도", 0) == 13, kinds)
chk("  성유 이름이 한글이다",
    all(any("가" <= c <= "힣" for c in r[0]) for r in con.execute("SELECT oils_ko FROM oil_recipe LIMIT 40")))
r = con.execute("SELECT * FROM oil_recipe WHERE kind='반지' LIMIT 1").fetchone()
chk("  표본: 반지", bool(r), r and "%s → %s" % (r["oils_ko"][:26], (r["effect_ko"] or "")[:26]))

# ── 화면 ──────────────────────────────────────────────────────────────
os.chdir(tmp)
sys.path.insert(0, tmp)
for f in os.listdir(SRC):
    if f.endswith((".py", ".json")):
        shutil.copy2(os.path.join(SRC, f), tmp)
import tkinter.font as tkfont                                          # noqa: E402
import poe_db as PDB                                                   # noqa: E402
import poe_convert_gui_v02 as G                                        # noqa: E402

app = G.App()
app.update()
app.pick_tab("제작")
app.update()


def mode(m, cls=None):
    app.cr_gen.set(m)
    if cls:
        app.cr_cls.set(cls)
    app.craft_mode()
    app.update()
    return ([app.craft.heading(c)["text"] for c in app.craft["columns"]],
            app.craft.get_children())

# 🔴 **에센스도 목록 화면이 아니다** (2026-08-07 · CE장). 화석과 같은 길로 옮겼다 —
#    「무리 → 계열 → 제작법(에센스) → 에센스 걸기」로 가면 접두·접미 표가 그 자리에서
#    다시 계산된다. 값 대조는 `t_cofossil.py` 가 한다 (저쪽 순서를 그대로 밟는다).
#    ⚠ 옛 검사는 「에센스·부위·효과」 세 열짜리 목록을 봤다. 그 화면은 이제 없다.
cols, ks = mode(G.ESSENCE, "투구")
chk("에센스 화면은 **접두·접미 표**다", cols == [c[1] for c in G.COE_COLS], cols)
chk("  에센스 고르는 줄이 뜨고 기본형 칸이 살아 있다",
    app.cr_essbar.winfo_ismapped() and str(app.cr_base_cb.cget("state")) != "disabled",
    (app.cr_essbar.winfo_ismapped(), app.cr_base_cb.cget("state")))
# 🔴 등급 이름과 부위 이름이 다르다 — 무기는 세 부위에 걸쳐 있는데 `essence_list` 가
#    **좁은 부위 쪽을 골라 하나로 접는다** (안 접으면 같은 에센스가 두 번 나온다)
mode(G.ESSENCE, "한손 검")
_ev = list(app.cr_ess_cb["values"])
chk("  한손 검도 에센스 하나에 줄 하나다", len(_ev) == len(set(_ev)),
    "%d줄 · 겹침 %d" % (len(_ev), len(_ev) - len(set(_ev))))

# 🔴 **화석은 목록 화면이 아니다** (2026-08-07 · 사용자 지적). craftofexile 의
#    Calculator 처럼 「무리 → 계열 → 제작법(화석) → 화석 담기」로 가면
#    **접두·접미 표가 그 자리에서 다시 계산**된다. 자세한 것은 `t_cofossil.py`
cols, ks = mode(G.FOSSIL)
chk("화석 화면은 **접두·접미 표**다", cols == [c[1] for c in G.COE_COLS], cols)
# 이제는 부위·계열·기본형이 다 뜻이 있다 (「이 기본형에 무엇이 굴러가나」이므로)
chk("  부위·기본형 칸이 살아 있다",
    str(app.cr_cls_cb.cget("state")) != "disabled"
    and str(app.cr_base_cb.cget("state")) != "disabled",
    (str(app.cr_cls_cb.cget("state")), str(app.cr_base_cb.cget("state"))))
chk("  화석 고르는 줄이 뜬다", app.cr_fosbar.winfo_ismapped())

cols, ks = mode(G.OIL)
chk("성유 화면", cols == ["갈래", "성유 조합", "노터블", "효과"] and len(ks) == 576,
    (cols, len(ks)))
# 🔴 화면에 **효과가 실제로 찍히나** — 표에 열만 있고 값이 비면 못 잡는다
_row = next((app.craft.item(i)["values"] for i in app.craft.get_children()
             if app.craft.item(i)["values"][2] == "역전 용사"), None)
chk("  🔴 역전 용사 줄에 효과가 찍힌다",
    bool(_row) and "생명력 최대치" in str(_row[3]), _row and str(_row[3])[:52])
# 검색이 **효과 글에도** 걸린다 (「생명력」으로 노터블을 찾을 수 있어야 한다)
_n_eff = len(PDB.oil_recipes(con, None, "생명력"))
chk("  검색이 효과 글에도 걸린다", _n_eff > 50, "%d줄" % _n_eff)

# 🔴 **치는 대로 걸린다** — Enter 를 안 눌러도 된다 (craftofexile 처럼)
app.cr_q.set("반지")
app.craft_search_later()
app.after(400, app.quit)
app.mainloop()
app.update()
chk("검색이 치는 대로 걸린다", len(app.craft.get_children()) == 91,
    "%d줄 · %s" % (len(app.craft.get_children()), app.cr_count.cget("text")))
chk("  검색이 갈래에도 걸린다",
    all(app.craft.item(k, "values")[0] == "반지" for k in app.craft.get_children()))
app.cr_q.set("")
app.craft_refresh()
app.update()

# ── 둘째 묶음: 야수 · 수확 · 미궁 · 강령술사 ──────────────────────────
for tb, lo, hi in (("bestiary_recipe", 130, 160), ("harvest_craft", 60, 90),
                   ("lab_craft", 50, 70), ("necro_mod", 150, 200)):
    n2 = q("SELECT COUNT(*) FROM %s" % tb)
    chk("%s 줄" % tb, lo <= n2 <= hi, "%d줄" % n2)
    col = "text_ko"
    chk("  글이 빈 줄이 없다",
        q("SELECT COUNT(*) FROM %s WHERE coalesce(%s,'')=''" % (tb, col)) == 0)
# 🔴 표시 마크업(`<white>{재련}`)을 안 벗기면 화면에 꺾쇠가 그대로 나온다
for tb in ("harvest_craft", "lab_craft", "bestiary_recipe", "necro_mod"):
    bad = q("SELECT COUNT(*) FROM %s WHERE text_ko LIKE '%%<%%' OR text_ko LIKE '%%{%%'" % tb)
    chk("  %s 마크업이 안 남았다" % tb, bad == 0, bad)
# 🔴 야수 재료는 `BestiaryCapturableMonsters` 를 거쳐 이름이 나오는데, **이름이 없는 것도
#    있다** — 「희귀 심해 야수」처럼 무리로 지정한 것들이다 (속·무리·계열 + 등급).
#    예전에는 그 26줄이 통째로 빈칸이었다 (2026-08-07).
_no_beast = q("SELECT COUNT(*) FROM bestiary_recipe WHERE coalesce(beasts,'')=''")
chk("🔴 야수 재료가 **한 줄도 안 빈다**", _no_beast == 0, _no_beast)
_grp = q("SELECT COUNT(*) FROM bestiary_recipe WHERE beasts LIKE '%희귀%'"
         " OR beasts LIKE '%마법%' OR beasts LIKE '%고유%'")
chk("  무리로 지정한 것도 글이 있다 (등급 + 무리)", _grp >= 20, "%d줄" % _grp)
# 🔴 **조건(note)** — 「희귀 아이템에만 적용」 같은 말이 자료에만 잠겨 있었다
_note = q("SELECT COUNT(*) FROM bestiary_recipe WHERE coalesce(note,'')<>''")
chk("  조건이 적힌 줄이 있다", _note >= 30, "%d줄" % _note)
# 🔴 **강령술사 부위** — 189줄 중 스물은 부위가 정해져 있다 (페란두스 → 투구 …)
_it = q("SELECT COUNT(*) FROM necro_mod WHERE coalesce(item_ko,'')<>''")
chk("  강령술사에 부위가 붙은 줄", _it == 20, "%d줄" % _it)
# ⚠ 미궁 `family` 는 **참조가 아니라 번호**다 — 이름 표가 클라이언트에 없다.
#   예전에는 없는 표를 열려다 61줄 전부 빈칸이었다
_fam = q("SELECT COUNT(*) FROM lab_craft WHERE coalesce(family,'')<>''")
chk("  미궁 무리 번호가 채워졌다", _fam == 61, "%d줄" % _fam)
# 🔴 생기 색은 **poewiki `List of harvest crafting options` 로 확정한 값**이다 (AV장).
#   그 표의 열 머리가 Wild·Vivid·Primal·Sacred·Rancour 이고 비용까지 우리 값과 맞았다.
#     LifeforceType 1=야생 · 2=혈기 · 3=원시
#   ⚠ 밭에서 나는 셋만 쓰인다 — **「신성한」이 나오면 매핑이 틀어진 것**이다.
kinds = {(r[0] or "").split()[0] for r in con.execute(
    "SELECT cost FROM harvest_craft WHERE coalesce(cost,'')<>''")}
chk("  생기 색이 셋뿐이다", kinds == {"야생", "혈기", "원시"}, sorted(kinds))
chk("  신성한 생기는 안 나온다",
    q("SELECT COUNT(*) FROM harvest_craft WHERE cost LIKE '%신성%'") == 0)

for m, want, n2 in ((G.BEAST, ["무엇을", "넣는 야수", "결과"], 144),
                    (G.HARVEST, ["등급", "비용", "효과"], 74),
                    (G.LAB, ["등급", "각인"], 61)):
    cols, ks = mode(m)
    chk("%s 화면" % m, cols == want and len(ks) == n2, (cols, len(ks)))
    chk("  등급 칸까지 잠근다", str(app.cr_cls_cb.cget("state")) == "disabled")

# 🔴 열만 있고 값이 안 찍히면 못 잡는다 — **화면에 실제로 나오나**를 본다
mode(G.BEAST)
_rows = [app.craft.item(k)["values"] for k in app.craft.get_children()]
# ⚠ 조건은 **결과 칸 안에** 꺾쇠로 붙는다 (열을 따로 두면 FULL_W 를 넘는다)
chk("  🔴 야수 화면에 조건이 찍힌다",
    any("⟨" in str(v[2]) and "희귀 아이템에만" in str(v[2]) for v in _rows),
    next((str(v[2])[:56] for v in _rows if "⟨" in str(v[2])), "(없다)"))
chk("  🔴 무리 지정 야수가 찍힌다",
    any(("희귀" in str(v[1]) or "마법" in str(v[1])) for v in _rows),
    next((str(v[1])[:34] for v in _rows if "희귀" in str(v[1])), "(없다)"))
# ⛔ **강령술사는 화면에서 뺐다** (CK장 · 2026-08-07 · 사용자 지시) —
#    Necropolis 는 **3.24 · 2024-07-23 에 끝난 리그**다 (poewiki). 지금 리그에서 못 하는
#    것을 제작법 칸에 두면 **할 수 있는 일로 읽힌다.**
#    ⚠ 자료는 안 지웠다 — `necro_mod` 189줄과 `poe_db.necro_mods` 는 그대로다
chk("  ⛔ 강령술사 제작법이 **없다**",
    not [m for m in G.CRAFT_MODES if "강령술사" in m],
    [m for m in G.CRAFT_MODES if "강령술사" in m])
chk("    그래도 자료는 그대로다 (189줄)", len(PDB.necro_mods(con)) == 189,
    len(PDB.necro_mods(con)))

# 열 폭이 값을 담나 — ⚠ 칸 안쪽 여백이 10px쯤 있어 실측값보다 넉넉해야 한다
f = tkfont.Font(family=G.FONT, size=9)
con2 = PDB.connect()
SETS = [  # ⛔ 화석·에센스는 여기서 빠졌다 — 이제 목록 표가 아니라 접두·접미 표다 (위 참조)
        ("성유", G.OIL_COLS, PDB.oil_recipes(con2), {}),
        # ⚠ 야수의 마지막 열은 **만들어 낸 열**이다 (결과 + 조건) → 원본 열로 되짚어 준다
        ("야수", G.BEAST_COLS, PDB.bestiary_recipes(con2), {"result_1": "text_ko"}),
        ("수확", G.HARVEST_COLS, PDB.harvest_crafts(con2), {}),
        ("미궁", G.LAB_COLS, PDB.lab_crafts(con2), {})]
# ⚠ **마지막 열(모드 글)은 못 담는다** — 660px 짜리 글이 있어 991px 창에 애초에 안 들어간다.
#   그 열만 `stretch=True` 로 두어 창을 넓히면 더 보이게 했다. 검사는 **앞 열들**만 본다
#   (이름·부위·갈래가 잘리면 무엇인지 못 알아보니 그건 반드시 담아야 한다).
for nm, cs, rows, alias in SETS:
    over = []
    for key, label, wd, _a in cs[:-1]:
        src = alias.get(key, key)
        for r in rows:
            v = " · ".join(str(r.get(src) or "").splitlines())
            if f.measure(v) > wd - 12:
                over.append((label, v[:22]))
                break
    chk("%s 앞 열들이 값을 담는다" % nm, not over, over[:2])
    chk("  %s 열 폭 합이 표를 안 넘긴다" % nm,
        sum(c[2] for c in cs) <= G.FULL_W,
        "%d / %d" % (sum(c[2] for c in cs), G.FULL_W))
# 마지막 열은 **자리를 남기지 않아야** 한다 — 둘 중 하나다 (`_fit_last`)
#   ① 글이 자리보다 짧다  → `stretch` 켜서 창을 따라 늘어난다
#   ② 글이 자리보다 길다  → `stretch` 를 끄고 **글에 맞춰 넓혀** 가로로 민다
# ⚠ ②를 안 담으면 성유처럼 긴 글(제일 긴 효과 1,238px)에서 거짓 실패가 난다
for nm, cs, _rows, _a in SETS:
    mode({"성유": G.OIL, "야수": G.BEAST,
          "수확": G.HARVEST, "미궁": G.LAB}[nm])
    last, cfg = cs[-1][0], cs[-1][2]
    stretch = bool(app.craft.column(last, "stretch"))
    wide = app.craft.column(last, "width")
    chk("  %s 마지막 열이 자리를 다 쓴다" % nm, stretch or wide > cfg,
        "stretch=%s · 폭 %d (설정 %d)" % (stretch, wide, cfg))
con2.close()
app.destroy()

con.close()
shutil.rmtree(tmp, ignore_errors=True)
print("\n실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
