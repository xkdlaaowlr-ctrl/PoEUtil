# -*- coding: utf-8 -*-
"""제작 시뮬레이터 **1단계 — 아이템 상태 모형과 「무엇을 쓸 수 있나」 판정**.

🔴 **로직은 영어 id 로만 짠다.** 한글 이름은 이 파일에 한 글자도 없다 —
   보여줄 때 바깥에서 얹는다 (사용자 지시: 「로직은 영어, 한글은 카카오 공홈에서 조립」).
   그래서 이유 코드(`reason`)도 영어다: `need_rarity` · `no_open_prefix` …

담는 것
    Item     지금 아이템이 어떤 상태인가 (희귀도 · 접두/접미 · 영향력 · 분열 …)
    Rules    등급·희귀도 규칙 (poe_items.db 의 class_rule · rarity_rule)
    can()    이 방법을 지금 쓸 수 있나 → (True, "") | (False, 이유)

전제조건의 **말**은 craftofexile 의 `poec_cmethods` 를 그대로 옮겼다 (분석 문서 2절).
값은 **우리 클라이언트 자료**로 판정한다 — 저쪽은 `bgroup=|1|2|…` 같은 자기 번호를 쓰는데,
우리는 클라이언트가 등급마다 들고 있는 깃발(`can_veiled`·`can_corrupt` …)이 있어 그쪽이 낫다.

    저쪽 flags=is_rare        → class_rule.can_upgrade   (레어로 올릴 수 있는 등급인가)
    저쪽 flags=is_influenced  → class_rule.can_influence
    저쪽 bgroup=|1..8| (가려진) → class_rule.can_veiled
    저쪽 cannot bgroup (타락)   → class_rule.can_corrupt

⚠ **아직 굴리지 않는다.** 실제로 모드를 붙이는 것과 확률은 2·3단계다.
"""
import sqlite3

# ── 희귀도 ─────────────────────────────────────────────────────────────
NORMAL, MAGIC, RARE, UNIQUE = "normal", "magic", "rare", "unique"
RARITIES = (NORMAL, MAGIC, RARE, UNIQUE)

# 영향력 여섯. 내부 이름(클라이언트 태그)으로만 쓴다 — 한글은 화면에서 붙인다
INFLUENCES = ("shaper", "elder", "crusader", "basilisk", "eyrie", "adjudicator")
# 엘드리치 두 갈래. 28·29 를 poedb 로 갈라 둔 그것이다 (개발기록 AZ장)
ELDRITCH = ("exarch", "eater")

PREFIX, SUFFIX = "prefix", "suffix"


class Rules(object):
    """등급·희귀도 규칙. `poe_items.db` 의 `class_rule` · `rarity_rule` 을 읽는다.

    ⚠ 한 번 읽어 두고 쓴다 — 판정마다 DB 를 열면 시뮬레이터가 기어간다.
    """

    def __init__(self, con):
        self.rarity = {}
        for r in con.execute("SELECT id, max_prefix, max_suffix, max_mods FROM rarity_rule"):
            self.rarity[(r[0] or "").lower()] = {"prefix": r[1] or 0, "suffix": r[2] or 0,
                                                 "mods": r[3] or 0}
        self.cls = {}
        for r in con.execute(
                "SELECT cls_en, can_veiled, can_influence, can_corrupt, can_fracture,"
                " can_aspect, can_upgrade, max_prefix, max_suffix FROM class_rule"):
            self.cls[r[0]] = {"veiled": r[1], "influence": r[2], "corrupt": r[3],
                              "fracture": r[4], "aspect": r[5], "upgrade": r[6],
                              "prefix": r[7], "suffix": r[8]}
        # 🔴 **재조합이 되는 등급 스물여섯** (CS장) — 클라이언트 `RecombinableClasses` 다.
        #    표가 없는 옛 DB 에서도 돌아야 하니 없으면 **빈 집합**으로 두고,
        #    `can_recomb` 이 그때 「자료가 없다」로 정직하게 막는다 (다 되는 척하지 않는다).
        self.recomb = set()
        try:
            self.recomb = {r[0] for r in con.execute("SELECT cls_en FROM recomb_class")}
        except Exception:
            pass

    def cap(self, cls_en, rarity, gen):
        """이 등급·이 희귀도에서 접두(또는 접미)를 **몇 개까지** 붙일 수 있나.

        🔴 **둘 중 작은 쪽이다.** 희귀도가 정하는 한도(레어 3)와 등급이 정하는 한도
           (주얼 2 · 플라스크 1)를 같이 본다. 레어 주얼은 3 이 아니라 **2** 다.
        """
        r = self.rarity.get(rarity, {}).get(gen, 0)
        c = self.cls.get(cls_en, {}).get(gen)
        return r if c is None else min(r, c)


class Item(object):
    """지금 아이템의 상태. **굴리는 일은 안 한다** — 담고 세기만 한다."""

    def __init__(self, base=None, cls_en="", tags=(), ilvl=100, rarity=NORMAL,
                 rules=None, implicits=(), quality=0, enchants=()):
        self.base = base                    # craft_base 한 줄 (dict) · 없어도 된다
        self.cls_en = cls_en                # ItemClasses.Id — class_rule 의 열쇠
        self.tags = list(tags)              # 기본형 태그 (모드 가중치가 보는 것)
        self.ilvl = ilvl
        self.rarity = rarity
        self.rules = rules
        self.implicits = list(implicits)    # 고정 속성(implicit) · 글 목록
        # 🔴 **기본형이 늘 갖고 있는 인챈트** (DT장 · 부적 43종 · 물렁이 부적의 젬 레벨 +1).
        #    고정 속성과 **다른 것이다** — PoB `enchant`·poedb `enchantMod`·거래소 `enchant.`
        #    셋이 다 그렇게 가른다. 굴림과는 아무 상관이 없어서 담아 두기만 한다
        #    (접두·접미 자리를 안 먹는 것은 고정 속성과 같다).
        self.enchants = list(enchants)
        self.prefixes = []                  # craft_mod 줄들
        self.suffixes = []
        self.influences = []                # INFLUENCES 중 걸린 것 (최대 2)
        self.eldritch = {}                  # {'exarch': 티어, 'eater': 티어}
        # 🔴 **굳은 모드의 id 들** (5단계 · 분열의 오브). 예전에는 참/거짓 하나였는데
        #    「어느 모드가 굳었나」를 담을 자리가 없어서 다시 굴릴 때 지켜 줄 수가 없었다.
        #    빈 집합은 거짓이라 `_STATE["fractured"]` 는 그대로 돈다.
        self.fractured = set()
        self.corrupted = False
        # 🔴 **파괴됐나** (CO장) — 각성자의 오브처럼 아이템 둘을 쓰는 방법이 제물을 태운다.
        #    화면·비용이 「이건 이제 없다」를 알아야 한다
        self.destroyed = False
        self.veiled = 0                     # 아직 안 연 가려진 모드 수 (자리는 차지한다)
        # 🔴 **퀄리티는 굴러가는 모드를 안 바꾼다.** 붙은 모드의 **값**을 키우는 것인데
        #    우리 모형은 값 범위를 글 안에 담고 있어(BD장) 그것을 보여줄 수가 없다.
        #    그래서 **상태로만** 들고 있는다 — 조건으로 물어볼 수 있고, 촉매를 바르는 값이
        #    비용에 잡힌다. (craftofexile 도 여기까지다 — `poec_remCatQuality` 가 빈 함수다.)
        self.quality = quality
        self.qual_kind = ""                 # 촉매 갈래 (촉매를 발랐을 때만)
        # 장인의 작업대로 붙인 것. **아이템 하나에 하나뿐**이다
        self.crafted = []
        # 🔴 **각인** (CX장) — 야수 제작으로 떠 둔 **그 순간의 아이템 한 벌**.
        #    「원본을 대상으로 각인된 아이템을 복구합니다」 (클라이언트 문구)
        self.imprint = None

    # ── 세기 ───────────────────────────────────────────────────────────
    def mods(self, gen=None):
        if gen == PREFIX:
            return list(self.prefixes)
        if gen == SUFFIX:
            return list(self.suffixes)
        return list(self.prefixes) + list(self.suffixes)

    def n_affixes(self):
        return len(self.prefixes) + len(self.suffixes)

    def cap(self, gen):
        return self.rules.cap(self.cls_en, self.rarity, gen) if self.rules else 0

    def open_slots(self, gen):
        return max(0, self.cap(gen) - len(self.mods(gen)))

    def has_open(self, which="any"):
        if which == "any":
            return self.open_slots(PREFIX) > 0 or self.open_slots(SUFFIX) > 0
        return self.open_slots(which) > 0

    def families(self):
        """지금 붙어 있는 모드들의 **무리**. 같은 무리는 하나만 붙는다."""
        out = set()
        for m in self.mods():
            for f in (m.get("families") or "").split(","):
                if f:
                    out.add(f)
        return out

    def can_take(self, mod):
        """이 모드를 지금 붙일 수 있나 — 자리와 **무리**를 본다.

        🔴 무리를 안 보면 「생명력 최대치」가 두 번 붙는다. 시뮬레이터의 급소다.
        """
        gen = mod.get("gen")
        if gen not in (PREFIX, SUFFIX):
            return False
        if self.open_slots(gen) <= 0:
            return False
        have = self.families()
        return not any(f and f in have for f in (mod.get("families") or "").split(","))

    def flag(self, name):
        """등급이 가진 깃발 (클라이언트 값). 모르는 등급이면 **막지 않는다**."""
        if not self.rules:
            return True
        c = self.rules.cls.get(self.cls_en)
        return True if c is None else bool(c.get(name))

    def rollable_implicits(self):
        """암시에 **굴릴 값이 있나** (축복의 오브를 쓸 수 있나).

        범위 표기 `(a~b)` 가 있으면 굴릴 것이 있다는 뜻이다.
        """
        return any("~" in (t or "") for t in self.implicits)


# ── 제작 방법의 전제조건 ────────────────────────────────────────────────
# 🔴 craftofexile `poec_cmethods.currency` 에서 **그대로 옮긴 것**이다 (지어내지 않았다).
#    말은 저쪽 것, 판정은 우리 클라이언트 자료로 한다 (파일 첫머리 설명).
#      rarity   그 희귀도여야 한다
#      not_rarity  그 희귀도면 안 된다
#      open     빈 자리가 있어야 한다 (any | prefix | suffix)
#      affixes  붙어 있는 모드가 최소 몇 개
#      ilvl     아이템 레벨이 최소 얼마
#      flags    등급이 가져야 하는 깃발 (can_upgrade · can_influence …)
#      needs    아이템 상태 (influenced · woke · eldritched · dominance · dualeldritch)
#      nots     그 상태면 안 된다
METHODS = {
    "transmute":  {"rarity": NORMAL},
    "alteration": {"rarity": MAGIC},
    "augmentation": {"rarity": MAGIC, "open": "any"},
    "regal":      {"rarity": MAGIC, "flags": ["upgrade"]},
    "alchemy":    {"rarity": NORMAL, "flags": ["upgrade"]},
    "chaos":      {"rarity": RARE, "flags": ["upgrade"]},
    "exalted":    {"rarity": RARE, "flags": ["upgrade"], "open": "any"},
    "scour":      {"not_rarity": NORMAL},
    "annul":      {"affixes": 1, "not_rarity": NORMAL},
    "blessed":    {"flags": ["rollable_implicits"]},
    "divine":     {"affixes": 1, "not_rarity": NORMAL},
    "woke":       {"ilvl": 68, "needs": ["woke"], "flags": ["influence", "upgrade"]},
    # 🔴 **지배의 오브** (CX장) — 저쪽 말고 **클라이언트 설명 글**이 근거다
    #    (`Metadata/Items/Currency/CurrencyUpgradeInfluenceMod` · Action `upgrade_influence_mod`) —
    #      「영향을 받은 속성이 2개 이상 부여된 아이템에서 영향을 받은 속성을 1개 제거합니다.
    #        다른 1개의 속성은 업그레이드합니다.
    #        업그레이드하는 속성의 등급이 가장 높은 상태라면, 해당 속성은 고양된 속성으로 바뀝니다.
    #        고양된 속성을 업그레이드하는 경우 해당 수치는 무작위로 변경됩니다.
    #        **갑옷, 장화, 장갑, 투구에 사용할 수 있습니다.**」
    #    ⚠ 저쪽(craftofexile)에는 **부위 제한도 「2개 이상」도 없다.** 클라이언트가 더 자세하다
    "maven":      {"ilvl": 68, "not_rarity": NORMAL, "inf_affixes": 2,
                   "classes": ("Body Armour", "Boots", "Gloves", "Helmet"),
                   "flags": ["influence", "upgrade"]},
    # 🔴 **각인** (CX장) — 야수 제작으로 **매직 아이템의 사본**을 뜬다 (크라칸 물렁이 ·
    #    `bestiary_recipe` 의 「각인본 생성」). 되돌리는 쪽 문구는 클라이언트 그대로다
    #    (`CurrencyImprint` · Action `restore_imprint`) —
    #      「원본을 대상으로 각인된 아이템을 복구합니다. **분열된 아이템에는 적용할 수 없습니다.**」
    #    ⚠ 만드는 쪽의 「분열이면 안 된다」는 craftofexile 것이다 (`cannot: {fractured:true}`).
    #      두 근거를 갈라 적어 둔다
    "imprint":    {"rarity": MAGIC, "nots": ["fractured"]},
    "restimprint": {"need_imprint": True, "nots": ["fractured"]},
    # 🔴 **분열의 오브 — 전제조건을 클라이언트 설명 글로 확정했다** (2026-08-09 · 사용자 제보).
    #    BC장부터 「저쪽 대로면 일반 아이템에도 걸린다 · 근거를 못 찾았다」로 남겨 둔 자리인데,
    #    사용자가 인게임 툴팁을 찍어 보내 줘서 갈렸다. **설명 글에 다 있었다** —
    #
    #      Description  「**속성이 4개 이상**인 **희귀** 아이템 1개의 무작위 속성 1개를
    #                    분열시켜 고정합니다.」
    #      Directions   「… **영향을 받았거나 분열된** 아이템에는 사용할 수 없습니다.」
    #                   (`CurrencyItems` 한국어판 · `CurrencyFractureRare`)
    #
    #    → 희귀 · **모드 4개 이상** · 영향력 없음 · 이미 분열 아님.
    #    ⚠ 예전에는 희귀도도 개수도 안 봤다 — **빈 일반 아이템에도 걸렸다.**
    #
    #    ⛔ **`eldritched` 는 뺐다** (2026-08-09 · 사용자 지적 —「엘드리치는 분열이랑 상관 없어」).
    #       근거가 둘이 같은 말을 한다 —
    #         ㉠ 클라이언트 `Directions` 가 막는 것으로 적은 것은 **영향력·분열 둘뿐**이다
    #         ㉡ 게임을 하는 사람이 상관없다고 한다
    #       막고 있던 것은 **craftofexile 뿐**이었다 (`cannot: {eldritched:true}`).
    #       ⚠ 저쪽이 낡은 자리가 이번이 **셋째**다 — 재조합기(센티넬판 · CS장) ·
    #         공명기 전제조건(연금술 시절 · DA장) · 이것. **저쪽과 갈리면 클라이언트가 이긴다.**
    "fracturing": {"rarity": RARE, "affixes": 4, "flags": ["upgrade"],
                   "nots": ["influenced", "fractured"]},
    "vaal":       {"flags": ["corrupt"]},
    "veiled":     {"rarity": RARE, "flags": ["veiled", "upgrade"], "open": "any"},
    "veiledchaos": {"rarity": RARE, "flags": ["veiled", "upgrade"]},
    # 🔴 **개봉** — 붙은 가려진 모드를 셋 중 하나로 고른다 (5단계)
    "unveil":     {"need_veiled": True},
    # 🔴 **에센스** — 정해진 모드 하나를 박고 나머지를 굴린다.
    #    일반은 레어로 올리고 레어는 다시 굴린다. **매직에는 못 쓴다**
    #    (저쪽 `poec_cmethods.essence.cannot = {rarity:"magic"}` · 인게임도 그렇다)
    #    🔴 **메타모드가 붙어 있으면 못 쓴다** (DX장 · 저쪽 `/metamods` 「Prevents usage」)
    "essence":    {"flags": ["upgrade"], "not_rarity": MAGIC, "no_metamod": True},
    # 🔴 **수확 「〈태그〉 재련」** (DY장) — 태그 하나가 보장되는 카오스 오브다.
    #    전제조건은 카오스와 같다 (희귀 아이템을 재련한다).
    #    ⚠ 메타모드가 막는지는 **저쪽 표에 적혀 있다** — 잠금은 「재련의 지우는 쪽에」
    #      걸리고(Applies to the remove part) 공격/시전 불가는 **안 걸린다**.
    #      우리 `clear()` 가 잠금을 이미 보므로 그대로 두면 저쪽과 같아진다
    "harvest":    {"rarity": RARE},
    # 🔴 **수확 「저항·피해 맞바꾸기」 열둘** (2026-08-09 · 사용자 지시) —
    #    「냉기 저항을 부여하는 속성 1개를 화염 저항을 부여하는 **비슷한 등급**의 속성으로 변경」
    #    ⚠ 재련이 아니라 **한 자리만 갈아 끼운다** — 나머지 모드는 그대로다.
    #      그래서 `clear()` 를 안 부르고, 자리 수도 안 바뀐다.
    "harvest_swap": {"rarity": RARE},
    # 🔴 **장인의 작업대** — 굴리는 게 아니라 **골라 붙인다.** 아이템당 하나뿐
    "bench":      {"open": "any", "no_crafted": True, "not_rarity": NORMAL},
    # 🔴 **화석 + 공명기 — 희귀 아이템에만 쓴다** (DA장 · 인게임이 근거다).
    #    지금 리그(3.29)에 남아 있는 공명기는 **혼돈 공명기** 넷뿐이고, 그것은
    #    **카오스 오브에 대응**한다. 그래서 전제조건도 `chaos` 와 똑같이 둔다.
    #      인게임    일반 아이템에 쓰면 「**희귀 아이템이 아닙니다.**」 (사용자가 눌러 봤다)
    #      클라이언트 「**희귀 아이템**을 재련해 무작위 신규 속성 부여」 ·
    #                「우클릭한 뒤, **희귀 아이템**을 좌클릭해 적용」 (`delve_currency_reroll`)
    #      poewiki   「Chaotic and Alchemical Resonators function similarly to
    #                 Chaos Orb and Orb of Alchemy respectively」 ·
    #                무자비판(연금술)만 「can only be applied to **normal** rarity items」
    #      poedb·maxroll 도 같다
    #    ⛔ **여기서 craftofexile 과 갈린다** (저쪽은 `cannot={rarity:"magic"}` 이라
    #      일반에도 걸린다). 저쪽이 **연금술 공명기 시절 규칙**을 그대로 두고 있는 것이다 —
    #      재조합기가 센티넬판인 것과 같은 자리다 (CS장). **인게임이 이긴다.**
    #    굴러가는 것은 같고 **가중치만** 화석이 바꾼다 —
    #    그 계산은 `Pool` 이 미리 해 둔다 (`fossil_spec` · `fossil_mult`).
    # ⚠ 「화석을 담았나」는 `can()` 이 못 본다 (`can` 은 아이템만 받는다). `apply()` 가 본다
    #    🔴 **메타모드가 붙어 있으면 못 쓴다** (DX장 · 저쪽 `/metamods` 「Prevents usage」)
    "fossil":     {"rarity": RARE, "flags": ["upgrade"], "no_metamod": True},
    # 🔴 **촉매(기폭제)** — 퀄리티를 1 올린다. 「반지나 목걸이, 허리띠에」만 쓴다.
    #    ⚠ 어느 부위인지는 `can()` 이 못 가린다 (태그를 봐야 한다) → `apply()` 가 본다.
    #      타락한 아이템은 `can()` 이 이미 막는다 (더럽혀진 기폭제는 안 만들었다)
    "catalyst":   {},
}
# 🔴 **촉매를 바를 수 있는 부위와 한도.** 공식 문구 그대로다 (poedb /kr/Catalysts) —
#    「퀄리티를 추가하여 **반지나 목걸이, 허리띠**에 부여된 … 속성을 향상합니다.
#      **기존 퀄리티 유형을 대체합니다.**」 · 「중첩 개수: 1 / **20**」
CATALYST_SLOTS = ("ring", "amulet", "belt")
QUALITY_MAX = 20
# 영향력 엑잘 여섯 — 전제조건이 똑같아서 한 번에 만든다.
#
# 🔴 **근거는 클라이언트다** (2026-08-09 · 사용자 지적 「니가 궁금한거 화폐 툴팁에 있어」) —
#      `CurrencyAddModToRareShaper` 「희귀 아이템에 쉐이퍼 영향력 및 신규 쉐이퍼 속성 추가」
#      Directions 「… **영향을 받지 않은 고레벨 희귀 아이템**을 좌클릭해 적용할 수 있습니다.
#                  희귀 아이템은 최대 6개의 무작위 속성을 가질 수 있습니다.」
#    → 희귀 · 고레벨(68) · 영향력 없음 · 빈 자리 있음.
#
# 🔴 **`eldritched` 는 여기서는 맞다** — 툴팁에는 없지만 **오류 문구가 따로 있다** —
#      `ItemErrorHasEldritchImplicit`
#      「작열의 총주교 속성 또는 세계 포식자 속성이 부여된 아이템에는 **영향력을 추가할 수 없습니다.**」
#    ⚠ **분열의 오브와 반대 방향이다.** 분열은 엘드리치를 안 막고(툴팁·사용자 확인),
#      영향력 엑잘은 막는다(오류 문구). 저쪽 표를 통째로 베끼면 이 둘을 못 가른다 —
#      **화폐마다 제 툴팁과 제 오류 문구를 봐야 한다.**
# ⚠ 거꾸로도 맞다 — 엘드리치 화폐(`Grand Eldritch Ember`) 툴팁이
#   「쉐이퍼, 엘더, 또는 엘더슬레이더의 영향력을 받은 아이템에는 사용할 수 없습니다」라고 적는다.
#   둘은 **서로 못 붙는 짝**이고, 우리는 영향력 쪽에서만 막으면 된다
#   (엘드리치를 거는 단추는 시뮬레이터에 없다 — `Item.eldritch` 는 상태로만 든다).
for _inf in INFLUENCES:
    METHODS[_inf] = {"rarity": RARE, "ilvl": 68, "open": "any",
                     "flags": ["influence", "upgrade"],
                     "nots": ["influenced", "fractured", "eldritched"]}

# 상태 이름 → 어떻게 재나. 판정을 한 곳에 모아 둔다
_STATE = {
    "influenced": lambda it: bool(it.influences),
    "eldritched": lambda it: bool(it.eldritch),
    "fractured": lambda it: it.fractured,
    "corrupted": lambda it: it.corrupted,
    # 각성자의 오브는 **영향력이 서로 다른 두 아이템**을 합친다. 여기서는
    # 「영향력이 하나 있는 아이템인가」만 본다 (짝은 시뮬레이터가 고른다)
    "woke": lambda it: len(it.influences) == 1,
    "dominance": lambda it: bool(it.eldritch),
    "dualeldritch": lambda it: len(it.eldritch) == 2,
}


# ══ 🔴 영향력 모드 · 고양된 모드 (CX장) ═══════════════════════════════
# 지배의 오브가 보는 것들이다. **가중치 태그**로 가른다 —
# 영향력 모드의 가중치는 `body_armour_shaper:400,default:0` 꼴이라 `_<영향력>` 태그가 있다.
# 🔴 **고양된 모드는 값이 0 이지만 태그는 그대로 있다** (`body_armour_shaper:0`) —
#    그래서 값이 아니라 **태그가 있나**로 봐야 둘 다 잡힌다.
# ══ 🔴 메타모드 (DX장 · craftofexile `/metamods` · 사용자 지시) ═══════════
# 작업대에서 붙이는 **다른 제작을 바꾸는 제작**이다. 다섯이 있고 자료는 원래부터
# `craft_mod`(domain='bench') 에 있었는데 **효과가 하나도 안 만들어져 있었다.**
#
#   lock_prefix  「접두어 변경 불가」  (접미 자리를 먹는다)  신성한 오브 x2
#   lock_suffix  「접미어 변경 불가」  (접두 자리를 먹는다)  신성한 오브 x2
#   no_attack    「공격 속성 부여 불가」                     신성한 오브
#   no_caster    「시전 속성 부여 불가」                     신성한 오브
#   multi        「제작 속성 부여 최대 3개 보유 가능」         신성한 오브 x2
#
# ⚠ **저쪽이 스스로 적어 둔 경고를 옮겨 둔다** — 「이 상호작용은 패치 노트에 없이
#   바뀌는 일이 잦다」. 그러니 여기 규칙이 게임과 어긋나 보이면 **저쪽 표를 다시 볼 것.**
METAMOD = {
    "StrMasterItemGenerationCannotChangePrefixes": "lock_prefix",
    "DexMasterItemGenerationCannotChangeSuffixes": "lock_suffix",
    "IntMasterItemGenerationCannotRollAttackAffixes": "no_attack",
    "StrDexMasterItemGenerationCannotRollCasterAffixes": "no_caster",
    "StrIntMasterItemGenerationCanHaveMultipleCraftedMods": "multi",
}
# 「공격/시전 속성 부여 불가」가 막는 태그
_META_TAG = {"no_attack": "attack", "no_caster": "caster"}
CRAFT_CAP, CRAFT_CAP_MULTI = 1, 3      # 작업대 모드 한도 (다중 제작이면 셋)


def metamods(item):
    """이 아이템에 붙어 있는 **메타모드 갈래**들 → 집합."""
    return {METAMOD[m["id"]] for m in item.mods() if m.get("id") in METAMOD}


def craft_cap(item):
    """작업대 모드를 몇 개까지 붙일 수 있나 — **다중 제작이 있으면 셋**.

    ⚠ 다중 제작 **자신도 한 자리를 센다** (저쪽 basics 그대로 —
      「This crafted modifier is itself counted as a modifier」).
    """
    return CRAFT_CAP_MULTI if "multi" in metamods(item) else CRAFT_CAP


def meta_blocked_tags(item):
    """새 모드에 **붙으면 안 되는 태그**들 (「공격/시전 속성 부여 불가」)."""
    ms = metamods(item)
    return {t for k, t in _META_TAG.items() if k in ms}


def _has_tag(mod, tag):
    return tag in [t.strip() for t in ((mod or {}).get("tags") or "").split(",")]


# ══ 🔴 수확 「저항·피해 맞바꾸기」 열둘 (2026-08-09) ════════════════════════
#
# 「냉기 저항을 부여하는 속성 1개를 화염 저항을 부여하는 **비슷한 등급**의 속성으로 변경」
#
# DY장이 「무리·티어로 짝을 찾으면 된다」로 남겨 둔 자리다. 실제로 그러면 됐다 —
#
#   ① **어느 모드를 바꾸나**  스탯 id 로 고른다 (글이 아니라 자료로)
#        저항  `base_fire_damage_resistance_%`
#        피해  `…_added_fire_damage` · `fire_damage_+%` …
#   ② **무엇으로 바꾸나**    무리 이름에서 **원소 낱말만** 갈아 끼운다
#        `ColdResistance` → `FireResistance` · `LocalColdDamage` → `LocalFireDamage`
#   ③ **어느 등급으로**     `tier` 가 같은 것. 없으면 제일 가까운 것
#        (한 기본형의 풀에서 세 무리의 티어 수가 같다 — 빌더가 검산한다)
#
# ⚠ 짝이 없는 무리는 **못 바꾼다** (`AvatarOfFire` 같은 화염 전용 구조). 그게 맞다.
ELEM_FAMILY = {"fire": "Fire", "cold": "Cold", "lightning": "Lightning"}


def _swap_match(mod, elem, kind):
    """이 모드가 「〈원소〉 〈저항/피해〉를 부여하는 속성」인가 — **스탯 id 로 본다.**"""
    stats = [s.strip() for s in ((mod or {}).get("stats") or "").split(",") if s.strip()]
    if kind == "res":
        return any(("%s_damage_resistance_" % elem) in s for s in stats)
    # 피해 — 저항 스탯은 뺀다 (`base_fire_damage_resistance_%` 가 걸리면 안 된다)
    return any(elem in s and "damage" in s and "resistance" not in s for s in stats)


def swap_sources(item, elem, kind):
    """이 아이템에서 바꿀 수 있는 모드들. 무리에 그 원소 낱말이 있어야 짝을 찾을 수 있다."""
    cap = ELEM_FAMILY.get(elem, "")
    return [m for m in item.mods()
            if cap and cap in (m.get("family") or "") and _swap_match(m, elem, kind)]


def swap_target(pool, mod, src, dst):
    """`mod` 를 `dst` 원소의 **같은 등급** 모드로 바꾼 것 → 없으면 None."""
    s, d = ELEM_FAMILY.get(src, ""), ELEM_FAMILY.get(dst, "")
    fam = mod.get("family") or ""
    if not s or not d or s not in fam:
        return None
    want = fam.replace(s, d)
    same = [m for m in pool.mods
            if (m.get("family") or "") == want and m.get("gen") == mod.get("gen")]
    if not same:
        return None
    t = mod.get("tier") or 1
    # 같은 티어를 먼저, 없으면 제일 가까운 티어 (「비슷한 등급」)
    same.sort(key=lambda m: (abs((m.get("tier") or 1) - t), m.get("tier") or 1))
    return same[0]


def meta_ok(item, mod):
    """이 모드를 **새로 붙여도 되나** — 메타모드가 막는 태그를 안 가졌나."""
    return not any(_has_tag(mod, t) for t in meta_blocked_tags(item))


def mod_influence(mod):
    """이 모드가 **어느 영향력의 것인가** → 영향력 id 아니면 빈 글자."""
    for pair in ((mod or {}).get("weights") or "").split(","):
        tag = pair.rsplit(":", 1)[0].strip()
        for inf in INFLUENCES:
            if tag.endswith("_" + inf):
                return inf
    return ""


def is_elevated(mod):
    """**고양된(Elevated) 모드**인가 — `craft_mod.elevated` (`build_maven.py`).

    ⚠ id 의 `Uber` 는 고양된 것이 **아니다** (쉐이퍼·엘더의 평범한 모드다 · CU장).
    """
    return bool((mod or {}).get("elevated"))


def influenced_mods(item, gen=None):
    """아이템에 붙어 있는 **영향을 받은 속성**들 (지배의 오브가 세는 것)."""
    return [m for m in item.mods(gen) if mod_influence(m)]


def can(method, item):
    """이 방법을 지금 쓸 수 있나 → `(True, "")` 아니면 `(False, 이유)`.

    이유는 **영어 코드**다 — 화면에서 한글로 옮긴다.
    """
    r = METHODS.get(method)
    if r is None:
        return False, "unknown_method"
    # 🔴 **타락한 아이템에는 아무것도 못 쓴다 — 바알 오브도 못 쓴다** (DE장 · 인게임).
    #    예전에는 `method not in ("vaal",)` 로 바알만 빼 뒀는데, 그래서 굳혀 놓은
    #    아이템에 **바알 단추 하나만 살아** 있었다 (사용자 지적 — 「바알 오브를 바르면
    #    원래 더 진행이 안 될 거잖아」). 인게임에서 타락한 아이템에 바알 오브를 대면
    #    쓸 수 없다. 이제 굳히면 **모든 단추가 잠긴다.**
    if item.corrupted:
        return False, "corrupted"
    if "rarity" in r and item.rarity != r["rarity"]:
        return False, "need_rarity_" + r["rarity"]
    if "not_rarity" in r and item.rarity == r["not_rarity"]:
        return False, "bad_rarity_" + r["not_rarity"]
    # 🔴 **유니크라고 다 막으면 안 된다** (2026-08-09 · 사용자 지적 —
    #    「유니크의 경우 바알, 디바인 빼고는 안 돈다」). 예전에는 **통째로** 막고 있었다.
    #    근거는 화폐마다 제 툴팁이다 (`CurrencyItems` 한국어판) —
    #      신성한 오브  「**마법, 희귀, 고유** 아이템을 좌클릭해 적용할 수 있습니다」
    #      바알 오브    「**다른 아이템**을 좌클릭해 타락시킬 수 있습니다」  (제한 없음)
    #      축복의 오브  「**다른 아이템**을 좌클릭해 적용할 수 있습니다」    (제한 없음)
    #    ⚠ 셋 다 **값만 굴리거나 타락시키는 것**이라 접두·접미를 안 건드린다 —
    #      유니크에 되는 것이 그것뿐인 까닭이 그거다.
    #    ⚠ 신성한·축복은 화면이 따로 잠근다 (`NO_VALUE_ROLL` — 우리는 값을 안 굴린다).
    #      그래서 유니크에서 실제로 살아나는 단추는 **바알 하나**다. 그래도 규칙은
    #      게임대로 적어 둔다 — 값 굴리기가 생기면 그때 화면만 풀면 된다.
    if item.rarity == UNIQUE and method not in UNIQUE_OK:
        return False, "unique"
    if "ilvl" in r and item.ilvl < r["ilvl"]:
        return False, "need_ilvl_%d" % r["ilvl"]
    if "affixes" in r and item.n_affixes() < r["affixes"]:
        return False, "need_affixes_%d" % r["affixes"]
    for f in r.get("flags", ()):
        if f == "rollable_implicits":
            if not item.rollable_implicits():
                return False, "no_rollable_implicits"
        elif not item.flag(f):
            return False, "class_cannot_" + f
    for s in r.get("needs", ()):
        if not _STATE[s](item):
            return False, "need_" + s
    for s in r.get("nots", ()):
        if _STATE[s](item):
            return False, "is_" + s
    # 🔴 아이템 하나에 **작업대 모드는 하나뿐** — 단 **다중 제작이 있으면 셋**이다
    #    (DX장 · 저쪽 basics 「this item can have up to three crafted modifiers」)
    if r.get("no_crafted") and len(item.crafted) >= craft_cap(item):
        return False, "already_crafted"
    # 🔴 **화석·에센스는 메타모드가 붙어 있으면 못 쓴다** (DX장 · 저쪽 `/metamods` 표의
    #    「Prevents usage」). 네 갈래 다 그렇다 — 다중 제작만은 안 막는다
    if r.get("no_metamod") and (metamods(item) - {"multi"}):
        return False, "metamod_blocks"
    # 개봉은 **안 연 가려진 모드가 있어야** 한다
    if r.get("need_veiled") and not item.veiled:
        return False, "no_veiled"
    # 🔴 **부위 제한** (CX장) — 지배의 오브는 「갑옷, 장화, 장갑, 투구에 사용할 수 있습니다」
    if "classes" in r and item.cls_en not in r["classes"]:
        return False, "class_not_allowed"
    # 🔴 **영향을 받은 속성이 몇 개 붙어 있나** (CX장) — 지배의 오브는 둘 이상이어야 한다
    if "inf_affixes" in r and len(influenced_mods(item)) < r["inf_affixes"]:
        return False, "need_inf_affixes_%d" % r["inf_affixes"]
    # 각인 되돌리기는 **떠 둔 사본이 있어야** 한다
    if r.get("need_imprint") and getattr(item, "imprint", None) is None:
        return False, "no_imprint"
    if "open" in r:
        which = r["open"]
        if not item.has_open(which):
            return False, "no_open_" + which
    return True, ""


def usable(item):
    """지금 쓸 수 있는 방법 전부 (영어 id 목록 · 정해진 차례로)."""
    return [k for k in sorted(METHODS) if can(k, item)[0]]


# ── 자료에서 아이템 만들기 ──────────────────────────────────────────────
def load_rules(con):
    return Rules(con)


def make_item(con, base_en, rules=None, ilvl=100, rarity=NORMAL, quality=0):
    """`craft_base` 한 줄로 아이템을 만든다.

    ⚠ `class_rule` 의 열쇠는 `ItemClasses.Id`(영문)인데 `craft_base` 는 한글 등급만
      들고 있다. 그래서 한글 등급 → 영문 등급을 `class_rule` 에서 되찾는다.
      **한글로 잇는 유일한 자리**라 여기 한 곳에 가둬 둔다 (바깥 로직은 영어만 본다).
    """
    con.row_factory = sqlite3.Row
    b = con.execute("SELECT * FROM craft_base WHERE en=?", (base_en,)).fetchone()
    if b is None:
        return None
    cls_en = ""
    r = con.execute("SELECT cls_en FROM class_rule WHERE cls_ko=? AND cls_ko<>''",
                    (b["cls_ko"],)).fetchone()
    if r:
        cls_en = r[0]
    keys = b.keys()
    return Item(base=dict(b), cls_en=cls_en,
                tags=[t for t in (b["tags"] or "").split(",") if t],
                ilvl=ilvl, rarity=rarity, rules=rules, quality=quality,
                implicits=[x for x in ((b["implicit_ko"] or "").split("\n")
                                       if "implicit_ko" in keys else []) if x],
                # ⚠ 열이 없는 옛 DB 에서도 죽지 않게 `keys` 를 본다 (암시와 같은 처리)
                enchants=[x for x in ((b["enchant_ko"] or "").split("\n")
                                      if "enchant_ko" in keys else []) if x])


# ═══ 2단계 — 실제로 굴린다 ═════════════════════════════════════════════
# 🔴 **접두/접미가 몇 개 붙나.** craftofexile `affNumProbs` 를 그대로 옮겼다
#    (`package.js` · 분석 문서 4-2절). 열쇠는 **한 쪽 한도**다 —
#      3 장비 레어 · 2 주얼 레어 · 1 매직
#    장비 레어는 모드 4개가 65% · 5개 25% · 6개 10% 라는 뜻이다.
#    ⚠ 지어낸 값이 아니다. 합이 1 인지 `t_sim` 이 잰다.
AFFIX_COUNT = {
    3: [(1, 3, 0.2166666666666667), (3, 1, 0.2166666666666667), (2, 2, 0.2166666666666667),
        (2, 3, 0.125), (3, 2, 0.125), (3, 3, 0.1)],
    2: [(2, 1, 0.325), (1, 2, 0.325), (2, 2, 0.35)],
    1: [(1, 0, 0.25), (0, 1, 0.25), (1, 1, 0.5)],
}


# 🔴 **화석 여럿을 어떻게 겹치나** — craftofexile 의 `poec_cFosMode` 그대로다.
#    주소의 `&l=` 이 이 값이고 **저쪽 기본값은 "a"(덧셈)** 이다. 저쪽 설명 그대로 —
#      Additive       "This is the most commonly agreed way they function"
#      Multiplicative "This is unlikely"
#    ⚠ 예전에는 우리가 늘 곱했다. 주석에는 「저쪽 기본 모드가 곱셈이다」라고 적혀 있었는데
#      **거짓이었다** — 저쪽 기본은 덧셈이고, 우리 값은 저쪽 `l=m` 과 똑같았다.
#      (분광+차디찬 화석 · 우주의 판금 갑옷 접미 — 저쪽 l=a 210,200 / l=m 562,200 = 우리 것)
#    🔴 **더하는 쪽만 갈린다. 깎는 쪽(neg)은 어느 모드에서도 늘 곱셈이다** (저쪽 코드 그대로).
FOSSIL_MODE = "a"


def fossil_spec(fossils, mode=None):
    """화석 여럿 → `(pos, neg, blocks)`. 값은 **백분율을 100 으로 나눈 것**이다.

    craftofexile 의 `poec_workoutFOMTypes` 를 그대로 옮겼다 (`package.js` 1500줄).

        값이 0        → 그 태그는 **막힌다**
        값/100 < 1    → neg 쪽에 **곱한다** (모드와 상관없이 늘 곱셈)
        값/100 >= 1   → pos 쪽에 **더한다** (`mode="m"` 이면 곱한다)
    """
    mode = mode or FOSSIL_MODE
    pos, neg, blocks = {}, {}, set()
    for f in fossils or ():
        merged = {}
        for col in ("more", "less"):
            for pair in ((f.get(col) or "") if isinstance(f, dict) else "").split(","):
                if ":" in pair:
                    t, v = pair.rsplit(":", 1)
                    try:
                        merged[t] = int(v)
                    except ValueError:
                        pass
        for t, v in merged.items():
            if v == 0:
                blocks.add(t)
                continue
            x = v / 100.0
            if x < 1:
                neg[t] = neg.get(t, 1.0) * x
            elif mode == "a":
                pos[t] = pos.get(t, 0.0) + x
            else:
                pos[t] = pos.get(t, 1.0) * x
    return pos, neg, blocks


def fossil_mult(mod_tags, spec, mode=None):
    """이 모드에 곱할 값. 막히면 0.

    🔴 **모드가 태그를 여럿 가지면 다 겹친다** — 첫 태그만 보는 게 아니다
       (등장 가중치의 「먼저 맞는 태그가 이긴다」와 **규칙이 다르다**. 헷갈리기 쉽다).
       겹치는 법은 `FOSSIL_MODE` 다 — 더하는 쪽은 덧셈, 깎는 쪽은 늘 곱셈.
       (분광 ×6 elemental + 차디찬 ×10 cold → 냉기 저항은 ×16 이지 ×60 이 아니다)
    """
    mode = mode or FOSSIL_MODE
    pos, neg, blocks = spec
    p = n = None
    for t in mod_tags:
        if t in blocks:
            return 0.0
        if t in pos:
            p = pos[t] if p is None else (p + pos[t] if mode == "a" else p * pos[t])
        if t in neg:
            n = neg[t] if n is None else n * neg[t]
    return (1.0 if p is None else p) * (1.0 if n is None else n)


class Pool(object):
    """이 기본형에 굴러갈 수 있는 모드 전부 + 가중치. **한 번 만들어 두고 쓴다.**

    ⚠ `poe_db.craft_mods` 는 도메인 전체를 훑고 티어까지 매긴다. 굴릴 때마다 부르면
      시뮬레이터가 기어간다 — 여기서 한 번만 부른다.
    """

    def __init__(self, con, item, influence=None, fossils=None, fos_mode=None):
        """`influence` 는 하나여도 되고 **둘 이상(목록)이어도 된다.**

        🔴 아이템 하나에 영향력이 **둘까지** 붙는다 (각성자의 오브로 합친다).
           엘더+쉐이퍼 갑옷이면 두 쪽 모드가 다 굴러가므로 풀도 둘을 다 얹어야 한다.

        `fossils` 를 주면 **가중치를 그 자리에서 고쳐 둔다** — 화석은 「무엇이 굴러가나」가
        아니라 「얼마나 자주 굴러가나」를 바꾸는 것이라 풀에 녹여 두는 것이 맞다.
        """
        import poe_db as PDB
        self.influences = ([] if not influence else
                           [influence] if isinstance(influence, str) else list(influence))
        tags = (PDB.with_influence(con, item.tags, self.influences)
                if self.influences else item.tags)
        self.mods = PDB.craft_mods(con, tags, ilvl=item.ilvl,
                                   domain=_domain_of(item.tags))
        self._inf_ids = {}          # 영향력별 모드 id 집합 (`influence_ids` 가 채운다)
        self.fossils = list(fossils or [])
        self.fos_mode = fos_mode or FOSSIL_MODE
        if self.fossils:
            spec = fossil_spec(self.fossils, self.fos_mode)
            out = []
            for m in self.mods:
                mt = [t for t in (m.get("tags") or "").split(",") if t]
                w = m["weight"] * fossil_mult(mt, spec, self.fos_mode)
                if w <= 0:
                    continue                      # 막혔거나 0 이면 아예 안 굴러간다
                out.append(dict(m, weight=w))
            self.mods = out
        self.by_gen = {PREFIX: [m for m in self.mods if m["gen"] == PREFIX],
                       SUFFIX: [m for m in self.mods if m["gen"] == SUFFIX]}
        # 🔴 **가려진 모드는 딴 묶음이다** (`domain='veiled'` 258개). 평범하게 굴러가는
        #    풀에 섞으면 안 된다 — 개봉할 때만 여기서 셋을 뽑는다 (5단계)
        try:
            # 🔴 `cls_ko` 를 같이 넘긴다 — 장인 전용 장막 모드의 **부위**가 그것으로 갈린다
            self.veiled = PDB.craft_mods(con, item.tags, ilvl=item.ilvl, domain="veiled",
                                         cls_ko=(item.base or {}).get("cls_ko"))
        except Exception:
            self.veiled = []
        # 🔴 **고양된(Elevated) 모드도 딴 묶음이다** (CX장 · 247개). 가중치가 0 이라
        #    `craft_mods()` 가 버리고 평범한 풀에는 아예 안 들어온다 — 그게 맞다
        #    (그냥은 절대 안 굴러가고 **지배의 오브로만** 붙는다).
        #    id 로 바로 찾을 수 있게 dict 로 들고 있는다 (`_maven_upgrade` 가 쓴다).
        #    ⚠ **영향력을 얹은 태그**(`tags`)로 골라야 한다 — 고양된 모드의 태그는
        #      `body_armour_shaper` 라서 기본형 태그(`body_armour`)로는 하나도 안 걸린다
        try:
            self.elevated = {m["id"]: m for m in PDB.elevated_mods(con, tags)}
        except Exception:
            self.elevated = {}
        # 옛 이름 — 하나일 때만 값이 있다 (`apply` 는 `influences` 를 본다)
        self.influence = self.influences[0] if len(self.influences) == 1 else None

    def has_influence(self, inf):
        return inf in self.influences

    def influence_ids(self, inf):
        """그 영향력 **덕분에** 굴러가는 모드의 id 집합.

        🔴 영향력 엑잘 오브(쉐이퍼의 엑잘티드 오브 …)가 뽑는 풀이 이것이다.
           기본 풀은 안 뽑는다 — 인게임도 craftofexile 도 그렇다.

        가르는 법은 `poe_db.with_influence` 가 기대는 그 규칙 그대로다 —
        영향력 모드의 가중치는 `body_armour_shaper:400,default:0` 꼴이라
        **`_<영향력>` 으로 끝나는 태그에 0 보다 큰 값**이 붙어 있다.
        """
        if inf not in self._inf_ids:
            suf = "_" + inf
            ids = set()
            for m in self.mods:
                for pair in (m.get("weights") or "").split(","):
                    t, _, v = pair.rpartition(":")
                    if t.endswith(suf) and v.strip().isdigit() and int(v) > 0:
                        ids.add(m.get("id"))
                        break
            self._inf_ids[inf] = ids
        return self._inf_ids[inf]

    def candidates(self, item, gen, only=None):
        """지금 붙일 수 있는 것만 (자리·무리를 본 뒤).

        `only` — id 집합. 주면 그 안의 것만 남긴다 (영향력 엑잘이 쓴다).
        """
        have = item.families()
        # 🔴 **메타모드가 막는 태그** (DX장) — 「공격/시전 속성 부여 불가」.
        #    여기서 걸러야 굴리기·확률·조합 확률이 **다 같이** 그 규칙을 본다
        #    (`apply` 안에서만 걸렀다가는 화면의 확률만 옛 값이 된다)
        block = meta_blocked_tags(item)
        out = []
        for m in self.by_gen.get(gen, ()):
            if only is not None and m.get("id") not in only:
                continue
            fs = [f for f in (m.get("families") or "").split(",") if f]
            if any(f in have for f in fs):
                continue
            if block and not meta_ok(item, m):
                continue
            out.append(m)
        return out

    def total_weight(self, item, gen, only=None):
        return sum(m["weight"] for m in self.candidates(item, gen, only))


def _domain_of(tags):
    """기본형 태그 → 모드 도메인. 화면(`poe_convert_gui_v02._domain_of`)과 같은 규칙."""
    if "abyss_jewel" in tags:
        return "abyss_jewel"
    if "jewel" in tags:
        return "jewel"
    if "flask" in tags:
        return "flask"
    if "tincture" in tags:
        return "tincture"
    return "item"


def pick(cands, rng):
    """가중치대로 하나 고른다. 후보가 없으면 None."""
    tot = sum(m["weight"] for m in cands)
    if tot <= 0:
        return None
    x = rng.random() * tot
    for m in cands:
        x -= m["weight"]
        if x < 0:
            return m
    return cands[-1]


def add_mod(pool, item, rng, gen=None, only=None):
    """모드 하나를 굴려 붙인다. 붙인 것을 돌려준다 (못 붙이면 None).

    `gen` 이 없으면 **빈 자리가 있는 쪽 중에서** 고른다 —
    자리 수에 비례하지 않고 **반반**이다 (craftofexile 의 `affNumProbs` 와 같은 셈법).
    `only` — id 집합. 주면 그 안에서만 뽑는다 (영향력 엑잘 오브).
    """
    gens = [g for g in (PREFIX, SUFFIX) if item.open_slots(g) > 0] if gen is None else [gen]
    gens = [g for g in gens if item.open_slots(g) > 0]
    if not gens:
        return None
    rng.shuffle(gens)
    for g in gens:
        m = pick(pool.candidates(item, g, only), rng)
        if m is not None:
            (item.prefixes if g == PREFIX else item.suffixes).append(m)
            return m
    return None


def roll_counts(item, rng):
    """접두 몇 개 · 접미 몇 개로 굴릴 것인가 (`AFFIX_COUNT`).

    ⚠ **접두/접미가 같은 비중이라고 보는 옛 방식**이다. 「모두 몇 개」를 셀 때만 쓴다 —
      나누는 일은 `fill_n` 이 **풀에서 뽑아서** 한다 (CM장). 그대로 두는 것은
      매직·주얼처럼 표가 그대로 맞는 자리와, 밖에서 부르는 검사들 때문이다.
    """
    key = max(1, min(3, item.cap(PREFIX)))
    table = AFFIX_COUNT[key]
    x = rng.random()
    for p, s, w in table:
        x -= w
        if x < 0:
            return p, s
    return table[-1][0], table[-1][1]


# 🔴 **모두 몇 개를 굴리나** (CM장). 장비 레어는 **4개 8 · 5개 3 · 6개 1** 이다 —
#    인게임에 알려진 그 값이고, 저쪽 진단에도 4개 묶음 2/3 · 5개 1/4 · 6개 1/12 로 찍힌다.
#    ⚠ `AFFIX_COUNT` 를 더하면 0.65 / 0.25 / **0.10** 이라 6개가 살짝 후하다.
#      그것 때문에 조합 확률이 0.6%p 남게 어긋났다 — 여기서 바로잡는다.
AFFIX_N = {
    3: [(4, 8.0 / 12), (5, 3.0 / 12), (6, 1.0 / 12)],
    2: [(3, 0.65), (4, 0.35)],
    1: [(1, 0.5), (2, 0.5)],
}


# ══ 🔴 재조합기 (CP·CQ·CU장 · 2026-08-07~08) ═══════════════════════════
# 규칙 출처가 셋이다 — **어디서 왔는지 꼭 갈라 적는다**
#   클라이언트  `RecombinableClasses` 26개 (어느 등급이 되나) ·
#               `Mods.IsEssenceOnlyModifier`·`InfluenceTypes` (전용 모드 갈래 둘 · CU장)
#   poewiki     Mechanics 절 — 아래 표와 뽑는 차례 (**「예측 불가능」 쪽 규칙이다**)
#   인게임 화면  「예측 불가능한 재조합은 항상 성공하지만 … 속성을 선택할 수는 없습니다」 ·
#                성공 확률 3.08% 가 찍힌다 · **작업대로 붙인 것은 못 고른다** ·
#                고르는 한도는 **접두 3 · 접미 3**  (사용자가 찍어 주고 확인해 줬다)
#
# 🔴 「예측 가능」은 딴 규칙이 아니라 **같은 굴림에 조건을 건 것**이다 —
#    원하는 모드를 지정하면 그 결과가 나올 확률만큼 성공한다. 그래서 이 엔진 하나로 둘 다 된다.
#
# poewiki Table 1 — **모아진 개수 → 결과 개수**. 접두·접미를 따로 뽑는다
RECOMB_COUNT = {
    0: [(0, 1.0)],
    1: [(0, 0.41), (1, 0.59)],
    2: [(1, 0.667), (2, 0.333)],
    3: [(1, 0.40), (2, 0.50), (3, 0.10)],
    4: [(1, 0.10), (2, 0.60), (3, 0.30)],
    5: [(2, 0.43), (3, 0.57)],
    6: [(2, 0.30), (3, 0.70)],
}


def recomb_classes(item):
    """이 아이템의 등급이 **재조합이 되는가** — `Rules.recomb` (클라이언트 26개)."""
    r = getattr(item, "rules", None)
    return getattr(r, "recomb", None) if r is not None else None


def can_recomb(a, b=None):
    """재조합에 넣을 수 있나 → `(True, "")` 아니면 `(False, 이유)`.

    `b` 를 주면 **둘을 맞대는 것**까지 본다 (등급이 같아야 한다 — 인게임에서
    갑옷과 장화를 같이 못 넣는다).

    ⚠ 이유 코드는 영어다. 한글은 화면이 붙인다 (이 파일 규칙).
    """
    for it in (a, b):
        if it is None:
            continue
        cls_ok = recomb_classes(it)
        if cls_ok is None or not cls_ok:
            return False, "no_recomb_class_data"
        if it.cls_en not in cls_ok:
            return False, "class_not_recombinable"
        if it.corrupted:
            return False, "corrupted"
        # 🔴 **넣을 모드가 있어야 한다.** 둘 다 맨몸이면 굴려도 맨몸이 나온다.
        #    인게임에서도 일반 아이템은 재조합기에 안 올라간다
        if it.rarity == UNIQUE:
            return False, "unique"
    if b is not None:
        if a.cls_en != b.cls_en:
            return False, "class_differs"
        if not (a.mods() or b.mods()):
            return False, "no_mods_at_all"
    return True, ""


def recomb_pool(a, b, pick=False):
    """재조합에 들어가는 모드 — `{prefix: [...], suffix: [...]}`.

    🔴 **「굴림 풀」과 「고르는 풀」은 다르다** (CV장). 예전에는 하나가 둘을 겸했는데,
       그러다 **인게임에서 본 「못 고른다」를 굴림에까지 넓혀** 적용하고 있었다.

        pick=False  **굴림 풀** — `recombine` 이 뽑는 자리 (예측 불가능한 재조합)
        pick=True   **고르는 풀** — 화면에서 눌러 고를 수 있는 것 (예측 가능한 재조합)

    굴림 풀에서 빼는 것 둘 —
      · **가려진 자리** — 아직 무엇인지 정해지지도 않았다 (모드가 없다)
      · **분열된 모드** — ⚠ 아래 참고. 「못 고른다」만 확인된 자리를 그대로 두고 있다

    고르는 풀에서 **더** 빼는 것 둘 (둘 다 「고를 수 없다」만 인게임에서 확인된 것이다) —
      · **작업대로 붙인 것** — 「대가의 제작」이 늘 흐리다 (CP장).
        🔴 다만 **굴림에는 넘어간다** — poewiki 가 작업대 모드를 **전용 목록에 넣어**
           두었고 보기 글에도 "Multiple Crafted Mods" 가 결과 풀에 들어가 있다 (CV장)
      · **분열된 모드** — 「분열된 속성은 선택할 수 없습니다.」 (CQ장).
        🔴 이것도 **굴림에는 넘어간다** (CW장) — 「fractured modifiers are initially
           pooled with other modifiers」. 다만 **바탕이 분열이 아니면 빠진다** —
           그 판정은 바탕을 고른 뒤라야 하므로 여기가 아니라 `recombine` 이 한다.

    🔴 **「못 고른다」와 「안 넘어간다」는 다른 말이다.** 인게임에서 본 것은 앞엣것뿐인데
       한동안 뒤엣것까지 그렇게 해 두고 있었다 (CV·CW장에서 하나씩 바로잡았다).
    """
    drop = set()
    if pick:
        drop = {id(m) for m in a.crafted} | {id(m) for m in b.crafted}
    out = {}
    for gen in (PREFIX, SUFFIX):
        rows = []
        # ⚠ **어느 아이템에서 왔나**를 알아야 한다 — 같은 모드가 한 쪽에서만 분열일 수 있다.
        #   예전처럼 두 아이템의 분열 id 를 합쳐 놓고 보면 **멀쩡한 쪽까지 빠진다**
        for item in (a, b):
            for m in item.mods(gen):
                if id(m) in drop or m.get("id") == VEILED_ID:
                    continue
                if pick and m.get("id") in item.fractured:
                    continue
                rows.append(m)
        out[gen] = rows
    return out


def is_fractured(a, b, mod):
    """이 모드가 **어느 쪽에서든 분열이었나** (굴림이 개수를 셀 때 쓴다)."""
    mid = mod.get("id")
    return mid in a.fractured or mid in b.fractured


# 🔴 **전용(exclusive) 모드** (CU장 · poewiki Recombinator → Exclusive Modifiers)
#    재조합 결과에는 **딱 하나만** 남는다. 하나가 뽑히면 접두·접미 **양쪽 풀**의 나머지
#    전용 모드가 다 빠진다 — 그래서 정해진 개수를 못 채우는 일까지 생긴다.
#    갈래는 `craft_mod.exclusive` 가 들고 있다 (`poe1_data/build_exclusive.py`).
#    ⚠ **위키가 스스로 「전부는 아니다」라고 적어 두었다.** 우리가 가리는 것은 일곱 갈래다 —
#      장막 · 탐광 · 작업대 · 에센스 전용 · 야수 위상 · 브리치 ·
#      🔴 **고양된(Elevated) 영향력** (`craft_mod.elevated` · 지배의 오브로만 붙는다).
#      **기습(Incursion)은 못 가린다** — 자료는 있으나(`…EnhancedLevel50…` 85줄)
#      **제작이 아니라 드랍**이라 우리 시뮬레이터에는 붙을 길이 없다 (CI장).
#    ⚠ 표가 없는 옛 DB 에서는 열이 아예 없어 `get` 이 None 을 준다 → 그냥 안 걸린다.
#      「전용이 없는 것」과 「모르는 것」이 같아 보이지만, 없는 쪽으로 두는 편이 안전하다
#      (있다고 치면 안 빠질 모드를 빼 버린다).
def is_exclusive(mod):
    """이 모드가 **전용**인가 → 갈래 이름(`veiled`·`delve`…) 아니면 빈 글자."""
    return (mod or {}).get("exclusive") or ""


def recomb_locked(item, mod):
    """이 모드를 **왜 못 고르나** — 못 고를 까닭이 없으면 빈 글자.

    화면이 잠긴 줄에 까닭을 적을 때 쓴다 (인게임도 붉게 적어 준다).
    """
    if mod.get("id") == VEILED_ID:
        return "veiled"
    if any(id(mod) == id(m) for m in item.crafted):
        return "bench"
    if mod.get("id") in item.fractured:
        return "fractured"
    return ""


def recomb_n(pooled, rng):
    """모아진 개수 → 결과 개수 (`RECOMB_COUNT`). 여섯을 넘으면 여섯으로 본다."""
    table = RECOMB_COUNT[max(0, min(6, pooled))]
    x = rng.random()
    for n, w in table:
        x -= w
        if x < 0:
            return n
    return table[-1][0]


def recombine(a, b, rng, rules=None):
    """아이템 둘 → **새 아이템 하나** (예측 불가능한 재조합).

    poewiki Mechanics 를 그대로 옮겼다 —
      ① 바탕은 둘 중 하나를 **50 : 50** 으로 고른다. 영향력·퀄리티·암시를 물려받는다
      ② 접두끼리 · 접미끼리 **각각 한 풀**로 모은다 (`recomb_pool` · **굴림 풀**)
         🔴 **작업대로 붙인 것도 넘어간다** (CV장 · 위키 그대로). 인게임에서 「못 고른다」고
            확인된 것은 **예측 가능** 쪽 이야기라 화면만 막는다 (`recomb_pool(pick=True)`)
         🔴 **분열된 모드도 마찬가지다** (CW장) — 다만 **바탕이 분열이 아니면** ③ 전에 빠진다
      ③ 모아진 개수로 결과 개수를 뽑는다 (`RECOMB_COUNT`) — 접두·접미 따로
      ④ 접두를 먼저 채울지 접미를 먼저 채울지 **50 : 50** · **무게가 클수록 잘 뽑힌다** ·
         하나 뽑으면 **같은 무리는 빠진다** ·
         🔴 **전용(exclusive) 모드는 하나뿐**이다 — 하나 뽑히면 양쪽 풀에서 나머지가 다
            빠진다 (CU장 · `is_exclusive`). 그래서 ③에서 정한 개수를 **못 채울 수 있다**
    ⚠ 정확한 가중치 식은 **위키도 모른다고 적혀 있다** — 우리는 무게대로 뽑는다.
      화면에 그렇게 적을 것 (지어낸 값이 아니라 「저쪽도 모르는 자리」다).
      ⚠ 위키의 보기 글에는 전용끼리는 **고르게(uniform)** 뽑는다는 말이 한 번 나오는데,
        같은 문서의 규칙 절은 무게대로라고 적혀 있어 **따로 두지 않았다.** 전용 모드는
        대개 무게가 비어 있어(=1) 어차피 고르게 뽑힌다.
    """
    base = a if rng.random() < 0.5 else b
    out = Item(base=base.base, cls_en=base.cls_en, tags=list(base.tags),
               ilvl=base.ilvl, rarity=RARE, rules=rules or base.rules,
               implicits=list(base.implicits), quality=base.quality,
               enchants=list(base.enchants))
    out.influences = list(base.influences)
    out.eldritch = dict(base.eldritch)
    # 🔴 **풀은 `recomb_pool` 하나가 정한다** (CV장). 예전에는 여기에 같은 규칙을 한 번 더
    #    적어 두었는데, 두 곳에 적어 두면 언젠가 갈라진다.
    #    ⚠ 여기는 **굴림 풀**이다 (`pick=False`) — 작업대로 붙인 것도 **넘어간다.**
    #      화면이 눌러 고르는 것은 `pick=True` 쪽이다 (인게임에서는 못 고른다)
    pools = recomb_pool(a, b)
    # 🔴 작업대로 붙인 모드가 결과로 넘어가면 **결과도 그것을 「작업대 것」으로 알아야** 한다
    #    (안 그러면 작업대 모드를 하나 더 붙일 수 있게 되고 화면 표시도 사라진다)
    crafted = {id(m) for m in a.crafted} | {id(m) for m in b.crafted}
    # 🔴 **분열된 모드** (CW장 · poewiki NNN 절) — 「일단 풀에 들어가되, **바탕이 분열을
    #    가질 수 없으면 개수를 세기 전에** 빠진다」. 그 판정은 바탕을 고른 뒤라야 하므로
    #    `recomb_pool` 이 아니라 여기서 한다.
    #    ⚠ **「빠지는 것이 개수를 세기 전」이라는 차례가 규칙의 알맹이다** — 뒤에 빼면
    #      개수가 부풀어 남은 모드로 그 수를 채우게 된다. 위키가 굳이 그렇게 적어 두었다.
    #    무엇이 「분열을 가질 수 있는 바탕」인가 — **그 아이템이 분열이었나**다.
    #      위키 보기: 「An item with the fractured modifier … and a regular base item are
    #      combined. The regular base item is picked, and fractured modifiers cannot
    #      transfer.」 (평범한 바탕이 뽑히면 분열은 못 넘어간다)
    frac_cap = len(base.fractured)
    if not frac_cap:
        for gen in (PREFIX, SUFFIX):
            pools[gen] = [m for m in pools[gen] if not is_fractured(a, b, m)]
    # 🔴 개수는 **먼저** 정한다. 뒤에 전용 모드가 풀을 비워도 이 수를 다시 안 잡는다 —
    #    위키가 그렇게 적어 두었다 (「the final number … is enforced, even if no eligible
    #    exclusive modifiers are available」). 그래서 **못 채우고 끝나는 일**이 생긴다
    want = {gen: recomb_n(len(pools[gen]), rng) for gen in (PREFIX, SUFFIX)}
    order = [PREFIX, SUFFIX] if rng.random() < 0.5 else [SUFFIX, PREFIX]
    took_exclusive = False              # 🔴 전용을 하나 집었나 (CU장)
    n_frac = 0                          # 🔴 분열을 몇 개 붙였나 (CW장)
    for gen in order:
        cand = list(pools[gen])
        while len(out.mods(gen)) < want[gen] and cand:
            # 🔴 **전용이 하나 붙으면 나머지 전용은 양쪽 풀에서 다 빠진다.**
            #    두 번째 갈래도 `pools[gen]` 에서 새로 뜨므로 여기서 다시 걸러야 한다
            if took_exclusive:
                cand = [c for c in cand if not is_exclusive(c)]
                if not cand:
                    break
            # 🔴 **분열은 바탕이 갖고 있던 개수를 못 넘는다** — 위키: 「If a fractured base
            #    is chosen, the resulting item will either keep the same number or fewer
            #    fractured modifiers」. 재조합으로 분열이 **늘지는 않는다**
            if n_frac >= frac_cap:
                cand = [c for c in cand if not is_fractured(a, b, c)]
                if not cand:
                    break
            ok = [m for m in cand if out.can_take(m)]
            if not ok:
                break
            tot = sum((m.get("weight") or 1) for m in ok)
            x = rng.random() * tot
            for m in ok:
                x -= (m.get("weight") or 1)
                if x < 0:
                    break
            _put(out, m)
            if id(m) in crafted:
                out.crafted.append(m)
            # 🔴 넘어간 분열은 **결과에서도 분열이다** (다시 굴려도 남아야 한다 · `clear`)
            if is_fractured(a, b, m):
                out.fractured.add(m["id"])
                n_frac += 1
            if is_exclusive(m):
                took_exclusive = True
            cand = [c for c in cand if c is not m]
    a.destroyed = b.destroyed = True
    return out


def clone(item):
    """아이템 **한 벌 더** — 굴려 보고 버릴 때 쓴다 (`recomb_chance`).

    ⚠ 모드 dict 는 **같이 쓴다** (얕은 사본). 우리 코드는 붙은 모드의 내용을 고치지
      않는다 — 목록에서 넣고 빼기만 한다. 깊이 뜨면 2,000번 굴릴 때 기어간다.
    """
    out = Item(base=item.base, cls_en=item.cls_en, tags=list(item.tags),
               ilvl=item.ilvl, rarity=item.rarity, rules=item.rules,
               implicits=list(item.implicits), quality=item.quality,
               enchants=list(item.enchants))
    out.prefixes = list(item.prefixes)
    out.suffixes = list(item.suffixes)
    out.influences = list(item.influences)
    out.eldritch = dict(item.eldritch)
    out.fractured = set(item.fractured)
    out.corrupted = item.corrupted
    out.destroyed = item.destroyed
    out.veiled = item.veiled
    out.qual_kind = item.qual_kind
    out.crafted = list(item.crafted)
    return out


def recomb_chance(a, b, want_ids, rng=None, n=2000):
    """🔴 **성공 확률** — 고른 모드가 다 나올 확률. 인게임 화면에 찍히는 그 값이다.

    계산으로 못 낸다 (개수 뽑기 · 채우는 차례 · 같은 무리 빠짐이 얽혀 있다) —
    **굴려서 센다.** 조합 확률(CL장)과 같은 방식이다.

    ⚠ 아이템 둘은 **사본을 떠서** 굴린다. `recombine` 은 넣은 둘을 파괴하기 때문이다.
    ⚠ 아무것도 안 골랐으면 1.0 이다 — 「예측 불가능한 재조합은 **항상 성공**한다」
      (인게임 문구). 지어낸 값이 아니라 그 문구를 그대로 옮긴 것이다.
    """
    import random as _r
    want = set(want_ids or ())
    if not want:
        return 1.0
    rng = rng or _r.Random(0)
    hit = 0
    for _ in range(n):
        ok, _out = recombine_pick(clone(a), clone(b), want, rng)
        if ok:
            hit += 1
    return float(hit) / n if n else 0.0


def recombine_pick(a, b, want_ids, rng, rules=None):
    """🔴 **예측 가능한 재조합** — 원하는 모드를 지정하고 굴린다 → `(ok, 결과 or None)`.

    인게임에서 확인한 것 그대로다 (사용자가 화면을 찍어 줬다) —
      · 양쪽 아이템의 모드를 골라 둘 수 있다 (한도는 **접두 3 · 접미 3** — 자리 한도다)
      · **성공 확률**이 화면에 찍힌다 (다섯 골랐을 때 3.08%)
      · 🔴 **실패하면 「재조합 실패」가 뜨고 아이템 둘이 다 사라진다** — 결과도 없다
      · **분열된 모드**와 **작업대로 붙인 모드**는 못 고른다

    🔴 그러므로 예측 가능은 **딴 규칙이 아니다** — 같은 굴림을 하고, 고른 것이 다 나왔을
       때만 성공으로 친다. 「성공 확률」은 이 함수를 여러 번 돌려 세면 그대로 나온다.
    ⚠ **실패해도 둘은 사라진다** (`recombine` 이 이미 그렇게 한다). 그게 이 제작의 값이다.
    """
    out = recombine(a, b, rng, rules)
    got = set(m.get("id") for m in out.mods())
    if set(want_ids or ()) <= got:
        return True, out
    return False, None


def n_affixes(item, rng):
    """**모두 몇 개**를 굴릴 것인가 (`AFFIX_N`)."""
    key = max(1, min(3, item.cap(PREFIX)))
    x = rng.random()
    table = AFFIX_N[key]
    for n, w in table:
        x -= w
        if x < 0:
            return n
    return table[-1][0]


def fill_n(pool, item, rng, n):
    """🔴 **접두·접미를 가르지 않고 합친 풀에서 `n` 개를 뽑는다** (CM장 · 2026-08-07).

    예전에는 「접두 몇 · 접미 몇」을 먼저 정하고(`roll_counts`) 각각 채웠다. 그런데 그 표는
    **접두와 접미를 같은 비중으로** 본다 — 갑옷(DEX)이면 접두 45,500 · 접미 58,200 이라
    실제로는 접두가 덜 나오는데도 「접두 셋」과 「접미 셋」을 같은 확률로 뽑았다.
    그래서 조합 확률이 저쪽보다 **후하게** 나왔다 (40.6% 대 36.257% · CL장).

    합친 풀에서 뽑으면 **뽑을 때마다 남은 무게가 줄어드는 것**까지 반영된다 —
    큰 접두가 하나 빠지면 다음 뽑기는 접미 쪽으로 기운다. 그게 저쪽 값을 만든다.

    ⚠ 한쪽이 셋이 차면 그쪽은 후보에서 빠진다 (자리 한도).
    ⚠ 이미 붙어 있는 것(분열로 굳은 것 · 에센스가 박은 것)은 **세고 들어간다.**
    """
    for _ in range(max(0, n - len(item.mods(PREFIX)) - len(item.mods(SUFFIX)))):
        gens = [g for g in (PREFIX, SUFFIX) if len(item.mods(g)) < item.cap(g)]
        if not gens:
            break
        cand = []
        for g in gens:
            for m in pool.candidates(item, g):
                cand.append((g, m, m["weight"] or 0))
        tot = sum(w for _g, _m, w in cand)
        if tot <= 0:
            break
        x = rng.random() * tot
        for g, m, w in cand:
            x -= w
            if x < 0:
                _put(item, m)
                break


def fill(pool, item, rng, n_pre, n_suf):
    """접두가 `n_pre` 개 · 접미가 `n_suf` 개가 **되도록** 채운다.

    🔴 **더하는 게 아니라 목표치다.** 굳은 모드(분열)나 에센스가 박아 둔 모드가 이미
       붙어 있을 수 있어서, 그만큼 덜 채워야 개수가 안 넘친다.
       빈 아이템에서는 예전과 똑같이 돈다.
    """
    for gen, want in ((PREFIX, n_pre), (SUFFIX, n_suf)):
        want = max(want, len(item.mods(gen)))
        while len(item.mods(gen)) < want:
            if add_mod(pool, item, rng, gen) is None:
                break


def clear(item):
    """붙은 모드를 다 뗀다 — **굳은 것(분열)과 잠근 쪽(메타모드)은 남긴다.**

    🔴 굳은 모드가 다시 굴려도 남는 것이 분열의 오브의 전부다. 여기서 안 지켜 주면
       그 방법이 아무 뜻이 없어진다.
    🔴 **메타모드의 잠금**도 여기서 지킨다 (DX장) — 「접미어 변경 불가」를 걸고 카오스를
       쓰는 것이 고급 제작의 뼈대다. 잠근 쪽은 통째로 남는다.
       ⚠ 잠금 자체가 **반대쪽 자리**에 있다는 것이 급소다 — 「접미어 변경 불가」는
         **접두**라서, 접미를 다시 굴려도 그 잠금은 안 사라진다. 거꾸로 「접두어 변경
         불가」는 접미라서 접두를 굴려도 남는다. 그래서 둘을 같이 걸면 아무것도 안 바뀐다
    ⚠ 가려진 자리도 같이 사라진다 (센 것을 0 으로 되돌린다).
    """
    keep = item.fractured or set()
    ms = metamods(item)

    def stay(m, gen):
        if m.get("id") in keep:
            return True
        return ("lock_prefix" in ms and gen == PREFIX) or \
               ("lock_suffix" in ms and gen == SUFFIX)

    kept_crafted = [m for m in item.crafted
                    if stay(m, PREFIX if m.get("gen") == PREFIX else SUFFIX)]
    item.prefixes = [m for m in item.prefixes if stay(m, PREFIX)]
    item.suffixes = [m for m in item.suffixes if stay(m, SUFFIX)]
    item.veiled = 0
    # 작업대 표시도 살아남은 것만 남긴다 (안 그러면 지워진 모드가 「제작 하나 씀」으로 센다)
    item.crafted = kept_crafted


# 굴려도 값이 안 바뀌는 것 (우리 모형은 **값 범위를 글 안에** 담고 있어 굴릴 값이 없다)
NO_VALUE_ROLL = ("divine", "blessed")

# 🔴 **유니크 아이템에 쓸 수 있는 것** (2026-08-09) — 근거는 화폐마다 제 툴팁이다.
#    셋 다 접두·접미를 안 건드리고 **값만 굴리거나 타락시킨다.**
#      vaal     「다른 아이템을 좌클릭해 타락시킬 수 있습니다」
#      divine   「마법, 희귀, **고유** 아이템을 좌클릭해 적용할 수 있습니다」
#      blessed  「다른 아이템을 좌클릭해 적용할 수 있습니다」
#    ⚠ 여기 없는 것은 다 막힌다 (`can()` 이 `unique` 로 되돌린다).
UNIQUE_OK = ("vaal", "divine", "blessed")

# 🔴 `apply()` 가 **실제로 굴리는 것**만 적는다. 화면은 이것으로 버튼을 잠근다 —
#    안 그러면 눌러 보고서야 「아직 안 만들었습니다」를 알게 된다.
#    빠진 것: woke · maven · fracturing · veiled · veiledchaos (5단계)
IMPLEMENTED = frozenset(
    ("transmute", "alteration", "augmentation", "regal", "alchemy", "chaos",
     "exalted", "scour", "annul", "vaal", "fossil",
     # 5단계에서 더한 것들 (BJ장)
     "essence", "bench", "veiled", "veiledchaos", "unveil", "fracturing",
     # 🔴 **수확 「〈태그〉 재련」 열일곱** (DY장) · **「저항·피해 맞바꾸기」 열둘** (ED장)
     "harvest", "harvest_swap",
     # 7단계에서 더한 것 (BP장) — 퀄리티를 올린다
     "catalyst",
     # 🔴 8단계 — **아이템 둘** (CO장) · 재조합기는 `recombine()` 이 따로 한다
     "woke",
     # 🔴 9단계 — **지배의 오브 · 각인** (CX장 · 클라이언트 설명 글이 근거다)
     "maven", "imprint", "restimprint")
    + NO_VALUE_ROLL + INFLUENCES)


VEILED_ID = "__veiled__"


def veiled_slot(gen):
    """아직 안 연 **가려진 자리** 하나. 자리를 차지하되 무리는 아직 없다.

    ⚠ 글은 비워 둔다 — 이 파일에는 한글을 안 넣는다. 화면이 채운다.
    """
    return {"id": VEILED_ID, "gen": gen, "family": VEILED_ID, "families": "",
            "text_ko": "", "name_ko": "", "ilvl": 0, "weight": 0, "tags": "",
            "tier": 0, "tier_max": 0, "chance": 0.0, "veiled": True}


def veiled_choices(pool, item, rng, n=3):
    """개봉할 때 고르라고 내미는 후보 (기본은 셋 · 인게임과 같다).

    가중치대로 뽑되 **같은 것을 두 번 안 내민다.** 자리가 없는 쪽은 뺀다.
    """
    out = []
    left = [m for m in getattr(pool, "veiled", ())
            if item.open_slots(m["gen"]) > 0 or _has_veiled(item, m["gen"])]
    have = item.families()
    left = [m for m in left
            if not any(f and f in have for f in (m.get("families") or "").split(","))]
    for _ in range(n):
        m = pick(left, rng)
        if m is None:
            break
        out.append(m)
        left = [x for x in left if x["id"] != m["id"]]
    return out


def _has_veiled(item, gen):
    return any(m.get("id") == VEILED_ID for m in item.mods(gen))


def _put(item, mod):
    (item.prefixes if mod["gen"] == PREFIX else item.suffixes).append(mod)


def _woke_pick(item, rng):
    """각성자의 오브가 **이 아이템에서 가져갈 영향력 모드 하나** → 없으면 None (DW장).

    poewiki — 「If an item has two or more influenced mods, **one will be selected at
    random** during the merging process.」 그래서 여럿이면 무작위로 하나다.
    ⚠ 영향력 모드가 하나도 없으면 가져갈 것이 없다 (그때는 그냥 새로 굴린다).
    """
    got = influenced_mods(item)
    return rng.choice(got) if got else None


def _maven_upgrade(pool, item, mod):
    """지배의 오브가 **한 등급 올린** 모드 → 없으면 None (CX장).

    ① 아직 제일 높은 등급이 아니면 **바로 위 등급**으로 (같은 무리 · 같은 갈래)
    ② **제일 높은 등급이면 고양된 것**으로 (`craft_mod.elevated_id`)

    ⚠ 고양된 모드는 **가중치가 0 이라 풀에 없다** — `pool.elevated` 가 따로 들고 있다.
    ⚠ 티어는 「1 이 제일 높다」 (`craft_mods` 가 그렇게 매긴다). 그래서 **올린다 = 숫자를 줄인다.**
    """
    fam, gen, tier = mod.get("family"), mod.get("gen"), mod.get("tier") or 0
    if tier > 1:
        same = [m for m in pool.by_gen.get(gen, ())
                if m.get("family") == fam and (m.get("tier") or 0) == tier - 1]
        if same:
            return same[0]
    up_id = mod.get("elevated_id")
    if up_id:
        return (getattr(pool, "elevated", None) or {}).get(up_id)
    return None


def _restore(item, snap):
    """각인 되돌리기 — 떠 둔 사본의 상태를 **그대로 덮어쓴다.**

    ⚠ 아이템 **객체는 그대로 둔다.** 시뮬레이터가 그 객체를 붙들고 있어서, 새로 만들어
      갈아 끼우면 화면이 옛것을 계속 본다.
    ⚠ 되돌려도 **사본은 안 지운다** — 또 굴려 보고 또 되돌릴 수 있다.
      🔴 인게임의 각인은 **한 번 쓰면 없어진다.** 우리 것은 「그 자리로 돌아가기」라
        여러 번 쓸 수 있게 뒀다 — **다른 자리**이므로 화면에 그렇게 밝혀 적는다.
    """
    item.prefixes = list(snap.prefixes)
    item.suffixes = list(snap.suffixes)
    item.rarity = snap.rarity
    item.influences = list(snap.influences)
    item.eldritch = dict(snap.eldritch)
    item.fractured = set(snap.fractured)
    item.corrupted = snap.corrupted
    item.veiled = snap.veiled
    item.quality = snap.quality
    item.qual_kind = snap.qual_kind
    item.crafted = list(snap.crafted)


def apply(method, item, pool, rng, opt=None):
    """이 방법을 실제로 적용한다 → `(True, "")` 아니면 `(False, 이유)`.

    ⚠ 쓸 수 있나는 `can()` 이 먼저 본다. 여기서 다시 보지 않는다 (두 곳에 두면 어긋난다).
    `opt` 는 **고른 것**을 넘기는 자리다 — 에센스가 박을 모드 · 작업대 제조법 · 개봉한 모드.
      굴려서 정하는 게 아니라 사람이 고르는 갈래라 밖에서 받아야 한다.
    """
    ok, why = can(method, item)
    if not ok:
        return False, why
    if method == "transmute":
        item.rarity = MAGIC
        clear(item)
        fill_n(pool, item, rng, n_affixes(item, rng))
    elif method == "alteration":
        clear(item)
        fill_n(pool, item, rng, n_affixes(item, rng))
    elif method in ("augmentation", "exalted"):
        add_mod(pool, item, rng)
    elif method == "regal":
        item.rarity = RARE
        add_mod(pool, item, rng)
    elif method in ("alchemy", "chaos"):
        item.rarity = RARE
        clear(item)
        fill_n(pool, item, rng, n_affixes(item, rng))
    elif method == "fossil":
        # 🔴 화석을 안 담았으면 그냥 카오스 오브와 같아진다 — 그건 거짓말이므로 막는다
        if not getattr(pool, "fossils", None):
            return False, "no_fossil"
        item.rarity = RARE
        clear(item)
        fill_n(pool, item, rng, n_affixes(item, rng))
    elif method == "essence":
        # 🔴 **정해진 모드 하나를 박고** 나머지를 굴린다 (화석과 셈법이 다르다 —
        #    화석은 가중치를 바꾸고 에센스는 결과를 하나 못 박는다)
        m = (opt or {}).get("mod")
        if m is None:
            return False, "no_essence"
        item.rarity = RARE
        clear(item)
        if not item.can_take(m):
            return False, "same_family"
        _put(item, m)
        fill_n(pool, item, rng, n_affixes(item, rng))
    elif method == "harvest":
        # 🔴 **수확 「〈태그〉 재련」** (DY장 · 사용자 지시) —
        #      「희귀 아이템을 재련해 **화염** 속성을 포함하는 무작위 신규 속성 부여」
        #    = **태그 하나가 보장되는 카오스 오브**다. 에센스와 같은 모양인데, 에센스는
        #      「정해진 모드 하나」이고 이쪽은 **「그 태그를 가진 것 아무거나 하나」**다.
        #    ⚠ 그래서 보장분도 **굴려서** 뽑는다 (에센스처럼 밖에서 정해 주지 않는다).
        #    ⚠ BJ장에 「수확은 산문이라 못 굴린다」고 적어 두었는데 **열일곱은 아니었다.**
        #      나머지 쉰일곱(퀄리티 인챈트·중첩 화폐 바꾸기 …)은 그대로 잠가 둔다
        tag = (opt or {}).get("tag")
        if not tag:
            return False, "no_harvest_tag"
        item.rarity = RARE
        clear(item)
        n = n_affixes(item, rng)
        # ① 보장분 — 그 태그를 가진 것 중에서 무게대로 하나
        got = None
        for g in ([PREFIX, SUFFIX] if rng.random() < 0.5 else [SUFFIX, PREFIX]):
            if item.open_slots(g) <= 0:
                continue
            cand = [m for m in pool.candidates(item, g) if _has_tag(m, tag)]
            got = pick(cand, rng)
            if got is not None:
                _put(item, got)
                break
        if got is None:
            # 🔴 **그 태그로 굴러갈 것이 하나도 없으면 막는다.** 그냥 카오스가 되면
            #    「화염을 보장했는데 화염이 없다」가 조용히 지나간다
            return False, "no_mod_with_tag"
        # ② 나머지는 평범하게 (이미 붙은 하나를 세고 들어간다)
        fill_n(pool, item, rng, max(n, len(item.mods())))
    elif method == "harvest_swap":
        # 🔴 **수확 「저항·피해 맞바꾸기」 열둘** (ED장) — 재련이 아니다.
        #    **한 자리만 갈아 끼운다** — 나머지 모드는 그대로 남는다.
        #    ⚠ 그래서 `clear()` 도 `fill_n()` 도 안 부른다 (그게 이 제작의 요점이다)
        src, dst = (opt or {}).get("from"), (opt or {}).get("to")
        kind = (opt or {}).get("kind")
        if (src not in ELEM_FAMILY or dst not in ELEM_FAMILY or src == dst
                or kind not in ("res", "damage")):
            return False, "no_harvest_swap"
        cand = swap_sources(item, src, kind)
        if not cand:
            # 🔴 **바꿀 것이 없으면 막는다.** 조용히 아무 일도 안 하면
            #    「냉기를 화염으로 바꿨는데 그대로다」가 지나간다
            return False, "no_swap_source"
        old = rng.choice(cand)
        new = swap_target(pool, old, src, dst)
        if new is None:
            return False, "no_swap_target"
        # 🔴 **무리를 본다** — 이미 그쪽 무리가 붙어 있으면 못 바꾼다
        #    (냉기 저항을 화염으로 바꾸려는데 화염 저항이 이미 있는 경우).
        #    떼고 나서 봐야 한다 — 안 그러면 자기 자신 때문에 늘 막힌다
        bag = item.prefixes if old["gen"] == PREFIX else item.suffixes
        bag.remove(old)
        if not item.can_take(new):
            bag.append(old)                 # 되돌려 놓고 물러난다
            return False, "same_family"
        _put(item, new)
    elif method == "bench":
        # 굴리는 게 아니라 **골라 붙인다.** 무리가 겹치면 못 붙인다
        m = (opt or {}).get("mod")
        if m is None:
            return False, "no_bench_mod"
        if m.get("gen") not in (PREFIX, SUFFIX):
            return False, "no_bench_mod"
        if item.open_slots(m["gen"]) <= 0:
            return False, "no_open_" + m["gen"]
        if not item.can_take(m):
            return False, "same_family"
        _put(item, m)
        item.crafted.append(m)
    elif method in ("veiled", "veiledchaos"):
        # 🔴 가려진 모드는 **자리를 차지한 채 안 열려 있다.** 개봉해야 무엇인지 정해진다
        if method == "veiledchaos":
            item.rarity = RARE
            clear(item)
            n = n_affixes(item, rng)
            gen = PREFIX if item.open_slots(PREFIX) > 0 and (
                item.open_slots(SUFFIX) <= 0 or rng.random() < 0.5) else SUFFIX
            if item.open_slots(gen) <= 0:
                return False, "no_open_any"
            _put(item, veiled_slot(gen))
            item.veiled += 1
            # 가려진 자리도 **한 개로 센다** — 나머지를 합친 풀에서 채운다 (CM장)
            fill_n(pool, item, rng, n)
        else:
            gens = [g for g in (PREFIX, SUFFIX) if item.open_slots(g) > 0]
            if not gens:
                return False, "no_open_any"
            rng.shuffle(gens)
            _put(item, veiled_slot(gens[0]))
            item.veiled += 1
    elif method == "unveil":
        m = (opt or {}).get("mod")
        if m is None:
            return False, "no_unveil_choice"
        for lst in (item.prefixes, item.suffixes):
            for i, x in enumerate(lst):
                if x.get("id") == VEILED_ID:
                    # 고른 것이 딴 쪽이면 자리를 옮긴다 (후보가 접두·접미 섞여 나온다)
                    del lst[i]
                    item.veiled = max(0, item.veiled - 1)
                    if item.open_slots(m["gen"]) <= 0:
                        _put(item, veiled_slot(x["gen"]))
                        item.veiled += 1
                        return False, "no_open_" + m["gen"]
                    _put(item, m)
                    return True, ""
        return False, "no_veiled"
    elif method == "woke":
        # 🔴🔴 **아이템 둘을 쓰는 첫 방법** (CO장 · 2026-08-07). 클라이언트 문구 그대로다
        #    (poedb `/kr/Awakeners_Orb` · 카카오 한국어판) —
        #      「아이템을 파괴하여 해당 아이템에 적용된 영향력을 아이템 종류가 동일한
        #        다른 아이템에 적용하십시오. 영향력을 적용받은 아이템은 **두 종류의
        #        영향력과 신규 속성 부여가 적용된 희귀 아이템으로 재련**됩니다.」
        #    🔴🔴 **클라이언트 문구만으로는 모자랐다** (DW장 · 사용자 물음에서 드러났다).
        #       CO장에는 「옮기는 것은 영향력뿐이고 모드는 새로 굴린다」고 적어 두었는데,
        #       **틀렸다.** poewiki Mechanics 가 더 자세하다 —
        #         「One influenced mod … **from each item is guaranteed to merge** on the
        #           new item, except the case that the two mods are from the same mod
        #           group. The retained mods can be both prefixes, suffixes, or a
        #           combination. If an item has two or more influenced mods, **one will be
        #           selected at random** during the merging process.」
        #       → 양쪽에서 **영향력 모드가 하나씩 반드시 남는다.** 그래서 각성 뒤에는
        #         「접두 · 엘더」와 「접미 · 쉐이퍼」가 나란히 보이는 것이 정상이다.
        #       ⚠ 같은 무리(`families`)면 하나는 버려진다 — 위키가 적어 둔 그 예외다
        # ⚠ 풀은 **영향력 둘을 얹은 것**이어야 한다. `Pool` 은 밖에서 한 번 만들어 두는
        #   물건이라(성능) 여기서 못 만든다 → `opt["pool"]` 로 받는다. 안 주면 있는 것을
        #   그대로 쓰고, 그때는 **새 영향력 모드가 안 굴러간다** (조용히 틀리지 않게 적어 둔다)
        other = (opt or {}).get("other")
        if other is None:
            return False, "no_other_item"
        if other.cls_en != item.cls_en:
            return False, "other_class_differs"
        if not other.influences:
            return False, "other_not_influenced"
        add = [x for x in other.influences if x not in item.influences]
        if not add:
            return False, "same_influence"
        # 🔴 **합칠 것을 먼저 고른다** — 지우기 전에 골라야 한다 (지운 뒤엔 없다)
        keep = _woke_pick(item, rng)           # 이 아이템 쪽에서 하나
        gain = _woke_pick(other, rng)          # 파괴되는 쪽에서 하나
        item.influences = list(item.influences) + add[:1]
        other.destroyed = True                 # 파괴된다 (화면·비용이 본다)
        item.rarity = RARE
        clear(item)
        # ⚠ **같은 무리면 하나만 남는다** (위키의 그 예외). 무리가 겹치면 `can_take` 가
        #   막으므로 여기서 따로 세지 않아도 되지만, **차례가 뜻을 갖는다** —
        #   먼저 넣은 쪽이 남는다. 어느 쪽이 남을지는 정해진 바가 없어 **섞어서** 넣는다
        merge = [m for m in (keep, gain) if m is not None]
        rng.shuffle(merge)
        for m in merge:
            if item.can_take(m):
                _put(item, m)
        # 나머지는 새로 굴린다 — 이미 붙은 것이 정한 개수를 넘지는 않게
        want = max(len(item.mods()), n_affixes(item, rng))
        fill_n((opt or {}).get("pool") or pool, item, rng, want)
    elif method == "maven":
        # 🔴🔴 **지배의 오브** (CX장). 클라이언트 설명 글 그대로다 —
        #    「영향을 받은 속성이 2개 이상 … 1개 제거 … 다른 1개는 업그레이드 …
        #      등급이 가장 높은 상태라면 **고양된 속성으로** 바뀝니다」
        #    ⚠ 「2개 이상」과 「갑옷·장화·장갑·투구」는 `can()` 이 이미 봤다
        inf = influenced_mods(item)
        if len(inf) < 2:
            return False, "need_inf_affixes_2"
        # 하나는 지우고, **다른** 하나를 올린다 (같은 것을 두 번 고르지 않는다)
        i, j = rng.sample(range(len(inf)), 2)
        gone, up = inf[i], inf[j]
        (item.prefixes if gone in item.prefixes else item.suffixes).remove(gone)
        # 🔴 **고양된 것을 또 올리면 「수치가 무작위로 변경」된다** — 우리 모형에는 값이 없다
        #    (값 범위를 글 안에 담고 있어서다 · BD장). 지운 것은 실제로 지웠으니 성공이되,
        #    화면이 그렇게 말해 줄 수 있게 **다른 이유 코드**를 돌려준다
        if is_elevated(up):
            return True, "maven_reroll_only"
        nxt = _maven_upgrade(pool, item, up)
        if nxt is None:
            return True, "maven_no_upgrade"
        (item.prefixes if up in item.prefixes else item.suffixes).remove(up)
        _put(item, nxt)
    elif method == "imprint":
        # 🔴 **각인** (CX장) — 야수 제작으로 **매직 아이템의 사본**을 뜬다.
        #    ⚠ 되돌릴 때를 위해 **그 순간의 아이템 한 벌**을 통째로 들고 있는다
        item.imprint = clone(item)
    elif method == "restimprint":
        # 🔴 **각인 되돌리기** — 「원본을 대상으로 각인된 아이템을 복구합니다」
        #    ⚠ `can()` 이 이미 「사본이 있나」와 「분열된 아이템인가」를 봤다
        _restore(item, item.imprint)
    elif method == "fracturing":
        # 🔴 모드 하나를 **굳힌다.** 그 뒤로는 다시 굴려도 남는다 (`clear` 가 지킨다)
        # ⚠ `can()` 에는 「붙은 모드가 있어야 한다」를 안 넣었다 — 저쪽 전제조건에 없어서
        #   지어내지 않기로 한 것이다 (BC장). 그래서 여기서 정직하게 막는다
        cand = [m for m in item.mods() if m.get("id") != VEILED_ID]
        if not cand:
            return False, "no_mod_to_fracture"
        item.fractured.add(cand[rng.randrange(len(cand))]["id"])
    elif method == "scour":
        clear(item)
        # ⚠ 굳은 모드가 남으면 **일반으로 안 내려간다** (남은 모드를 담을 희귀도가 필요하다)
        if not item.mods():
            item.rarity = NORMAL
    elif method == "annul":
        # 🔴 **굳은 모드는 안 지워진다** (분열의 오브가 지켜 주는 것이 이것이다)
        allm = [m for m in item.mods() if m.get("id") not in item.fractured]
        # 🔴 **「공격/시전 속성 부여 불가」는 그 모드를 지워지지 않게 지킨다** (DX장 ·
        #    저쪽 `/metamods` 표의 「Protects attack mods from removal」).
        #    ⚠ 잠금 둘(접두·접미 변경 불가)은 소멸을 **안 막는다** — 저쪽 표가 비어 있다
        keep_tags = meta_blocked_tags(item)
        if keep_tags:
            left = [m for m in allm if meta_ok(item, m)]
            if left:                       # 다 보호 대상이면 어쩔 수 없이 그중에서 지운다
                allm = left
        if not allm:
            return False, "nothing_to_annul"
        m = allm[rng.randrange(len(allm))]
        if m.get("id") == VEILED_ID:
            item.veiled = max(0, item.veiled - 1)
        (item.prefixes if m in item.prefixes else item.suffixes).remove(m)
    elif method in INFLUENCES:
        # 🔴 영향력 엑잘은 **그 영향력 모드 풀에서만** 뽑는다 — 기본 풀은 안 뽑는다.
        #    ⚠ 예전에는 `add_mod(pool, item, rng)` 로 **풀 전체**에서 뽑고 있었다.
        #      머리말은 「그 영향력 풀에서 뽑는다」라고 적어 놓고 코드가 안 그랬다 —
        #      쉐이퍼 엑잘 500번 중 **454번(90.8%)이 기본 풀 모드**였다.
        #      craftofexile 도 인게임도 그 풀만 준다 (저쪽 `m=shaper` 는 8줄/3,000 뿐).
        if not pool.has_influence(method):
            return False, "pool_without_" + method
        only = pool.influence_ids(method)
        if not only:
            return False, "pool_without_" + method
        item.influences.append(method)
        if add_mod(pool, item, rng, only=only) is None:
            item.influences.pop()
            return False, "no_space"        # 그 풀에서 붙일 것이 없다 — 되돌린다
    elif method == "catalyst":
        # 🔴 공식 문구 그대로다 — 「반지나 목걸이, 허리띠에」 · 「중첩 개수 1/20」 ·
        #    「**기존 퀄리티 유형을 대체합니다**」. 그래서 갈래가 다르면 **0 부터 다시** 센다
        #    (「대체」를 글자 그대로 읽은 것이다. 얼마가 남는다는 말은 어디에도 없다).
        if not any(t in item.tags for t in CATALYST_SLOTS):
            return False, "catalyst_needs_jewellery"
        kind = (opt or {}).get("kind")
        if not kind:
            return False, "no_catalyst"
        if kind != item.qual_kind:
            item.qual_kind, item.quality = kind, 0
        elif item.quality >= QUALITY_MAX:
            return False, "quality_full"
        item.quality = min(QUALITY_MAX, item.quality + 1)
    elif method == "vaal":
        item.corrupted = True
    elif method in NO_VALUE_ROLL:
        pass                                    # 값 굴리기는 우리 모형에 없다
    else:
        return False, "not_implemented"
    return True, ""


# ═══ 3단계 — 확률 ══════════════════════════════════════════════════════
def chance_add(pool, item, want, gen=None):
    """모드 **하나를 더 붙일 때** 원하는 것이 나올 확률 (정확한 값 · 굴리지 않는다).

    `want(mod) -> bool` 로 무엇을 원하는지 정한다.
    빈 자리가 양쪽에 다 있으면 **반반**으로 고른다고 본다 (`add_mod` 와 같은 셈법).
    """
    gens = [g for g in (PREFIX, SUFFIX) if item.open_slots(g) > 0] if gen is None else [gen]
    gens = [g for g in gens if item.open_slots(g) > 0]
    if not gens:
        return 0.0
    share = 1.0 / len(gens)
    out = 0.0
    for g in gens:
        cands = pool.candidates(item, g)
        tot = sum(m["weight"] for m in cands)
        if tot <= 0:
            continue
        hit = sum(m["weight"] for m in cands if want(m))
        out += share * hit / tot
    return out


def simulate(method, item, pool, want, n=2000, rng=None, copy_item=None):
    """굴려 보고 세는 방식 — 다시 굴리는 방법(변화·카오스 …)은 이쪽이 정직하다.

    `want(item) -> bool` 로 「원하는 결과인가」를 정한다. → 맞은 비율
    ⚠ `copy_item()` 은 **매번 새 아이템**을 만들어 줘야 한다. 안 그러면 앞 결과가 쌓인다.
    """
    import random as _r
    rng = rng or _r.Random(0)
    hit = 0
    for _ in range(n):
        it = copy_item()
        ok, _why = apply(method, it, pool, rng)
        if ok and want(it):
            hit += 1
    return float(hit) / n if n else 0.0


# ═══ 7단계 — 제작 **순서** (craftofexile Simulator) ════════════════════
# 🔴 여기까지는 「하나를 굴려 본다」였다 (저쪽 Emulator). 이 절은 다른 것이다 —
#    **순서를 짜 놓고 수천 번 돌려 통계를 낸다** (저쪽 Simulator · Kranglandranator 9001).
#
#        단계 = 방법 + 조건 + 행동
#        방법   무엇을 쓰나 (`apply` 가 아는 것) · 안 쓰면 「조건만 본다」
#        조건   쓰고 난 아이템이 원하는 꼴인가
#        행동   성공하면 어디로 · 실패하면 어디로
#
# ⚠ **한글은 여전히 한 글자도 없다.** 조건 갈래도 영어 id 다 (화면이 옮긴다).

# 세는 조건. 저쪽 목록(Open Prefix · Number of Prefixes …)을 그대로 옮겼다
COUNTERS = {
    "open_prefix":   lambda it: it.open_slots(PREFIX),
    "open_suffix":   lambda it: it.open_slots(SUFFIX),
    "open_affix":    lambda it: it.open_slots(PREFIX) + it.open_slots(SUFFIX),
    "n_prefix":      lambda it: len(it.prefixes),
    "n_suffix":      lambda it: len(it.suffixes),
    "n_affix":       lambda it: it.n_affixes(),
    "n_inf_prefix":  lambda it: _n_tag(it.prefixes, "influence_mod"),
    "n_inf_suffix":  lambda it: _n_tag(it.suffixes, "influence_mod"),
    "n_inf_affix":   lambda it: _n_tag(it.mods(), "influence_mod"),
    "n_attack":      lambda it: _n_tag(it.mods(), "attack"),
    "n_non_attack":  lambda it: len(it.mods()) - _n_tag(it.mods(), "attack"),
    "n_caster":      lambda it: _n_tag(it.mods(), "caster"),
    "n_non_caster":  lambda it: len(it.mods()) - _n_tag(it.mods(), "caster"),
    "veiled_prefix": lambda it: sum(1 for m in it.prefixes if m.get("id") == VEILED_ID),
    "veiled_suffix": lambda it: sum(1 for m in it.suffixes if m.get("id") == VEILED_ID),
    # 우리 쪽에만 있는 것 둘 — 5단계에서 생긴 상태다 (저쪽 목록에는 없다)
    # ⚠ 저쪽 조건 목록에도 「Item Quality」가 있다 — 세는 것이라 여기에 둔다
    "quality":       lambda it: it.quality,
    "n_crafted":     lambda it: len(it.crafted),
    "n_fractured":   lambda it: len(it.fractured),
}


def _n_tag(mods, tag):
    return sum(1 for m in mods
               if tag in (t for t in (m.get("tags") or "").split(",") if t))


class Cond(object):
    """조건 하나. 세 갈래다.

        kind="mod"    그 **계열**의 모드가 붙어 있나 (접두/접미 · 최소 티어)
        kind="count"  세는 것이 범위 안인가 (`COUNTERS`)
        kind="group"  **묶음** — 안의 조건 중 `count` 개를 채웠나 (저쪽 condition group)

    🔴 묶음이 있어야 **괄호**를 적을 수 있다. 「생명력 이면서 (냉기 저항 이거나 화염 저항)」은
       평평한 목록 + 「몇 개」로는 못 적는다 — 그 셋 중 둘이면 「생명력 + 냉기」도 아니고
       「냉기 + 화염」도 통과해 버리기 때문이다.

    ⚠ 모드를 **id 가 아니라 계열(`family`)로** 본다. 티어가 다르면 id 도 다르기 때문이다 —
      「생명력 최대치가 T2 이상」은 계열로 묶어야 물어볼 수 있는 말이 된다.
    ⚠ 티어는 **작을수록 좋다** (T1 이 제일 높다). 그래서 `tier <= tier_max` 로 본다.
    """

    def __init__(self, kind="count", key="", gen=None, tier=None,
                 cmin=None, cmax=None, crafted=None, conds=None, count=None):
        self.kind = kind
        self.key = key                  # family (mod) 또는 COUNTERS 열쇠 (count)
        self.gen = gen                  # PREFIX | SUFFIX | None
        self.tier = tier                # mod: 최소 티어 (None 이면 안 본다)
        self.cmin = cmin                # count: 최소 (None 이면 안 본다)
        self.cmax = cmax                # count: 최대
        self.crafted = crafted          # mod: True 면 작업대로 붙인 것만
        self.conds = list(conds or ())  # group: 안에 든 조건들
        self.count = count              # group: 몇 개를 채워야 하나 (None 이면 전부)

    def test(self, item):
        if self.kind == "group":
            # 🔴 **빈 묶음은 거짓이다.** 「0개 중 0개를 채웠다」로 참을 주면 묶음 하나가
            #    조용히 단계를 늘 통과시킨다. 화면도 빈 묶음이면 돌리기를 막는다
            if not self.conds:
                return False
            n = sum(1 for c in self.conds if c.test(item))
            want = len(self.conds) if self.count is None else self.count
            return n >= want
        if self.kind == "count":
            f = COUNTERS.get(self.key)
            if f is None:
                return False
            n = f(item)
            if self.cmin is not None and n < self.cmin:
                return False
            if self.cmax is not None and n > self.cmax:
                return False
            return True
        # kind == "mod"
        crafted = {id(m) for m in item.crafted}
        for m in item.mods(self.gen):
            if (m.get("family") or "") != self.key:
                continue
            if self.tier is not None and (m.get("tier") or 99) > self.tier:
                continue
            if self.crafted is not None and (id(m) in crafted) != bool(self.crafted):
                continue
            return True
        return False


# 행동. 저쪽 ON SUCCESS / ON FAILURE 를 그대로 옮겼다
OK_ACTS = ("continue", "end", "goto")
FAIL_ACTS = ("loop", "restart", "goto")


class Step(object):
    """순서 한 단계.

    `count` 는 **조건 몇 개를 채워야 성공인가**다 (저쪽 COUNT). None 이면 전부다.
    `auto` 는 저쪽 「Automatic success」 — 조건을 안 보고 늘 성공으로 친다.
    """

    def __init__(self, method="", opt=None, conds=None, count=None, auto=True,
                 on_ok="continue", ok_step=0, on_fail="restart", fail_step=0,
                 label=""):
        self.method = method            # "" 면 조건만 본다 (저쪽 Condition check)
        self.opt = opt                  # 에센스·작업대가 고른 것
        self.conds = list(conds or ())
        self.count = count
        self.auto = auto
        self.on_ok, self.ok_step = on_ok, ok_step
        self.on_fail, self.fail_step = on_fail, fail_step
        self.label = label              # 비용을 셀 때 쓰는 열쇠 (화면이 정한다)

    def key(self):
        return self.label or self.method or "check"

    def check(self, item):
        if self.auto or not self.conds:
            return True
        n = sum(1 for c in self.conds if c.test(item))
        want = len(self.conds) if self.count is None else self.count
        return n >= want


# 순서가 멈춘 까닭
END_DONE, END_ACT, END_CANT, END_CAP = "done", "end", "cannot", "capped"


def run_sequence(steps, item, pool, rng, max_actions=400):
    """순서를 **한 번** 돌린다. 아이템은 그 자리에서 바뀐다.

    → `(ok, why, used, tried, passed, n)`
        ok      끝까지 갔나 (아이템을 얻었나)
        used    {단계 열쇠: 몇 번 썼나}   ← 비용은 화면이 곱한다 (시세는 한글 자료다)
        tried   {단계 번호: 몇 번 왔나}
        passed  {단계 번호: 몇 번 통과했나}

    🔴 **못 쓰는 화폐를 만나면 거기서 멈춘다** (`END_CANT`). 조용히 건너뛰면
       「레어에 진화의 오브」 같은 순서가 성공한 것처럼 세어진다.
    ⚠ `max_actions` 는 **되돌이(loop)가 안 끝나는 순서**를 위한 안전판이다.
       걸리면 실패로 센다 — 성공으로 세면 확률이 부풀어 오른다.

    🔴 **「처음부터」는 시작 아이템으로 되돌린다** (DH장 · 2026-08-08 · 저쪽이 근거다) —
       craftofexile 의 그 단추 툴팁이 못 박고 있다:
         **"Restart process from step one using starting item"**
       예전에는 `i = 0` 만 하고 **굴리던 아이템을 그대로 들고** 1단계로 갔다. 그러면
       1단계가 진화의 오브(일반 전용)일 때 **매직이 된 아이템**을 다시 대게 되어
       거기서 늘 막혔다 — 사용자가 10만 번 돌려 **0번 성공**한 것이 그 자리다.
       ⚠ **아이템 객체는 그대로 두고 상태만 덮어쓴다** (`_restore`) — 새로 만들어
         갈아 끼우면 `run_many` 가 붙들고 있는 것이 옛 껍데기가 되어, 성공한 아이템
         목록에 **빈 아이템**이 쌓인다 (각인 되돌리기가 같은 이유로 그렇게 돼 있다).
    """
    used, tried, passed = {}, {}, {}
    # 시작 아이템을 떠 둔다 (「처음부터」가 여기로 되돌린다)
    start = clone(item)
    i, n = 0, 0
    while 0 <= i < len(steps):
        if n >= max_actions:
            return False, END_CAP, used, tried, passed, n
        s = steps[i]
        n += 1
        tried[i] = tried.get(i, 0) + 1
        if s.method:
            ok, why = apply(s.method, item, pool, rng, s.opt)
            if not ok:
                return False, why, used, tried, passed, n
            k = s.key()
            used[k] = used.get(k, 0) + 1
        if s.check(item):
            passed[i] = passed.get(i, 0) + 1
            act, tgt = s.on_ok, s.ok_step
        else:
            act, tgt = s.on_fail, s.fail_step
        if act == "end":
            return True, END_ACT, used, tried, passed, n
        elif act == "continue":
            i += 1
        elif act == "loop":
            pass                        # 같은 단계를 다시
        elif act == "restart":
            # 🔴 **시작 아이템으로** 되돌린다 (저쪽 툴팁 그대로 · 위 머리말)
            _restore(item, start)
            i = 0
        elif act == "goto":
            i = tgt
        else:
            i += 1
    return True, END_DONE, used, tried, passed, n


def run_many(steps, new_item, pool, rng, runs=1000, max_actions=400,
             keep=0, on_step=None):
    """순서를 여러 번 돌려 **통계**를 낸다.

    `new_item()` 은 **매번 새 아이템**을 만들어 줘야 한다 (안 그러면 앞 결과가 쌓인다).
    `keep` 은 성공한 아이템을 몇 개까지 들고 있을까 (저쪽 「# stored」).
    `on_step(i, runs)` 를 주면 그때마다 부른다 — 화면이 진행을 보여 주고,
    **거짓을 돌려주면 거기서 멈춘다** (저쪽 「Stop simulation」).
    """
    out = {"runs": 0, "ok": 0, "used": {}, "tried": {}, "passed": {},
           "items": [], "why": {}, "per_run": []}
    for r in range(runs):
        it = new_item()
        ok, why, used, tried, passed, _n = run_sequence(
            steps, it, pool, rng, max_actions=max_actions)
        out["runs"] += 1
        out["why"][why] = out["why"].get(why, 0) + 1
        for k, v in used.items():
            out["used"][k] = out["used"].get(k, 0) + v
        for k, v in tried.items():
            out["tried"][k] = out["tried"].get(k, 0) + v
        for k, v in passed.items():
            out["passed"][k] = out["passed"].get(k, 0) + v
        if ok:
            out["ok"] += 1
            if len(out["items"]) < keep:
                out["items"].append(it)
        # 🔴 **한 번 돌 때 쓴 것**을 따로 남긴다 — 「제일 싼 제작 · 제일 비싼 제작」이
        #    여기서 나온다. 합계만 들고 있으면 그 둘을 못 낸다
        out["per_run"].append((ok, used))
        if on_step is not None and on_step(r + 1, runs) is False:
            break
    return out
