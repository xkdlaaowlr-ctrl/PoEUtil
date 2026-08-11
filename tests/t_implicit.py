# -*- coding: utf-8 -*-
"""**암시(implicit)를 화면에 붙인 것**을 지킨다 (BL장).

자료는 넉 달째 있었는데(AZ장 · `craft_base.implicit_ko` 588 · `implicit_mod` 4,074)
화면에 없었다. 여기서 보는 것은 셋이다.

  ① 시뮬레이터 아이템 표 맨 위에 **암시 줄**이 뜨나
     🔴 **접두·접미 자리를 안 차지하나** — `n_affixes()` 에 섞이면 시뮬레이터가 통째로 틀린다
  ② 제작 탭 **암시 줄**에 그 기본형의 암시가 적히나 (없으면 없다고 적나)
     ⚠ 그 줄이 **창을 끌고 가지 않나** (AP장 — 긴 글씨로 세 번 물렸다)
  ③ **타락 암시** (`vaal_implicit` 280개 · 새 빌더 `build_vaal_implicits.py`)
     🔴 poedb 의 「바알 오브 타락 Implicit /N」과 **개수가 같나** (받아 둔 22쪽으로 대조)

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
"""
import io
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POEDB = r"D:\Claude\poe1_data\_poedb"
# 🔴 이 폴더는 **저장소 밖**이다 (게임 자료 추출 도구는 저장소에 안 넣었다) — 없으면 건너뛴다.
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돌면 안 되기 때문이다.
if not os.path.exists(POEDB):
    # 콘솔이 cp949 라 「—」에서 깨진다 — 여기서 먼저 UTF-8 로 갈아 끼운다
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    print("건너뜀 — poedb 받아 둔 것이 없다 (%s)" % POEDB)
    print("\n실패 0개")
    sys.exit(0)
tmp = tempfile.mkdtemp(prefix="poe_imp_")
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

# ══ ① 시뮬레이터 — 암시 줄 ═════════════════════════════════════════════
print("── ① 시뮬레이터 아이템 표 ──")
app.pick_tab("시뮬레이터")
app.update()
app.sm_cls.set("반지")
app.sim_fill_attrs()
app.update()

it = app.sim_item
chk("반지 기본형에 암시가 실려 있다", bool(it.implicits), it.implicits)
vals = [app.sim.item(i, "values") for i in app.sim.get_children()]
chk("  표 맨 위가 암시 줄이다", vals and vals[0][0] == "고정 속성", vals[:1])
chk("  줄 수가 암시 수와 같다 (아직 접두·접미가 없다)", len(vals) == len(it.implicits))
chk("  암시 태그로 색이 갈린다",
    "implicit" in app.sim.item(app.sim.get_children()[0], "tags"))
chk("  효과 칸에 그 암시 글이 그대로 적힌다",
    vals[0][3] == it.implicits[0].replace("\n", " · "), vals[0][3])

# 🔴 여기가 급소 — 암시가 자리를 차지하면 시뮬레이터 전체가 틀린다
chk("🔴 암시는 접두·접미 자리를 안 차지한다", it.n_affixes() == 0
    and not it.prefixes and not it.suffixes)
app.sim_do("alchemy")
app.update()
it = app.sim_item
vals = [app.sim.item(i, "values") for i in app.sim.get_children()]
chk("  연금술 뒤에도 맨 위가 암시다", vals[0][0] == "고정 속성", vals[0][:2])
chk("  줄 수 = 암시 + 접두 + 접미",
    len(vals) == len(it.implicits) + it.n_affixes(),
    "%d = %d + %d" % (len(vals), len(it.implicits), it.n_affixes()))
# 🔴 한도를 정하는 것은 **희귀도와 등급**뿐이다 — 암시가 하나라도 3/3 이어야 한다
chk("  레어 한도는 암시가 있어도 3/3 이다",
    (it.cap(C.PREFIX), it.cap(C.SUFFIX)) == (3, 3),
    (it.cap(C.PREFIX), it.cap(C.SUFFIX)))
chk("  상태줄의 접두/접미 셈에 안 섞인다",
    ("접두 %d/" % it.n_affixes()) not in app.sm_state.cget("text")
    or not it.implicits, app.sm_state.cget("text")[:40])
# iid 가 겹치면 표가 통째로 안 그려진다 (같은 iid 로 두 번 넣으면 Tk 가 죽는다)
ids = app.sim.get_children()
chk("  암시 줄과 모드 줄의 iid 가 안 겹친다", len(set(ids)) == len(ids), len(ids))

# ── 축복의 오브 — 굴릴 값이 있나 없나가 이제 눈에 보인다 ────────────────
chk("굴릴 범위가 있으면 축복의 오브가 살아 있다",
    C.can("blessed", it)[0] == any("~" in x for x in it.implicits),
    it.implicits)
# 🔴 **범위가 없는 암시**(「적 방어도 관통 10% 증가」)면 굴릴 값이 없어 막혀야 한다.
#    표에 암시가 보이기 전에는 이 잠김이 왜 걸리는지 화면만 봐서는 알 수가 없었다
_c = PDB.connect()
_flat = _c.execute("SELECT en, ko, implicit_ko FROM craft_base"
                   " WHERE implicit_ko<>'' AND implicit_ko NOT LIKE '%~%'"
                   " ORDER BY en LIMIT 1").fetchone()
it2 = C.make_item(_c, _flat["en"], C.load_rules(_c))
_c.close()
chk("  범위가 없는 암시면 막힌다 (%s)" % (_flat["implicit_ko"] or "")[:22],
    C.can("blessed", it2)[1] == "no_rollable_implicits", C.can("blessed", it2))
chk("    표의 티어 칸이 「굴림」이 아니다 (굴릴 값이 없다는 표시)",
    not any("~" in x for x in it2.implicits), it2.implicits)
chk("    화면이 그 이유를 한글로 옮긴다",
    app.sim_why("no_rollable_implicits") == "굴릴 고정 속성이 없습니다")

# ══ ② 제작 탭 — 암시 줄 ════════════════════════════════════════════════
print("── ② 제작 탭 암시 줄 ──")
app.pick_tab("제작")
app.update()
app.cr_cls.set("반지")
app.craft_fill_attrs()
app.update()
b = app._cr_base_row()
# 🔴 DR장 — 이 줄은 **요구 사항과 한 칸을 나눠 쓴다.** 앞에 요구 사항이 적혀 있으면
#    암시는 「   ·   」로 이어 붙는다. 그래서 재는 것은 「그 뒤가 암시인가」다
SEP = "   ·   "
chk("고른 기본형의 암시가 적힌다",
    app.cr_imp.cget("text") == (b["implicit_ko"] or "").replace("\n", SEP),
    app.cr_imp.cget("text"))
chk("  뒤에 요구 사항이 이어 붙는다 (한 칸을 나눠 쓴다 · DR장)",
    app.cr_stat_r.cget("text") == SEP + (b["req_txt"] or ""),
    app.cr_stat_r.cget("text"))
app.cr_cls.set("갑옷")
app.craft_fill_attrs()
app.update()
chk("  암시가 없는 기본형은 **없다고** 적는다",
    app.cr_imp.cget("text") == "이 기본형에는 고정 속성이 없습니다",
    app.cr_imp.cget("text"))
# ══ 🔴 기본형 인챈트 (DT장 · `craft_base.enchant_ko`) ═══════════════════
# 물렁이 부적의 「모든 스킬 젬 레벨 +1」이 그것이다 (사용자 지적).
# 🔴 **고정 속성이 아니다** — PoB `enchant` · poedb `enchantMod` · 거래소 `enchant.` 다.
#    그래서 `Implicit_ModsKeys` 가 비어 있고, 여태 어느 화면에도 안 나왔다.
print("── 기본형 인챈트 (DT장) ──")
_c = PDB.connect()
_n_e = _c.execute("SELECT COUNT(*) FROM craft_base WHERE enchant_ko IS NOT NULL").fetchone()[0]
_frog = _c.execute("SELECT ko, enchant_ko, implicit_ko, req_txt FROM craft_base"
                   " WHERE en='Croaker Talisman'").fetchone()
_c.close()
chk("craft_base 에 인챈트가 붙었다 (부적 43종)", _n_e == 43, "%d종" % _n_e)
chk("  물렁이 부적 = 모든 스킬 젬 레벨 +1",
    _frog["enchant_ko"] == "모든 스킬 젬 레벨 +1", _frog["enchant_ko"])
chk("  🔴 그런데 고정 속성은 **없다** (둘은 다른 것이다)",
    not (_frog["implicit_ko"] or ""), _frog["implicit_ko"])
chk("  요구 레벨도 메워졌다 (PoB 는 비워 뒀다 · 위키가 36 을 준다)",
    _frog["req_txt"] == "요구 사항 레벨 36", _frog["req_txt"])
app.cr_cls.set("목걸이")
app.craft_fill_attrs()
app.update()
_b = next(x for x in app.cr_bases if x["en"] == "Croaker Talisman")
app.cr_base.set(app._base_txt(_b))
app.craft_refresh()
app.update()
chk("제작 탭에 인챈트가 뜬다", "모든 스킬 젬 레벨 +1" in app.cr_ench.cget("text"),
    app.cr_ench.cget("text"))
chk("  앞에 「인챈트」라고 적는다 (색만으로는 앞 문장에 붙어 읽힌다)",
    "인챈트" in app.cr_ench.cget("text"))
chk("  고정 속성 자리에는 **없다고** 적는다 (인챈트를 고정 속성인 척하지 않는다)",
    app.cr_imp.cget("text") == "이 기본형에는 고정 속성이 없습니다", app.cr_imp.cget("text"))
app.pick_tab("시뮬레이터")
app.sm_cls.set("목걸이")
app.sim_fill_attrs()
app.update()
app.sm_base.set(app._base_txt(_b))
app.sim_new()
app.update()
_v = [app.sim.item(i, "values") for i in app.sim.get_children()]
chk("시뮬레이터 표에 **인챈트 줄**이 뜬다",
    bool(_v) and _v[0][0] == "인챈트" and "젬 레벨" in _v[0][3], _v[:1])
chk("  굴림 자리를 안 차지한다 (고정 속성과 같다)",
    app.sim_item.n_affixes() == 0 and len(app.sim_item.enchants) == 1)
app.pick_tab("제작")
app.update()

app.cr_gen.set(G.BENCH)
app.craft_mode()
app.update()
chk("  작업대에서는 줄을 감춘다 (기본형 칸이 잠기는 제작법)",
    not app.cr_impbar.winfo_ismapped())
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
chk("  돌아오면 다시 뜬다", bool(app.cr_impbar.winfo_ismapped()))

# 🔴 긴 글씨가 창을 끄는 함정 (AP장) — 자리를 못 박고 잘라 적는지 본다
con = PDB.connect()
longest = con.execute("SELECT en, ko, implicit_ko FROM craft_base"
                      " WHERE implicit_ko<>'' ORDER BY LENGTH(implicit_ko) DESC"
                      " LIMIT 1").fetchone()
con.close()
w_before = app.tab_craft.winfo_reqwidth()
app._craft_imp_note({"implicit_ko": longest["implicit_ko"]})
app.update()
chk("제일 긴 암시(%s · %d자)를 넣어도 제작 탭 요구 폭이 그대로다"
    % (longest["ko"] or longest["en"], len(longest["implicit_ko"])),
    app.tab_craft.winfo_reqwidth() == w_before,
    "%d → %d" % (w_before, app.tab_craft.winfo_reqwidth()))
# 🔴 BS장에서 수치 줄과 칸을 합치면서 자리가 700 → 900px 이 됐다. **제일 긴 암시가
#    이제 안 잘린다** — 좋아진 것이라 「잘리는지」로는 더 못 잰다. 둘로 나눠 잰다
chk("  이제는 제일 긴 암시도 안 잘린다 (자리가 900px 이 됐다)",
    not app.cr_imp.cget("text").endswith("…"), app.cr_imp.cget("text")[-24:])
app._craft_imp_note({"implicit_ko": longest["implicit_ko"] * 4})
app.update()
chk("  그래도 정말 넘치면 「…」로 잘라 적는다", app.cr_imp.cget("text").endswith("…"),
    app.cr_imp.cget("text")[-24:])
chk("  넘쳐도 제작 탭 요구 폭이 그대로다",
    app.tab_craft.winfo_reqwidth() == w_before,
    "%d → %d" % (w_before, app.tab_craft.winfo_reqwidth()))

# ══ ③ 타락 암시 ════════════════════════════════════════════════════════
print("── ③ 타락 암시 (vaal_implicit) ──")
con = PDB.connect()
chk("vaal_implicit 표가 있다", PDB.has_vaal_implicit(con))
n_all = con.execute("SELECT COUNT(*) FROM vaal_implicit").fetchone()[0]
doms = dict(con.execute("SELECT domain, COUNT(*) FROM vaal_implicit GROUP BY domain"))
chk("  280개 · 도메인 셋 (item · jewel · abyss_jewel)",
    n_all == 280 and set(doms) == {"item", "jewel", "abyss_jewel"}, (n_all, doms))
# 🔴 지도 타락·성역 유물이 섞이면 `default:100` 이라 **모든 기본형에** 뜬다
bad = con.execute("SELECT COUNT(*) FROM vaal_implicit WHERE id LIKE 'MapCorruption%'"
                  " OR id LIKE 'Sanctum%' OR id LIKE 'Watchstone%'"
                  " OR id LIKE 'Graft%'").fetchone()[0]
chk("  🔴 지도·성역·감시자의 돌·이식이 안 섞였다 (섞이면 모든 기본형에 뜬다)", bad == 0, bad)
chk("  글이 빈 줄이 없다",
    con.execute("SELECT COUNT(*) FROM vaal_implicit WHERE text_ko=''").fetchone()[0] == 0)

# ── poedb 대조 — 「바알 오브 타락 Implicit /N」 ──────────────────────────
PAGES = [("Wands", "Imbued Wand"), ("Sceptres", "Void Sceptre"),
         ("Daggers", "Ambusher"), ("Rune_Daggers", "Imperial Skean"),
         ("Claws", "Imperial Claw"), ("One_Hand_Swords", "Eternal Sword"),
         ("Two_Hand_Axes", "Vaal Axe"), ("Bows", "Spine Bow"),
         ("Staves", "Imperial Staff"), ("Warstaves", "Judgement Staff"),
         ("Body_Armours_str", "Astral Plate"),
         ("Body_Armours_str_int", "Full Chainmail"),
         ("Body_Armours_int", "Vaal Regalia"), ("Helmets_str", "Royal Burgonet"),
         ("Gloves_str", "Titan Gauntlets"), ("Boots_str", "Titan Greaves"),
         ("Shields_str_int", "Archon Kite Shield"), ("Rings", "Gold Ring"),
         ("Amulets", "Onyx Amulet"), ("Belts", "Leather Belt"),
         ("Quivers", "Penetrating Arrow Quiver"), ("Cobalt_Jewel", "Cobalt Jewel")]
RX = re.compile(r"바알 오브 타락 Implicit\s*/(\d+)")
con.row_factory = sqlite3.Row
gap, seen = [], 0
for slug, en in PAGES:
    fp = os.path.join(POEDB, slug + ".html")
    if not os.path.isfile(fp):
        continue
    m = RX.search(io.open(fp, encoding="utf-8", errors="replace").read())
    row = con.execute("SELECT * FROM craft_base WHERE en=?", (en,)).fetchone()
    if m is None or row is None:
        continue
    seen += 1
    tags = [x for x in (row["tags"] or "").split(",") if x]
    ours = PDB.vaal_implicits(con, tags, ilvl=100, domain=G._domain_of(tags))
    if int(m.group(1)) != len(ours):
        gap.append("%s %s≠%d" % (slug, m.group(1), len(ours)))
chk("🔴 poedb 와 개수가 같다 (%d쪽)" % seen, seen >= 20 and not gap, gap or "0쪽 어긋남")

# ── poedb 대조 ② **가중치까지** (BT장) ─────────────────────────────────
# 개수가 맞아도 「어느 부위에 얼마나 잘 뜨나」가 틀리면 화면의 확률이 조용히 어긋난다.
# `poe1_data\cmp_vaal.py` 가 (글, 요구 레벨, 가중치) 세 값을 묶어 **줄 단위**로 견준다.
# ⚠ 칸(계열)으로도, 요구 레벨로도 짝지으면 안 된다 — 그 이유는 저 파일 머리말에 있다
sys.path.insert(0, r"D:\Claude\poe1_data")
try:
    import cmp_vaal as CV
except Exception as e:
    chk("cmp_vaal 을 읽는다", False, "%s: %s" % (type(e).__name__, e))
    CV = None
if CV:
    n_same = n_loose = n_bad = n_page = 0
    bad = []
    for slug, en in PAGES:
        fp = os.path.join(POEDB, slug + ".html")
        row = con.execute("SELECT * FROM craft_base WHERE en=?", (en,)).fetchone()
        if not os.path.isfile(fp) or row is None:
            continue
        theirs = CV.poedb_rows(io.open(fp, encoding="utf-8", errors="replace").read())
        if not theirs:
            continue
        n_page += 1
        ours = CV.our_rows(con, [x for x in (row["tags"] or "").split(",") if x])
        n_same += sum((ours & theirs).values())
        lo = Counter((CV.loose_key(t), lv, w)
                     for (t, lv, w), n in (ours - theirs).items() for _ in range(n))
        lt = Counter((CV.loose_key(t), lv, w)
                     for (t, lv, w), n in (theirs - ours).items() for _ in range(n))
        n_loose += sum((lo & lt).values())
        left = sum((lo - lt).values()) + sum((lt - lo).values())
        n_bad += left
        if left:
            bad.append("%s %d줄" % (slug, left))
    chk("🔴 poedb 와 **가중치**가 같다 (%d쪽 · %d줄)" % (n_page, n_same),
        n_page >= 20 and n_same > 480 and n_bad == 0, bad or "0줄 어긋남")
    chk("  차례만 다른 줄은 스탯 둘짜리뿐이다 (10줄)", n_loose == 10, n_loose)
    # 저쪽이 생성 가중치를 안 곱하는 자리(BF장)가 여기엔 없다 — 붙은 것 자체가 없다
    chk("  타락 암시에는 생성 가중치가 없다",
        con.execute("SELECT COUNT(*) FROM vaal_implicit"
                    " WHERE COALESCE(gweights,'')<>''").fetchone()[0] == 0)

# ── 셈이 맞나 ──────────────────────────────────────────────────────────
row = con.execute("SELECT * FROM craft_base WHERE en='Gold Ring'").fetchone()
tags = [x for x in (row["tags"] or "").split(",") if x]
ring = PDB.vaal_implicits(con, tags, ilvl=100, domain="item")
chk("몫의 합이 100% 다", abs(sum(x["chance"] for x in ring) - 100.0) < 1e-6,
    "%.6f" % sum(x["chance"] for x in ring))
# 🔴 티어는 **아이템 레벨로 거르기 전에** 매긴다 — 먼저 거르면 낮은 레벨에서 T1 이 거짓이 된다
lo = PDB.vaal_implicits(con, tags, ilvl=1, domain="item")
fam = next((x["family"] for x in ring if x["tier_max"] > 1), None)
hi_t = [x["tier"] for x in ring if x["family"] == fam]
lo_t = [x["tier"] for x in ring if x["family"] == fam and x["ilvl"] <= 1]
got = [x["tier"] for x in lo if x["family"] == fam]
chk("🔴 낮은 레벨에서도 티어 번호가 안 밀린다", got == lo_t and 1 in hi_t and 1 not in got,
    "lv100 %s → lv1 %s" % (hi_t, got))
chk("  레벨을 내리면 줄이 준다", len(lo) < len(ring), "%d → %d" % (len(ring), len(lo)))
con.close()

# ── 화면 ──────────────────────────────────────────────────────────────
app.cr_cls.set("반지")
app.craft_fill_attrs()
app.cr_gen.set(G.VAAL)
app.craft_mode()
app.update()
rows = [app.craft.item(i, "values") for i in app.craft.get_children()]
chk("제작법에 「타락 암시」 칸이 있다", G.VAAL in G.CRAFT_MODES)
chk("  표가 찼다", len(rows) == len(ring), len(rows))
chk("  티어가 「T1 / 3」 꼴이다", all(re.match(r"^T\d+ / \d+$", r[0]) for r in rows),
    rows[0][0] if rows else "")
# 🔴 계열(ModType)은 영문 id 뿐이다 — 화면에 그대로 내면 영어가 샌다
leak = [r for r in rows if re.search(r"[A-Za-z]{4,}", " ".join(str(x) for x in r))]
chk("🔴 표에 영문 id 가 안 샌다", not leak, leak[:1])
chk("  안내줄이 「실제 확률이 아니다」를 밝힌다",
    "자료에 없습니다" in app.cr_count.cget("text"), app.cr_count.cget("text")[-40:])
# 주얼은 도메인이 달라 그냥 두면 표가 통째로 빈다
app.cr_cls.set("주얼")
app.craft_fill_attrs()
app.update()
chk("  주얼도 표가 찬다 (도메인이 다르다)", len(app.craft.get_children()) > 0,
    len(app.craft.get_children()))

# ── 시뮬레이터는 **굴리지 않는다** (결과 갈래 확률이 자료에 없다) ────────
app.pick_tab("시뮬레이터")
app.update()
app.sm_cls.set("반지")
app.sim_fill_attrs()
app.sim_do("vaal")
app.update()
chk("바알의 오브는 굳히기만 한다", app.sim_item.corrupted)
chk("  「타락 암시는 굴리지 않는다」고 말해 준다",
    "굴리지 않습니다" in app.msg.cget("text"), app.msg.cget("text")[:50])
chk("  암시 줄은 그대로다 (타락 암시를 안 붙였다)",
    [app.sim.item(i, "values")[0] for i in app.sim.get_children()].count("고정 속성")
    == len(app.sim_item.implicits))

# ══ 창을 안 끌고 가나 ═══════════════════════════════════════════════════
print("── 창 ──")
app.pick_tab("계산")
app.update()
chk("메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024, "%dpx" % app.winfo_reqwidth())
chk("  제작 탭 · 시뮬레이터 탭 요구 크기",
    app.tab_craft.winfo_reqwidth() <= 1024 and app.tab_sim.winfo_reqwidth() <= 1024,
    "제작 %d x %d · 시뮬레이터 %d x %d"
    % (app.tab_craft.winfo_reqwidth(), app.tab_craft.winfo_reqheight(),
       app.tab_sim.winfo_reqwidth(), app.tab_sim.winfo_reqheight()))
chk("  제작 탭이 제일 높은 탭이 아니다 (암시 줄을 더해도)",
    app.tab_craft.winfo_reqheight() <= app.tab_sim.winfo_reqheight(),
    "%d / %d" % (app.tab_craft.winfo_reqheight(), app.tab_sim.winfo_reqheight()))

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
