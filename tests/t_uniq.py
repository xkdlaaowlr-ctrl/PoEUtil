# -*- coding: utf-8 -*-
"""유니크 탭 — Ctrl+클릭 복사 · 더블클릭 정보 창."""
import io, os, shutil, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_uq_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk
import poe_convert_gui_v02 as G

fail = []
def chk(name, ok, note=""):
    print("  %-46s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)

app = G.App(); app.update()
app.pick_tab("유니크"); app.update()

chk("유니크 %d줄 적재" % len(app.uniq_rows), len(app.uniq_rows) > 1000, len(app.uniq_rows))
have = [r for r in app.uniq_rows if r.get("mods_ko")]
# ⚠ 기준을 900 으로 두었다가 삭제·이벤트 전용 190행이 목록에서 빠지면서 889 가 되어 걸렸다.
#   표 전체로는 1,049행에 모드가 있다. 여기서 재는 것은 **보이는 줄** 기준이다.
chk("모드가 붙은 줄이 있다", len(have) > 850, "%d줄 (보이는 %d줄 중)" % (len(have), len(app.uniq_rows)))
sea = [r for r in app.uniq_rows if r["ko"] == "바다 물집"]
chk("바다 물집 자료", bool(sea) and "냉기 저항 최대치" in (sea[0]["mods_ko"] or ""),
    (sea[0]["mods_ko"] or "").replace("\n", " | ")[:60] if sea else "-")

# 목록에서 바다 물집 줄을 찾아 그 y 좌표로 이벤트를 흉내 낸다
app.uniq_q.set("바다 물집"); app.uniq_refresh(); app.update()
kids = app.uniq.get_children()
chk("검색으로 한 줄만 남는다", len(kids) == 1, len(kids))
bbox = app.uniq.bbox(kids[0])
class E:
    y = (bbox[1] + bbox[3] // 2) if bbox else 10

# Ctrl+클릭 = 복사
app.clipboard_clear(); app.clipboard_append("xxx")
app.uniq_copy(E()); app.update()
chk("Ctrl+클릭이 이름을 복사한다", app.clipboard_get() == "바다 물집", app.clipboard_get())

# 더블클릭 = 정보 창
before = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
app.uniq_info(E()); app.update()
tops = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
chk("더블클릭이 창을 띄운다", len(tops) == len(before) + 1, len(tops))
win = tops[-1]
texts = []
def walk(w):
    for c in w.winfo_children():
        if c.winfo_class() == "Label":
            texts.append(c.cget("text"))
        walk(c)
walk(win)
joined = " | ".join(texts)
chk("이름·기본형이 있다", "바다 물집" in joined and "가시투성이 원형 방패" in joined)
chk("요구 사항이 한글", "요구 사항 레벨 62" in joined,
    [t for t in texts if "요구" in t])
# ══ 🔴 요구 사항을 poedb 로 새로 깔았다 (DS장) ═══════════════════════════
# 예전에는 PoB 것이라 **1,257 중 592줄만** 차 있었고, 차 있는 것도 낡은 게 섞여 있었다.
import poe_db as _PDB                                              # noqa: E402
_c = _PDB.connect()
_n_all = _c.execute("SELECT COUNT(*) FROM unique_item WHERE removed=0"
                    " AND event_only=0").fetchone()[0]
_n_req = _c.execute("SELECT COUNT(*) FROM unique_item WHERE removed=0"
                    " AND event_only=0 AND req_ko<>''").fetchone()[0]
_src = dict(_c.execute("SELECT req_src, COUNT(*) FROM unique_item WHERE removed=0"
                       " AND event_only=0 GROUP BY req_src"))
chk("유니크 요구 사항이 **하나도 안 빈다** (예전 592)", _n_req == _n_all,
    "%d / %d" % (_n_req, _n_all))
chk("  출처가 기록돼 있다 (`req_src`) · 전부 poedb 다",
    _src.get("poedb", 0) == _n_all, _src)
# ══ 🔴 poedb 글을 **우리 꼴로 다시 쓴다** (DU장) ═════════════════════════
# poedb 는 두 가지가 어긋나 있었다 — 낱말 차례가 뒤집힌 것 여섯 · 소수가 찍힌 것 일곱.
_rev = _c.execute("SELECT COUNT(*) FROM unique_item WHERE req_ko LIKE '%힘 %'"
                  " OR req_ko LIKE '%민첩 %' OR req_ko LIKE '%지능 %'").fetchone()[0]
_dec = _c.execute("SELECT COUNT(*) FROM unique_item"
                  " WHERE req_ko LIKE '%.%'").fetchone()[0]
chk("  🔴 낱말 차례가 뒤집힌 줄이 없다 (「지능 300」 → 「300 지능」)", _rev == 0, _rev)
chk("  🔴 소수가 남은 줄이 없다 (인게임은 버린다 · PoB `m_floor`)", _dec == 0, _dec)
for _ko, _want in (("묠니르", "요구 사항 레벨 60, 412 힘, 300 지능"),
                   ("탐욕의 포옹", "요구 사항 레벨 56, 106 힘")):     # 106.4 → 106
    _g = _c.execute("SELECT req_ko FROM unique_item WHERE ko=? LIMIT 1", (_ko,)).fetchone()
    chk("    %s" % _ko, bool(_g) and _g[0] == _want, _g[0] if _g else "(없다)")
# ⚠ 범위 꼴은 **그대로 둔다** — 블런더보어는 모드가 힘 요구를 (500~700) 올린다
_bl = _c.execute("SELECT req_ko FROM unique_item WHERE ko='블런더보어' LIMIT 1").fetchone()
chk("    범위 꼴은 안 건드린다 (블런더보어)", bool(_bl) and "(" in _bl[0],
    _bl[0] if _bl else "(없다)")
# 🔴 **PoB 가 낡았던 자리 셋** — 여기가 바뀌었다는 것이 이 일의 요점이다
for _ko, _want in (("별을 부르는 자", "요구 사항 레벨 68, 128 힘, 60 민첩"),
                   ("타뷸라 라사", "요구 사항 레벨 3, 17 지능"),
                   ("불가능한 탈출", "요구 사항 레벨 20")):
    _got = _c.execute("SELECT req_ko FROM unique_item WHERE ko=? LIMIT 1",
                      (_ko,)).fetchone()
    chk("  %s — poedb 값이다" % _ko, bool(_got) and _got[0] == _want,
        _got[0] if _got else "(없다)")
# ⚠ 기본형 값을 그대로 옮겨 적으면 **없는 요구를 지어내는 것**이 된다 (넝마 조각이 그 예다).
#   그래서 유니크 창은 `craft_base.req_txt` 를 **안 쓴다** — 여기서 못 박는다
_tab = _c.execute("SELECT req_ko FROM unique_item WHERE ko='타뷸라 라사'").fetchone()[0]
_base = _c.execute("SELECT req_txt FROM craft_base WHERE en='Simple Robe'").fetchone()[0]
chk("  🔴 유니크 값과 기본형 값이 실제로 다르다 (그래서 갈라 둔다)", _tab != _base,
    "유니크「%s」 기본형「%s」" % (_tab, _base))
_c.close()
chk("암시 모드가 있다", "막기 회복 60% 증가" in joined)
chk("일반 모드가 있다", "냉기 저항 최대치 +3%" in joined)
chk("영문명도 적어 준다", "Seablister" in joined)
chk("색 코드가 안 샌다", "^" not in joined)
chk("모듈리스다 (본 창을 막지 않는다)", win.grab_current() is None, win.grab_current())
chk("다 만든 뒤에 보여준다 (번쩍임 없음)", win.state() == "normal", win.state())
chk("자리를 잡고 뜬다", "+" in win.geometry(), win.geometry())

# 만드는 도중에는 감춰져 있어야 한다 — Toplevel 생성 순간을 가로채 확인
seen_state = {}
import tkinter as _tk
_orig = _tk.Toplevel.withdraw
def spy(self):
    seen_state["withdrew"] = True
    return _orig(self)
_tk.Toplevel.withdraw = spy
app.uniq_info(E()); app.update()
_tk.Toplevel.withdraw = _orig
chk("만드는 동안 창을 감춘다", seen_state.get("withdrew") is True, seen_state)

# 여러 개 띄워도 되나
app.uniq_info(E()); app.update()
n_now = len([w for w in app.winfo_children() if isinstance(w, tk.Toplevel)])
chk("여러 개 띄울 수 있다", n_now >= len(before) + 2, "%d개" % n_now)
chk("겹치지 않게 어긋나 뜬다",
    len({w.geometry().split("+", 1)[1] for w in app.winfo_children()
         if isinstance(w, tk.Toplevel)}) == n_now,
    [w.geometry() for w in app.winfo_children() if isinstance(w, tk.Toplevel)])

# 모드가 없는 아이템
app.uniq_q.set("감시자의 눈"); app.uniq_refresh(); app.update()
k2 = app.uniq.get_children()
if k2:
    b2 = app.uniq.bbox(k2[0])
    class E2: y = (b2[1] + b2[3] // 2) if b2 else 10
    app.uniq_info(E2()); app.update()
    w2 = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    t2 = []
    def walk2(w):
        for c in w.winfo_children():
            if c.winfo_class() == "Label":
                t2.append(c.cget("text"))
            walk2(c)
    walk2(w2)
    chk("모드 없는 것도 안 죽는다", "감시자의 눈" in " | ".join(t2), " | ".join(t2)[:50])

for w in [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]:
    w.destroy()
app.update()

# ── 아이템 그림 (2026-08-06) ────────────────────────────────────────────
app.uniq_q.set("바다 물집"); app.uniq_refresh(); app.update()
k3 = app.uniq.get_children()
b3 = app.uniq.bbox(k3[0])
class E3: y = (b3[1] + b3[3] // 2) if b3 else 10
app.uniq_info(E3()); app.update()
w3 = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
chk("정보 창이 그림 참조를 붙들고 있다", getattr(w3, "image", None) is not None)
imgs = []
def walk3(w):
    for c in w.winfo_children():
        if c.winfo_class() == "Label" and str(c.cget("image")):
            imgs.append(c)
        walk3(c)
walk3(w3)
chk("그림 라벨이 하나 있다", len(imgs) == 1, len(imgs))
if imgs:
    ph = w3.image
    chk("그림이 64×64", (ph.width(), ph.height()) == (64, 64), (ph.width(), ph.height()))
for w in [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]:
    w.destroy()
app.update()

# ── 제조법 · 추가된 판/리그 (2026-08-06) ────────────────────────────────
app.uniq_q.set("집중 전투"); app.uniq_refresh(); app.update()
kf = app.uniq.get_children()
chk("집중 전투가 3줄", len(kf) == 3, len(kf))
bf = app.uniq.bbox(kf[0])
class EF: y = (bf[1] + bf[3] // 2) if bf else 10
app.uniq_info(EF()); app.update()
wf = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
tf = []
def walkf(w):
    for c in w.winfo_children():
        if c.winfo_class() == "Label":
            tf.append(c.cget("text"))
        walkf(c)
walkf(wf)
jf = " | ".join(tf)
chk("정보 창에 제조법이 뜬다", "분광 태그 젬" in jf and "반지" in jf,
    [t for t in tf if "젬" in t])
chk("제조법이 기본형마다 다르다",
    len({r["recipe_ko"] for r in app.uniq_rows if r["ko"] == "집중 전투"}) == 3)
chk("정보 창에 추가된 판·리그가 뜬다", "추가  3.3.0" in jf and "기습" in jf,
    [t for t in tf if t.startswith("추가")])
for w in [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]:
    w.destroy()
app.update()

app.uniq_q.set(""); app.uniq_refresh(); app.update()
vals = [app.uniq.item(k, "values") for k in app.uniq.get_children()[:3]]
chk("목록에 「리그」 열이 있다", len(vals[0]) == 5, vals[0])
chk("열 이름이 「리그」", [l for k, l, _w, _a in G.UNIQ_COLS if k == "added"] == ["리그"])
aul = [r for r in app.uniq_rows if r["ko"] == "아울의 반란"][0]
chk("아울의 반란 = 3.4 탐광", aul["added"] == "3.4 탐광", aul["added"])
chk("판번호가 없는 옛 아이템도 안 죽는다",
    all(isinstance(r.get("added"), str) for r in app.uniq_rows))
# 3.10 이 3.2 보다 뒤로 가야 한다 (글자 정렬이면 앞으로 온다)
k310 = [r["added_key"] for r in app.uniq_rows if r["added"].startswith("3.10 ")][:1]
k32 = [r["added_key"] for r in app.uniq_rows if r["added"].startswith("3.2 ")][:1]
chk("판번호 정렬이 숫자 순", bool(k310) and bool(k32) and k310[0] > k32[0], (k32, k310))

# ── 리그 콤보 ──────────────────────────────────────────────────────────
lgvals = list(app.uniq_lg_cb.cget("values"))
chk("리그 콤보가 찼다", len(lgvals) > 20, "%d개" % len(lgvals))
chk("리그명에 영문이 안 남았다",
    not [v for v in lgvals[1:-1] if __import__("re").search(r"[A-Za-z]", v)],
    [v for v in lgvals if __import__("re").search(r"[A-Za-z]", v)][:4])
# PoB 는 새 리그 유니크를 늦게 싣는다. 위키에서 채우지 않으면 3.29 가 5종밖에 안 잡혔다
n329 = sum(1 for r in app.uniq_rows if r["added"].startswith("3.29 "))
chk("3.29 유니크가 다 들어왔다 (poedb 21종)", n329 >= 20, "%d행" % n329)
chk("맨 앞은 전체", lgvals[0] == G.ALL, lgvals[0])
chk("최신 리그가 위", lgvals[1].startswith("3.2"), lgvals[1])
chk("리그 이전이 맨 뒤", lgvals[-1].startswith(G.PRE_LEAGUE), lgvals[-1])
pick = next(v for v in lgvals if v.startswith("3.4 탐광"))
app.uniq_league.set(pick); app.uniq_refresh(); app.update()
kk = app.uniq.get_children()
chk("리그로 거를 수 있다", len(kk) == int(pick.rsplit("(", 1)[1].rstrip(")")),
    "%s → %d줄" % (pick, len(kk)))
chk("걸린 줄이 전부 그 리그",
    all(app.uniq_rows[int(k)]["added"] == "3.4 탐광" for k in kk))
prev = next(v for v in lgvals if v.startswith(G.PRE_LEAGUE))
app.uniq_league.set(prev); app.uniq_refresh(); app.update()
kk2 = app.uniq.get_children()
chk("「리그 이전」도 걸린다",
    kk2 and all(not app.uniq_rows[int(k)]["league_ko"] for k in kk2), len(kk2))
chk("리그 이전에 0.9·0.10 이 함께 묶인다",
    len({app.uniq_rows[int(k)]["added"] for k in kk2}) > 1,
    sorted({app.uniq_rows[int(k)]["added"] for k in kk2}))
app.uniq_league.set(G.ALL); app.uniq_refresh(); app.update()
chk("전체로 되돌아온다", len(app.uniq.get_children()) == len(app.uniq_rows))

# ── Ctrl / Ctrl+Shift 복사 ────────────────────────────────────────────
app.uniq_q.set("바다 물집"); app.uniq_refresh(); app.update()
kc = app.uniq.get_children()
bc = app.uniq.bbox(kc[0])
class EC: y = (bc[1] + bc[3] // 2) if bc else 10
app.clipboard_clear(); app.clipboard_append("xxx")
app.uniq_copy(EC()); app.update()
chk("Ctrl+클릭 = 한글명", app.clipboard_get() == "바다 물집", app.clipboard_get())
app.clipboard_clear(); app.clipboard_append("xxx")
app.uniq_copy_en(EC()); app.update()
chk("Ctrl+Shift+클릭 = 영문명", app.clipboard_get() == "Seablister", app.clipboard_get())
chk("Ctrl+Shift 바인딩이 걸려 있다",
    bool(app.uniq.bind("<Control-Shift-Button-1>")))
app.uniq_q.set(""); app.uniq_refresh(); app.update()

# ── 사실은 표에 남기고 목록에서만 뺀다 ──────────────────────────────────
import sqlite3
import poe_db as PDB
con = PDB.connect()
tot = con.execute("SELECT COUNT(*) FROM unique_item").fetchone()[0]
hid = con.execute("SELECT COUNT(*) FROM unique_item u WHERE %s" % PDB.uniq_hide_sql()).fetchone()[0]
chk("표에는 삭제·이벤트 전용이 남아 있다", hid > 100, "%d행" % hid)
chk("목록에는 그만큼 빠져 나온다", len(app.uniq_rows) == tot - hid,
    "%d = %d - %d" % (len(app.uniq_rows), tot, hid))
chk("보이는 줄에 removed 가 없다",
    not [r for r in app.uniq_rows if r.get("removed") or r.get("event_only")])
avs = {r.get("avail") for r in app.uniq_rows}
chk("획득 콤보에 「더 이상 획득 불가」가 안 뜬다", "더 이상 획득 불가" not in avs, sorted(avs))
chk("「이벤트 전용」도 안 뜬다", "이벤트 전용" not in avs)
chk("이벤트 전용 11종이 표에는 있다",
    con.execute("SELECT COUNT(*) FROM unique_item WHERE event_only=1").fetchone()[0] == 11)

# ── 기본형 (2026-08-06) ────────────────────────────────────────────────
n_pre = con.execute("SELECT COUNT(*) FROM unique_item WHERE en=?",
                    ("Precursor's Emblem",)).fetchone()[0]
chk("선도자의 상징이 기본형 7종으로 쪼개졌다", n_pre == 7, n_pre)
n_multi = con.execute("SELECT COUNT(*) FROM (SELECT en FROM unique_item "
                      "GROUP BY en HAVING COUNT(*)>1)").fetchone()[0]
# PoB 에서 5종 + 위키에만 있는 「교두보」(지도 5·10·15등급) = 6종
chk("쪼개진 이름은 6종뿐이다", n_multi == 6, n_multi)
icons = con.execute("SELECT COUNT(DISTINCT icon) FROM unique_item WHERE en=?",
                    ("Precursor's Emblem",)).fetchone()[0]
chk("그 7행이 서로 다른 그림을 쓴다", icons == 7, icons)
woe = con.execute("SELECT base_ko FROM unique_item WHERE en='Wings of Entropy'").fetchone()
chk("옛 기본형이 아니라 현재 기본형", woe and woe[0] == "에조미어 도끼", woe and woe[0])
n_noicon = con.execute("SELECT COUNT(*) FROM unique_item WHERE icon IS NULL").fetchone()[0]
chk("그림이 빈 행이 없다", n_noicon == 0, n_noicon)

# ── 모드 파싱: 태그로 시작하는 줄을 안 버린다 (2026-08-06) ──────────────
# PoB 에 있는 줄만 놓고 보면 모드가 빈 것은 거의 없다.
#
# 🔴 빈 줄 전체(134)를 「PoB 가 아직 안 실은 새 유니크」로 읽으면 안 된다. 2026-08-06 에
#    PoB 2.67.1 과 전수 대조한 결과가 이렇다 (개발기록 AM장).
#      78  PoB 가 애초에 안 싣는 등급 — 우상 36·고유 지도 19·성역 유물 10·조각 8·계약 5
#      34  위키에도 없는 것 — 데미갓 9 · 고유 지도 · 선도자의 상징 7 · 감시자의 눈 …
#      22  장비류. 대부분 PoB `Special/Generated.lua` 에 코드로 생성돼 있어 못 읽는다
#    즉 **PoB 를 기다려서 줄어드는 수가 아니다.** 이 값이 줄려면 파서를 고쳐야 한다.
n_nomod = con.execute("SELECT COUNT(*) FROM unique_item "
                      "WHERE mods_ko='' AND mods_en='' AND removed=0 AND event_only=0"
                      " AND en IN (SELECT en FROM unique_item WHERE mods_en<>'')").fetchone()[0]
chk("PoB 가 아는 줄은 모드가 거의 다 찼다", n_nomod <= 20, "%d행" % n_nomod)
n_all_nomod = con.execute("SELECT COUNT(*) FROM unique_item "
                          "WHERE mods_ko='' AND removed=0 AND event_only=0").fetchone()[0]
chk("모드가 빈 줄 전체", n_all_nomod <= 160,
    "%d행 (PoB 가 안 싣는 등급 78 · 위키에도 없는 것 34 · 장비류 22)" % n_all_nomod)
ast = con.execute("SELECT mods_ko FROM unique_item WHERE en='Astramentis'").fetchone()
chk("{tags:…} 로 시작하는 모드를 읽는다", ast and "모든 능력치" in (ast[0] or ""),
    (ast[0] or "").replace("\n", " | ")[:52] if ast else "-")
obl = con.execute("SELECT mods_ko FROM unique_item WHERE en='Obliteration'").fetchone()
chk("Implicits 수가 변종보다 많아도 모드가 남는다",
    obl and "카오스 피해" in (obl[0] or ""), (obl[0] or "")[:44])
lst = con.execute("SELECT variant_en FROM unique_item WHERE en='Lord of Steel'").fetchone()
chk("옛 판이 아니라 현재 변종을 고른다", lst and "Current" in (lst[0] or ""), lst and lst[0])
chk("「Current」는 화면에 안 띄운다", G.App._variant_label("Impale Effect (Current)") == "Impale Effect"
    and G.App._variant_label("Current") == "")

# ── 손으로 적은 번역 (2026-08-06) ──────────────────────────────────────
lom = con.execute("SELECT source_ko FROM unique_item WHERE en='The Light of Meaning'").fetchone()
chk("의미의 빛 획득처가 공식 표기", lom and lom[0] == "허무의 핵심의 연무 속의 왕 처치 시 드랍",
    lom and lom[0])
con.close()

# ── 단추 3종 + 거래소 링크 (2026-08-06) ────────────────────────────────
import json as _json, urllib.parse as _up
u = PDB.trade_search_url("바다 물집", "가시투성이 원형 방패")
chk("거래소 주소가 리그를 담는다", "/trade/search/%s?q=" % PDB.TRADE_LEAGUE in u, u[:64])
q = _json.loads(_up.unquote(u.split("?q=", 1)[1]))
chk("이름·기본형이 검색 조건에 들어간다",
    q["query"]["name"] == "바다 물집" and q["query"]["type"] == "가시투성이 원형 방패", q["query"])
chk("즉시 구입 · 싼 것부터",
    q["query"]["status"]["option"] == "securable" and q["sort"]["price"] == "asc",
    q["query"]["status"]["option"])
chk("status 값이 거래소가 쓰는 id 다", PDB.TRADE_STATUS["securable"] == "즉시 구입"
    and PDB.TRADE_STATUS["online"] == "직접 거래 (온라인)")
u2 = PDB.trade_search_url("선도자의 상징", "쌍보석 반지 (냉기/번개)")
q2 = _json.loads(_up.unquote(u2.split("?q=", 1)[1]))
chk("기본형의 꼬리 괄호를 뗀다 (거래소는 「쌍보석 반지」)",
    q2["query"]["type"] == "쌍보석 반지", q2["query"]["type"])
u3 = PDB.trade_search_url("타뷸라 라사", "")
q3 = _json.loads(_up.unquote(u3.split("?q=", 1)[1]))
chk("기본형이 없으면 type 을 안 넣는다", "type" not in q3["query"], q3["query"])

app.uniq_q.set("바다 물집"); app.uniq_refresh(); app.update()
k4 = app.uniq.get_children()
b4 = app.uniq.bbox(k4[0])
class E4: y = (b4[1] + b4[3] // 2) if b4 else 10
app.uniq_info(E4()); app.update()
w4 = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
btns = []
def walkb(w):
    for c in w.winfo_children():
        if c.winfo_class() == "TButton":
            btns.append(c.cget("text"))
        walkb(c)
walkb(w4)
chk("단추가 넷이다", btns == ["한글명 복사", "영문명 복사", "거래소", "닫기"], btns)

# 거래소 단추가 진짜로 그 주소를 여는가 (webbrowser 를 가로챈다)
import webbrowser
opened = []
_ow = webbrowser.open
webbrowser.open = lambda x, *a, **k: opened.append(x)
row = [r for r in app.uniq_rows if r["ko"] == "바다 물집"][0]
app.uniq_trade(row)
webbrowser.open = _ow
chk("거래소 단추가 검색 주소를 연다", len(opened) == 1 and "바다" in _up.unquote(opened[0]),
    _up.unquote(opened[0])[:70] if opened else "-")
for w in [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]:
    w.destroy()
app.update()
chk("창을 다 닫을 수 있다",
    not [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)])
app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
