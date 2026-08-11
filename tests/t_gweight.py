# -*- coding: utf-8 -*-
"""🔴 **생성 가중치**(`craft_mod.gweights`) — craftofexile 대조에서 잡은 결함.

시전 모드까지 굴러가는 무기(마법봉·셉터·룬 단검·지팡이)는 **공격 모드의 등장 가중치가
절반**이 된다. 우리는 `SpawnWeight` 만 읽고 있어서 두 배로 잡고 있었다.

    LocalCriticalStrikeChance1
        SpawnWeight       weapon:1000, default:0
        GenerationWeight  attack_dagger:100, dagger:50, warstaff:100, staff:50,
                          sceptre:50, wand_can_roll_caster_modifiers:50, default:100

⚠ **이름으로 기본형을 고르면 틀린다.** 백금 크리스는 보통 단검이 아니라 룬 단검이고,
  심판의 지팡이는 지팡이가 아니라 전투 지팡이다 — 둘 다 여기서 한 번씩 헛짚었다.
  태그(`attack_dagger` · `warstaff`)로 갈라야 한다.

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
tmp = tempfile.mkdtemp(prefix="poe_gw_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_db as PDB                                                   # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-58s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


con = PDB.connect()
cols = [r[1] for r in con.execute("PRAGMA table_info(craft_mod)")]
chk("craft_mod 에 gweights 열이 있다", "gweights" in cols)
n = con.execute("SELECT COUNT(*) FROM craft_mod WHERE gweights IS NOT NULL"
                " AND gweights<>''").fetchone()[0]
chk("값이 붙은 줄이 300개 넘는다", n > 300, n)

# ── 규칙 자체 ─────────────────────────────────────────────────────────
spec = "attack_dagger:100,dagger:50,warstaff:100,staff:50,sceptre:50," \
       "wand_can_roll_caster_modifiers:50,default:100"
chk("적힌 것이 없으면 100", PDB.gen_weight(None, {"wand"}) == 100)
chk("맞는 태그가 없으면 default", PDB.gen_weight(spec, {"axe"}) == 100)
chk("🔴 먼저 맞는 태그가 이긴다 — 보통 단검은 100",
    PDB.gen_weight(spec, {"attack_dagger", "dagger"}) == 100,
    PDB.gen_weight(spec, {"attack_dagger", "dagger"}))
chk("  룬 단검(attack_dagger 없음)은 50", PDB.gen_weight(spec, {"dagger"}) == 50)
chk("  전투 지팡이는 100", PDB.gen_weight(spec, {"warstaff", "staff"}) == 100)
chk("  지팡이는 50", PDB.gen_weight(spec, {"staff"}) == 50)

# ── 실제 조회 ─────────────────────────────────────────────────────────
MOD = "LocalCriticalStrikeChance1"


def w_of(en, mod_id=MOD):
    b = con.execute("SELECT tags FROM craft_base WHERE en=?", (en,)).fetchone()
    if b is None:
        return None
    tags = [t for t in (b[0] or "").split(",") if t]
    got = [x for x in PDB.craft_mods(con, tags, ilvl=100, domain="item")
           if x["id"] == mod_id]
    return got[0]["weight"] if got else None


for en, want, why in [("Imbued Wand", 500, "마법봉 — 절반"),
                      ("Convoking Wand", 500, "소환 마법봉 — 절반"),
                      ("Void Sceptre", 500, "셉터 — 절반"),
                      ("Imperial Skean", 500, "룬 단검 — 절반"),
                      ("Platinum Kris", 500, "백금 크리스는 **룬 단검**이다"),
                      ("Ambusher", 1000, "보통 단검 — 그대로"),
                      ("Imperial Staff", 500, "지팡이 — 절반"),
                      ("Judgement Staff", 1000, "전투 지팡이 — 그대로"),
                      ("Eternal Sword", 1000, "한손 검 — 그대로"),
                      ("Imperial Claw", 1000, "클로 — 그대로")]:
    got = w_of(en)
    chk("  %-18s %s" % (en, why), got == want, "%s (바라는 값 %d)" % (got, want))

# ── 내림인가 (저쪽도 175×0.5 를 87 로 쓴다) ────────────────────────────
b = con.execute("SELECT tags FROM craft_base WHERE en='Imbued Wand'").fetchone()[0]
tags = [t for t in b.split(",") if t]
rows = {x["id"]: x["weight"] for x in PDB.craft_mods(con, tags, ilvl=100, domain="item")}
chk("반올림이 아니라 **내림**이다 (175 → 87)", rows.get("LocalAddedColdDamage9") == 87,
    rows.get("LocalAddedColdDamage9"))
chk("  45 → 22", rows.get("LocalAddedColdDamage10__") == 22,
    rows.get("LocalAddedColdDamage10__"))

# ── 0 이면 아예 빠진다 (확장 주얼의 has_affliction_notable) ─────────────
chk("0 이면 안 굴러간다", PDB.gen_weight("has_affliction_notable:0,default:100",
                                   {"has_affliction_notable"}) == 0)

# ── 안 건드린 것은 그대로인가 ─────────────────────────────────────────
chk("갑옷은 값이 안 바뀐다 (생명력 T1 = 1000)",
    w_of("Astral Plate", "IncreasedLife1") == 1000,
    w_of("Astral Plate", "IncreasedLife1"))

con.close()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
