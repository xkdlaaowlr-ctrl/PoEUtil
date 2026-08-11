# -*- coding: utf-8 -*-
"""배포 한 벌을 만든다 — 남에게 건네줄 수 있는 폴더 + zip.

    python 배포.py            →  D:\\Claude\\_배포\\PoE유틸_v1.0\\  +  같은 이름 .zip

⚠ 이름이 **`PoE유틸_v1.0`** 으로 바뀌었다 (ER·ES장 · 사용자 지시). 옛 이름으로 된
  백업(`*.bak*`)은 그대로 뒀다 — 그건 그때의 기록이다.

🔴 **무엇이 같이 가야 하나**

    PoE유틸_v1.0.exe   프로그램 (onefile)
    poe_items.db            아이템·유니크·카드·젬·제작 자료. **이게 없으면 탭이 다 빈다**
    poe_currency.json       환율 922줄 — 🔴 **보유량은 비운다** (남의 소지품이다)
    poe_static.json         웹 거래소 화폐 목록 캐시 (없어도 돌지만 첫 실행이 빨라진다)
    읽어보세요.txt           받는 사람이 볼 안내

⛔ **안 넣는 것**

    icons/            그림은 이미 `poe_items.db` 안에 BLOB 으로 들어 있다.
                      이 폴더는 DB 를 **만들 때만** 쓴다 (`poe_db.build`)
    *.py · tests/     소스는 배포물이 아니다
    *.bak*            백업
    poe_favorites.json  v0.1 즐겨찾기 (사용자 자료)
    poe_items_api.json · _translate_ko.js · *.txt  작업 부스러기

🔴 **내 자취를 지우는 것이 이 스크립트의 가장 중요한 일이다.**

    poe_currency.json 의 `held`   **내 소지품**이다. 그대로 내보내면 남이 내 창고를 본다
    poe_items.db 의 `favorite`    내가 별을 단 화폐다 (한 줄이었지만 남의 것이다)

   둘 다 여기서 **반드시 비운다.** ⚠ 늘면 이 목록에도 더할 것.

⚠ exe 가 켜져 있으면 그 파일을 못 읽는다 — 끄고 돌릴 것.
⚠ 받는 사람은 **쓰기가 되는 폴더**에 풀어야 한다 (프로그램 폴더에 풀면 저장이 막힌다).
"""
import io
import json
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = r"D:\Claude\_배포"
NAME = "PoE유틸_v1.0"

# (파일, 꼭 있어야 하나)
FILES = [
    ("PoE유틸_v1.0.exe", True),
    ("poe_items.db", True),
    ("poe_static.json", False),
]

READ_ME = """PoE 유틸 v1.0  (올플레임의 저주 리그 3.29)
=======================================

■ 쓰는 법
  1. 이 폴더를 통째로 **쓰기가 되는 곳**에 두십시오.
     (C:\\Program Files 안에 두면 저장이 막힙니다. 바탕화면·문서 폴더면 됩니다)
  2. PoE유틸_v1.0.exe 를 실행하십시오. 따로 설치할 것은 없습니다.

■ 처음 켜면 「계산」 탭이 비어 있습니다 — 고장이 아닙니다
  가진 화폐가 0 이라서 그렇습니다. 아래 둘 중 하나를 하십시오.
    · 「보유한 것만」 체크를 끄면 화폐 922종이 다 보입니다.
    · 「가지고 있는 화폐」 칸을 더블클릭해 가진 개수를 적으면 그 줄부터 나옵니다.
  나머지 탭(유니크·카드·스킬젬·제작 …)은 처음부터 다 차 있습니다.

■ 같이 있어야 하는 파일
  poe_items.db        아이템·유니크·카드·스킬젬·제작 자료입니다.
                      이 파일이 없으면 계산 말고는 다 빈 화면이 됩니다.
                      ※ 잠겨 있어 다른 프로그램으로는 열리지 않습니다.
                        프로그램이 알아서 읽으니 그대로 두시면 됩니다.
  poe_currency.json   환율표입니다. 프로그램이 여기에 저장합니다.
  poe_static.json     화폐 목록 캐시입니다. 없어도 돌아갑니다.

■ 무엇을 하는 프로그램인가
  계산       화폐 교환소에서 정수로 떨어지는 최대 거래량을 구합니다.
  환율       화폐끼리의 비율을 적어 둡니다. poe.ninja 에서 받아올 수 있습니다.
  유니크     유니크 1,257종 — 속성·요구 사항·플레이버 문구.
  카드       점술 카드 449장 — 보상·드랍처. 유니크 이름으로 거꾸로도 찾습니다.
  스킬젬     젬 872종 — 레벨별 수치·퀄리티 효과.
  제작       이 기본형에 무슨 속성이 몇 티어로 붙나, 확률이 얼마인가.
  시뮬레이터  실제로 굴려 봅니다.
  제작 순서   순서를 짜 놓고 몇천 번 돌려 통계를 냅니다.

  ※ 자세한 것은 프로그램 오른쪽 아래 [도움말] 단추를 누르십시오. 탭마다 따로 있습니다.

■ 알아 두실 것
  · 환율의 카오스 값은 **받은 시점의 시세**입니다. 리그 내내 움직이니
    환율 탭에서 poe.ninja 로 새로 받아 쓰십시오.
  · 보상·드랍처 등 일부 자료는 poewiki 것이고, 화면에 그렇게 적어 둡니다.
  · 3.29 기준입니다. 리그가 바뀌면 자료도 새로 만들어야 합니다.
"""


def main():
    dst = os.path.join(OUT_ROOT, NAME)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    got, miss = [], []
    for fn, need in FILES:
        src = os.path.join(HERE, fn)
        if not os.path.exists(src):
            (miss if need else got).append(fn)
            if need:
                continue
            continue
        shutil.copy2(src, os.path.join(dst, fn))
        got.append("%s  %.1fMB" % (fn, os.path.getsize(src) / 1048576.0))
    if miss:
        raise SystemExit("★ 없어서 못 넣은 것: %s" % ", ".join(miss))

    # 🔴 환율은 넣되 **보유량은 비운다** — 남의 소지품이다
    cur = json.load(io.open(os.path.join(HERE, "poe_currency.json"), encoding="utf-8"))
    n_held = len([1 for v in (cur.get("held") or {}).values() if v])
    cur["held"] = {}
    json.dump(cur, io.open(os.path.join(dst, "poe_currency.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    got.append("poe_currency.json  환율 %d줄 · 보유량 %d개를 **비웠다**"
               % (len(cur.get("rates") or []), n_held))

    # 🔴 DB 의 즐겨찾기도 **내 것**이다 — 사본에서 비운다
    import sqlite3
    db = os.path.join(dst, "poe_items.db")
    con = sqlite3.connect(db)
    n_fav = con.execute("SELECT COUNT(*) FROM favorite").fetchone()[0]
    con.execute("DELETE FROM favorite")
    con.commit()
    # ⚠ WAL 이라 checkpoint 를 안 하면 `-wal` 파일이 따라간다 (그러면 지운 게 안 지워진다)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    # 🔴 **WAL 을 끄고 VACUUM** — 배포본은 읽기 위주라 뜻이 없고, 잠글 때도 깔끔하다
    con.execute("PRAGMA journal_mode=DELETE")
    con.execute("VACUUM")
    con.close()
    for junk in ("poe_items.db-wal", "poe_items.db-shm"):
        p = os.path.join(dst, junk)
        if os.path.exists(p):
            os.remove(p)
    got.append("poe_items.db  즐겨찾기 %d줄을 **비웠다** · WAL 끄고 VACUUM (%.1fMB)"
               % (n_fav, os.path.getsize(db) / 1048576.0))

    # 🔴 **잠근다** (EP장 · 사용자 지시 「아무나 못 열게」) — SQLCipher AES-256.
    #    ⚠ 자물쇠가 아니라 **문턱**이다. 열쇠가 exe 안에 같이 가므로 작정한 사람은
    #      풀 수 있다 (`poe_db` 머리말에 그대로 적어 뒀다). DB 브라우저를 막는 값이다.
    import poe_db
    if poe_db._sqlcipher is None:
        raise SystemExit("★ SQLCipher 가 없다 —  pip install sqlcipher3")
    tmp_plain = db + ".plain"
    os.replace(db, tmp_plain)
    src_c = poe_db._sqlcipher.connect(tmp_plain)
    # ⚠ `ATTACH … KEY` 도 매개변수를 안 받는다. 경로의 홑따옴표만 막아 준다
    src_c.execute("ATTACH DATABASE '%s' AS enc KEY \"x'%s'\""
                  % (db.replace("\\", "/").replace("'", "''"), poe_db._raw_key()))
    src_c.execute("SELECT sqlcipher_export('enc')")
    src_c.execute("DETACH DATABASE enc")
    src_c.close()
    os.remove(tmp_plain)
    head = open(db, "rb").read(16)
    if head == poe_db.SQLITE_MAGIC:
        raise SystemExit("★ 안 잠겼다 — 파일 머리가 그대로 SQLite 다")
    got.append("poe_items.db  🔴 **SQLCipher 로 잠갔다** (%.1fMB · 머리 %s…)"
               % (os.path.getsize(db) / 1048576.0, head[:4].hex()))

    io.open(os.path.join(dst, "읽어보세요.txt"), "w", encoding="utf-8").write(READ_ME)
    got.append("읽어보세요.txt")

    # zip — 폴더째 담는다 (풀면 폴더 하나가 나온다)
    zp = os.path.join(OUT_ROOT, NAME + ".zip")
    if os.path.exists(zp):
        os.remove(zp)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for fn in sorted(os.listdir(dst)):
            z.write(os.path.join(dst, fn), "%s/%s" % (NAME, fn))

    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    out.write("배포 폴더 %s\n" % dst)
    for g in got:
        out.write("   %s\n" % g)
    out.write("zip  %s  %.1fMB\n" % (zp, os.path.getsize(zp) / 1048576.0))
    out.flush()


if __name__ == "__main__":
    main()
