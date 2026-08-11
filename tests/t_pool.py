# -*- coding: utf-8 -*-
"""「가능한 모드 목록」 — 풀 기반 유니크 (감시자의 눈 등)

자료는 `poe1_data/build_unique_pools.py` 가 PoB `Data/Uniques/Special/` 에서 만든다.
여기서는 **표에 제대로 들어갔나**와 **정보 창에 제대로 뜨나**를 본다.

⚠ 임시 폴더 사본에서 돈다. GUI 를 띄우면 refresh() → save() 가 돌아 실 데이터를 덮는다.
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_pool_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import sqlite3                                                        # noqa: E402
import tkinter as tk                                                  # noqa: E402
import poe_convert_gui_v02 as G                                       # noqa: E402

n_fail = 0


def chk(name, cond, got=""):
    global n_fail
    if not cond:
        n_fail += 1
    print("  %-52s %s %s" % (name, "OK" if cond else "**실패**", got))


con = sqlite3.connect(os.path.join(tmp, "poe_items.db"))
con.row_factory = sqlite3.Row

# ── ① 표 ──────────────────────────────────────────────────────────────
cols = [r[1] for r in con.execute("PRAGMA table_info(unique_item)")]
chk("pool 세 열이 있다", all(c in cols for c in ("pool_en", "pool_ko", "pool_note")),
    [c for c in cols if c.startswith("pool")])

n_pool = con.execute("SELECT COUNT(*) FROM unique_item WHERE coalesce(pool_en,'')<>''").fetchone()[0]
chk("풀이 붙은 행이 있다", n_pool >= 15, "%d행" % n_pool)

we = con.execute("SELECT * FROM unique_item WHERE en=\"Watcher's Eye\"").fetchone()
lines = (we["pool_ko"] or "").split("\n")
chk("감시자의 눈에 풀이 있다", len(lines) > 80, "%d줄" % len(lines))
chk("  결의 모드가 들어 있다", any("결의" in x for x in lines),
    next((x for x in lines if "결의" in x), "-")[:34])
chk("  숭고한 환영 모드가 안 섞였다", not any("숭고" in x for x in lines))

# 🔴 WatchersEye.lua 하나가 세 아이템으로 갈린다. 남의 모드가 섞이면 안 된다
sv = con.execute("SELECT pool_ko FROM unique_item WHERE en='Sublime Vision'").fetchone()
vm = con.execute("SELECT pool_ko FROM unique_item WHERE en=\"Vorana's March\"").fetchone()
a = set(x for x in (we["pool_ko"] or "").split("\n") if x)
b = set(x for x in (sv["pool_ko"] or "").split("\n") if x)
c = set(x for x in (vm["pool_ko"] or "").split("\n") if x)
chk("세 아이템의 풀이 서로 안 겹친다", not (a & b) and not (a & c) and not (b & c),
    "겹침 %d" % len((a & b) | (a & c) | (b & c)))

# 🔴 group = "…" 값이 모드 줄로 섞이던 결함 (2026-08-06). 모드가 아닌 식별자는 공백이 없다
idlike = [x for x in a if " " not in x and len(x) > 12]
chk("식별자가 모드 줄로 안 섞였다", not idlike, idlike[:2])

ko_rate = sum(1 for x in a if any("\uac00" <= ch <= "\ud7a3" for ch in x)) / max(len(a), 1)
chk("풀이 한글로 옮겨졌다", ko_rate > 0.9, "%.0f%%" % (100 * ko_rate))

# 🔴 한글은 **클라이언트 분해분**에서 온다 (`poe1_data/mod_ko.py`). PoB 한글판은 안 본다.
#    감시자의 눈은 전부 클라이언트에 있으므로 한 줄도 영문으로 남으면 안 된다.
#    ⚠ 문구 안의 `\n`(게임이 줄을 바꾸는 표시)을 안 풀면 두 줄이 영문으로 남는다.
def has_ko(s):
    return any("가" <= ch <= "힣" for ch in s)


en_left = [x for x in a if not has_ko(x)]
chk("감시자의 눈은 영문이 한 줄도 안 남는다", not en_left, en_left[:1])

# 🔴 PoB 가 `watchersEyeLegacyMods` 의 **빈 표**로 일부러 뺀 모드가 있다.
#    안 빼면 게임에서 사라진 모드가 목록에 선다.
chk("PoB 가 뺀 레거시 모드가 안 들어 있다", not any("반사 번개 피해" in x for x in a))

# ⚠ **줄 수는 행마다 세면 곱해진다.** 선도자의 상징은 기본형이 7행이라 같은 풀이 7번 센다
#   (945 = 603 + 선도자의 상징 57 × 6). 서로 다른 줄로 세야 뜻이 맞는다.
allline = [x for r in con.execute(
    "SELECT pool_ko FROM unique_item WHERE coalesce(pool_ko,'')<>''")
    for x in (r[0] or "").split("\n") if x.strip()]
en_uniq = {x for x in allline if not has_ko(x)}
chk("풀 전체 한글화", len(en_uniq) <= 6,
    "서로 다른 영문 %d줄 (전체 %d줄 중 %.1f%% 한글)"
    % (len(en_uniq), len(allline),
       100.0 * (len(allline) - sum(1 for x in allline if not has_ko(x))) / len(allline)))
# 남은 것은 PoB 가 손으로 쓴 글이라 클라이언트에 그 문장이 없다. 짐작으로 옮기지 않는다
chk("  남은 영문은 PoB 가 쓴 글뿐",
    all(("Charge" in x or "Temporal Chains" in x) for x in en_uniq), sorted(en_uniq)[:1])

# 🔴 카카오 공홈과 대조해 고른 문구 (poe1_data/check_kakao.py · 513줄 중 501줄 그대로 일치).
#    영문이 같고 한글이 다른 클라이언트 설명이 둘 있어 엉뚱한 쪽을 집고 있었다.
#      「{0}%의 확률로 공격 피해를 막아냄」  ← 파일에 먼저 나온다
#      「공격 피해 막기 확률 {0}%」        ← 카카오 거래소가 쓰는 쪽. 이게 맞다
#    tradeHashes 로 모드마다 카카오 문구를 찾아 후보를 가린다.
twt = con.execute("SELECT pool_ko FROM unique_item WHERE en='That Which Was Taken'").fetchone()
blk = [x for x in (twt["pool_ko"] or "").split("\n") if "공격 피해" in x and "막" in x]
chk("카카오가 쓰는 쪽 문구를 골랐다",
    bool(blk) and all("공격 피해 막기 확률" in x for x in blk), blk[:1])

# 🔴 풀을 채워도 **삭제된 유니크는 앱 목록에서 빠진다** (poe_db.uniq_hide_sql).
#    빼앗긴 것(3.23.2c 삭제 · 142줄)과 금단의 샤코 모조품(3.16.0)이 그렇다.
#    표에는 남으므로 자료가 없어진 게 아니라 **정책대로 안 보이는 것**이다.
hid = con.execute(
    "SELECT ko FROM unique_item"
    " WHERE (coalesce(pool_en,'')<>'' OR coalesce(pool_note,'')<>'')"
    "   AND (removed=1 OR event_only=1) ORDER BY ko").fetchall()
chk("풀이 붙었는데 숨는 것은 둘뿐", len(hid) == 2, [r[0] for r in hid])
vis_pool = con.execute(
    "SELECT COUNT(*) FROM unique_item WHERE coalesce(pool_en,'')<>''"
    " AND removed=0 AND event_only=0").fetchone()[0]
chk("  앱에 보이는 풀 행", vis_pool == 16, "%d / %d" % (vis_pool, n_pool))

# 안내만 있는 것 — 목록을 지어내지 않았나
mg = con.execute("SELECT pool_en, pool_note FROM unique_item WHERE en='Megalomaniac'").fetchone()
chk("과대망상은 목록 없이 안내만", not (mg["pool_en"] or "") and "PoB" in (mg["pool_note"] or ""),
    mg["pool_note"])

# ── ② 정보 창 ─────────────────────────────────────────────────────────
app = G.App()
app.update()
app.pick_tab("유니크")


def open_info(want):
    app.uniq_q.set(want)
    app.uniq_refresh()
    app.update()
    k = app.uniq.get_children()
    if not k:
        return None
    bb = app.uniq.bbox(k[0])

    class E:
        y = bb[1] + bb[3] // 2
    app.uniq_info(E())
    app.update()
    return [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]


win = open_info("감시자의 눈")
chk("정보 창이 뜬다", win is not None)
labels = [w.cget("text") for w in win.winfo_children() if w.winfo_class() == "Label"]
head = [x for x in labels if "가능한 모드" in x]
chk("「가능한 모드 N개」 머리말이 있다", bool(head), head[0] if head else "-")
chk("  「무작위로 붙는다」를 밝힌다", bool(head) and "무작위" in head[0])
chk("  전용 모드라고 적는다", any("감시자의 눈 전용" in x for x in labels))

texts = []
for f in win.winfo_children():
    if f.winfo_class() == "Frame":
        texts += [x for x in f.winfo_children() if x.winfo_class() == "Text"]
chk("풀이 스크롤 칸에 담긴다", len(texts) == 1, "%d개" % len(texts))
if texts:
    body = texts[0].get("1.0", "end").strip().split("\n")
    chk("  칸에 풀이 다 들어 있다", len(body) == len(lines), "%d / %d" % (len(body), len(lines)))
    chk("  높이는 12줄로 묶인다", int(texts[0].cget("height")) == 12,
        texts[0].cget("height"))
    chk("  고쳐 쓸 수 없다", str(texts[0].cget("state")) == "disabled")
    sbs = [x for x in texts[0].master.winfo_children() if "crollbar" in x.winfo_class()]
    chk("  12줄을 넘으면 스크롤 막대가 붙는다", bool(sbs) and bool(sbs[0].winfo_ismapped()))
win.destroy()

# 안내만 있는 것은 칸이 없어야 한다
win = open_info("과대망상")
if win:
    labels = [w.cget("text") for w in win.winfo_children() if w.winfo_class() == "Label"]
    has_text = any(x.winfo_class() == "Text"
                   for f in win.winfo_children() if f.winfo_class() == "Frame"
                   for x in f.winfo_children())
    chk("과대망상은 칸 없이 안내만", not has_text and any("PoB" in x for x in labels),
        next((x for x in labels if "PoB" in x), "-"))
    chk("  「모드 정보가 없습니다」를 안 띄운다",
        not any("모드 정보가 없습니다" in x for x in labels))
    win.destroy()

# 풀도 안내도 없는 것은 예전 문구 그대로
win = open_info("타뷸라 라사")
if win:
    labels = [w.cget("text") for w in win.winfo_children() if w.winfo_class() == "Label"]
    chk("타뷸라 라사는 예전 문구 그대로",
        any("모드 정보가 없습니다" in x for x in labels))
    win.destroy()

# 고정 모드가 있는 것은 건드리지 않았다
win = open_info("바다 물집")
if win:
    labels = [w.cget("text") for w in win.winfo_children() if w.winfo_class() == "Label"]
    chk("고정 모드 아이템은 그대로", any("냉기 저항 최대치" in x for x in labels))
    chk("  가능한 모드 칸이 안 붙는다", not any("가능한 모드" in x for x in labels))
    win.destroy()

app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
print("\n실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
