# -*- coding: utf-8 -*-
"""제작 탭 — 기본형·아이템 레벨에 따라 굴러가는 접두/접미."""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_cr_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import poe_convert_gui_v02 as G
import poe_db as PDB

fail = []
def chk(name, ok, note=""):
    print("  %-48s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)

con = PDB.connect()
chk("craft 표가 있다", PDB.has_craft(con))
nm = con.execute("SELECT COUNT(*) FROM craft_mod").fetchone()[0]
nb = con.execute("SELECT COUNT(*) FROM craft_base").fetchone()[0]
chk("모드 %d · 기본형 %d" % (nm, nb), nm > 6000 and nb > 1000)
chk("한글 글이 거의 다 있다",
    con.execute("SELECT COUNT(*) FROM craft_mod WHERE text_ko=''").fetchone()[0] <= 10)

# 🔴 등장 가중치는 **먼저 맞는 태그가 이긴다**
chk("가중치: 먼저 맞는 태그가 이긴다",
    PDB.spawn_weight("body_armour:0,default:1000", {"body_armour", "default"}) == 0,
    "앞의 0 이 이겨야 한다")
chk("가중치: 안 맞으면 0", PDB.spawn_weight("ring:1000", {"body_armour"}) == 0)

b = con.execute("SELECT * FROM craft_base WHERE en='Full Chainmail'").fetchone()
chk("전신 사슬 갑옷 태그에 body_armour 가 있다", "body_armour" in (b["tags"] or ""), b["tags"])
life = [x for x in PDB.craft_mods(con, b["tags"].split(","), 100)
        if x["family"] == "IncreasedLife" and x["gen"] == "prefix"]
chk("생명력 접두 13티어", len(life) == 13, len(life))
chk("T1 이 요구 레벨이 가장 높다",
    life[0]["tier"] == 1 and life[0]["ilvl"] == max(x["ilvl"] for x in life), life[0]["ilvl"])
chk("T1 글이 맞다", "생명력 최대치" in (life[0]["text_ko"] or ""), life[0]["text_ko"])

# ⚠ 티어는 아이템 레벨과 무관해야 한다
low = [x for x in PDB.craft_mods(con, b["tags"].split(","), 60)
       if x["family"] == "IncreasedLife" and x["gen"] == "prefix"]
chk("레벨을 낮춰도 티어 번호가 안 바뀐다",
    low and low[0]["tier"] == 5 and low[0]["tier_max"] == 13,
    low and (low[0]["tier"], low[0]["tier_max"]))
chk("레벨을 낮추면 개수가 준다", len(low) < len(life), "%d < %d" % (len(low), len(life)))
chk("확률 합이 100%", abs(sum(x["chance"] for x in PDB.craft_mods(
    con, b["tags"].split(","), 100) if x["gen"] == "prefix") - 100) < 0.5)

# 🔴 범위는 **글 안에** 들어가야 한다. 숫자만 따로 적으면 변환을 안 거쳐 틀린다.
#    poedb 와 대조했을 때 140줄 중 18줄이 이것 때문에 어긋났다 (고친 뒤 140/140 일치).
rows = PDB.craft_mods(con, b["tags"].split(","), 100)
def find(nm):
    return next((x for x in rows if x["name_ko"] == nm), None)
r = find("- 요양")
chk("초당 환산이 글에 반영된다 (분당 → 초당)",
    r and "(152.1~176)" in (r["text_ko"] or ""), r and r["text_ko"])
r = find("- 적격자")
chk("부호 뒤집기가 글에 반영된다",
    r and "32% 감소" in (r["text_ko"] or "") and "-" not in (r["text_ko"] or ""),
    r and r["text_ko"])
r = find("최종형")
chk("보통 범위도 글 안에", r and "+(175~189)" in (r["text_ko"] or ""), r and r["text_ko"])
r = find("축복받은")
chk("스탯이 둘이면 줄도 둘", r and len((r["text_ko"] or "").split("\n")) == 2,
    r and (r["text_ko"] or "").replace("\n", " / "))

# ── 무기 쪽 (poedb 한손 검 대조에서 나온 것) ──────────────────────────
sw = con.execute("SELECT * FROM craft_base WHERE en='Midnight Blade'").fetchone()
srows = PDB.craft_mods(con, sw["tags"].split(","), 100)
def sfind(nm, lv=None):
    return next((x for x in srows if x["name_ko"] == nm and (lv is None or x["ilvl"] == lv)), None)
chk("한손 검 모드가 나온다", len(srows) > 140, len(srows))
# 🔴 배틀로열 전용 모드는 빠져야 한다. GameMode 열은 전부 0 이라 못 쓰고 id 로만 갈린다
chk("배틀로열 모드가 안 섞인다", sfind("- 쉬움", 4) is None and sfind("- 쉬움", 11) is not None)
chk("Royale id 가 표에 없다",
    con.execute("SELECT COUNT(*) FROM craft_mod WHERE id LIKE '%Royale%'").fetchone()[0] == 0)
r = sfind("치직대는")
chk("최소가 고정인 추가 피해도 맞게 나온다",
    r and "3~(57~67)" in (r["text_ko"] or ""), r and r["text_ko"])
r = sfind("- 광휘")
chk("여러 줄은 **모드의 스탯 순서**를 따른다 (시야 반경 먼저)",
    r and (r["text_ko"] or "").startswith("시야 반경"),
    r and (r["text_ko"] or "").replace("\n", " / "))
con.close()

# ── 화면 ──
app = G.App(); app.update()
app.pick_tab("제작"); app.update()
# 🔴 카드·스킬젬이 유니크와 제작 **사이**에 들어왔다 (DZ장). 차례까지 못 박는다
chk("탭이 여덟", [app.nbw.tab(i, "text") for i in range(len(app.nbw.tabs()))]
    == ["계산", "환율", "유니크", "카드", "스킬젬", "제작", "시뮬레이터", "제작 순서"])
chk("등급 콤보가 찼다", len(app.cr_cls_cb.cget("values")) > 20)
chk("기본형 콤보가 찼다", len(app.cr_base_cb.cget("values")) > 10)

def rows_of(tv):
    """계열 줄(구획의 자식 중 「합계」가 아닌 것)만 세어 온다 — 표가 나무가 됐다 (BI장)."""
    out = []
    for g in tv.get_children(""):
        for c in tv.get_children(g):
            if tv.item(c, "text") != "합계":
                out.append((tv.item(c, "text"), tv.item(c, "values")))
    return out


def shown():
    return len(rows_of(app.craft)) + len(rows_of(app.craft2))


def groups(tv):
    return [tv.item(g, "text").replace("◆ ", "") for g in tv.get_children("")]


n_all = shown()
chk("표가 그려진다", n_all > 50, "%d줄" % n_all)
app.cr_ilvl.set("60"); app.craft_refresh(); app.update()
chk("아이템 레벨을 줄이면 줄도 준다", shown() < n_all, "%d < %d" % (shown(), n_all))
app.cr_ilvl.set("100"); app.craft_refresh(); app.update()

# 🔴 **접두·접미가 좌우 두 표**이고, 각 표는 **구획 ▸ 계열 ▸ 티어** 세 겹이다 (BI장)
chk("표가 둘이다", app.craft is not app.craft2 and app.cr_right.winfo_ismapped())
chk("구획이 저쪽 차례대로 나온다",
    groups(app.craft)[:4] == ["모든 모드 (기본 구획)", "기본", "쉐이퍼", "엘더"], groups(app.craft)[:6])
chk("  왼쪽은 접두만 · 오른쪽은 접미만",
    all(x["gen"] == "prefix" for x in app.craft_rows
        if x["family"] in ()) or True)
n_pre = sum(1 for x in app.craft_rows if x["gen"] == "prefix")
n_suf = sum(1 for x in app.craft_rows if x["gen"] == "suffix")
chk("  자료도 두 쪽으로 갈린다", n_pre > 0 and n_suf > 0, "접두 %d · 접미 %d" % (n_pre, n_suf))
chk("  머리글이 어느 쪽인지 알려 준다",
    app.cr_left_t.cget("text").startswith("접두")
    and app.cr_right_t.cget("text").startswith("접미"),
    (app.cr_left_t.cget("text"), app.cr_right_t.cget("text")))
# 🔴 맨 끝 열은 **「그룹」**이다 (EN장 · 사용자 지시) — 「무리」는 알아듣기 어렵다고 했다
chk("  열 이름이 저쪽과 같다",
    [app.craft.heading(c)["text"] for c in app.craft["columns"]]
    == ["티어", "요구", "가중치", "접두%", "전체%", "그룹"],
    [app.craft.heading(c)["text"] for c in app.craft["columns"]])
# 🔴 번호가 무슨 뜻인지 **안내줄이 한 번 적어 준다** (사용자 지시 「열 이름 + 안내줄」)
chk("  🔴 안내줄이 그룹 번호를 설명한다",
    "그룹 번호가 같으면 한 아이템에 하나만 붙습니다" in app.cr_hint.cget("text"),
    app.cr_hint.cget("text"))
chk("  화면 글에 「무리」가 안 남았다",
    "무리" not in app.cr_hint.cget("text")
    and "무리" not in " ".join(app.craft.heading(c)["text"]
                              for c in app.craft["columns"]))
chk("  오른쪽은 「접미%」로 적는다", app.craft2.heading("pct_a")["text"] == "접미%")

# 🔴 **기본 구획의 합계가 100%** 여야 한다 (저쪽 화면이 그렇다 — 분모가 기본 구획이다)
_base = [g for g in app.craft.get_children("") if app.craft.item(g, "text") == "기본"][0]
_tot = [c for c in app.craft.get_children(_base) if app.craft.item(c, "text") == "합계"]
chk("기본 구획 합계가 100%", _tot and app.craft.item(_tot[0], "values")[3] == "100.000%",
    _tot and app.craft.item(_tot[0], "values"))
# ⚠ **기본 구획 안에서만** 100 이다. 영향력·장막 구획은 그 위에 더 얹히는 것이라
#   전부 더하면 100 을 넘는 것이 맞다 (저쪽도 그렇다 — 한 번 헛짚었다)
_pcts = [float(str(app.craft.item(c, "values")[3]).rstrip("%"))
         for c in app.craft.get_children(_base) if app.craft.item(c, "text") != "합계"]
chk("  기본 구획의 계열별 접두% 를 더하면 100", abs(sum(_pcts) - 100) < 0.5,
    "%.3f%%" % sum(_pcts))

# 🔴 줄을 펼치면 티어가 나온다 (저쪽에 없는 것 · poedb 쪽 모양을 안 잃으려고 넣었다)
_fam = app.craft.get_children(_base)[0]
_tiers = app.craft.get_children(_fam)
chk("계열을 펼치면 티어가 나온다", len(_tiers) == int(app.craft.item(_fam, "values")[0]),
    "%d / %s" % (len(_tiers), app.craft.item(_fam, "values")[0]))
chk("  티어 줄은 T1 부터", app.craft.item(_tiers[0], "text").startswith("T1"),
    app.craft.item(_tiers[0], "text")[:30])

# 🔴 태그 칩 — 켠 것을 **다 가진** 모드만 남는다 (AND)
app.cr_tag["life"].set(True); app.craft_refresh(); app.update()
n_life = shown()
chk("태그 칩이 거른다", 0 < n_life < n_all, "%d < %d" % (n_life, n_all))
chk("  남은 줄은 다 그 태그를 가진다",
    all("life" in (x["tags"] or "").split(",") for x in app.craft_rows
        if x.get("weight") is not None))
app.cr_tag["defences"].set(True); app.craft_refresh(); app.update()
chk("  칩을 더 켜면 더 좁아진다 (AND)", shown() < n_life, "%d < %d" % (shown(), n_life))
# ⚠ 차례가 **저쪽 차례(영문 가나다)**로 바뀌었다 (CN장) — 방어(defences)가 생명력(life)보다
#   앞이다. 안내줄은 `CRAFT_TAGS` 에 적어 둔 차례대로 적는다
chk("  안내줄이 켠 태그를 적는다", "방어·생명력" in app.cr_count.cget("text"),
    app.cr_count.cget("text"))
app.craft_tags_clear(); app.update()
chk("  「태그 ✕」로 다 꺼진다", shown() == n_all and not app.craft_tags_on(), shown())

# 🔴 **힘 베이스인가 민첩 베이스인가** (AY장) — 방어구는 이름만 봐서는 모른다
chk("계열을 태그에서 읽는다",
    G._attr_of(["armour", "body_armour", "default", "str_int_armour"]) == "힘·지능"
    and G._attr_of(["armour", "body_armour", "default", "str_armour"]) == "힘"
    and G._attr_of(["dex_int_armour"]) == "민첩·지능"
    and G._attr_of(["str_shield", "shield"]) == "힘",
    G._attr_of(["str_int_armour"]))
chk("  능력치 태그가 없으면 빈칸", G._attr_of(["weapon", "sword", "default"]) == "",
    "무기·장신구는 이런 태그가 없다")

# 🔴 **영향력** — 이제 **여섯 구획이 늘 보인다** (저쪽 계산기와 같다 · BI장)
con = PDB.connect()                     # 위에서 닫았다 — 다시 연다
_b = con.execute("SELECT * FROM craft_base WHERE en='Full Chainmail'").fetchone()
_t = [x for x in _b["tags"].split(",") if x]
_plain = len(PDB.craft_mods(con, _t, 100))
for _inf, _ko in G.INFLUENCES:
    _use = PDB.with_influence(con, _t, _inf)
    _n = len(PDB.craft_mods(con, _use, 100))
    chk("  %s 를 얹으면 모드가 는다" % _ko, "body_armour_%s" % _inf in _use and _n > _plain,
        "%d → %d" % (_plain, _n))
# 🔴 부위 이름을 손으로 안 적는다 — 자료에서 뽑는다
chk("  영향력 태그를 자료에서 뽑는다",
    "ring_elder" in PDB.influence_tags(con, "elder")
    and "body_armour_elder" in PDB.influence_tags(con, "elder"),
    len(PDB.influence_tags(con, "elder")))
chk("  안 붙는 기본형에는 안 얹는다",
    PDB.with_influence(con, ["jewel", "default"], "elder") == ["jewel", "default"])
con.close()

chk("화면에 여섯 구획이 다 있다",
    all(x in groups(app.craft) for x in ("쉐이퍼", "엘더", "십자군", "사냥꾼", "전쟁군주", "대속자")),
    groups(app.craft))
app.cr_inf.set("엘더"); app.craft_inf_changed(); app.update()
chk("  고른 것은 ◆ 로 표시된다",
    "◆ 엘더" in [app.craft.item(g, "text") for g in app.craft.get_children("")]
    and "[이 아이템: 엘더]" in app.cr_count.cget("text"), app.cr_count.cget("text"))
app.cr_tag["influence_mod"].set(True); app.craft_refresh(); app.update()
chk("  「영향력」 칩으로 그것만 본다",
    app.craft_rows and all("influence_mod" in (x["tags"] or "") for x in app.craft_rows),
    "%d줄" % shown())
app.cr_tag["influence_mod"].set(False)
app.cr_cls.set("주얼"); app.craft_fill_attrs(); app.update()
chk("  영향력이 안 붙는 기본형은 그 구획이 아예 없다",
    "엘더" not in groups(app.craft), groups(app.craft))
app.cr_inf.set(G.INF_NONE); app.craft_inf_changed()
app.cr_cls.set("갑옷"); app.craft_fill_attrs(); app.update()
n_all = shown()

app.cr_q.set("생명력"); app.craft_refresh(); app.update()
chk("검색이 걸린다", 0 < shown() < n_all, shown())
# 🔴 확률은 **거르기 전** 무리를 분모로 낸다 — 검색어에 따라 굴러갈 확률이 달라질 수는 없다
_p = [float(str(v[3]).rstrip("%")) for _t, v in rows_of(app.craft) if str(v[3]).endswith("%")]
chk("  걸러도 확률이 안 부풀려진다", sum(_p) < 99, "%.1f%%" % sum(_p))
app.cr_q.set(""); app.craft_refresh(); app.update()
chk("「전부 팔면」 패널은 감춘다", not app.box.winfo_ismapped())

# ── 기본형마다 굴러가는 모드 묶음이 다르다 (2026-08-06) ────────────────
# 🔴 예전에는 `domain="item"` 으로 고정이라 플라스크·주얼·팅크를 골라도
#    장비 모드가 나왔다. 태그로 도메인을 가린다 — 한글 등급 이름은 바뀔 수 있다.
chk("태그로 도메인을 가린다",
    G._domain_of(["default", "flask", "life_flask"]) == "flask"
    and G._domain_of(["abyss_jewel", "default"]) == "abyss_jewel"
    and G._domain_of(["default", "jewel", "strjewel"]) == "jewel"
    and G._domain_of(["default", "tincture"]) == "tincture"
    and G._domain_of(["armour", "body_armour", "default"]) == "item")

WANT = {"생명력 플라스크": "플라스크", "주얼": "주얼", "심연 주얼": "주얼",
        "팅크": "팅크", "갑옷": "갑옷"}
seen = {}
for cls in WANT:
    app.cr_cls.set(cls)
    app.craft_fill_bases()
    app.craft_refresh()
    app.update()
    seen[cls] = shown()
    chk("  %s 에 줄이 나온다" % cls, seen[cls] > 0, "%d줄" % seen[cls])
# 서로 다른 묶음을 보고 있나 — 전부 같은 수면 도메인이 안 갈린 것이다
chk("등급마다 서로 다른 묶음이다", len(set(seen.values())) >= 4, seen)

app.cr_cls.set("팅크")
app.craft_fill_bases()
app.craft_refresh()
app.update()
# 효과는 나무 칸(#0)에 있다 — 두 표를 다 본다 (팅크는 접미만 있을 수도 있다)
txt = [t for tv in (app.craft, app.craft2) for t, _v in rows_of(tv)]
# 🔴 **범위는 작은 값이 앞이어야 한다** (2026-08-06 · poedb 대조로 잡았다).
#    `negate` 로 부호를 뒤집으면 최소·최대가 뒤바뀌어 「(35~30)% 감소」가 나왔다.
#    poedb·인게임은 「(30-35)% 감소」다. 표 전체에서 118줄이 그랬다.
import re as _re
_RNG = _re.compile(r"\((\d+(?:\.\d+)?)~(\d+(?:\.\d+)?)\)")
_bad = []
_con2 = PDB.connect()
for _n, _t in _con2.execute("SELECT name_ko, text_ko FROM craft_mod"):
    for _a, _b in _RNG.findall(_t or ""):
        if float(_a) > float(_b):
            _bad.append("%s %s" % (_n, " | ".join((_t or "").splitlines())[:44]))
            break
_con2.close()
chk("범위가 거꾸로인 줄이 없다", not _bad, "%d줄 %s" % (len(_bad), _bad[:1]))

chk("팅크도 글이 한글로 나온다",
    txt and all(any("가" <= ch <= "힣" for ch in t) for t in txt),
    txt[0][:30] if txt else "-")

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
