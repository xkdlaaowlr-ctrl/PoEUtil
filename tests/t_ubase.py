# -*- coding: utf-8 -*-
"""유니크 정보 창의 **기본형 수치 · 퀄리티 20% · 플레이버 문구**.

표 둘(`base_stat` · `unique_flavour`)과 그것을 그리는 창을 같이 잰다.
자료는 `poe1_data\\build_base_stats.py` · `poe1_data\\build_flavour.py` 가 만든다.

급소 셋
  ① **이름만으로 이으면 안 된다** — `BaseItemTypes` 는 같은 이름이 겹친다.
     배틀로열판이 새어 들어오면 수치가 조용히 딴 것이 된다.
  ② **「두 가지 색 장화」는 갈래가 셋이다** — 하나만 보여주면 나머지 둘을 없는 셈 친다.
  ③ **퀄리티 줄은 계산한 값이다** — 곱하는 것과 안 곱하는 것이 갈린다
     (방어도·회피·보호막·수호·물리 피해는 곱하고, 치명타·공속·사거리·막기는 그대로).
"""
import io, os, shutil, sqlite3, sys, tempfile
import os as _os                                                  # noqa: E402
# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_ub_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp); sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
import tkinter as tk                                                # noqa: E402
import poe_convert_gui_v02 as G                                     # noqa: E402
import poe_db as PDB                                                # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-52s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


con = sqlite3.connect(os.path.join(tmp, "poe_items.db"))
con.row_factory = sqlite3.Row

print("\n── base_stat — 클라이언트에서 뽑은 기본형 수치 ──")
n = con.execute("SELECT COUNT(*) FROM base_stat").fetchone()[0]
chk("표가 차 있다", n > 800, "%d줄" % n)

# PoB Data/Bases/*.lua 의 같은 값과 맞춘 것들. 하나라도 어긋나면 읽는 규칙이 틀린 것이다
WANT = {
    ("Astral Plate", "갑옷"): "방어도: 711~782 · 이동 속도 5% 감소",
    ("Siege Axe", "한손 도끼"): ("물리 피해: 38~70 · 치명타 확률: 5.00% · "
                             "초당 공격 횟수: 1.50 · 무기 범위: 1.1미터"),
    ("Archon Kite Shield", "방패"): ("방어도: 156~179 · 에너지 보호막: 32~37 · "
                                  "막기 확률: 22% · 이동 속도 3% 감소"),
    ("Sorcerer Boots", "장화"): "에너지 보호막: 51~59",
    ("Imperial Bow", "활"): ("물리 피해: 29~117 · 치명타 확률: 5.00% · "
                           "초당 공격 횟수: 1.45 · 무기 범위: 12.0미터"),
}
for (en, cls), want in WANT.items():
    got = con.execute("SELECT text_ko FROM base_stat WHERE en=? AND cls_ko=?",
                      (en, cls)).fetchone()
    chk("PoB 와 같은 값 — %s" % en, bool(got) and got[0] == want,
        (got[0] if got else "(없다)"))

# 이름표가 클라이언트에서 온 것인지 (여기서 지어낸 말이 아닌지)
one = con.execute("SELECT text_ko FROM base_stat WHERE en='Siege Axe'").fetchone()[0]
for w in ("물리 피해", "치명타 확률", "초당 공격 횟수", "무기 범위"):
    chk("클라이언트 이름표 — %s" % w, w in one)

print("\n── 급소① 배틀로열판이 안 새어 들어오나 ──")
r = con.execute("SELECT base_id, text_ko FROM base_stat WHERE en='Crude Bow'").fetchall()
chk("조잡한 활이 한 줄뿐이다", len(r) == 1, "%d줄" % len(r))
chk("Royale 이 아니다", bool(r) and "Royale" not in r[0]["base_id"],
    r[0]["base_id"] if r else "-")
n_r = con.execute("SELECT COUNT(*) FROM base_stat WHERE base_id LIKE '%Royale%'").fetchone()[0]
chk("Royale 줄이 하나도 없다", n_r == 0, n_r)

print("\n── 급소② 갈래가 여럿인 기본형 ──")
tt = con.execute("SELECT seq, text_ko FROM base_stat WHERE en='Two-Toned Boots'"
                 " ORDER BY seq").fetchall()
chk("두 가지 색 장화가 3갈래다", len(tt) == 3, "%d갈래" % len(tt))
chk("갈래마다 수치가 다르다", len({x["text_ko"] for x in tt}) == 3)
chk("seq 가 0,1,2 다", [x["seq"] for x in tt] == [0, 1, 2])
n_multi = con.execute("SELECT COUNT(*) FROM (SELECT en,cls_ko FROM base_stat"
                      " GROUP BY en,cls_ko HAVING COUNT(*)>1)").fetchone()[0]
chk("갈래가 여럿인 것은 그것 하나뿐이다", n_multi == 1, n_multi)

print("\n── 급소③ 퀄리티 20% 는 곱할 것만 곱한다 ──")
q = con.execute("SELECT text_q20 FROM base_stat WHERE en='Siege Axe'").fetchone()[0]
chk("무기는 물리 피해만 곱한다", q == "퀄리티 20% — 물리 피해 46~84", q)
for w in ("치명타", "초당 공격", "무기 범위"):
    chk("퀄리티 줄에 %s 가 없다" % w, w not in q)
q = con.execute("SELECT text_q20 FROM base_stat WHERE en='Archon Kite Shield'").fetchone()[0]
chk("방패는 방어도·보호막을 곱한다",
    q == "퀄리티 20% — 방어도 187~215 · 에너지 보호막 38~44", q)
chk("퀄리티 줄에 막기 확률이 없다", "막기" not in q)
q = con.execute("SELECT text_q20 FROM base_stat WHERE en='Astral Plate'").fetchone()[0]
chk("퀄리티 줄에 이동 속도가 없다", "이동 속도" not in q, q)
# 782 × 1.2 = 938.4 → 938. 반올림 자리가 밀리면 여기서 걸린다
chk("반올림이 PoB 와 같다", "938" in q, q)

print("\n── unique_flavour — 플레이버 문구 ──")
n = con.execute("SELECT COUNT(*) FROM unique_flavour").fetchone()[0]
n_ko = con.execute("SELECT COUNT(*) FROM unique_flavour WHERE text_ko<>''").fetchone()[0]
chk("표가 차 있다", n > 1400, "%d줄" % n)
chk("한글이 9할 넘게 이어졌다", n_ko * 100 // n >= 90, "%d / %d (%d%%)" % (n_ko, n, n_ko * 100 // n))
chk("영문이 빈 줄은 없다",
    con.execute("SELECT COUNT(*) FROM unique_flavour WHERE text_en=''").fetchone()[0] == 0)

hh = con.execute("SELECT fid,how,text_ko FROM unique_flavour"
                 " WHERE en='Headhunter'").fetchone()
chk("헤드헌터 문구가 클라이언트 것이다", hh["fid"] == "UniqueBelt7", hh["fid"])
chk("헤드헌터가 한글이다", "카옴의 자문관 라비앙가" in hh["text_ko"])
chk("위키 링크 markup 이 안 남았다",
    con.execute("SELECT COUNT(*) FROM unique_flavour WHERE text_en LIKE '%[[%'"
                " OR text_ko LIKE '%[[%'").fetchone()[0] == 0)
chk("HTML 이 안 남았다",
    con.execute("SELECT COUNT(*) FROM unique_flavour WHERE text_en LIKE '%&lt;%'"
                " OR text_en LIKE '%<br%'").fetchone()[0] == 0)

# 웅대한 스펙트럼은 보석 색마다 문구가 다르다 — 이름 하나로 뭉치면 둘을 잃는다
gs = con.execute("SELECT base_en,text_ko FROM unique_flavour WHERE en='Grand Spectrum'"
                 " ORDER BY base_en").fetchall()
chk("웅대한 스펙트럼이 기본형별로 남았다", len(gs) >= 3, "%d개" % len(gs))
chk("기본형마다 문구가 다르다", len({x["text_ko"] for x in gs}) == len(gs))

# 헐겁게·닮은꼴로 이은 것도 자기가 어떻게 이었는지 적어 둔다
how = dict(con.execute("SELECT how, COUNT(*) FROM unique_flavour GROUP BY how").fetchall())
chk("이은 방법이 기록돼 있다", how.get("exact", 0) > 1000, str(how))
ab = con.execute("SELECT how,fid,text_ko FROM unique_flavour"
                 " WHERE en=\"Abberath's Hooves\"").fetchone()
chk("닮은꼴로 이은 것이 맞게 붙었다", ab["fid"] == "UniqueBootsDex10" and ab["how"] == "fuzzy",
    "%s %s" % (ab["how"], ab["fid"]))
chk("아베라스의 발굽이 한글이다", "염소왕" in ab["text_ko"])
# 🔴 「~필의 두건」 셋은 원소만 다르고 글이 거의 같다. 2등과의 차이로는 못 가르지만
#    (셋이 서로 0.02 차이다) **1등이 서로 다른 투구**라서 `alone` 판이 받아 낸다.
#    잘못 받으면 원소가 뒤바뀌므로 **글에 든 원소 낱말까지** 본다
COWL = {"Cowl of the Ceraunophile": "번개",
        "Cowl of the Cryophile": ("추위", "냉기"),
        "Cowl of the Thermophile": ("불", "화염")}
cowl = con.execute("SELECT en,how,fid,text_ko FROM unique_flavour"
                   " WHERE en LIKE 'Cowl of the %phile'").fetchall()
chk("두건 셋이 다 이어졌다", len(cowl) == 3 and all(x["how"] == "alone" for x in cowl),
    ", ".join("%s=%s" % (x["en"].split()[-1], x["how"]) for x in cowl))
chk("  셋이 서로 다른 투구에 붙었다", len({x["fid"] for x in cowl}) == 3,
    [x["fid"] for x in cowl])
for x in cowl:
    want = COWL[x["en"]]
    want = (want,) if isinstance(want, str) else want
    chk("  %s 는 %s 글이다" % (x["en"].split()[-1], "/".join(want)),
        any(w in x["text_ko"] for w in want), x["text_ko"].replace("\n", " / ")[:38])

# 🔴 `alone` 은 **아무도 안 노리는 후보**만 받는다 — 둘이 같은 문구를 가져가면 안 된다
alone = con.execute("SELECT en,fid FROM unique_flavour WHERE how='alone'").fetchall()
chk("alone 으로 받은 것이 있다", len(alone) >= 10, "%d줄" % len(alone))
# ⚠ 같은 문구를 여럿이 쓰는 것은 **원래 정상이다** (하강 단검 13종이 한 문구다).
#   `alone` 으로 받은 것만은 겹치면 안 된다 — 그것이 그 규칙의 근거이기 때문이다
dupe = con.execute("SELECT f.fid, COUNT(*) c FROM unique_flavour f"
                   " JOIN unique_flavour g ON g.fid=f.fid"
                   " WHERE f.how='alone' GROUP BY f.fid HAVING c > 1").fetchall()
chk("alone 으로 받은 문구는 임자가 하나뿐이다", not dupe,
    [(r["fid"], r["c"]) for r in dupe][:5])
# 아홉 반지 한 벌이 클라이언트 아홉과 일대일로 붙었나 (한 벌은 2등이 바짝 붙어 fuzzy 로는 못 받는다)
ring = con.execute("SELECT en,fid,how FROM unique_flavour"
                   " WHERE en LIKE '%''s Meadow' OR en LIKE '%''s Mountain'"
                   " OR en LIKE '%''s Valley'").fetchall()
chk("초원·산·계곡 반지 한 벌이 서로 다른 문구를 받았다",
    len(ring) >= 8 and len({x["fid"] for x in ring if x["fid"]}) == len([x for x in ring if x["fid"]]),
    "%d줄 · 이어진 것 %d" % (len(ring), len([x for x in ring if x["fid"]])))

print("\n── poe_db.uniq_extra — 창이 부르는 자리 ──")
e = PDB.uniq_extra(con, "Seablister", "Spiny Round Shield", "방패")
chk("수치가 온다", len(e["stats"]) == 1 and "막기 확률: 27%" in e["stats"][0][0],
    e["stats"][0][0] if e["stats"] else "-")
chk("문구가 온다", "따개비" in e["flavour"], e["flavour"].replace("\n", " / ")[:40])
chk("한글이면 영문 표시가 꺼진다", e["flavour_en"] == 0)
e = PDB.uniq_extra(con, "Headhunter", "Leather Belt", "허리띠")
chk("허리띠는 수치가 없다", e["stats"] == [], e["stats"])
e = PDB.uniq_extra(con, "Beacon of Madness", "Two-Toned Boots", "장화")
chk("갈래 셋이 다 온다", len(e["stats"]) == 3, len(e["stats"]))
e = PDB.uniq_extra(con, "없는 아이템", "없는 기본형", "없는 등급")
chk("없는 것을 물어도 안 죽는다", e["stats"] == [] and e["flavour"] == "")

print("\n── 창에 실제로 그려지나 ──")
app = G.App(); app.update(); app.pick_tab("유니크"); app.update()


def draw(ko):
    app.uniq_q.set(ko); app.uniq_refresh(); app.update()
    kids = app.uniq.get_children()
    b = app.uniq.bbox(kids[0])

    class E:
        y = (b[1] + b[3] // 2) if b else 10
    app.uniq_info(E()); app.update()
    win = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    out = []
    for c in win.winfo_children():
        if c.winfo_class() == "Label" and c.cget("text"):
            out.append((str(c.cget("fg")), c.cget("text"), str(c.cget("font"))))
    return win, out


win, rows = draw("바다 물집")
txt = [t for _, t, _ in rows]
chk("「기본형 수치」 머리말이 있다", "기본형 수치" in txt, txt[:6])
chk("수치 줄이 있다", any("막기 확률: 27%" in t for t in txt))
chk("퀄리티 줄이 있다", any(t.startswith("퀄리티 20%") for t in txt))
chk("문구가 있다", any("따개비" in t for t in txt))
chk("문구가 기울임이다",
    any("italic" in f for fg, t, f in rows if "따개비" in t))
chk("문구 색이 따로 있다", any(fg == G.App.UI_FLAV for fg, t, _ in rows if "따개비" in t))
# 인게임 차례 — 수치가 요구 사항보다 **위**, 문구는 맨 아래(영문명 줄 바로 위)
i_stat = next(i for i, t in enumerate(txt) if t == "기본형 수치")
i_req = next(i for i, t in enumerate(txt) if t.startswith("요구 사항"))
i_mod = next(i for i, t in enumerate(txt) if "냉기 저항 최대치" in t)
# ⚠ 「따개비」는 모드 줄에도 있다 (20레벨 사나운 따개비 부여). 문구 쪽 낱말로 찾는다
i_flav = next(i for i, t in enumerate(txt) if "크라켄" in t)
i_en = next(i for i, t in enumerate(txt) if t.startswith("Seablister"))
chk("차례가 인게임과 같다", i_stat < i_req < i_mod < i_flav < i_en,
    "%d < %d < %d < %d < %d" % (i_stat, i_req, i_mod, i_flav, i_en))

# 🔴 창 폭 (AP장) — 새 줄이 길어서 창을 벌리면 여기서 걸린다
win.update_idletasks()
w = win.winfo_reqwidth()
chk("창이 안 넓어졌다", w <= 520, "%dpx" % w)
win.destroy()

win, rows = draw("광기의 신호")            # 두 가지 색 장화 — 갈래 셋
txt = [t for _, t, _ in rows]
chk("갈래가 셋이라고 적는다", any("3갈래" in t for t in txt),
    [t for t in txt if "갈래" in t])
chk("수치 줄이 셋이다", sum(1 for t in txt if t.startswith(("방어도:", "회피:"))) == 3,
    [t for t in txt if t.startswith(("방어도:", "회피:"))])
win.update_idletasks()
chk("갈래가 셋이어도 창이 안 넓어졌다", win.winfo_reqwidth() <= 520,
    "%dpx" % win.winfo_reqwidth())
win.destroy()

# 한글이 아직 없는 문구는 그렇다고 적는다 (번역을 빠뜨린 것으로 읽히면 안 된다)
row = con.execute("SELECT en FROM unique_flavour f WHERE text_ko=''"
                  " AND EXISTS(SELECT 1 FROM unique_item u WHERE u.en=f.en"
                  "            AND u.removed=0 AND u.event_only=0) LIMIT 1").fetchone()
ko = con.execute("SELECT ko FROM unique_item WHERE en=?", (row[0],)).fetchone()[0]
win, rows = draw(ko)
txt = [t for _, t, _ in rows]
chk("영문 문구에는 안내를 붙인다 — %s" % ko,
    any("한국어판에 아직 없는" in t for t in txt), row[0])
win.destroy()

print("\n── 제작 탭 「수치」 줄 ──")
n_cb = con.execute("SELECT COUNT(*) FROM craft_base").fetchone()[0]
n_hit = con.execute("SELECT COUNT(*) FROM craft_base WHERE stat_ko IS NOT NULL").fetchone()[0]
chk("craft_base 에 열이 붙었다", n_hit > 800, "%d / %d" % (n_hit, n_cb))
# 「두 가지 색 장화」 셋은 등급이 비어 있어 (이름,등급)으로는 못 잇는다.
# PoB 가 태그에 넣어 둔 메타 id (bootsatlas1/2/3) 로 이어야 맞는다
tt = con.execute("SELECT en, tags, stat_ko FROM craft_base"
                 " WHERE en LIKE 'Two-Toned Boots%' ORDER BY en").fetchall()
chk("두 가지 색 장화 셋이 다 붙었다", len(tt) == 3 and all(x["stat_ko"] for x in tt),
    ["%s → %s" % (x["en"][-22:], x["stat_ko"]) for x in tt])
chk("갈래마다 딴 수치가 붙었다", len({x["stat_ko"] for x in tt}) == 3)
# 태그의 메타 id 와 실제로 맞는가 (엉뚱한 갈래가 붙으면 여기서 걸린다)
for x in tt:
    meta = [t for t in x["tags"].split(",") if t.startswith("bootsatlas")][0]
    want = con.execute("SELECT text_ko FROM base_stat WHERE LOWER(base_id) LIKE ?",
                       ("%/" + meta,)).fetchone()[0]
    chk("%s 가 %s 것과 같다" % (x["en"][-22:], meta), x["stat_ko"] == want, x["stat_ko"])

app.pick_tab("제작"); app.update()
# 🔴 AP장 — 새 줄이 제작 탭을 넓히거나 **높이면** 메인창이 통째로 따라간다.
#    높이 쪽은 실제로 한 번 물렸다 (수치를 따로 한 줄로 뒀더니 503 > 488).
chk("제작 탭이 메인창을 안 넓혔다",
    app.tab_craft.winfo_reqwidth() <= app.tab_uniq.winfo_reqwidth(),
    "%d / %d" % (app.tab_craft.winfo_reqwidth(), app.tab_uniq.winfo_reqwidth()))
# 🔴 DA장에서 못이 바뀌었다 — 시뮬레이터 재료 줄이 창으로 가면서 그 탭이 480 이 되어
#    이제 **제작 탭이 제일 높다.** 재는 것은 그대로 「메인창을 안 끌었나」다
chk("제작 탭이 511 을 안 넘는다 (예전 시뮬레이터 높이가 예산이다)",
    app.tab_craft.winfo_reqheight() <= 511,
    "%d / 시뮬 %d" % (app.tab_craft.winfo_reqheight(), app.tab_sim.winfo_reqheight()))
chk("  메인창 요구 높이가 680 안", app.winfo_reqheight() <= 680,
    "%dpx" % app.winfo_reqheight())
# 수치는 암시와 **한 칸을 나눠 쓴다** (칸을 따로 두면 탭이 높아진다). 수치가 위다
# ⚠ 두 줄 다 라벨이 여럿이라 **줄을 감싼 칸**끼리 견준다 (DR장에서 둘째 줄에도
#   요구 사항이 들어와 `cr_imp` 가 칸 바로 밑이 아니게 됐다)
kids = list(app.cr_stat.master.master.pack_slaves())
chk("수치가 요구·암시 줄 위다",
    kids.index(app.cr_stat.master) < kids.index(app.cr_imp.master),
    "%d < %d" % (kids.index(app.cr_stat.master), kids.index(app.cr_imp.master)))
# 🔴 DR장 — 둘째 줄은 **암시(초록)가 먼저**, 요구 사항(회색)이 뒤에 이어 붙는다.
#    이름표가 「암시」라서 그렇다 (찍어 보니 「요구」로 바꾸면 뒤의 암시가 요구의 일부로
#    읽혔다). 대신 **자리는 요구 사항이 먼저 챙긴다** — 아래 「요구+암시」 검사가 그것이다
irow = list(app.cr_imp.master.pack_slaves())
chk("  고정 속성이 요구 사항보다 앞이다 (이름표가 「고정」이다)",
    irow.index(app.cr_imp) < irow.index(app.cr_stat_r))
chk("  이름표는 「수치 / 고정」이다 (DT장 — 「암시」는 지어낸 말이었다)",
    [w.cget("text") for w in app.cr_impbar.pack_slaves()[0].pack_slaves()]
    == ["수치", "고정"],
    [w.cget("text") for w in app.cr_impbar.pack_slaves()[0].pack_slaves()])

for cls, want in (("활", "무기 범위"), ("갑옷", "이동 속도"), ("방패", "막기 확률")):
    app.cr_cls.set(cls); app.craft_fill_attrs(); app.update()
    t, q = app.cr_stat.cget("text"), app.cr_stat_q.cget("text")
    chk("%s — 수치가 뜬다" % cls, want in t, "%s | %s" % (app.cr_base.get(), t))
    chk("%s — 퀄리티는 **따로 흐리게** 붙는다" % cls,
        q.strip().startswith("·") and "퀄리티 20%" in q, q)
    chk("%s — 안 잘리고 자리에 들어간다" % cls,
        not t.endswith("…") and app._f9b.measure(t) + app._f9.measure(q)
        <= app.cr_stat_w - 6,
        "%dpx / %dpx" % (app._f9b.measure(t) + app._f9.measure(q), app.cr_stat_w - 6))

# 제일 긴 것도 안 잘리나 — 잘리면 **퀄리티 쪽이 통째로 날아간다** (뒤에 붙어 있다)
worst = con.execute("SELECT ko, en, stat_ko, stat_q20 FROM craft_base"
                    " WHERE stat_ko IS NOT NULL").fetchall()
wide = max(worst, key=lambda r: app._f9.measure("%s   ·   %s" % (r["stat_ko"], r["stat_q20"])))
px = app._f9.measure("%s   ·   %s" % (wide["stat_ko"], wide["stat_q20"]))
chk("제일 긴 기본형도 자리에 들어간다 — %s" % (wide["ko"] or wide["en"]),
    px <= app.cr_stat_w - 6, "%dpx / %dpx" % (px, app.cr_stat_w - 6))

# 🔴 「한눈에 안 보인다」는 지적에서 나온 것 — 값은 굵게, 계산값은 흐리게
app.cr_cls.set("방패"); app.craft_fill_attrs(); app.update()
chk("값은 굵은 글씨다", "bold" in str(app.cr_stat.cget("font")), app.cr_stat.cget("font"))
chk("퀄리티는 굵지 않다", "bold" not in str(app.cr_stat_q.cget("font")))
chk("색이 갈린다", str(app.cr_stat.cget("foreground")) != str(app.cr_stat_q.cget("foreground")),
    "%s / %s" % (app.cr_stat.cget("foreground"), app.cr_stat_q.cget("foreground")))

app.cr_cls.set("반지"); app.craft_fill_attrs(); app.update()
chk("반지는 「수치가 없다」고 적는다", app.cr_stat.cget("text") == "이 기본형에는 수치가 없습니다",
    app.cr_stat.cget("text"))
chk("  그때는 퀄리티 줄이 비어 있다", app.cr_stat_q.cget("text") == "")

# 🔴 **두 줄이 다 보이나** — 칸 높이를 32 로 못 박았더니 둘째 줄(암시) 아래가 잘렸다.
#    `ttk.Label` 은 글꼴 높이(9pt=15)에 테마 여백이 더 붙어 실제로는 19px 이다.
#    사용자가 화면을 보고 잡아 준 것이라 여기서 다시는 안 나오게 잰다
app.cr_cls.set("갑옷"); app.craft_fill_attrs(); app.update()
box = app.cr_imp.master          # 수치 줄과 암시 줄을 같이 담은 칸
lh = app._line_h()
chk("한 줄 높이를 글꼴이 아니라 라벨에서 잰다", lh > 15, "%dpx (9pt 글꼴은 15)" % lh)
# 값은 10pt (표 글씨와 같은 층) · 암시는 9pt — 줄마다 제 높이를 다 받아야 한다
chk("수치 줄이 안 눌렸다", app.cr_stat.master.winfo_height() == app._line_h(10),
    "%d / %d" % (app.cr_stat.master.winfo_height(), app._line_h(10)))
chk("암시 줄이 안 눌렸다", app.cr_imp.winfo_height() == lh,
    "%d / %d" % (app.cr_imp.winfo_height(), lh))
chk("두 줄이 칸 안에 다 들어간다",
    app.cr_imp.winfo_y() + app.cr_imp.winfo_height() <= box.winfo_height(),
    "아래끝 %d / 칸 %d" % (app.cr_imp.winfo_y() + app.cr_imp.winfo_height(),
                        box.winfo_height()))

# 작업대처럼 기본형을 안 고르는 제작법에서는 줄 자체를 감춘다 (지난 기본형이 남으면 안 된다)
app.cr_gen.set(G.BENCH); app.craft_mode(); app.update()
chk("작업대에서는 수치 줄이 사라진다", not app.cr_impbar.winfo_ismapped())
app.cr_gen.set(G.AFFIX); app.craft_mode(); app.update()
chk("접두·접미로 돌아오면 다시 뜬다", app.cr_impbar.winfo_ismapped())

print("\n── 시뮬레이터 탭 「수치」 줄 ──")
app.pick_tab("시뮬레이터"); app.update()
for cls, want in (("활", "무기 범위"), ("갑옷", "이동 속도"), ("방패", "막기 확률")):
    app.sm_cls.set(cls); app.sim_fill_attrs(); app.update()
    t, q = app.sm_stat.cget("text"), app.sm_stat_q.cget("text")
    chk("%s — 수치가 뜬다" % cls, want in t and "퀄리티 20%" in q,
        "%s | %s%s" % (app.sm_base.get(), t, q))
    chk("%s — 안 잘린다" % cls, not t.endswith("…") and not q.endswith("…"),
        "%dpx" % (app._f9b.measure(t) + app._f9.measure(q)))
app.sm_cls.set("반지"); app.sim_fill_attrs(); app.update()
chk("반지는 「수치가 없다」고 적는다", app.sm_stat.cget("text") == "이 기본형에는 수치가 없습니다",
    app.sm_stat.cget("text"))
# 굴려도 이 줄은 그대로다 (기본형의 값이지 붙은 값이 아니다)
app.sm_cls.set("갑옷"); app.sim_fill_attrs(); app.update()
before = app.sm_stat.cget("text")
app.sim_do("transmute"); app.update()
chk("굴려도 수치 줄은 안 바뀐다", app.sm_stat.cget("text") == before)

print("\n── 콤보 펼친 목록이 한눈에 들어오나 ──")
# 🔴 자리가 좁아 콤보를 13칸까지 줄여 놨더니 「귀를 찢는 불안의」에서 잘려 무슨
#    에센스인지 알 수가 없었다 (사용자 지적). 칸을 넓히면 그 줄이 창을 끄니
#    **펼친 목록만** 넓힌다 — Tk 는 목록을 칸 폭에 맞추므로 그 한 줄을 고쳐 뒀다
app.pick_tab("시뮬레이터"); app.update()
app.sm_cls.set("갑옷"); app.sim_fill_attrs(); app.update()


def popdown_w(cb):
    pd = cb.tk.call("ttk::combobox::PopdownWindow", cb)
    return int(cb.tk.call("%s.f.l" % pd, "cget", "-width")) * app._f9.measure("0")


# ⛔ **시뮬레이터의 에센스·작업대·화석·촉매 콤보는 없어졌다** (DA장) — 칸이 좁아 잘리던
#    그 문제를 「칸을 넓히지 말고 목록만 넓히자」로 풀었었는데, 이제 아예 **창의 표**로
#    갔다. 표는 이름과 효과가 **다른 열**이라 애초에 안 잘린다.
#    → 그 자리를 지키던 검사 다섯은 아래 「고른 것이 안내줄에 온전히 적히나」만 남긴다
app.pick_tab("시뮬레이터"); app.update()
app.sm_cls.set("갑옷"); app.sim_fill_attrs(); app.update()
win = app.sim_mat_win("essence")
app.update()
tv = app._mat_tv["essence"]
tv.selection_set("0")
app.update()
first = app.sm_ess_all[0]["essence_ko"]
chk("에센스 창의 표가 이름과 효과를 갈라 놓는다",
    tv.item("0", "values")[0] == first and len(tv.item("0", "values")[1]) > 4,
    " | ".join(tv.item("0", "values")[:2])[:60])
app.sim_refresh()
chk("고른 에센스를 안내줄이 온전히 적는다", first in app.sm_note.cget("text"),
    app.sm_note.cget("text")[-46:])
app._mat_close()
app.sm_cls.set("주얼"); app.sim_fill_attrs(); app.update()
chk("에센스가 없는 부위에서는 안 적는다", "에센스" not in app.sm_note.cget("text"),
    app.sm_note.cget("text")[:60])
# 🔴 재료가 창으로 갔어도 **탭 폭은 그대로여야** 한다 (AP장)
app.sm_cls.set("갑옷"); app.sim_fill_attrs(); app.update()
chk("시뮬레이터 탭 폭이 그대로다", app.tab_sim.winfo_reqwidth() <= 946,
    "%dpx" % app.tab_sim.winfo_reqwidth())

print("\n── 제작 순서 탭 「수치」 줄 ──")
app.pick_tab("제작 순서"); app.update()
for cls, want in (("활", "무기 범위"), ("갑옷", "이동 속도"), ("방패", "막기 확률")):
    app.sq_cls.set(cls); app.seq_fill_attrs(); app.update()
    t, q = app.sq_stat.cget("text"), app.sq_stat_q.cget("text")
    chk("%s — 수치가 뜬다" % cls, want in t and "퀄리티 20%" in q,
        "%s | %s%s" % (app.sq_base.get(), t, q))
    chk("%s — 안 잘린다" % cls, not t.endswith("…") and not q.endswith("…"),
        "%dpx" % (app._f9b.measure(t) + app._f9.measure(q)))
app.sq_cls.set("반지"); app.seq_fill_attrs(); app.update()
chk("반지는 「수치가 없다」고 적는다", app.sq_stat.cget("text") == "이 기본형에는 수치가 없습니다",
    app.sq_stat.cget("text"))

# 네 화면이 **같은 글**을 낸다 (공용 `_stat_note` 를 쓴다 — 따로 적으면 갈라진다)
app.cr_cls.set("방패"); app.craft_fill_attrs()
app.sm_cls.set("방패"); app.sim_fill_attrs()
app.sq_cls.set("방패"); app.seq_fill_attrs()
app.update()
three = {app.cr_stat.cget("text") + app.cr_stat_q.cget("text"),
         app.sm_stat.cget("text") + app.sm_stat_q.cget("text"),
         app.sq_stat.cget("text") + app.sq_stat_q.cget("text")}
chk("제작·시뮬레이터·제작 순서가 같은 글을 낸다", len(three) == 1,
    " ／ ".join(sorted(three))[:90])

# ══ 🔴 요구 사항 줄 (DR장 · `craft_base.req_txt` · build_base_reqs.py) ═══════
#    craftofexile 의 카드가 적는 「Requires level: 62, 180 Str」이다.
print("\n── 요구 사항 줄 (DR장) ──")
_n_txt = con.execute("SELECT COUNT(*) FROM craft_base"
                     " WHERE req_txt IS NOT NULL AND req_txt<>''").fetchone()[0]
_n_att = con.execute("SELECT COUNT(*) FROM craft_base WHERE COALESCE(req_str,0)"
                     " + COALESCE(req_dex,0) + COALESCE(req_int,0) > 0").fetchone()[0]
chk("craft_base 에 요구 사항이 붙었다", _n_txt > 900 and _n_att > 800,
    "글 %d줄 · 능력치 %d줄" % (_n_txt, _n_att))
# 🔴 저쪽 카드에 적힌 값 그대로인가 — BW장이 적어 둔 보기가 우주의 판금 갑옷이다
for _en, _want in (("Astral Plate", "요구 사항 레벨 62, 180 힘"),
                   ("Twilight Regalia", "요구 사항 레벨 84, 293 지능"),
                   ("Vaal Axe", "요구 사항 레벨 64, 158 힘, 76 민첩")):
    _got = con.execute("SELECT req_txt FROM craft_base WHERE en=?", (_en,)).fetchone()[0]
    chk("  %s — 저쪽 카드와 같다" % _en, _got == _want, _got)
# ⚠ 요구 능력치가 **원래 없는 등급**은 레벨만 적는다. 0 을 적으면 「힘 0 이 필요」로 읽힌다
_ring = con.execute("SELECT req_txt, req_str, req_dex, req_int FROM craft_base"
                    " WHERE en='Vermillion Ring'").fetchone()
chk("  반지는 레벨만 적는다 (능력치 요구가 원래 없다)",
    _ring[0] == "요구 사항 레벨 80" and _ring[1] is None, tuple(_ring))
# 🔴 요구 레벨 1 짜리는 **레벨을 안 적는다** — 인게임도 「레벨 1」이라고 안 쓴다.
#    ⚠ 그렇다고 줄이 늘 비는 것은 아니다. 단순한 로브는 레벨이 1 인데 지능 17 을 요구한다
#      (「요구 사항 17 지능」) — 처음에 이 검사를 「빈 글이다」로 적었다가 걸렸다
chk("  요구 레벨 1 짜리에는 「레벨」이 안 적힌다",
    con.execute("SELECT COUNT(*) FROM craft_base WHERE req_lvl<=1"
                " AND req_txt LIKE '%레벨%'").fetchone()[0] == 0)
chk("    그래도 능력치는 적는다 (단순한 로브 = 지능 17)",
    con.execute("SELECT req_txt FROM craft_base"
                " WHERE en='Simple Robe'").fetchone()[0] == "요구 사항 17 지능")

for _cls in ("활", "갑옷", "방패", "반지"):
    app.cr_cls.set(_cls); app.craft_fill_attrs()
    app.sm_cls.set(_cls); app.sim_fill_attrs()
    app.sq_cls.set(_cls); app.seq_fill_attrs()
    app.update()
    _b = app._cr_base_row()
    # ⚠ 제작 탭은 암시 뒤에 붙어서 **앞에 「   ·   」가 하나 더 있다** (DR장)
    _r = app.cr_stat_r.cget("text").lstrip(" ·")
    chk("%s — 세 화면이 같은 요구 사항을 낸다" % _cls,
        len({_r, app.sm_stat_r.cget("text"), app.sq_stat_r.cget("text")}) == 1, _r)
    chk("  %s — 안 잘린다" % _cls, not _r.endswith("…"),
        "%dpx" % app._f9.measure(_r))
    chk("  %s — DB 값 그대로다" % _cls, _r == (_b["req_txt"] or ""), _r)
# 🔴 제작 탭은 **요구와 암시가 한 칸을 나눠 쓴다** — 둘을 더해도 칸(894)을 안 넘어야 한다
app.cr_cls.set("반지"); app.craft_fill_attrs(); app.update()
_w = app._f9.measure(app.cr_stat_r.cget("text")) + app._f9.measure(app.cr_imp.cget("text"))
chk("제작 탭 — 요구+암시가 칸(894)을 안 넘는다", _w <= 894, "%dpx" % _w)
chk("  둘 다 안 잘렸다",
    not app.cr_stat_r.cget("text").endswith("…")
    and not app.cr_imp.cget("text").endswith("…"),
    "%s ／ %s" % (app.cr_stat_r.cget("text"), app.cr_imp.cget("text")))

# 🔴 **창 크기를 못 박는다** (AP장). 시뮬레이터 탭 수치 줄은 창을 21px 높인 것이
#    **알고 한 일**이다 (BS장 — 여기는 암시와 합칠 짝이 없고 표는 여섯 줄이라 못 줄인다).
#    여기 숫자를 넘기면 그때는 **모르고 커진 것**이니 다시 봐야 한다
tabs = [(app.nbw.tab(t, "text"), app.nametowidget(t)) for t in app.nbw.tabs()]
hi_w = max(tabs, key=lambda x: x[1].winfo_reqwidth())
hi_h = max(tabs, key=lambda x: x[1].winfo_reqheight())
chk("제일 넓은 탭이 유니크(967) 그대로다",
    hi_w[0] == "유니크" and hi_w[1].winfo_reqwidth() <= 967,
    "%s %dpx" % (hi_w[0], hi_w[1].winfo_reqwidth()))
# 🔴 DA장 — 시뮬레이터 재료 줄이 창으로 가면서 그 탭이 511 → 480 이 됐다.
#    이제 **제일 높은 탭은 제작 탭**이고, 예산(511)은 그대로다
chk("제일 높은 탭이 제작 · 511px 를 안 넘는다",
    hi_h[0] == "제작" and hi_h[1].winfo_reqheight() <= 511,
    "%s %dpx" % (hi_h[0], hi_h[1].winfo_reqheight()))
chk("메인창 요구 폭이 991 그대로다", app.winfo_reqwidth() <= 991,
    "%dpx" % app.winfo_reqwidth())

app.destroy()
con.close()
shutil.rmtree(tmp, ignore_errors=True)
print("\n실패 %d개" % len(fail))
for f in fail:
    print("   ★ %s" % f)
sys.exit(1 if fail else 0)
