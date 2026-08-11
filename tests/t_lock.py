# -*- coding: utf-8 -*-
"""🔴 잠근 DB (EP장 · 사용자 지시 「아무나 못 열게」).

여기서 지키는 것 넷

    ① 잠근 DB 를 **평범한 sqlite3 로는 못 연다** (DB 브라우저를 막는 값이다)
    ② **열쇠가 틀리면 못 연다**
    ③ 우리 `connect()` 는 **잠긴 것도 평문도 다 연다** (파일 머리로 가른다)
       — 작업용 DB 는 안 잠그므로 이게 깨지면 빌더·검사 서른둘이 다 죽는다
    ④ 배포본이 **정말 잠겨 나갔나** (`배포.py` 가 빼먹지 않았나)

🔴🔴 **이 잠금은 자물쇠가 아니라 문턱이다.** 열쇠가 exe 안에 같이 가므로 작정한
     사람은 푼다 — 그 사실을 `poe_db` 머리말에 적어 뒀고, 이 검사도 그것까지는
     지키지 않는다. 지키는 것은 「툭 열리지는 않는다」뿐이다.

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
REL = r"D:\Claude\_배포\PoE유틸_v1.0"
# 🔴 이 폴더는 **저장소 밖**이다 (`배포.py` 를 돌려야 생긴다) — 없으면 건너뛴다.
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돌면 안 되기 때문이다.
if not os.path.exists(REL):
    # 콘솔이 cp949 라 「—」에서 깨진다 — 여기서 먼저 UTF-8 로 갈아 끼운다
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    print("건너뜀 — 배포본 폴더가 없다 (%s)" % REL)
    print("\n실패 0개")
    sys.exit(0)
tmp = tempfile.mkdtemp(prefix="poe_lock_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_db as PDB                                                  # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


print("── ① SQLCipher 가 있나 ──")
chk("sqlcipher3 이 붙어 있다", PDB._sqlcipher is not None,
    PDB._sqlcipher and PDB._sqlcipher.__name__)
if PDB._sqlcipher is None:
    print("\n실패 %d개 %s" % (len(fail), fail))
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1)

print()
print("── ② 작업용 DB 는 안 잠근다 (빌더·검사가 쓰는 것이다) ──")
PDB.DB_FILE = os.path.join(tmp, "poe_items.db")
chk("작업용은 평문이다", not PDB.is_locked())
con = PDB.connect()
n_card = con.execute("SELECT COUNT(*) FROM card").fetchone()[0]
chk("  그대로 읽힌다", n_card == 470, n_card)
con.close()

print()
print("── ③ 잠근 사본 만들어 보기 ──")
lock = os.path.join(tmp, "locked.db")
src = PDB._sqlcipher.connect(os.path.join(tmp, "poe_items.db"))
src.execute("ATTACH DATABASE '%s' AS enc KEY \"x'%s'\""
            % (lock.replace("\\", "/"), PDB._raw_key()))
src.execute("SELECT sqlcipher_export('enc')")
src.execute("DETACH DATABASE enc")
src.close()
chk("잠근 파일이 생겼다", os.path.exists(lock))
head = open(lock, "rb").read(16)
chk("  🔴 파일 머리가 SQLite 가 아니다", head != PDB.SQLITE_MAGIC, head[:6].hex())
chk("  is_locked() 가 알아본다", PDB.is_locked(lock))

# ① 평범한 sqlite3 로는 못 연다
try:
    sqlite3.connect(lock).execute("SELECT COUNT(*) FROM card").fetchone()
    ok_plain = False
except sqlite3.DatabaseError:
    ok_plain = True
chk("  🔴 평범한 sqlite3 로는 못 연다 (DB 브라우저를 막는 값)", ok_plain)

# ② 열쇠가 틀리면 못 연다
try:
    c = PDB._sqlcipher.connect(lock)
    c.execute('PRAGMA key = "x\'%s\'"' % ("00" * 32))
    c.execute("SELECT COUNT(*) FROM card").fetchone()
    ok_key = False
except Exception:
    ok_key = True
chk("  🔴 열쇠가 틀리면 못 연다", ok_key)

# ③ 우리 connect() 는 연다
PDB.DB_FILE = lock
con = PDB.connect()
got = con.execute("SELECT COUNT(*) FROM card").fetchone()[0]
chk("  🔴 우리 connect() 는 연다", got == n_card, "%d / %d" % (got, n_card))
r = con.execute("SELECT ko, drop_ko FROM card WHERE en='Triskaidekaphobia'").fetchone()
chk("    글자도 멀쩡하다", r and r[1] == "우버 앗지리에게서 드랍", r and r[1])
b = con.execute("SELECT image FROM item WHERE image IS NOT NULL LIMIT 1").fetchone()
chk("    그림 BLOB 도 나온다", b and len(b[0]) > 100, b and len(b[0]))
con.close()

print()
print("── ④ 배포본이 정말 잠겨 나갔나 ──")
rel_db = os.path.join(REL, "poe_items.db")
if not os.path.exists(rel_db):
    chk("배포본이 아직 없다 (python 배포.py 를 돌리면 생긴다)", True, "건너뜀")
else:
    chk("배포본 DB 가 잠겨 있다", PDB.is_locked(rel_db),
        open(rel_db, "rb").read(6).hex())
    PDB.DB_FILE = rel_db
    con = PDB.connect()
    chk("  앱이 읽을 수 있다",
        con.execute("SELECT COUNT(*) FROM card").fetchone()[0] == n_card)
    # 🔴 사용자 자료가 안 딸려 갔나 (EO장에서 비우기로 한 것들)
    chk("  🔴 즐겨찾기가 비어 있다",
        con.execute("SELECT COUNT(*) FROM favorite").fetchone()[0] == 0)
    con.close()
    import json
    cur = json.load(io.open(os.path.join(REL, "poe_currency.json"), encoding="utf-8"))
    chk("  🔴 보유량이 비어 있다", not cur.get("held"), cur.get("held"))
    chk("  환율은 들어 있다", len(cur.get("rates") or []) > 900, len(cur.get("rates") or []))

print("\n실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
