# -*- coding: utf-8 -*-
"""제작 시뮬레이터 1단계 — 아이템 상태 모형과 「무엇을 쓸 수 있나」 판정.

🔴 이 검사는 **로직에 한글이 안 섞였는지**까지 본다 (사용자 지시).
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
tmp = tempfile.mkdtemp(prefix="poe_sim_")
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
    print("  %-52s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


con = PDB.connect()
R = C.load_rules(con)

# ── 규칙 표가 들어왔나 ─────────────────────────────────────────────────
chk("희귀도 규칙 넷", sorted(R.rarity) == ["magic", "normal", "rare", "unique"], sorted(R.rarity))
chk("  레어는 접두 3 · 접미 3", R.rarity["rare"] == {"prefix": 3, "suffix": 3, "mods": 6})
chk("  매직은 1 · 1", R.rarity["magic"]["prefix"] == 1 and R.rarity["magic"]["suffix"] == 1)
chk("  일반은 0", R.rarity["normal"]["prefix"] == 0)
chk("등급 규칙이 100개 넘는다", len(R.cls) > 90, len(R.cls))

# 🔴 **한도는 둘 중 작은 쪽** — 레어 주얼은 3 이 아니라 2 다
# ⚠ 등급 id 는 공백이 든 「Body Armour」다 — 붙여 쓰면 **없는 열쇠**라 한도가 안 걸린다
chk("등급 id 가 실재한다", "Body Armour" in R.cls and "BodyArmour" not in R.cls)
chk("레어 갑옷 접두 3", R.cap("Body Armour", C.RARE, C.PREFIX) == 3,
    R.cap("Body Armour", C.RARE, C.PREFIX))
chk("레어 주얼 접두 **2** (희귀도 3 · 등급 2 중 작은 쪽)",
    R.cap("Jewel", C.RARE, C.PREFIX) == 2, R.cap("Jewel", C.RARE, C.PREFIX))
chk("매직 주얼 접두 1", R.cap("Jewel", C.MAGIC, C.PREFIX) == 1)
chk("매직 플라스크 접두 1", R.cap("LifeFlask", C.MAGIC, C.PREFIX) == 1)

# ── 아이템 만들기 ──────────────────────────────────────────────────────
it = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.NORMAL)
chk("기본형으로 아이템을 만든다", it is not None and it.cls_en != "",
    it and "%s / %s" % (it.base["ko"], it.cls_en))
chk("  태그가 딸려온다", "body_armour" in it.tags, it.tags[:4])
chk("  일반은 빈 자리가 0", it.open_slots(C.PREFIX) == 0 and not it.has_open())

it.rarity = C.RARE
chk("레어로 바꾸면 접두 3 자리", it.open_slots(C.PREFIX) == 3)

# ── 같은 무리는 하나만 ─────────────────────────────────────────────────
con.row_factory = __import__("sqlite3").Row
life = [dict(r) for r in con.execute(
    "SELECT * FROM craft_mod WHERE domain='item' AND gen='prefix'"
    " AND families='IncreasedLife' ORDER BY ilvl DESC LIMIT 2")]
chk("생명력 접두를 둘 뽑았다", len(life) == 2 and life[0]["families"] == "IncreasedLife")
chk("  빈 아이템에는 붙는다", it.can_take(life[0]))
it.prefixes.append(life[0])
chk("  🔴 같은 무리 둘째는 **못 붙는다**", not it.can_take(life[1]),
    life[1]["families"])
es = dict(con.execute(
    "SELECT * FROM craft_mod WHERE domain='item' AND gen='prefix'"
    " AND families='IncreasedEnergyShield' LIMIT 1").fetchone())
chk("  다른 무리는 붙는다", it.can_take(es), es["families"])
it.prefixes += [es, dict(con.execute(
    "SELECT * FROM craft_mod WHERE domain='item' AND gen='prefix'"
    " AND families='BaseLocalDefences' LIMIT 1").fetchone())]
chk("  접두가 3이면 자리가 없다", it.open_slots(C.PREFIX) == 0 and it.has_open(C.SUFFIX))

# ── 무엇을 쓸 수 있나 ──────────────────────────────────────────────────
n = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.NORMAL)
ok, why = C.can("transmute", n)
chk("일반에 변질(transmute) 된다", ok, why)
chk("  일반에 변화(alteration) 안 된다", C.can("alteration", n) == (False, "need_rarity_magic"),
    C.can("alteration", n))
chk("  일반에 소각(scour) 안 된다", C.can("scour", n)[1] == "bad_rarity_normal")

mg = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.MAGIC)
chk("매직에 증강(augmentation) 된다 — 빈 자리가 있으니", C.can("augmentation", mg)[0])
mg.prefixes.append(life[0])
mg.suffixes.append(dict(con.execute(
    "SELECT * FROM craft_mod WHERE domain='item' AND gen='suffix' LIMIT 1").fetchone()))
chk("  꽉 찬 매직에는 증강 안 된다", C.can("augmentation", mg) == (False, "no_open_any"),
    C.can("augmentation", mg))
chk("  매직에 왕의 오브(regal) 된다", C.can("regal", mg)[0])

rare = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.RARE)
chk("빈 레어에 엑잘 된다", C.can("exalted", rare)[0])
chk("  빈 레어에 소멸(annul) 안 된다 (붙은 게 없다)",
    C.can("annul", rare) == (False, "need_affixes_1"), C.can("annul", rare))

# ── 영향력 엑잘 ────────────────────────────────────────────────────────
chk("레어 ilvl100 갑옷에 엘더 엑잘 된다", C.can("elder", rare)[0], C.can("elder", rare))
low = C.make_item(con, "Full Chainmail", R, ilvl=67, rarity=C.RARE)
chk("  ilvl 67 이면 안 된다", C.can("elder", low) == (False, "need_ilvl_68"), C.can("elder", low))
rare.influences.append("shaper")
chk("  이미 영향력이 있으면 안 된다", C.can("elder", rare) == (False, "is_influenced"),
    C.can("elder", rare))
chk("  대신 각성자의 오브(woke)가 된다", C.can("woke", rare)[0])
# 🔴 지배의 오브는 **영향력이 있는 것만으로는 안 된다** (CX장) — 클라이언트 설명 글이
#    「영향을 **받은 속성이 2개 이상 부여된** 아이템」이라고 못 박고 있다.
#    (craftofexile 은 `influenced:true` 하나뿐이라 여기서 갈린다 — 클라이언트가 더 자세하다)
chk("  ⛔ 지배의 오브는 **영향받은 속성이 둘**이어야 한다 (영향력만 있어서는 안 된다)",
    C.can("maven", rare) == (False, "need_inf_affixes_2"), C.can("maven", rare))

# 주얼은 영향력이 안 붙는다 (클라이언트 깃발)
jw = C.make_item(con, "Cobalt Jewel", R, ilvl=100, rarity=C.RARE)
chk("주얼에는 영향력 엑잘이 안 된다",
    jw is not None and C.can("elder", jw) == (False, "class_cannot_influence"),
    jw and C.can("elder", jw))
chk("  주얼은 레어라도 접두 2 자리", jw.open_slots(C.PREFIX) == 2, jw.open_slots(C.PREFIX))

# ── 축복의 오브는 **굴릴 암시가 있어야** ────────────────────────────────
ring = C.make_item(con, "Coral Ring", R, ilvl=100, rarity=C.RARE)
chk("산호 반지는 암시에 범위가 있다 → 축복 된다",
    ring is not None and ring.rollable_implicits() and C.can("blessed", ring)[0],
    ring and ring.implicits)
chk("  갑옷은 암시가 없어 축복 안 된다",
    C.can("blessed", rare) == (False, "no_rollable_implicits"), rare.implicits)

# ── 타락하면 대부분 막힌다 ─────────────────────────────────────────────
cor = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.RARE)
cor.corrupted = True
chk("타락한 아이템에는 엑잘이 안 된다", C.can("exalted", cor) == (False, "corrupted"))
chk("  타락 자체는 등급 깃발을 본다", C.can("vaal", rare)[0])

# ── 쓸 수 있는 것 목록 ─────────────────────────────────────────────────
u = C.usable(C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.NORMAL))
# ⚠ `fracturing` 이 섞여 있는 것은 **일부러 그대로 둔 것**이다. craftofexile 의 전제조건에
#   희귀도·모드 개수 조건이 없다(`flags=[is_rare]` 와 「영향력·균열·엘드리치 아님」뿐).
#   게임에서는 붙은 모드가 있어야 할 텐데 근거를 못 찾았다 → 손으로 확인할 것 (개발기록).
#   지어내서 조건을 더하지 않는다.
# 🔴 `fossil`(공명기)은 **여기 없다** — 희귀 아이템에만 쓰기 때문이다 (DA장).
#   인게임에서 일반 아이템에 대 보면 「희귀 아이템이 아닙니다.」가 뜬다 (사용자 확인) ·
#   클라이언트·poedb·poewiki·maxroll 도 다 「희귀 아이템을 재련」이라고 적는다.
#   ⚠ 그래도 **화석을 담았나는 `can()` 이 못 본다** (`can` 은 아이템만 받는다) —
#     그 자리는 `apply()` 의 `no_fossil` 과 창의 「소켓을 다 채워야」가 막는다.
# ⚠ `catalyst`(촉매)도 같은 자리다 — 「반지·목걸이·허리띠에만」은 **태그**를 봐야 알고
#   `can()` 은 등급 깃발만 본다. `apply()` 가 `catalyst_needs_jewellery` 로 막는다 (BP장)
# 🔴 **`fracturing` 이 여기서 빠졌다** (2026-08-09) — 클라이언트 설명 글로 전제조건을
#    확정했기 때문이다. 「**속성이 4개 이상**인 **희귀** 아이템 …」이라 일반에는 못 쓴다.
#    예전에는 희귀도도 개수도 안 봐서 **빈 일반 아이템에도 걸렸다.**
chk("일반 갑옷에 쓸 수 있는 것",
    u == ["alchemy", "catalyst", "essence", "transmute", "vaal"], u)
chk("  🔴 분열의 오브는 일반에 안 뜬다 (속성 4개 이상인 희귀만)",
    "fracturing" not in u, u)
ur = C.usable(C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.RARE))
chk("  🔴 공명기는 **희귀**에서만 나온다 (인게임 · DA장)",
    "fossil" in ur and "fossil" not in u, ur)

# ══ 🔴 유니크에는 값 굴리기·타락만 된다 (2026-08-09 · 사용자 지적) ═══════════
# 「유니크의 경우 바알, 디바인 빼고는 안 돈다」 — 예전에는 **통째로** 막고 있었다.
# 근거는 화폐마다 제 툴팁이다 (신성한 오브 「마법, 희귀, **고유** 아이템을 …」).
uq = C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=C.UNIQUE)
chk("🔴 유니크에 바알 오브는 된다", C.can("vaal", uq)[0], C.can("vaal", uq))
# ⚠ 축복의 오브는 **유니크라서** 막히면 안 된다 — 굴릴 고정 속성이 없어서 막히는 것은
#   기본형 사정이라 맞다 (전신 사슬 갑옷에는 값 있는 고정 속성이 없다)
chk("  축복의 오브는 「유니크」로는 안 막힌다", C.can("blessed", uq)[1] != "unique",
    C.can("blessed", uq))
chk("  🔴 접두·접미를 건드리는 것은 다 막힌다",
    all(not C.can(m, uq)[0] for m in
        ("chaos", "exalted", "scour", "alchemy", "annul", "regal", "alteration",
         "essence", "fossil", "bench", "harvest", "fracturing")),
    [m for m in ("chaos", "exalted", "scour", "annul", "essence", "fossil")
     if C.can(m, uq)[0]])
chk("  정제의 오브는 「유니크」라고 까닭을 댄다", C.can("scour", uq)[1] == "unique",
    C.can("scour", uq))
# ⚠ 바알을 바르면 유니크도 굳는다 — 그때는 값 굴리기까지 다 막힌다
uq.corrupted = True
chk("  타락한 뒤에는 바알도 축복도 막힌다",
    C.can("vaal", uq)[1] == "corrupted" and C.can("blessed", uq)[1] == "corrupted",
    (C.can("vaal", uq), C.can("blessed", uq)))
# ⛔ 기회의 오브는 **아직 없다** — 매직/레어/유니크로 갈리는 **확률이 자료에 없어서**다
chk("⛔ 기회의 오브는 아직 안 만들었다 (확률이 자료에 없다)",
    "chance" not in C.METHODS and "chance" not in C.IMPLEMENTED)

# ══ 2단계 — 실제로 굴린다 ═════════════════════════════════════════════
import random                                                           # noqa: E402

chk("모드 개수 분포의 합이 1", all(abs(sum(w for _p, _s, w in v) - 1) < 1e-9
                                for v in C.AFFIX_COUNT.values()),
    {k: round(sum(w for _p, _s, w in v), 4) for k, v in C.AFFIX_COUNT.items()})
chk("  장비 레어는 4개 65% · 5개 25% · 6개 10%",
    abs(sum(w for p, s, w in C.AFFIX_COUNT[3] if p + s == 4) - 0.65) < 1e-9
    and abs(sum(w for p, s, w in C.AFFIX_COUNT[3] if p + s == 6) - 0.10) < 1e-9)

rng = random.Random(12345)
mk = lambda r=C.NORMAL: C.make_item(con, "Full Chainmail", R, ilvl=100, rarity=r)
pool = C.Pool(con, mk())
chk("모드 풀을 만든다", len(pool.by_gen[C.PREFIX]) > 40 and len(pool.by_gen[C.SUFFIX]) > 40,
    "접두 %d · 접미 %d" % (len(pool.by_gen[C.PREFIX]), len(pool.by_gen[C.SUFFIX])))

x = mk()
ok, why = C.apply("transmute", x, pool, rng)
chk("변질 → 매직이 되고 모드가 1~2개", ok and x.rarity == C.MAGIC and 1 <= x.n_affixes() <= 2,
    "%s %d개" % (x.rarity, x.n_affixes()))
ok, _ = C.apply("regal", x, pool, rng)
chk("  왕의 오브 → 레어", ok and x.rarity == C.RARE, "%s %d개" % (x.rarity, x.n_affixes()))

y = mk()
C.apply("alchemy", y, pool, rng)
chk("연금술 → 레어 4~6개", y.rarity == C.RARE and 4 <= y.n_affixes() <= 6, y.n_affixes())
chk("  🔴 같은 무리가 두 번 안 붙는다",
    len(y.families()) == len([f for m in y.mods() for f in (m["families"] or "").split(",") if f]),
    sorted(y.families()))
chk("  한도를 안 넘는다", len(y.prefixes) <= 3 and len(y.suffixes) <= 3)

C.apply("scour", y, pool, rng)
chk("소각 → 일반·모드 0", y.rarity == C.NORMAL and y.n_affixes() == 0)

z = mk(C.RARE)
C.fill(pool, z, rng, 2, 2)
before = z.n_affixes()
C.apply("annul", z, pool, rng)
chk("소멸 → 하나 줄어든다", z.n_affixes() == before - 1, "%d → %d" % (before, z.n_affixes()))

# 100번 굴려 개수 분포가 표와 비슷한가 (씨앗 고정이라 값이 흔들리지 않는다)
cnt = {}
r2 = random.Random(7)
for _ in range(400):
    w = mk()
    C.apply("alchemy", w, pool, r2)
    cnt[w.n_affixes()] = cnt.get(w.n_affixes(), 0) + 1
chk("연금술 400번 — 4개가 가장 흔하다", max(cnt, key=cnt.get) == 4, cnt)

# ══ 3단계 — 확률 ══════════════════════════════════════════════════════
life_want = lambda m: (m.get("families") or "") == "IncreasedLife"
e = mk(C.RARE)
p1 = C.chance_add(pool, e, life_want, C.PREFIX)
chk("빈 레어에 엑잘로 생명력 접두가 나올 확률", 0 < p1 < 1, "%.4f" % p1)
e.prefixes.append(life[0])
p2 = C.chance_add(pool, e, life_want, C.PREFIX)
chk("  이미 붙어 있으면 0 (같은 무리)", p2 == 0.0, p2)

# 굴려 센 값과 계산한 값이 맞나 — 시뮬레이터의 뼈대가 맞는지 보는 검사다
e2 = mk(C.RARE)
calc = C.chance_add(pool, e2, life_want, C.PREFIX)
sim = C.simulate("exalted", e2, pool,
                 lambda it: any(life_want(m) for m in it.prefixes),
                 n=3000, rng=random.Random(99),
                 copy_item=lambda: mk(C.RARE))
chk("🔴 계산한 확률과 굴려 센 값이 맞는다 (접두·접미 반반이라 절반)",
    abs(sim - calc / 2.0) < 0.02, "계산 %.4f(접두만) · 굴림 %.4f" % (calc, sim))

# ── 🔴 영향력 엑잘은 **그 영향력 풀에서만** 뽑는다 (BX장) ──────────────
# craftofexile 과 맞대 보다가 잡은 결함이다. 예전에는 `add_mod(pool, item, rng)` 로
# **풀 전체**에서 뽑아서 쉐이퍼 엑잘 500번 중 454번(90.8%)이 **기본 풀 모드**였다.
# 저쪽 `m=shaper` 는 「All modifiers 8줄 / 3,000」— 쉐이퍼 풀만 준다.
print("── 영향력 엑잘 ──")
it0 = C.make_item(con, "Sadist Garb", R)
ipool = C.Pool(con, it0, influence="shaper")
ids = ipool.influence_ids("shaper")
chk("쉐이퍼 모드만 골라낸다", 0 < len(ids) < len(ipool.mods),
    "%d / 풀 %d" % (len(ids), len(ipool.mods)))
w = sum(m["weight"] for m in ipool.candidates(it0, C.PREFIX, ids))
chk("🔴 쉐이퍼 접두 풀 무게가 저쪽과 같다 (3,000)", w == 3000, w)
seen = {"inf": 0, "base": 0}
r9 = random.Random(7)
for _ in range(300):
    it = C.make_item(con, "Sadist Garb", R)
    it.rarity = C.RARE
    ok, _why = C.apply("shaper", it, ipool, r9)
    if not ok:
        continue
    m = (it.prefixes + it.suffixes)[-1]
    seen["inf" if m["id"] in ids else "base"] += 1
chk("🔴 300번 다 쉐이퍼 풀에서 나온다 (기본 풀이 하나도 안 섞인다)",
    seen["base"] == 0 and seen["inf"] > 250, seen)
# 그 영향력 모드가 아예 없는 기본형이면 **못 굴린다** (조용히 기본 풀을 주면 안 된다)
it2 = C.make_item(con, "Sadist Garb", R)
it2.rarity = C.RARE
ok, why = C.apply("shaper", it2, C.Pool(con, it2), r9)
chk("영향력 풀이 없으면 못 굴린다", not ok and why == "pool_without_shaper", why)

# ── 🔴 에센스 · 화석 여럿 — craftofexile 과 **숫자로** 맞춘다 (BY장) ───
# BX장에서 「숫자로 맞춰 본 것은 넷뿐」이라 적어 둔 나머지를 굴려서 맞춘 것이다.
# 저쪽 값은 우주의 판금 갑옷(`b=45&bi=7492`) 화면에서 그대로 읽어 적었다.
print("── 에센스 · 화석 여럿 ──")
ap = C.make_item(con, "Astral Plate", R, ilvl=100)
apool = C.Pool(con, ap)
_tot = lambda ms: (len(ms), sum(m["weight"] for m in ms))
chk("우주의 판금 갑옷 기본 접두 풀이 저쪽과 같다 (46줄 / 45,500)",
    _tot(apool.by_gen[C.PREFIX]) == (46, 45500), _tot(apool.by_gen[C.PREFIX]))

# 🔴 **에센스는 보장 모드의 무리를 풀에서 뺀다** — 탐욕(생명력 13줄/13,000)을 걸면
#    46/45,500 이 **33/32,500** 이 된다. 저쪽 `m=essence&e=1233` 의 값이다.
ess = [x for x in PDB.essence_list(con, "갑옷")
       if x["essence_ko"] == "귀를 찢는 탐욕의 에센스"]
chk("  🔴 갑옷에 탐욕 에센스가 있다 (없어서 이 대조를 못 하고 있었다)", len(ess) == 1,
    "%d개" % len(ess))
emod = PDB.mod_row(con, ess[0]["mod_id"]) if ess else None
ei = C.make_item(con, "Astral Plate", R, ilvl=100)
ei.rarity = C.RARE
C._put(ei, emod)
chk("  🔴 보장 모드를 박으면 남는 접두 풀이 저쪽과 같다 (33줄 / 32,500)",
    _tot(apool.candidates(ei, C.PREFIX)) == (33, 32500),
    _tot(apool.candidates(ei, C.PREFIX)))
r10 = random.Random(11)
guar = dup = 0
for _ in range(400):
    x = C.make_item(con, "Astral Plate", R, ilvl=100)
    ok, _why = C.apply("essence", x, apool, r10, {"mod": emod})
    if not ok:
        continue
    if any(m["id"] == emod["id"] for m in x.mods()):
        guar += 1
    if sum(1 for m in x.mods() if (m["families"] or "") == "IncreasedLife") > 1:
        dup += 1
chk("  400번 다 보장 모드가 붙고 같은 무리가 두 번 안 붙는다", guar == 400 and dup == 0,
    "보장 %d · 무리 중복 %d" % (guar, dup))
# 🔴 에센스는 **매직에 못 쓴다** (저쪽 `cannot:{rarity:"magic"}`) ·
#    화석은 **희귀에만** 쓴다 (DA장 · 인게임) — 이유 코드가 서로 다르다
emg = C.make_item(con, "Astral Plate", R, ilvl=100, rarity=C.MAGIC)
chk("  🔴 매직에는 에센스도 화석도 못 쓴다",
    C.can("essence", emg)[1] == "bad_rarity_magic"
    and C.can("fossil", emg)[1] == "need_rarity_rare",
    (C.can("essence", emg)[1], C.can("fossil", emg)[1]))

# 🔴 **화석 여럿은 더한다 — 곱하지 않는다** (저쪽 `&l=a` 가 기본 · `l=m` 이 곱셈).
#    분광(elemental ×6) + 차디찬(cold ×10) → 냉기 저항은 **×16** 이지 ×60 이 아니다.
#    저쪽 접미 합계 **55줄 / 210,200** (l=m 이면 562,200 = 예전 우리 값이었다).
_fos = {f["ko"]: f for f in PDB.fossils(con)}
two = [_fos["분광 화석"], _fos["차디찬 화석"]]
fpool = C.Pool(con, ap, fossils=two)
chk("🔴 화석 둘을 걸면 접미 풀이 저쪽과 같다 (55줄 / 210,200 · 덧셈)",
    _tot(fpool.by_gen[C.SUFFIX]) == (55, 210200), _tot(fpool.by_gen[C.SUFFIX]))
_cold = sum(m["weight"] for m in fpool.by_gen[C.SUFFIX]
            if (m["families"] or "") == "ColdResistance")
chk("  냉기 저항이 ×16 이다 (6+10) — ×60 이면 곱셈으로 돌아간 것이다", _cold == 128000, _cold)
chk("  차디찬 화석이 막은 화염 저항은 사라진다",
    not [m for m in fpool.by_gen[C.SUFFIX] if (m["families"] or "") == "FireResistance"])
chk("  기본값은 저쪽 기본값과 같다 (덧셈)", C.FOSSIL_MODE == "a", C.FOSSIL_MODE)
mpool = C.Pool(con, ap, fossils=two, fos_mode="m")
chk("  곱셈으로 부르면 저쪽 l=m 과 같다 (562,200)",
    _tot(mpool.by_gen[C.SUFFIX]) == (55, 562200), _tot(mpool.by_gen[C.SUFFIX]))

# ── 🔴 구획 전수 대조에서 잡은 것 (BZ장) ───────────────────────────────
# craftofexile 의 **구획 열일곱**을 기본형 17종에 걸쳐 맞대다가 나온 결함 셋이다.
print("── 구획 대조 (BZ장) ──")

# ① 양손 무기·룬 단검·전쟁지팡이의 **영향력 태그**
#    영향력 가중치는 `2h_axe_elder` 처럼 등급마다 하나인데, PoB 태그에는 `axe` 밖에
#    없어서 ㉠ 한손 전용 모드가 굴러가고 ㉡ 양손 전용 모드가 하나도 안 굴러갔다.
axe = C.make_item(con, "Vaal Axe", R, ilvl=100)
chk("🔴 양손 도끼가 2h_axe 태그를 갖는다", "2h_axe" in axe.tags and "axe" in axe.tags,
    [t for t in axe.tags if "axe" in t])
inf_tags = PDB.with_influence(con, axe.tags, "shaper")
chk("  영향력은 좁은 쪽만 얹는다 (axe_shaper 는 안 얹는다)",
    "2h_axe_shaper" in inf_tags and "axe_shaper" not in inf_tags,
    [t for t in inf_tags if t.endswith("_shaper")])
apool = C.Pool(con, axe, influence="shaper")
_fams = {m["families"] for m in apool.mods if m["id"] in apool.influence_ids("shaper")}
chk("  🔴 쌍수 전용 모드가 양손 도끼에 안 붙는다",
    "BlockWhileDualWielding" not in _fams)
chk("  🔴 양손 전용 모드가 붙는다 (2h_*_elder 짜리)",
    "WeaponSupportUber" in {m["families"] for m in
                            C.Pool(con, axe, influence="elder").mods})
rk = C.make_item(con, "Carving Knife", R, ilvl=100)
chk("  룬 단검도 같다 (rune_dagger)",
    "rune_dagger" in rk.tags
    and "dagger_shaper" not in PDB.with_influence(con, rk.tags, "shaper"),
    [t for t in rk.tags if "dagger" in t])

# ② **장인 전용 장막 모드** — 가중치에 부위가 없어 22줄이 통째로 빠져 있었다
vsrc = PDB.craft_sources(con, ap.tags, "갑옷", ilvl=100, domain="item")
vfam = {m["families"] for m in vsrc["veiled"]}
chk("🔴 장인 전용 장막 모드가 갑옷에 뜬다 (깃발 효과 · 모든 능력치)",
    "BannerEffect" in vfam and "PercentageAllAttributes" in vfam,
    sorted(vfam & {"BannerEffect", "PercentageAllAttributes"}))
chk("  투구 전용은 갑옷에 안 뜬다 (외침 효과)", "WarcryBuffEffect" not in vfam)
hsrc = PDB.craft_sources(con, C.make_item(con, "Royal Burgonet", R, ilvl=100).tags,
                         "투구", ilvl=100, domain="item")
chk("  그 투구 전용은 투구에 뜬다",
    "WarcryBuffEffect" in {m["families"] for m in hsrc["veiled"]})
chk("  개봉할 길이 없는 것은 안 뜬다 (헌납 계열)",
    "OfferingEffect" not in vfam and "MultipleOfferingsAllowed" not in vfam)

# ③ **에센스 구획은 에센스 하나에 한 줄** — 부위가 여럿인 무기에서 두 번 나왔다
for _en, _cls, _n in (("Astral Plate", "갑옷", 105), ("Eternal Sword", "한손 검", 105),
                      ("Vaal Axe", "양손 도끼", 105)):
    _it = C.make_item(con, _en, R, ilvl=100)
    _rows = PDB.craft_sources(con, _it.tags, _cls, ilvl=100, domain="item")["essence"]
    chk("🔴 에센스 구획 %s = %d줄 (저쪽과 같다)" % (_cls, _n),
        len(_rows) == _n and len({m["id"] for m in _rows}) == _n, len(_rows))

# ══ 🔴 굴리는 눈금 — **저쪽과 맞췄다** (CM장 · 2026-08-07) ═══════════════
# 예전에는 「접두 몇 · 접미 몇」을 먼저 정하고 채웠는데, 그 표는 접두와 접미를
# **같은 비중**으로 봤다. 갑옷(DEX)은 접두 45,500 · 접미 58,200 이라 실제로는
# 접두가 덜 나오는데도 「접두 셋」을 「접미 셋」과 같은 확률로 뽑았다 →
# 조합 확률이 저쪽보다 후했다 (40.6% 대 36.257%).
# 이제 **합친 풀에서 하나씩 뽑는다** (`fill_n`) — 뽑을 때마다 남은 무게가 준다.
print("── 굴리는 눈금 (저쪽과 대조) ──")
chk("모드 개수는 4:5:6 = 8:3:1 이다 (저쪽 진단의 2/3 · 1/4 · 1/12)",
    abs(C.AFFIX_N[3][0][1] - 8.0 / 12) < 1e-9
    and abs(C.AFFIX_N[3][2][1] - 1.0 / 12) < 1e-9, C.AFFIX_N[3])
for _k, _tbl in C.AFFIX_N.items():
    chk("  한도 %d 표의 합이 1 이다" % _k, abs(sum(w for _n, w in _tbl) - 1.0) < 1e-9,
        sum(w for _n, w in _tbl))

_b = "Syndicate's Garb"                      # 갑옷(DEX) · 저쪽 b=46 과 같은 계열


def _fresh():
    _it = C.make_item(con, _b, R, ilvl=100)
    _it.rarity = C.RARE
    return _it


_pool = C.Pool(con, _fresh())
_cond = C.Cond(kind="mod", key="LocalEvasionRatingIncreasePercent", gen=C.PREFIX)
_step = C.Step(method="chaos", conds=[_cond], auto=False, on_ok="end", on_fail="end")
_out = C.run_many([_step], _fresh, _pool, random.Random(7), runs=20000)
_p = 100.0 * _out["passed"][0] / _out["tried"][0]
# 🔴 저쪽 값은 **진단 출력에서 그대로 읽어 온 것**이다 (`poec_computeFinalProbsV2`).
#    저쪽은 셈으로, 우리는 굴려서 낸다 — 20,000번이면 ±0.7%p 안이라 1%p 를 잣대로 둔다
chk("🔴 조합 확률이 저쪽과 같다 (회피 % 증가 · 카오스 · 저쪽 36.257%)",
    abs(_p - 36.257) <= 1.0, "우리 %.3f%% · 저쪽 36.257%%" % _p)
# ⚠ 이 검사가 지키는 것은 **눈금**이다. 예전 방식이면 40.6% 가 나와 바로 걸린다
_cnt = {}
_rng = random.Random(3)
for _ in range(20000):
    _it = _fresh()
    C.apply("chaos", _it, _pool, _rng, None)
    _key = (len(_it.mods(C.PREFIX)), len(_it.mods(C.SUFFIX)))
    _cnt[_key] = _cnt.get(_key, 0) + 1
_tot = sum(_cnt.values())
chk("  접두 셋(3/1)이 접미 셋(1/3)보다 드물다 (접두 풀이 더 작다)",
    _cnt.get((3, 1), 0) < _cnt.get((1, 3), 0),
    "3/1 %.4f · 1/3 %.4f" % (_cnt.get((3, 1), 0) / _tot, _cnt.get((1, 3), 0) / _tot))
chk("  여섯 개(3/3)가 저쪽 1/12 언저리다",
    abs(_cnt.get((3, 3), 0) / _tot - 1.0 / 12) <= 0.02,
    "%.4f 대 %.4f" % (_cnt.get((3, 3), 0) / _tot, 1.0 / 12))

# ══ 🔴 아이템 **둘**을 쓰는 방법 — 각성자의 오브 (CO장 · 2026-08-07) ══════
# 이 프로그램의 모형은 오래 **아이템 하나**였다 (BJ·BW장에 「모형을 늘려야 한다」로 적혀
# 있던 그것이다). 각성자의 오브가 그 첫 자리다.
# 🔴 규칙은 **클라이언트 문구 그대로**다 (poedb /kr/Awakeners_Orb · 카카오 한국어판) —
#   「아이템을 파괴하여 해당 아이템에 적용된 영향력을 아이템 종류가 동일한 다른 아이템에
#     적용하십시오. 영향력을 적용받은 아이템은 두 종류의 영향력과 신규 속성 부여가
#     적용된 희귀 아이템으로 재련됩니다.」
#   → 옮기는 것은 **영향력**이고 모드는 **새로 굴린다**. 「파괴한 쪽의 영향력 모드가
#     남는다」는 말은 그 문구에 없어서 **안 넣었다** (지어내지 않는다).
print("── 아이템 둘 — 각성자의 오브 ──")
_EN = "Syndicate's Garb"


def _inf_item(infs, rarity=C.RARE):
    _x = C.make_item(con, _EN, R, ilvl=100)
    _x.rarity = rarity
    _x.influences = list(infs)
    return _x


chk("각성자의 오브가 이제 만들어져 있다", "woke" in C.IMPLEMENTED)
_a, _b = _inf_item(["shaper"]), _inf_item(["elder"])
_pool2 = C.Pool(con, _a, influence=["shaper", "elder"])
chk("  영향력 하나짜리면 쓸 수 있다", C.can("woke", _a)[0], C.can("woke", _a))
_ok, _why = C.apply("woke", _a, _pool2, random.Random(1), {"other": _b, "pool": _pool2})
chk("🔴 합쳐진다", _ok, _why)
chk("  **영향력이 둘**이 된다", sorted(_a.influences) == ["elder", "shaper"], _a.influences)
chk("  **제물은 파괴된다**", _b.destroyed)
chk("  레어로 재련되고 모드가 새로 붙는다",
    _a.rarity == C.RARE and 4 <= len(_a.mods()) <= 6, "%s · %d개" % (_a.rarity, len(_a.mods())))
# 🔴 막아야 하는 자리 셋 — 조용히 통과하면 「아무 아이템이나 합쳐진다」가 된다
chk("⛔ 상대를 안 주면 막는다",
    C.apply("woke", _inf_item(["shaper"]), _pool2, random.Random(2), {})[1] == "no_other_item")
chk("⛔ **같은 영향력**이면 막는다 (옮길 것이 없다)",
    C.apply("woke", _inf_item(["shaper"]), _pool2, random.Random(3),
            {"other": _inf_item(["shaper"])})[1] == "same_influence")
_d = _inf_item(["elder"])
_d.cls_en = "OtherClass"
chk("⛔ **아이템 종류가 다르면** 막는다 (문구에 「동일한 종류」라고 적혀 있다)",
    C.apply("woke", _inf_item(["shaper"]), _pool2, random.Random(4),
            {"other": _d})[1] == "other_class_differs")
chk("⛔ 상대가 영향력이 없으면 막는다",
    C.apply("woke", _inf_item(["shaper"]), _pool2, random.Random(5),
            {"other": _inf_item([])})[1] == "other_not_influenced")
# ⚠ 풀을 안 주면 **새 영향력 모드가 안 굴러간다** — 조용히 틀리지 않게 적어 둔 그 자리
_e, _f = _inf_item(["shaper"]), _inf_item(["elder"])
_pool1 = C.Pool(con, _e, influence=["shaper"])
chk("  풀을 안 주면 그냥 있는 풀로 굴린다 (막지는 않는다)",
    C.apply("woke", _e, _pool1, random.Random(6), {"other": _f})[0])
chk("🔴 영향력 둘 풀이 하나짜리보다 크다 (합친 뒤 쓸 풀)",
    len(_pool2.by_gen[C.PREFIX]) > len(_pool1.by_gen[C.PREFIX]),
    "%d > %d" % (len(_pool2.by_gen[C.PREFIX]), len(_pool1.by_gen[C.PREFIX])))

# ══ 🔴 **양쪽에서 영향력 모드가 하나씩 남는다** (DW장 · 사용자 물음) ═══════════
# poewiki Mechanics — 「One influenced mod … **from each item is guaranteed to merge**
#   … except the case that the two mods are from the same mod group. If an item has two
#   or more influenced mods, one will be selected at random.」
# ⚠ CO장에는 「옮기는 것은 영향력뿐이고 모드는 새로 굴린다」고 적혀 있었다 — **틀렸다.**
#   클라이언트 문구만 보고 적은 것이었고, 그래서 각성 뒤에 「어느 게 엘더고 어느 게
#   쉐이퍼인지」가 화면에 안 나타났다 (표시가 아니라 **모형**이 문제였다).
_n_both = _n_fam = _n_bad = _n_skip = 0
for _s in range(120):
    _R2 = random.Random(4000 + _s)
    _t = _inf_item(["elder"])
    _pt = C.Pool(con, _t, influence=["elder"])
    C.fill_n(_pt, _t, _R2, C.n_affixes(_t, _R2))
    _o = _inf_item(["shaper"])
    _po = C.Pool(con, _o, influence=["shaper"])
    # 🔴 **영향력 모드를 먼저 박고** 나머지를 채운다 (거꾸로 하면 자리가 없다 · DW장)
    C.add_mod(_po, _o, _R2, only=_po.influence_ids("shaper"))
    C.fill_n(_po, _o, _R2, C.n_affixes(_o, _R2))
    if not C.influenced_mods(_t):
        _n_skip += 1                       # 바탕에 영향력 모드가 없으면 넘길 것도 없다
        continue
    _fa = {x.get("families") for x in C.influenced_mods(_t)}
    _fb = {x.get("families") for x in C.influenced_mods(_o)}
    C.apply("woke", _t, _pt, _R2,
            {"other": _o, "pool": C.Pool(con, _t, influence=["elder", "shaper"])})
    _got = {C.mod_influence(m) for m in _t.mods() if C.mod_influence(m)}
    if _got == {"elder", "shaper"}:
        _n_both += 1
    elif _fa & _fb:
        _n_fam += 1                        # 같은 무리 — 위키가 적어 둔 그 예외다
    else:
        _n_bad += 1
chk("🔴 제물에 영향력 모드가 **반드시** 하나 있다 (먼저 박는다)", _n_skip < 120)
chk("🔴 각성 뒤 **엘더와 쉐이퍼가 나란히 남는다**",
    _n_both > 0 and _n_bad == 0,
    "둘 다 %d · 같은 무리라 하나 %d · 설명 안 됨 %d (바탕에 영향력이 없어 건너뜀 %d)"
    % (_n_both, _n_fam, _n_bad, _n_skip))
# ══ 🔴 9단계 — 지배의 오브 · 각인 (CX장 · 2026-08-08) ═══════════════════
# 규칙 출처는 **클라이언트 설명 글**이다 (craftofexile 보다 자세하다) —
#   지배  `CurrencyUpgradeInfluenceMod` · Action `upgrade_influence_mod`
#   각인  `CurrencyImprint` · Action `restore_imprint` + 야수 제작 「각인본 생성」
print("── 지배의 오브 · 각인 (CX장) ──")
chk("셋 다 만들었다 (IMPLEMENTED)",
    {"maven", "imprint", "restimprint"} <= set(C.IMPLEMENTED))

# ── 고양된(Elevated) 모드 자료 ────────────────────────────────────────
_hi_n = con.execute("SELECT COUNT(*) FROM craft_mod WHERE elevated=1").fetchone()[0]
chk("고양된 모드가 자료에 있다 (`build_maven.py`)", _hi_n > 200, "%d줄" % _hi_n)
_link = con.execute("SELECT COUNT(*) FROM craft_mod"
                    " WHERE elevated_id IS NOT NULL").fetchone()[0]
chk("  보통 모드에서 고양된 것으로 가는 길이 있다", _link > 400, "%d줄" % _link)
# 🔴 `Uber` 를 고양된 것으로 헛짚었던 자리 (CU장) — 여기서도 못 박는다
_uber_hi = con.execute("SELECT COUNT(*) FROM craft_mod WHERE id LIKE '%Uber%'"
                       " AND id NOT LIKE '%Maven%' AND elevated=1").fetchone()[0]
chk("🔴 `Uber`(평범한 쉐이퍼·엘더)를 고양된 것으로 안 적었다", _uber_hi == 0, _uber_hi)
_hipool = C.Pool(con, C.make_item(con, _EN, R, ilvl=100), influence=["shaper", "elder"])
chk("고양된 모드는 **평범한 풀에 안 들어온다** (가중치가 0 이다)",
    not any(C.is_elevated(m) for m in _hipool.mods))
chk("  대신 `pool.elevated` 가 따로 들고 있다", len(_hipool.elevated) > 0,
    "%d개" % len(_hipool.elevated))

# ── 지배의 오브 ───────────────────────────────────────────────────────
# 「갑옷, 장화, 장갑, 투구에 사용할 수 있습니다」 (클라이언트 문구)
_ring = C.make_item(con, "Vermillion Ring", R, ilvl=100, rarity=C.RARE)
_ring.influences = ["shaper", "elder"]
chk("🔴 부위 제한 — 반지에는 못 쓴다 (갑옷·장화·장갑·투구만)",
    C.can("maven", _ring) == (False, "class_not_allowed"), C.can("maven", _ring))


def _inf_rare(seed):
    """영향력 둘짜리 풀에서 굴린 레어 (영향받은 속성이 붙을 수 있다)."""
    x = C.make_item(con, _EN, R, ilvl=100)
    x.influences = ["shaper", "elder"]
    C.apply("alchemy", x, _hipool, random.Random(seed))
    return x


_mv_ok = _mv_hi = _mv_rero = 0
_lost_one = True
for _i in range(400):
    _x = _inf_rare(_i)
    _inf0 = C.influenced_mods(_x)
    if len(_inf0) < 2:
        continue
    _n0 = len(_x.mods())
    _ok, _why = C.apply("maven", _x, _hipool, random.Random(2000 + _i))
    if not _ok:
        continue
    _mv_ok += 1
    if len(_x.mods()) != _n0 - 1:
        _lost_one = False           # 하나 지우고 하나 갈아 끼우니 딱 하나 줄어야 한다
    if any(C.is_elevated(m) for m in _x.mods()):
        _mv_hi += 1
    if _why == "maven_reroll_only":
        _mv_rero += 1
chk("🔴 지배의 오브가 굴러간다", _mv_ok > 20, "%d번 성공" % _mv_ok)
chk("  **모드가 딱 하나 줄어든다** (1개 제거 + 1개는 갈아 끼움)", _lost_one)
chk("🔴 **등급이 제일 높으면 고양된 속성으로 바뀐다**", _mv_hi > 0,
    "%d / %d" % (_mv_hi, _mv_ok))

# 고양된 것이 이미 붙어 있으면 **수치만 바뀐다** (우리 모형에는 값이 없다)
_found = False
for _i in range(400):
    _x = _inf_rare(_i)
    if len(C.influenced_mods(_x)) < 2:
        continue
    if not C.apply("maven", _x, _hipool, random.Random(2000 + _i))[0]:
        continue
    if not any(C.is_elevated(m) for m in _x.mods()):
        continue
    if len(C.influenced_mods(_x)) < 2:
        continue
    # ⚠ 올릴 것을 **무작위로** 고르므로 고양된 것이 안 뽑힐 수도 있다 —
    #   사본을 떠서 여러 씨앗으로 굴려 「그 자리가 실제로 있나」를 본다
    _whys = set()
    for _s in range(60):
        _c = C.clone(_x)
        _o, _w = C.apply("maven", _c, _hipool, random.Random(_s))
        if _o:
            _whys.add(_w)
    chk("🔴 이미 고양된 것을 또 올리면 **수치만** (그렇다고 말해 준다)",
        "maven_reroll_only" in _whys, sorted(_whys))
    chk("  고양된 것이 안 뽑히면 평범하게 승급한다", "" in _whys, sorted(_whys))
    _found = True
    break
if not _found:
    print("  (고양된 것이 붙은 채 둘이 남는 경우를 못 만들어 건너뛴다)")

# ── 각인 ─────────────────────────────────────────────────────────────
_im = C.make_item(con, _EN, R, ilvl=100)
_impool = C.Pool(con, _im)
C.apply("transmute", _im, _impool, random.Random(9))
chk("각인은 **매직 아이템**에만 뜬다", C.can("imprint", _im)[0], _im.rarity)
chk("  사본이 없으면 복구를 못 한다",
    C.can("restimprint", _im) == (False, "no_imprint"))
chk("  레어에는 못 뜬다",
    C.can("imprint", C.make_item(con, _EN, R, ilvl=100, rarity=C.RARE))
    == (False, "need_rarity_magic"))
_fr = C.make_item(con, _EN, R, ilvl=100)
C.apply("transmute", _fr, _impool, random.Random(2))
_fr.fractured.add(_fr.mods()[0]["id"])
chk("  🔴 **분열된 아이템에는 못 쓴다** (클라이언트 문구)",
    C.can("imprint", _fr) == (False, "is_fractured"))
C.apply("imprint", _im, _impool, random.Random(1))
_snap = [m["id"] for m in _im.mods()]
for _ in range(3):
    C.apply("alteration", _im, _impool, random.Random(_))
chk("각인을 뜬 뒤 굴리면 달라진다", [m["id"] for m in _im.mods()] != _snap)
chk("🔴 **복구하면 그 자리로 돌아온다**",
    C.apply("restimprint", _im, _impool, random.Random(1))[0]
    and [m["id"] for m in _im.mods()] == _snap)
C.apply("alteration", _im, _impool, random.Random(5))
chk("  **여러 번 되돌릴 수 있다** (인게임 각인은 한 번 쓰면 없어진다 — 다른 자리다)",
    C.apply("restimprint", _im, _impool, random.Random(1))[0]
    and [m["id"] for m in _im.mods()] == _snap)

# ══ 🔴 재조합기 (CP·CQ장 · 2026-08-07) ═══════════════════════════════════
# 규칙 출처를 갈라 적어 둔다 — 클라이언트(등급 26) · poewiki(Table 1·뽑는 차례) ·
# **인게임 화면**(항상 성공 · 성공 확률 3.08% · 작업대 것은 못 고름 · 한도 접두3 접미3).
print("── 재조합기 ──")
chk("Table 1 이 poewiki 값 그대로다 (모아진 6 → 2개 30% · 3개 70%)",
    C.RECOMB_COUNT[6] == [(2, 0.30), (3, 0.70)], C.RECOMB_COUNT[6])
for _k, _tbl in C.RECOMB_COUNT.items():
    chk("  모아진 %d 의 합이 1 이다" % _k, abs(sum(w for _n, w in _tbl) - 1.0) < 1e-6,
        sum(w for _n, w in _tbl))

_r0 = C.make_item(con, _EN, R, ilvl=100)
_r0.rarity = C.RARE
_rpool = C.Pool(con, _r0)


def _rare(seed):
    _x = C.make_item(con, _EN, R, ilvl=100)
    _x.rarity = C.RARE
    C.apply("chaos", _x, _rpool, random.Random(seed), None)
    return _x


_rng = random.Random(5)
_x, _y = _rare(1), _rare(2)
_o = C.recombine(_x, _y, _rng, R)
chk("🔴 재조합이 새 아이템을 낸다", _o is not None and _o.rarity == C.RARE)
chk("  **둘 다 파괴된다** (각성자는 대상이 살아남는 것과 다르다)",
    _x.destroyed and _y.destroyed)
chk("  자리 한도를 안 넘는다 (접두 3 · 접미 3 · 인게임 한도)",
    len(_o.mods(C.PREFIX)) <= 3 and len(_o.mods(C.SUFFIX)) <= 3,
    "%d · %d" % (len(_o.mods(C.PREFIX)), len(_o.mods(C.SUFFIX))))
chk("  나온 모드는 **넣은 둘에서만** 온다 (새로 굴리지 않는다)",
    all(any(m is n for n in (_x.mods() + _y.mods())) for m in _o.mods()))
# 🔴 **작업대로 붙인 것은 「못 고르지만 넘어간다」** (CV장 · 2026-08-08 에 뒤집은 자리)
#    인게임 화면에서 확인된 것은 **「고를 수 없다」**뿐이고 (「대가의 제작」이 늘 흐리다),
#    poewiki 는 작업대 모드를 **전용 목록에 넣어** 두었다 = 굴림에는 넘어간다.
#    예전에는 「못 고른다」를 굴림에까지 넓혀 적용해 한 번도 안 넘어가게 해 뒀었다.
_bench = dict(_rare(11).mods(C.SUFFIX)[0])
_bench["id"] = "__bench_test__"
_bench["families"] = "BenchTestFamily"
_bench["exclusive"] = "bench"            # 작업대 모드는 전용이다 (CU장)
_seen, _knows, _twice = 0, 0, 0
for _i in range(300):
    _a2, _b2 = _rare(11), _rare(12)
    C._put(_a2, _bench)
    _a2.crafted.append(_bench)
    _r = C.recombine(_a2, _b2, random.Random(_i), R)
    if any(m.get("id") == "__bench_test__" for m in _r.mods()):
        _seen += 1
        if any(m.get("id") == "__bench_test__" for m in _r.crafted):
            _knows += 1
    if len(_r.crafted) > 1:
        _twice += 1
chk("🔴 작업대로 붙인 모드가 **넘어간다** (위키 그대로 · CV장)", _seen > 0, "%d/300" % _seen)
chk("  결과가 그것을 **「작업대 것」으로 안다** (안 그러면 하나 더 붙일 수 있게 된다)",
    _knows == _seen, "%d/%d" % (_knows, _seen))
chk("  그래도 작업대는 **아이템당 하나뿐**이다 (전용 규칙이 막는다)", _twice == 0,
    "둘이 된 적 %d" % _twice)
# ⚠ 화면에서 **고르는 것**은 여전히 막힌다 — 인게임 확인 그대로다
_pk1, _pk2 = _rare(11), _rare(12)
C._put(_pk1, _bench)
_pk1.crafted.append(_bench)
chk("⚠ 그래도 **고르는 풀에는 안 든다** (인게임에서 못 고른다)",
    not any(m.get("id") == "__bench_test__"
            for g in (C.PREFIX, C.SUFFIX)
            for m in C.recomb_pool(_pk1, _pk2, pick=True)[g]))
chk("  굴림 풀에는 든다", any(m.get("id") == "__bench_test__"
                          for g in (C.PREFIX, C.SUFFIX)
                          for m in C.recomb_pool(_pk1, _pk2)[g]))
# 🔴 **분열된 모드는 「못 고르지만 넘어간다」** (CW장 · 작업대와 같은 자리를 또 뒤집었다).
#    인게임 붉은 글 「분열된 속성은 선택할 수 없습니다.」는 **고르는 것**에 대한 말이고,
#    poewiki 는 「일단 풀에 들어가되 **바탕이 분열이 아니면** 개수를 세기 전에 빠진다」고
#    적어 두었다. 그래서 **바탕이 어느 쪽으로 뽑혔나**에 따라 갈린다.
#    ⚠ 기본형이 같으면 바탕이 어느 쪽인지 못 가른다 → **서로 다른 기본형**으로 잰다


def _rare_of(en, seed):
    x = C.make_item(con, en, R, ilvl=100)
    x.rarity = C.RARE
    C.apply("chaos", x, C.Pool(con, x), random.Random(seed), None)
    return x


_from_frac = _n_frac_base = _from_plain = _n_plain_base = 0
_knows = _over = 0
for _i in range(400):
    _a4 = _rare_of("Astral Plate", 31 + _i)          # 분열이 하나 있는 쪽
    _b4 = _rare_of("Glorious Plate", 900 + _i)       # 맨몸
    _fid = _a4.mods(C.PREFIX)[0].get("id")
    _a4.fractured.add(_fid)
    _r = C.recombine(_a4, _b4, random.Random(4000 + _i), R)
    _got = any(m.get("id") == _fid for m in _r.mods())
    if (_r.base or {}).get("en") == "Astral Plate":
        _n_frac_base += 1
        _from_frac += 1 if _got else 0
    else:
        _n_plain_base += 1
        _from_plain += 1 if _got else 0
    if _got and _fid in _r.fractured:
        _knows += 1
    if len(_r.fractured) > 1:
        _over += 1
chk("🔴 바탕이 **분열된 쪽**이면 분열 모드가 넘어간다 (위키 그대로 · CW장)",
    _from_frac > 0, "%d/%d" % (_from_frac, _n_frac_base))
chk("🔴 바탕이 **맨몸 쪽**이면 **한 번도 안 넘어간다**", _from_plain == 0,
    "%d/%d" % (_from_plain, _n_plain_base))
chk("  넘어간 분열은 **결과에서도 분열이다** (다시 굴려도 남아야 한다)",
    _knows == _from_frac, "%d/%d" % (_knows, _from_frac))
chk("  분열이 **늘지는 않는다** (바탕이 갖고 있던 개수를 못 넘는다)", _over == 0,
    "둘 이상 된 적 %d" % _over)
# ⚠ 화면에서 **고르는 것**은 여전히 막힌다 — 인게임 붉은 글 그대로다
_fk1 = _rare_of("Astral Plate", 77)
_fk2 = _rare_of("Astral Plate", 78)
_fid2 = _fk1.mods(C.PREFIX)[0].get("id")
_fk1.fractured.add(_fid2)
chk("⚠ 그래도 **고르는 풀에는 안 든다** (「분열된 속성은 선택할 수 없습니다.」)",
    not any(m.get("id") == _fid2 and m is _fk1.mods(C.PREFIX)[0]
            for g in (C.PREFIX, C.SUFFIX)
            for m in C.recomb_pool(_fk1, _fk2, pick=True)[g]))
chk("  굴림 풀에는 든다", any(m is _fk1.mods(C.PREFIX)[0]
                          for g in (C.PREFIX, C.SUFFIX)
                          for m in C.recomb_pool(_fk1, _fk2)[g]))
# 🔴 **한 쪽만 분열이면 다른 쪽의 같은 모드는 멀쩡하다** — 예전에는 두 아이템의 분열 id 를
#    합쳐 놓고 봐서 **멀쩡한 쪽까지 빠졌다**
_sh1, _sh2 = _rare_of("Astral Plate", 91), _rare_of("Astral Plate", 91)
_shid = _sh1.mods(C.PREFIX)[0].get("id")
_sh1.fractured.add(_shid)
_pick_pool = C.recomb_pool(_sh1, _sh2, pick=True)
chk("🔴 한 쪽만 분열이면 **다른 쪽의 같은 모드는 고를 수 있다**",
    any(m is _sh2.mods(C.PREFIX)[0] for m in _pick_pool[C.PREFIX])
    and not any(m is _sh1.mods(C.PREFIX)[0] for m in _pick_pool[C.PREFIX]))
# 🔴 「예측 가능」 확률 = **이 엔진을 굴려서 세면 나온다** (딴 규칙이 아니다)
_want = {m.get("id") for m in (_rare(1).mods(C.PREFIX)[:1] + _rare(2).mods(C.SUFFIX)[:1])}
_hit = 0
for _i in range(2000):
    _a3, _b3 = _rare(1), _rare(2)
    _r = C.recombine(_a3, _b3, random.Random(1000 + _i), R)
    if _want <= {m.get("id") for m in _r.mods()}:
        _hit += 1
chk("🔴 고른 조합이 나올 확률을 잴 수 있다 (인게임 「성공 확률」과 같은 값)",
    0 < _hit < 2000, "%.2f%% (%d/2000)" % (100.0 * _hit / 2000, _hit))
# 🔴 **예측 가능한 재조합** — 지정하고 굴린다. 실패하면 **결과가 없고 둘은 사라진다**
#    (인게임 「재조합 실패」 화면 · 슬롯 셋이 다 빈다 · 사용자가 찍어 줬다)
_ok_n = _fail_n = 0
for _i in range(400):
    _a5, _b5 = _rare(1), _rare(2)
    _w = {_a5.mods(C.PREFIX)[0].get("id"), _b5.mods(C.SUFFIX)[0].get("id")}
    _ok, _res = C.recombine_pick(_a5, _b5, _w, random.Random(3000 + _i), R)
    if _ok:
        _ok_n += 1
        chk_res = _res
    else:
        _fail_n += 1
        if _res is not None:
            _fail_n = -999
    if not (_a5.destroyed and _b5.destroyed):
        _fail_n = -998
chk("🔴 예측 가능 — 성공도 실패도 난다", _ok_n > 0 and _fail_n > 0,
    "성공 %d · 실패 %d" % (_ok_n, _fail_n))
chk("🔴 **실패하면 결과가 없다** (인게임 「재조합 실패」)", _fail_n != -999)
chk("🔴 **실패해도 아이템 둘은 사라진다**", _fail_n != -998)
# ══ 🔴 전용(exclusive) 모드 (CU장 · 2026-08-08) ═════════════════════════
# 재조합 결과에는 전용 모드가 **딱 하나만** 남는다. 하나가 뽑히면 접두·접미 양쪽 풀의
# 나머지 전용이 다 빠져서 **정한 개수를 못 채우는 일**까지 생긴다
# (poewiki Recombinator → Special modifiers: Exclusive Modifiers).
print("── 전용(exclusive) 모드 ──")
_kinds = {r[0]: r[1] for r in con.execute(
    "SELECT exclusive, COUNT(*) FROM craft_mod WHERE exclusive IS NOT NULL"
    " GROUP BY exclusive")}
chk("`craft_mod.exclusive` 열이 채워져 있다", sum(_kinds.values()) > 2000,
    "%d줄" % sum(_kinds.values()))
for _k in ("veiled", "delve", "bench", "essence", "aspect", "breach", "elevated"):
    chk("  갈래 %s 가 있다" % _k, _kinds.get(_k, 0) > 0, _kinds.get(_k, 0))
chk("`is_exclusive` 가 갈래 이름을 준다",
    C.is_exclusive({"exclusive": "veiled"}) == "veiled"
    and C.is_exclusive({}) == "" and C.is_exclusive(None) == "")

# 🔴🔴 **쉐이퍼·엘더 영향력 모드(`*Uber*`)를 전용으로 적으면 안 된다.**
#    한 번 그렇게 만들었다가 되돌린 자리다 — 적어 두면 영향력 아이템의 재조합이
#    통째로 망가진다 (쉐이퍼·엘더 모드가 하나만 남는다). 여기서 못 박는다.
_ipool = C.Pool(con, C.make_item(con, _EN, R, ilvl=100), influence=["shaper", "elder"])
chk("🔴 영향력 풀에는 전용이 **한 줄도 없다** (`Uber` 는 평범한 쉐이퍼·엘더 모드다)",
    sum(1 for m in _ipool.mods if C.is_exclusive(m)) == 0,
    "%d / %d줄" % (sum(1 for m in _ipool.mods if C.is_exclusive(m)), len(_ipool.mods)))
chk("  그래서 쉐이퍼 엑잘 풀도 전용이 아니다",
    not any(C.is_exclusive(m) for m in _ipool.mods
            if m["id"] in _ipool.influence_ids("shaper")))
chk("가려진 모드는 **전부** 전용이다",
    _ipool.veiled and all(C.is_exclusive(m) == "veiled" for m in _ipool.veiled),
    "%d줄" % len(_ipool.veiled))

# 🔴 **고양된(Elevated) 것도 전용이다** — CU장에서 「못 가린다」로 비워 뒀던 자리다.
#    CX장에서 지배의 오브를 만들면서 붙을 길이 생겼으니 이제 가린다.
#    ⚠ 가르는 것은 **`elevated` 열**이지 이름(`Uber`)이 아니다. 아래 두 줄이 그 못이다 —
#      「고양된 것은 하나도 안 빠지고 전용」이면서 「평범한 `Uber` 는 하나도 전용이 아니다」.
_n_hi = con.execute("SELECT COUNT(*) FROM craft_mod WHERE elevated=1").fetchone()[0]
_n_hi_x = con.execute("SELECT COUNT(*) FROM craft_mod"
                      " WHERE elevated=1 AND exclusive='elevated'").fetchone()[0]
chk("🔴 고양된(Elevated) 모드는 **전부** 전용이다 (CX장에서 찾은 그 247줄)",
    _n_hi > 0 and _n_hi == _n_hi_x, "%d / %d줄" % (_n_hi_x, _n_hi))
_n_ub_x = con.execute("SELECT COUNT(*) FROM craft_mod WHERE id LIKE '%Uber%'"
                      " AND id NOT LIKE '%Maven%'"
                      " AND exclusive IS NOT NULL").fetchone()[0]
chk("  그래도 평범한 `Uber` 는 **한 줄도** 전용이 아니다 (헛짚었던 자리)",
    _n_ub_x == 0, "%d줄" % _n_ub_x)
# 🔴 고양된 것은 **가중치가 0 이라 평범한 풀에 없다** — 그러니 위의 「영향력 풀에 전용 0」이
#    이 변경으로도 안 무너진다. 무너지면 지배의 오브가 아니라 굴림으로도 붙는다는 뜻이다
chk("  고양된 것이 평범한 영향력 풀로 새어 들어오지 않는다",
    not any(C.is_elevated(m) for m in _ipool.mods),
    "%d / %d줄" % (sum(1 for m in _ipool.mods if C.is_elevated(m)), len(_ipool.mods)))


def _veiled_item(seed):
    """장막을 걸고 개봉까지 한 레어 — **전용 모드가 하나 붙은 아이템**."""
    x = C.make_item(con, _EN, R, ilvl=100)
    x.rarity = C.RARE
    C.apply("chaos", x, _ipool, random.Random(seed), None)
    rng = random.Random(seed + 7)
    if C.apply("veiled", x, _ipool, rng)[0]:
        ch = C.veiled_choices(_ipool, x, rng)
        if ch:
            C.apply("unveil", x, _ipool, rng, {"mod": ch[0]})
    return x


_two, _got1 = 0, 0
for _i in range(400):
    _ea, _eb = _veiled_item(100 + _i), _veiled_item(5000 + _i)
    _res = C.recombine(_ea, _eb, random.Random(3000 + _i), R)
    _n = sum(1 for m in _res.mods() if C.is_exclusive(m))
    _two += 1 if _n > 1 else 0
    _got1 += 1 if _n == 1 else 0
chk("🔴 결과에 전용이 **둘 이상 안 붙는다** (400번)", _two == 0, "둘 이상 %d번" % _two)
chk("  그래도 하나는 곧잘 붙는다 (규칙이 다 막아 버리는 게 아니다)", _got1 > 100,
    "하나 붙은 것 %d / 400" % _got1)

# 🔴 **정한 개수를 못 채우는 일**이 실제로 생긴다 — 이 규칙의 진짜 결과다.
#    접두를 전용으로만 채워 놓으면, 접미에서 전용이 하나 뽑히는 순간 접두가 0 이 된다.
_vpre = [m for m in _ipool.veiled if m["gen"] == C.PREFIX]
_vsuf = [m for m in _ipool.veiled if m["gen"] == C.SUFFIX]
if len(_vpre) >= 3 and len(_vsuf) >= 2:
    _short = 0
    for _i in range(400):
        _xa = C.make_item(con, _EN, R, ilvl=100)
        _xa.rarity = C.RARE
        _xb = C.make_item(con, _EN, R, ilvl=100)
        _xb.rarity = C.RARE
        # 접두는 **전용만** 셋씩 · 접미도 전용 하나씩
        for _j, _it in ((0, _xa), (1, _xb)):
            for _m in _vpre[_j * 3:_j * 3 + 3] or _vpre[:3]:
                _it.prefixes.append(dict(_m))
            _it.suffixes.append(dict(_vsuf[_j % len(_vsuf)]))
        _res = C.recombine(_xa, _xb, random.Random(6000 + _i), R)
        # 모아진 접두가 여섯이면 표는 2개(30%)·3개(70%) 를 준다 — 전용 탓에 못 채운다
        if len(_res.mods(C.PREFIX)) < 2:
            _short += 1
    chk("🔴 전용 탓에 **정한 개수를 못 채우는 일**이 생긴다 (위키가 적은 그 결과)",
        _short > 0, "400번 중 %d번" % _short)
else:
    print("  (가려진 접두·접미가 모자라 「못 채운다」 검사를 건너뛴다)")

# ⚠ 전용이 아닌 모드까지 막아 버리면 안 된다
_pa, _pb = _rare(71), _rare(72)
_plain = C.recombine(_pa, _pb, random.Random(4321), R)
chk("전용이 없는 아이템끼리는 여러 개가 그대로 붙는다", len(_plain.mods()) >= 2,
    "%d개" % len(_plain.mods()))

# ══ 🔴 재조합 판정·확률 (CS장 · 2026-08-08) ══════════════════════════════
# 화면이 「단추를 살릴까」·「성공 확률이 몇 %인가」를 물어보는 자리다.
print("── 재조합 판정·확률 (CS장) ──")
chk("클라이언트 `RecombinableClasses` 스물여섯이 들어왔다", len(R.recomb) == 26,
    len(R.recomb))
for _c in ("Body Armour", "Ring", "AtlasRelic", "Warstaff"):
    chk("  %s 가 들어 있다" % _c, _c in R.recomb)
for _c in ("LifeFlask", "Jewel", "AbyssJewel", "Tincture"):
    chk("  ⛔ %s 는 안 들어 있다 (인게임에서 안 된다)" % _c, _c not in R.recomb)

_g1, _g2 = _rare(21), _rare(22)
chk("🔴 갑옷은 재조합이 된다", C.can_recomb(_g1) == (True, ""), C.can_recomb(_g1))
chk("  같은 부위끼리는 맞댈 수 있다", C.can_recomb(_g1, _g2) == (True, ""))
_flask = C.make_item(con, "Sanctified Life Flask", R, ilvl=100)
chk("  ⛔ 플라스크는 막는다", C.can_recomb(_flask)[1] == "class_not_recombinable",
    C.can_recomb(_flask)[1])
chk("  ⛔ 부위가 다르면 막는다",
    C.can_recomb(_g1, _flask)[1] in ("class_not_recombinable", "class_differs"))
_cor = _rare(23)
_cor.corrupted = True
chk("  ⛔ 타락한 아이템은 막는다", C.can_recomb(_cor)[1] == "corrupted")
_n1 = C.make_item(con, _EN, R, ilvl=100)
_n2 = C.make_item(con, _EN, R, ilvl=100)
chk("  ⛔ 둘 다 맨몸이면 막는다", C.can_recomb(_n1, _n2)[1] == "no_mods_at_all")
# ⚠ 자료 표가 없는 옛 DB 에서는 **다 되는 척하지 않고** 정직하게 막는다
_noR = C.Rules.__new__(C.Rules)
_noR.rarity, _noR.cls, _noR.recomb = R.rarity, R.cls, set()
_bare = C.make_item(con, _EN, _noR, ilvl=100)
chk("  ⛔ 등급 표가 없으면 「자료가 없다」로 막는다 (다 되는 척 안 한다)",
    C.can_recomb(_bare)[1] == "no_recomb_class_data", C.can_recomb(_bare)[1])

# 🔴 **굴림 풀 ⊇ 고르는 풀** (CV장) — 둘은 다르지만 **한 쪽이 다른 쪽을 품어야** 한다.
#    화면에서 누를 수 있는데 굴림에서는 절대 안 나오는 모드가 생기면 안 된다
_p1, _p2 = _rare(31), _rare(32)
_p1.fractured.add(_p1.mods(C.PREFIX)[0]["id"])
_p1.crafted.append(_p1.mods(C.SUFFIX)[0])
_roll = C.recomb_pool(_p1, _p2)
_pickp = C.recomb_pool(_p1, _p2, pick=True)
chk("🔴 분열된 모드도 **고르는 풀에만** 빠진다 (굴림에는 넘어간다 · CW장)",
    not any(m is _p1.mods(C.PREFIX)[0] for m in _pickp[C.PREFIX])
    and any(m is _p1.mods(C.PREFIX)[0] for m in _roll[C.PREFIX]))
chk("🔴 작업대로 붙인 것은 **고르는 풀에만** 빠진다 (굴림에는 넘어간다 · CV장)",
    not any(m is _p1.crafted[0] for m in _pickp[C.SUFFIX])
    and any(m is _p1.crafted[0] for m in _roll[C.SUFFIX]))
chk("  고르는 풀은 굴림 풀의 **부분집합**이다",
    all(any(m is n for g2 in (C.PREFIX, C.SUFFIX) for n in _roll[g2])
        for g in (C.PREFIX, C.SUFFIX) for m in _pickp[g]))
chk("  `recomb_locked` 가 까닭을 말해 준다",
    C.recomb_locked(_p1, _p1.mods(C.PREFIX)[0]) == "fractured"
    and C.recomb_locked(_p1, _p1.crafted[0]) == "bench"
    and C.recomb_locked(_p2, _p2.mods(C.PREFIX)[0]) == "")
# 200번 굴려 **굴림 풀 밖의 것이 한 번도 안 나오나**
_leak = 0
for _i in range(200):
    _q1, _q2 = _rare(40 + _i), _rare(500 + _i)
    _q1.fractured.add(_q1.mods(C.PREFIX)[0]["id"])
    _ok_ids = {m["id"] for g in (C.PREFIX, C.SUFFIX)
               for m in C.recomb_pool(_q1, _q2)[g]}
    _res = C.recombine(_q1, _q2, random.Random(9000 + _i), R)
    _leak += sum(1 for m in _res.mods() if m["id"] not in _ok_ids)
chk("🔴 200번 굴려도 **굴림 풀 밖의 모드가 안 나온다**", _leak == 0,
    "새어 나온 것 %d개" % _leak)

# ── 성공 확률 (인게임 화면에 찍히는 그 값) ─────────────────────────────
_h1, _h2 = _rare(61), _rare(62)
_before = (len(_h1.mods()), len(_h2.mods()), _h1.destroyed, _h2.destroyed)
_pp = C.recomb_chance(_h1, _h2, [], random.Random(1), n=20)
chk("🔴 아무것도 안 고르면 100% (「예측 불가능한 재조합은 항상 성공」)", _pp == 1.0, _pp)
_one = C.recomb_pool(_h1, _h2)[C.PREFIX][0]["id"]
_p_one = C.recomb_chance(_h1, _h2, [_one], random.Random(2), n=1500)
chk("  하나만 고르면 0 과 1 사이다", 0.0 < _p_one < 1.0, "%.3f" % _p_one)
chk("🔴 **확률을 재도 아이템이 안 상한다** (사본을 떠서 굴린다)",
    (len(_h1.mods()), len(_h2.mods()), _h1.destroyed, _h2.destroyed) == _before)
# 고를수록 내려간다 — 조합 확률(CL장)과 같은 성질이다
_many = [m["id"] for g in (C.PREFIX, C.SUFFIX) for m in C.recomb_pool(_h1, _h2)[g]][:4]
_p_many = C.recomb_chance(_h1, _h2, _many, random.Random(2), n=1500)
chk("  더 고르면 확률이 안 올라간다", _p_many <= _p_one + 1e-9,
    "하나 %.3f → 넷 %.3f" % (_p_one, _p_many))
# 🔴 확률과 실제 굴림이 **같은 값**인가 (재는 자와 굴리는 자가 따로 놀면 안 된다)
_hit = 0
for _i in range(1500):
    _ok, _res = C.recombine_pick(C.clone(_h1), C.clone(_h2), [_one],
                                 random.Random(7000 + _i), R)
    _hit += 1 if _ok else 0
chk("🔴 `recomb_chance` 가 실제 굴림과 같은 값이다",
    abs(_hit / 1500.0 - _p_one) < 0.05, "굴림 %.3f · 잰 값 %.3f" % (_hit / 1500.0, _p_one))

# ── `clone` — 한 벌 더 (얕은 사본) ────────────────────────────────────
_cl = C.clone(_h1)
chk("`clone` 이 모드까지 그대로 옮긴다",
    [m["id"] for m in _cl.mods()] == [m["id"] for m in _h1.mods()])
_cl.prefixes = []
chk("  사본을 비워도 **원본은 그대로다**", len(_h1.mods(C.PREFIX)) > 0)

# ── 🔴 로직에 한글이 안 섞였나 ─────────────────────────────────────────
src = io.open(os.path.join(tmp, "poe_craft.py"), encoding="utf-8").read()
code = "\n".join(ln.split("#")[0] for ln in src.splitlines())
code = code.replace('"""', "\x00").split("\x00")
code = "".join(code[::2])          # 설명글(docstring)은 뺀다 — 거기엔 한글이 있어도 된다
han = sorted({ch for ch in code if "가" <= ch <= "힣"})
chk("🔴 코드(설명글 뺀)에 한글이 없다", not han, "".join(han[:20]))

con.close()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
