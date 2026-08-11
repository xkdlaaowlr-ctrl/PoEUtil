# -*- coding: utf-8 -*-
"""제작 시뮬레이터 **5단계 — 나머지 갈래** (BJ장).

    에센스   정해진 모드 하나를 박고 나머지를 굴린다 (화석과 셈법이 다르다)
    작업대   굴리는 게 아니라 **골라 붙인다.** 아이템당 하나뿐
    장막     가려진 자리가 **자리를 차지한 채** 붙고, 개봉해서 셋 중 하나를 고른다
    분열     모드 하나를 **굳힌다** — 다시 굴려도 남고 소멸로도 안 지워진다

🔴 이 넷은 **굴려서 정하는 게 아니라 사람이 고르는** 갈래다. `apply(..., opt)` 로 받는다.
⚠ 임시 폴더 사본에서 돈다.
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
tmp = tempfile.mkdtemp(prefix="poe_s5_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_craft as C                                                   # noqa: E402
import poe_db as PDB                                                    # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


con = PDB.connect()
R = C.load_rules(con)
rng = random.Random(4242)


def mk(rar=C.NORMAL, en="Astral Plate"):
    return C.make_item(con, en, R, ilvl=100, rarity=rar)


pool = C.Pool(con, mk())

# ══ 에센스 ═══════════════════════════════════════════════════════════
print("── 에센스 ──")
es = PDB.essence_list(con, "갑옷")
chk("갑옷 에센스 목록", len(es) > 30, len(es))
chk("  에센스 하나에 모드 하나다", len({e["essence_en"] for e in es}) == len(es))
# 🔴 부위가 여럿인 등급은 **좁은 쪽이 이긴다** (한손 검 = 무기·근접 무기·한손 무기)
sw = PDB.essence_list(con, "한손 검")
chk("한손 검도 에센스 하나에 모드 하나", len({e["essence_en"] for e in sw}) == len(sw),
    len(sw))
rank = PDB.slot_rank(con)
chk("  좁은 부위가 이긴다 (한손 무기 < 근접 무기 < 무기)",
    rank["한손 무기"] < rank["근접 무기"] < rank["무기"],
    {k: rank[k] for k in ("한손 무기", "근접 무기", "무기")})

e = es[-1]
m = PDB.mod_row(con, e["mod_id"])
it = mk()
ok, why = C.apply("essence", it, pool, rng, {"mod": m})
chk("일반 아이템에도 쓴다 → 레어", ok and it.rarity == C.RARE, why or it.rarity)
chk("  🔴 고른 모드가 반드시 박힌다",
    any(x["id"] == m["id"] for x in it.mods()),
    "%s → %s" % (e["essence_ko"], (m["text_ko"] or "")[:30]))
chk("  나머지는 굴려서 4~6개", 4 <= it.n_affixes() <= 6, it.n_affixes())
chk("  같은 무리가 두 번 안 붙는다",
    len(it.families()) == len([f for x in it.mods()
                               for f in (x["families"] or "").split(",") if f]))
ok, why = C.apply("essence", it, pool, rng, None)
chk("  안 고르면 막는다", not ok and why == "no_essence", why)

# 여러 번 써도 늘 박힌다 (한 번 운이 좋았던 게 아닌지)
hit = 0
for _ in range(30):
    y = mk()
    if C.apply("essence", y, pool, rng, {"mod": m})[0] and \
            any(x["id"] == m["id"] for x in y.mods()):
        hit += 1
chk("  30번 다 박힌다", hit == 30, hit)

# ══ 작업대 ═══════════════════════════════════════════════════════════
print("── 작업대 ──")
br = [dict(r) for r in PDB.bench_recipes(con, "갑옷")]
chk("갑옷 작업대 제조법", len(br) > 50, len(br))
bm = PDB.mod_row(con, br[0]["mod_id"])
chk("  제조법이 craft_mod 로 이어진다", bm is not None and bm["gen"] in ("prefix", "suffix"),
    bm and bm["gen"])
it2 = mk(C.RARE)
ok, why = C.apply("bench", it2, pool, rng, {"mod": bm})
chk("빈 레어에 붙는다", ok and it2.n_affixes() == 1, why or it2.n_affixes())
chk("  crafted 로 남는다", len(it2.crafted) == 1)
ok, why = C.apply("bench", it2, pool, rng, {"mod": bm})
chk("  🔴 둘째는 막힌다 (아이템당 하나)", not ok and why == "already_crafted", why)
chk("  일반 아이템에는 못 쓴다",
    C.can("bench", mk()) == (False, "bad_rarity_normal"), C.can("bench", mk()))
# 자리가 없으면 못 붙인다
it3 = mk(C.RARE)
C.fill(pool, it3, rng, 3, 3)
ok, why = C.apply("bench", it3, pool, rng, {"mod": bm})
chk("  꽉 차면 막는다", not ok and why.startswith("no_open"), why)

# ══ 장막 ═════════════════════════════════════════════════════════════
print("── 장막 ──")
chk("가려진 풀이 있다", len(pool.veiled) > 5, len(pool.veiled))
it4 = mk(C.RARE)
C.fill(pool, it4, rng, 1, 1)
n0 = it4.n_affixes()
ok, why = C.apply("veiled", it4, pool, rng)
chk("장막 엑잘 → 가려진 자리가 하나 는다",
    ok and it4.veiled == 1 and it4.n_affixes() == n0 + 1, why or it4.n_affixes())
chk("  🔴 자리를 차지한다 (빈 칸이 아니다)",
    any(x["id"] == C.VEILED_ID for x in it4.mods()))
chk("  글은 비어 있다 (로직에 한글을 안 넣는다 · 화면이 채운다)",
    all(not x.get("text_ko") for x in it4.mods() if x["id"] == C.VEILED_ID))
ch = C.veiled_choices(pool, it4, rng)
chk("개봉 후보가 셋", len(ch) == 3, len(ch))
chk("  서로 다른 것이다", len({x["id"] for x in ch}) == len(ch))
ok, why = C.apply("unveil", it4, pool, rng, {"mod": ch[0]})
chk("개봉 → 고른 것으로 바뀐다",
    ok and it4.veiled == 0 and any(x["id"] == ch[0]["id"] for x in it4.mods()), why)
chk("  개수는 그대로", it4.n_affixes() == n0 + 1, it4.n_affixes())
chk("  이제 개봉 못 한다", C.can("unveil", it4) == (False, "no_veiled"),
    C.can("unveil", it4))

it5 = mk(C.RARE)
C.fill(pool, it5, rng, 2, 2)
ok, why = C.apply("veiledchaos", it5, pool, rng)
chk("장막의 카오스 오브 → 다시 굴리고 가려진 하나",
    ok and it5.veiled == 1 and 4 <= it5.n_affixes() <= 6,
    "%s %d개" % (why, it5.n_affixes()))

# ══ 분열 ═════════════════════════════════════════════════════════════
print("── 분열 ──")
it6 = mk(C.RARE)
C.fill(pool, it6, rng, 2, 2)
ok, why = C.apply("fracturing", it6, pool, rng)
chk("모드 하나가 굳는다", ok and len(it6.fractured) == 1, why or it6.fractured)
keep = set(it6.fractured)
for meth in ("chaos", "alchemy"):
    C.apply(meth, it6, pool, rng)
    chk("  🔴 %s 로 다시 굴려도 남는다" % meth,
        keep <= {x["id"] for x in it6.mods()},
        "%d개 · 굳은 것 %s" % (it6.n_affixes(), list(keep)[0][:28]))
    chk("    개수가 안 넘친다", it6.n_affixes() <= 6 and len(it6.prefixes) <= 3
        and len(it6.suffixes) <= 3, it6.n_affixes())
for _ in range(12):
    C.apply("annul", it6, pool, rng)
chk("  🔴 소멸로도 안 지워진다", keep <= {x["id"] for x in it6.mods()},
    [x["text_ko"][:20] for x in it6.mods()])
ok, why = C.apply("annul", it6, pool, rng)
chk("  지울 것이 없으면 그렇다고 한다", not ok and why == "nothing_to_annul", why)
C.apply("scour", it6, pool, rng)
chk("정제해도 굳은 것은 남는다", keep <= {x["id"] for x in it6.mods()},
    "%s %d개" % (it6.rarity, it6.n_affixes()))
chk("  그래서 일반으로 안 내려간다", it6.rarity != C.NORMAL, it6.rarity)
empty = mk(C.RARE)
ok, why = C.apply("fracturing", empty, pool, rng)
# 🔴 이제 **모드 4개** 조건에서 먼저 걸린다 (예전에는 굳힐 것이 없어서 걸렸다)
chk("빈 희귀에는 못 쓴다", not ok and why == "need_affixes_4", why)

# ══ 🔴 분열의 오브 전제조건 — **클라이언트 설명 글이 근거다** (2026-08-09) ═══════
# BC장부터 「저쪽 대로면 일반 아이템에도 된다 · 근거를 못 찾았다」로 남겨 둔 자리를
# 사용자가 인게임 툴팁을 찍어 줘서 확정했다. 설명 글에 다 있었다 —
#   「속성이 4개 이상인 희귀 아이템 1개의 무작위 속성 1개를 분열시켜 고정합니다.」
#   「… 영향을 받았거나 분열된 아이템에는 사용할 수 없습니다.」
print("── 분열의 오브 전제조건 (클라이언트 설명 글) ──")
chk("🔴 일반 아이템에는 못 쓴다 (예전에는 걸렸다)",
    C.can("fracturing", mk(C.NORMAL))[1] == "need_rarity_rare",
    C.can("fracturing", mk(C.NORMAL)))
for n, want in ((1, False), (3, False), (4, True), (5, True)):
    x = mk(C.RARE)
    C.fill_n(pool, x, rng, n)
    got = C.can("fracturing", x)
    chk("  모드 %d개 → %s" % (len(x.mods()), "된다" if want else "막힌다"),
        got[0] == want, got)
inf = mk(C.RARE)
C.fill_n(pool, inf, rng, 5)
inf.influences = ["shaper"]
chk("  영향을 받은 아이템에는 못 쓴다", C.can("fracturing", inf)[1] == "is_influenced",
    C.can("fracturing", inf))
fr = mk(C.RARE)
C.fill_n(pool, fr, rng, 5)
C.apply("fracturing", fr, pool, rng)
chk("  이미 분열된 아이템에는 못 쓴다", C.can("fracturing", fr)[1] == "is_fractured",
    C.can("fracturing", fr))
# ⚠ 클라이언트 설명 글은 **개수를 4로 못 박는다** — 3 에서 되면 규칙이 무너진 것이다
chk("  🔴 설명 글의 「4개 이상」이 그대로 지켜진다",
    C.METHODS["fracturing"].get("affixes") == 4
    and C.METHODS["fracturing"].get("rarity") == C.RARE,
    C.METHODS.get("fracturing"))

# 🔴 **엘드리치는 분열과 상관 없다** (2026-08-09 · 사용자 지적).
#    막고 있던 것은 craftofexile 뿐이었고, 클라이언트 `Directions` 는 영향력·분열만 적는다.
eld = mk(C.RARE)
C.fill_n(pool, eld, rng, 5)
eld.eldritch = {"exarch": 3, "eater": 2}
chk("🔴 엘드리치가 붙어 있어도 분열은 된다", C.can("fracturing", eld)[0],
    C.can("fracturing", eld))
chk("  규칙에서 eldritched 를 뺐다",
    "eldritched" not in C.METHODS["fracturing"].get("nots", []),
    C.METHODS["fracturing"].get("nots"))
# ⚠ **엘드리치는 접두·접미가 아니다** — 고정 속성이라 분열이 집을 수 있는 자리가 아니다
chk("  엘드리치는 접두·접미 목록에 안 섞인다",
    not [m for m in eld.mods() if m.get("id") in ("exarch", "eater")],
    len(eld.mods()))
_before = dict(eld.eldritch)
C.apply("fracturing", eld, pool, rng)
chk("  분열해도 엘드리치는 그대로다", eld.eldritch == _before, eld.eldritch)
chk("  굳은 것은 접두·접미 중 하나다",
    len(eld.fractured) == 1
    and list(eld.fractured)[0] in {m["id"] for m in eld.mods()},
    eld.fractured)
# 엘드리치 자리는 **엘드리치로만** 굴린다 — 딴 화폐가 건드리면 안 된다
for _m in ("chaos", "scour", "vaal"):
    _b = dict(eld.eldritch)
    C.apply(_m, eld, pool, rng)
    chk("  %s 로도 엘드리치는 안 바뀐다" % _m, eld.eldritch == _b, eld.eldritch)

# 🔴 **영향력 엑잘은 반대다 — 엘드리치를 막는 것이 맞다** (클라이언트 오류 문구가 근거).
#      `ItemErrorHasEldritchImplicit`
#      「작열의 총주교 속성 또는 세계 포식자 속성이 부여된 아이템에는 영향력을 추가할 수 없습니다.」
#    ⚠ 분열과 **반대 방향**이라 저쪽 표를 통째로 베끼면 둘을 못 가른다
eld2 = mk(C.RARE)
C.fill_n(pool, eld2, rng, 2)
chk("🔴 엘드리치가 없으면 영향력 엑잘이 된다", C.can("shaper", eld2)[0],
    C.can("shaper", eld2))
eld2.eldritch = {"exarch": 3}
chk("  🔴 엘드리치가 붙으면 영향력 엑잘은 막힌다 (분열과 반대다)",
    C.can("shaper", eld2)[1] == "is_eldritched", C.can("shaper", eld2))
chk("  여섯 개가 다 그렇다",
    all(C.can(i, eld2)[1] == "is_eldritched" for i in C.INFLUENCES),
    [(i, C.can(i, eld2)[1]) for i in C.INFLUENCES][:2])

# ── 🔴 로직에 한글이 안 섞였나 (5단계에서도) ───────────────────────────
src = io.open(os.path.join(tmp, "poe_craft.py"), encoding="utf-8").read()
code = "\n".join(ln.split("#")[0] for ln in src.splitlines())
code = code.replace('"""', "\x00").split("\x00")
code = "".join(code[::2])
han = sorted({ch for ch in code if "가" <= ch <= "힣"})
chk("🔴 코드(설명글 뺀)에 한글이 없다", not han, "".join(han[:20]))

# ══ 🔴 메타모드 다섯 (DX장 · craftofexile `/metamods` · 사용자 지시) ═══════
# 자료는 원래부터 `craft_mod`(domain='bench') 에 있었는데 **효과가 하나도 없었다.**
print("── 메타모드 (DX장) ──")


def _meta(mid):
    return dict(con.execute("SELECT * FROM craft_mod WHERE id=?", (mid,)).fetchone())


_LOCK_P = _meta("StrMasterItemGenerationCannotChangePrefixes")   # 접두 잠금 = 접미다
_LOCK_S = _meta("DexMasterItemGenerationCannotChangeSuffixes")   # 접미 잠금 = 접두다
_MULTI = _meta("StrIntMasterItemGenerationCanHaveMultipleCraftedMods")
_NOATK = _meta("IntMasterItemGenerationCannotRollAttackAffixes")
chk("다섯이 다 자료에 있다", len(C.METAMOD) == 5, sorted(set(C.METAMOD.values())))
# 🔴 **잠금은 반대쪽 자리를 먹는다** — 그래서 잠근 쪽을 굴려도 잠금 자신은 안 사라진다
chk("  「접두어 변경 불가」는 **접미**다", _LOCK_P["gen"] == C.SUFFIX, _LOCK_P["gen"])
chk("  「접미어 변경 불가」는 **접두**다", _LOCK_S["gen"] == C.PREFIX, _LOCK_S["gen"])


def _rare(en, pre=3, suf=2):
    _i = C.make_item(con, en, R, ilvl=100, rarity=C.RARE)
    _p = C.Pool(con, _i)
    for _ in range(pre):
        C.add_mod(_p, _i, rng, gen=C.PREFIX)
    for _ in range(suf):
        C.add_mod(_p, _i, rng, gen=C.SUFFIX)
    return _i, _p


# ① 접두 잠금 + 카오스 → 접두가 그대로 남는다
_i, _p = _rare("Vaal Regalia", 3, 2)
C.apply("bench", _i, _p, rng, {"mod": dict(_LOCK_P)})
chk("🔴 잠금이 붙는다", "lock_prefix" in C.metamods(_i), C.metamods(_i))
_b = [m.get("id") for m in _i.prefixes]
C.apply("chaos", _i, _p, rng)
_a = [m.get("id") for m in _i.prefixes]
chk("🔴 **접두 잠금 + 카오스 → 접두가 그대로다**", _a[:len(_b)] == _b,
    "%d → %d" % (len(_b), len(_a)))
chk("  ⚠ 잠금(접미) 자신은 카오스에 지워진다 (인게임도 매번 다시 건다)",
    "lock_prefix" not in C.metamods(_i), C.metamods(_i))
# ② 접미 잠금 + 카오스 → 접미가 그대로
_i, _p = _rare("Vaal Regalia", 2, 2)
C.apply("bench", _i, _p, rng, {"mod": dict(_LOCK_S)})
_b = [m.get("id") for m in _i.suffixes]
C.apply("chaos", _i, _p, rng)
chk("🔴 **접미 잠금 + 카오스 → 접미가 그대로다**",
    [m.get("id") for m in _i.suffixes][:len(_b)] == _b)
# ③ 다중 제작 — 작업대 모드가 셋까지
_i, _p = _rare("Vaal Regalia", 1, 0)
chk("작업대 모드는 기본 하나뿐이다", C.craft_cap(_i) == 1, C.craft_cap(_i))
C.apply("bench", _i, _p, rng, {"mod": dict(_MULTI)})
chk("🔴 **다중 제작을 걸면 셋까지다**", C.craft_cap(_i) == 3, C.craft_cap(_i))
chk("  그래서 작업대를 또 쓸 수 있다", C.can("bench", _i)[0], C.can("bench", _i))
# ④ 메타모드가 있으면 화석·에센스를 못 쓴다
_i, _p = _rare("Vaal Regalia", 2, 1)
C.apply("bench", _i, _p, rng, {"mod": dict(_NOATK)})
chk("🔴 **메타모드가 붙으면 화석·에센스가 막힌다**",
    C.can("fossil", _i)[1] == "metamod_blocks"
    and C.can("essence", _i)[1] == "metamod_blocks",
    (C.can("fossil", _i), C.can("essence", _i)))
# ⑤ 「공격 속성 부여 불가」 — 새로 안 굴러가고, 소멸로도 안 지워진다
_i, _p = _rare("Vaal Axe", 3, 2)
C.apply("bench", _i, _p, rng, {"mod": dict(_NOATK)})
chk("🔴 **공격 태그가 후보에서 빠진다**",
    not any("attack" in (m.get("tags") or "") for m in _p.candidates(_i, C.PREFIX)),
    len(_p.candidates(_i, C.PREFIX)))
_gone = _tries = 0
for _s in range(60):
    _c = C.clone(_i)
    _c.crafted = list(_i.crafted)
    _bset = {m.get("id") for m in _c.mods() if "attack" in (m.get("tags") or "")}
    if not _bset:
        continue
    _tries += 1
    C.apply("annul", _c, _p, random.Random(_s))
    if _bset - {m.get("id") for m in _c.mods() if "attack" in (m.get("tags") or "")}:
        _gone += 1
chk("🔴 **소멸이 공격 모드를 지킨다** (저쪽 표의 「Protects attack mods from removal」)",
    _tries > 0 and _gone == 0, "공격 모드가 있던 %d판 중 지워진 판 %d" % (_tries, _gone))

# ══ 🔴 수확 「〈태그〉 재련」 열일곱 (DY장 · 사용자 지시) ═══════════════════
# BJ장에 「수확은 자료가 **산문**이라 굴리려면 지어내야 한다」고 적고 잠가 뒀는데,
# 74줄을 갈라 보니 **열일곱은 산문이 아니었다** —
#   「희귀 아이템을 재련해 **화염** 속성을 포함하는 무작위 신규 속성 부여」
#   = 태그 하나가 보장되는 카오스 오브. 태그는 `craft_mod.tags` 에 처음부터 다 있었다.
print("── 수확 「〈태그〉 재련」 (DY장) ──")
_hv = con.execute("SELECT COUNT(*) FROM harvest_craft WHERE tag IS NOT NULL").fetchone()[0]
_all = con.execute("SELECT COUNT(*) FROM harvest_craft").fetchone()[0]
chk("자료에 태그가 붙었다 (열일곱)", _hv == 17, "%d / %d" % (_hv, _all))
chk("  나머지는 그대로 잠겨 있다 (퀄리티 인챈트·중첩 화폐 …)", _all - _hv == 57,
    _all - _hv)
chk("  `harvest` 가 만들어져 있다", "harvest" in C.IMPLEMENTED)
# 🔴 태그 id 가 **화면의 태그 칩과 같은 것**이어야 한다 — 다르면 「화염 재련」이
#    화염 칩과 딴 것을 가리킨다
_chip = {t for t, _ko in G.CRAFT_TAGS} if "G" in dir() else None
_tags = {r[0] for r in con.execute("SELECT DISTINCT tag FROM harvest_craft"
                                   " WHERE tag IS NOT NULL")}
_bad = [t for t in _tags if not con.execute(
    "SELECT 1 FROM craft_mod WHERE ','||tags||',' LIKE ? LIMIT 1",
    ("%," + t + ",%",)).fetchone()]
chk("  태그마다 굴러갈 모드가 실제로 있다", not _bad, _bad)

_i, _p = _rare("Vaal Regalia", 3, 2)
for _tag in ("fire", "life", "defences"):
    _ok = 0
    for _s in range(30):
        _c = C.clone(_i)
        _r, _w = C.apply("harvest", _c, _p, random.Random(_s), {"tag": _tag})
        if _r and any(_tag in [t.strip() for t in (m.get("tags") or "").split(",")]
                      for m in _c.mods()):
            _ok += 1
    chk("🔴 「%s 재련」이 그 태그를 **반드시** 붙인다" % _tag, _ok == 30, "%d / 30" % _ok)
# 🔴 **그 태그로 굴러갈 것이 없으면 막는다** — 그냥 카오스가 되면 거짓말이다
_r, _w = C.apply("harvest", C.clone(_i), _p, rng, {"tag": "minion"})
chk("🔴 그 기본형에 없는 갈래는 **막는다** (조용히 카오스가 되지 않는다)",
    not _r and _w == "no_mod_with_tag", (_r, _w))
chk("  갈래를 안 주면 막는다",
    C.apply("harvest", C.clone(_i), _p, rng, {})[1] == "no_harvest_tag")
chk("  일반 아이템에는 못 쓴다 (희귀를 재련하는 것이다)",
    C.can("harvest", C.make_item(con, "Vaal Regalia", R, ilvl=100))[1]
    == "need_rarity_rare")

# ══ 🔴 수확 「저항·피해 맞바꾸기」 열둘 (ED장 · 사용자 지시) ════════════════
print()
print("── 수확 저항·피해 맞바꾸기 (ED장) ──")
_hc = [dict(r) for r in con.execute(
    "SELECT text_ko, swap_from, swap_to, swap_kind FROM harvest_craft"
    " WHERE swap_from IS NOT NULL ORDER BY rowid")]
chk("자료에 맞바꾸기가 열둘이다", len(_hc) == 12, len(_hc))
chk("  저항 여섯 · 피해 여섯",
    sum(1 for r in _hc if r["swap_kind"] == "res") == 6
    and sum(1 for r in _hc if r["swap_kind"] == "damage") == 6,
    [r["swap_kind"] for r in _hc])
# ⚠ DY장은 이것을 6 으로 세어 뒀다 — 원소 셋의 순서쌍 여섯 × 저항·피해 두 벌 = 12 다
chk("  원소 순서쌍이 여섯 갈래 다 있다",
    len(set((r["swap_from"], r["swap_to"]) for r in _hc)) == 6,
    sorted(set((r["swap_from"], r["swap_to"]) for r in _hc)))
chk("  자기 자신으로 바꾸는 줄은 없다",
    not [r for r in _hc if r["swap_from"] == r["swap_to"]])

_ring = C.make_item(con, "Two-Stone Ring", R, ilvl=84, rarity=C.RARE)
_pool = C.Pool(con, _ring)
_rng = random.Random(11)
# 냉기 저항이 붙은 아이템을 하나 만든다
# ⚠ **화염 저항이 이미 붙은 것은 안 된다** — 같은 무리라 바꿀 수가 없다
#   (그것이 맞는 동작이라 아래에서 따로 검사한다). 여기서는 바뀌는 자리를 본다
_it = None
for _ in range(800):
    x = C.make_item(con, "Two-Stone Ring", R, ilvl=84, rarity=C.RARE)
    C.fill_n(_pool, x, _rng, 6)
    if C.swap_sources(x, "cold", "res") and not C.swap_sources(x, "fire", "res"):
        _it = x
        break
chk("냉기 저항만 붙은 아이템을 만들었다", _it is not None)
if _it is not None:
    _before = [(m.get("family"), m.get("tier")) for m in _it.mods()]
    _src = C.swap_sources(_it, "cold", "res")[0]
    _t = _src.get("tier")
    ok, why = C.apply("harvest_swap", _it, _pool, _rng,
                      opt={"from": "cold", "to": "fire", "kind": "res"})
    _after = [(m.get("family"), m.get("tier")) for m in _it.mods()]
    chk("  냉기 저항 → 화염 저항으로 바뀐다", ok, why)
    chk("  🔴 등급(tier)이 그대로다 (「비슷한 등급」)",
        ("FireResistance", _t) in _after, "%s → %s" % (_t, _after))
    chk("  냉기 저항은 없어졌다", not [f for f, _x in _after if f == "ColdResistance"])
    chk("  🔴 모드 개수가 그대로다 (재련이 아니라 한 자리만 바꾼다)",
        len(_before) == len(_after), "%d → %d" % (len(_before), len(_after)))
    chk("  나머지 모드는 그대로다",
        sorted(x for x in _before if x[0] != "ColdResistance")
        == sorted(x for x in _after if x[0] != "FireResistance"))

# 🔴 **바꿔 넣을 쪽이 이미 붙어 있으면 막는다** — 화염 저항이 둘일 수는 없다 (같은 무리).
#    ⚠ 막을 때 **원본을 되돌려 놔야** 한다. 안 그러면 냉기 저항이 조용히 사라진다
_both = None
for _ in range(800):
    x = C.make_item(con, "Two-Stone Ring", R, ilvl=84, rarity=C.RARE)
    C.fill_n(_pool, x, _rng, 6)
    if C.swap_sources(x, "cold", "res") and C.swap_sources(x, "fire", "res"):
        _both = x
        break
chk("냉기·화염 저항이 둘 다 붙은 아이템을 만들었다", _both is not None)
if _both is not None:
    _n0 = len(_both.mods())
    ok, why = C.apply("harvest_swap", _both, _pool, _rng,
                      opt={"from": "cold", "to": "fire", "kind": "res"})
    chk("  둘 다 있으면 막는다 (같은 무리)", (ok, why) == (False, "same_family"), why)
    chk("  🔴 막을 때 원본을 되돌려 놓는다 (조용히 사라지지 않는다)",
        len(_both.mods()) == _n0 and C.swap_sources(_both, "cold", "res"),
        "%d → %d" % (_n0, len(_both.mods())))

# 🔴 바꿀 것이 없으면 **막는다** — 조용히 아무 일도 안 하면 안 된다
_empty = C.make_item(con, "Two-Stone Ring", R, ilvl=84, rarity=C.RARE)
chk("바꿀 속성이 없으면 막는다",
    C.apply("harvest_swap", _empty, _pool, _rng,
            opt={"from": "cold", "to": "fire", "kind": "res"}) == (False, "no_swap_source"),
    C.apply("harvest_swap", _empty, _pool, _rng,
            opt={"from": "cold", "to": "fire", "kind": "res"}))
chk("  원소를 안 주면 막는다",
    C.apply("harvest_swap", _empty, _pool, _rng, opt={})[1] == "no_harvest_swap")
chk("  같은 원소로는 못 바꾼다",
    C.apply("harvest_swap", _empty, _pool, _rng,
            opt={"from": "fire", "to": "fire", "kind": "res"})[1] == "no_harvest_swap")
chk("  일반 아이템에는 못 쓴다",
    C.can("harvest_swap", C.make_item(con, "Vaal Regalia", R, ilvl=100))[1]
    == "need_rarity_rare")
chk("  잠긴 방법이 아니다 (IMPLEMENTED 에 있다)", "harvest_swap" in C.IMPLEMENTED)

con.close()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
