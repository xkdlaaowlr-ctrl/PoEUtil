# -*- coding: utf-8 -*-
"""카오스 오브 아이콘을 `chaos.ico` 로 만든다 (창·작업 표시줄·트레이가 다 쓴다).

    python make_icon.py     →  chaos.ico

🔴 그림은 **우리 DB 안에** 있다 (`item` 표의 48x48 PNG BLOB · id=`chaos`).
   따로 파일을 받아 두지 않는다 — 리그가 바뀌어 DB 를 다시 만들면 이것도 다시 돌리면 된다.

⚠ **`.ico` 는 얼릴 때만 쓴다** (`--icon`). 실행 중에는 —
     창·작업 표시줄  DB 에서 PNG 를 읽어 `iconphoto` 로 건다
     트레이         얼린 exe 는 **제 아이콘**을 꺼내 쓰고, 파이썬으로 돌 때만 이 파일을 읽는다
   그래서 배포물에는 안 넣는다.

⚠ 여러 크기를 한 파일에 담는다 (16·24·32·48·64·128·256). 윈도우가 자리마다 골라 쓴다 —
  한 크기만 넣으면 작업 표시줄에서 뭉개진다.
"""
import io
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "poe_items.db")
OUT = os.path.join(HERE, "chaos.ico")
SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def chaos_png():
    """DB 에서 카오스 오브 48x48 PNG 를 꺼낸다. 잠긴 DB 도 연다."""
    sys.path.insert(0, HERE)
    import poe_db
    con = poe_db.connect()
    r = con.execute("SELECT image FROM item WHERE id='chaos'").fetchone()
    con.close()
    if not r or not r[0]:
        raise SystemExit("★ DB 에 카오스 오브 그림이 없다 (poe_db.py 로 다시 만들 것)")
    return bytes(r[0])


def main():
    from PIL import Image
    src = Image.open(io.BytesIO(chaos_png())).convert("RGBA")
    # ⚠ 48 짜리를 256 으로 늘리면 뭉개진다. 그래도 큰 자리에 쓰이므로 **매끄럽게** 늘린다
    src.save(OUT, format="ICO", sizes=SIZES)
    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    out.write("%s  %.1fKB  (%s)\n"
              % (OUT, os.path.getsize(OUT) / 1024.0,
                 " · ".join("%dx%d" % s for s in SIZES)))
    out.flush()


if __name__ == "__main__":
    main()
