# -*- coding: utf-8 -*-
"""메인창 전체 폭 — **탭 하나가 창을 통째로 늘리고 있지 않나.**

🔴 `t_width` 는 열 폭이 값을 담나만 본다. **창 전체 폭은 아무도 안 재고 있었다.**
   그래서 조작 줄 끝에 붙인 안내 라벨이 창을 1,378px 까지 늘려 놓은 것을
   넉 달 가까이 못 잡았다 (개발기록 AP장).

   `pack(side="right")` 로 붙이면 눈으로는 오른쪽 끝에 얌전히 있는 것처럼 보이는데
   `winfo_reqwidth()` 에는 그대로 더해진다. 긴 안내 글씨는 **줄을 나눠** 아래로 내릴 것.

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_mw_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402

n_fail = 0


def chk(name, cond, got=""):
    global n_fail
    if not cond:
        n_fail += 1
    print("  %-46s %s %s" % (name, "OK" if cond else "**실패**", got))


app = G.App()
app.update_idletasks()


def pick(label):
    """🔴 탭을 **번호가 아니라 이름으로** 고른다.

    번호로 박아 두었더니 카드·스킬젬 탭이 유니크와 제작 사이에 들어오면서
    `select(3)` 이 제작이 아니라 카드를 골라 검사 둘이 엉뚱하게 실패했다.
    탭이 또 늘어도 안 깨지게 이름으로 찾는다.
    """
    for i in range(app.nbw.index("end")):
        if app.nbw.tab(i, "text") == label:
            app.nbw.select(i)
            return i
    raise SystemExit("그런 탭이 없다: %s" % label)

W = app.winfo_reqwidth()
# 1,024 는 흔한 노트북 가로폭의 하한이다. 그 안에 들어가야 창이 화면을 안 넘는다
chk("메인창이 1024px 안에 들어간다", W <= 1024, "%dpx" % W)

tabs = [("계산", app.tab_calc), ("환율", app.tab_rate),
        ("유니크", app.tab_uniq), ("카드", app.tab_card),
        ("스킬젬", app.tab_gem), ("제작", app.tab_craft)]
for name, tab in tabs:
    print("     %-6s 요구폭 %5d" % (name, tab.winfo_reqwidth()))

# 🔴 표보다 조작 줄이 훨씬 넓으면 안내 글씨가 폭을 끌고 있다는 뜻이다
for name, tab in tabs:
    kids = tab.winfo_children()
    if len(kids) < 2:
        continue
    bar = kids[0].winfo_reqwidth()                    # 맨 위 조작 줄
    body = max(k.winfo_reqwidth() for k in kids[1:])  # 표(+안내줄)
    chk("  %s 탭 — 조작 줄이 표보다 넓지 않다" % name, bar <= body + 60,
        "조작 %d · 표 %d" % (bar, body))

# 넓힌 것이 잘리지는 않나 — 값이 있는 안내줄은 살아 있어야 한다
pick("제작")
app.update()
chk("제작 안내줄이 살아 있다", bool(app.cr_count.cget("text")), app.cr_count.cget("text"))
pick("유니크")
app.update()
chk("유니크 개수줄이 살아 있다", bool(app.uniq_count.cget("text")), app.uniq_count.cget("text"))

# 🔴 **제작법을 옮겨 다녀도 창이 안 커져야 한다** (AW장에서 물린 것).
#    `_set_cols` 가 열을 갈아 끼울 때 `-columns` 를 다시 주는데, 그러면 표의 **요구 폭**이
#    열 하나당 200px 로 굳는다. 그 뒤에 폭을 제대로 넣어도 안 돌아온다.
#    좌우 두 표에서는 요구 폭 1,019 x 2 가 967px 자리에 안 들어가
#    **오른쪽 표가 통째로 사라졌다.** 첫 화면만 재는 검사로는 못 잡는다.
pick("제작")
app.update()
for m in G.CRAFT_MODES:
    app.cr_gen.set(m)
    app.craft_mode()
    app.update()
    W2 = app.winfo_reqwidth()
    chk("  제작법 %s 에서도 1024px 안" % m, W2 <= 1024, "%dpx" % W2)
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
chk("접두·접미로 돌아오면 오른쪽 표가 다시 보인다", app.cr_right.winfo_ismapped())

# 🔴 **제작 탭에 있는 동안만 창을 넓힌다** (AX장) — 좌우 두 표라 991px 로는 효과 글이
#    한 쪽 222px 밖에 안 된다. 나오면 **들어가기 전 크기·자리로** 되돌려야 한다.
#    ⚠ 넓히는 것은 **보이는 폭**뿐이다. 요구 폭이 같이 커지면 위의 결함이 되살아난다.
pick("계산")
app.update()
base_geo = app.geometry()
base_w = app.winfo_width()
pick("제작")
app.update()
wide_w, wide_req = app.winfo_width(), app.winfo_reqwidth()
chk("제작 탭에 가면 창이 넓어진다", wide_w > base_w, "%d → %d" % (base_w, wide_w))
# 🔴 효과 글은 이제 **나무 칸(#0)** 에 있다 (BI장). 늘어나는 자리도 그쪽이다
chk("  효과 칸이 한 표였을 때만큼 는다",
    app.craft.column("#0", "width") >= 350 and app.craft2.column("#0", "width") >= 350,
    "좌 %d · 우 %d" % (app.craft.column("#0", "width"),
                      app.craft2.column("#0", "width")))
chk("  넓혀도 요구 폭은 그대로다", wide_req <= 1024, "%dpx" % wide_req)
chk("  화면 밖으로 안 나간다", wide_w <= app.winfo_screenwidth(),
    "%d / %d" % (wide_w, app.winfo_screenwidth()))
# 🔴 넓힌 창에서 **제작법을 옮기면 마지막 열이 다시 좁아진다** — Tk 는 창 크기가 바뀔 때만
#    늘린다. `_set_cols` 가 채워 주는지 본다 (표 오른쪽에 빈 자리가 남으면 안 된다)
for m in G.CRAFT_MODES:
    app.cr_gen.set(m)
    app.craft_mode()
    app.update()
    # ⚠ 접두·접미 화면은 **나무**라 `#0` 도 자리를 차지한다 (BI장)
    gap = (app.craft.winfo_width() - 2
           - sum(app.craft.column(c, "width") for c in app.craft["columns"])
           - (app.craft.column("#0", "width")
              if str(app.craft.cget("show")).find("tree") >= 0 else 0))
    chk("  %s 로 옮겨도 표에 빈 자리가 없다" % m, gap <= 0, "%dpx 남음" % gap)
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()

pick("계산")
app.update()
chk("나오면 원래 크기·자리로 되돌아온다", app.geometry() == base_geo,
    "%s → %s" % (base_geo, app.geometry()))
# 🔴 **가로 스크롤** (AY장) — 창을 넓혀도 안 담기는 긴 모드 글은 옆으로 밀어 읽는다.
#    ⚠ `stretch` 를 켜 두면 Tk 가 마지막 열을 창에 딱 맞게 줄여 **밀 것이 없어진다.**
#      글이 자리보다 길 때만 꺼야 한다.
pick("제작")
app.update()
for i, b in enumerate(app.cr_bases):
    if b["ko"] == "전신 사슬 갑옷":
        app.cr_base_cb.current(i)
        app.craft_refresh()
        break
app.geometry("991x547")                 # 좁혀 두면 긴 글이 안 담긴다
app.update()


def over(tv):
    # ⚠ 나무 칸(#0)도 자리를 차지한다 — 안 세면 늘 「안 넘친다」가 나온다
    return (sum(tv.column(c, "width") for c in tv["columns"])
            + tv.column("#0", "width") - tv.winfo_width())


chk("좁히면 표가 옆으로 넘친다 (밀어 읽는다)", over(app.craft) > 0, "%dpx" % over(app.craft))
chk("  그때는 마지막 열을 안 늘린다",
    not app.craft.column(app.craft["columns"][-1], "stretch"))
# ⚠ 나무가 된 뒤로 1,600px 로는 아직 안 담긴다 (가장 긴 모드 글이 있다).
#   충분히 넓혀서 「담기면 남는 자리를 채우나」를 본다
app.geometry("2600x547")
app.update()
chk("아주 넓히면 안 넘친다", over(app.craft) <= 0, "%dpx" % over(app.craft))
chk("  그때는 남는 자리를 채운다", -6 <= over(app.craft) <= 0, "%dpx" % over(app.craft))
chk("  넘쳐도 메인창은 안 커진다", app.winfo_reqwidth() <= 1024, "%dpx" % app.winfo_reqwidth())
pick("계산")
app.update()

# 사람이 더 크게 키워 뒀으면 줄이지 않는다
app.geometry("1600x700")
app.update()
big = app.geometry()
pick("제작")
app.update()
chk("사람이 키워 둔 창은 안 건드린다", app.geometry() == big, "%s → %s" % (big, app.geometry()))

# ══ 🔴 「전부 팔면」 안내줄이 창을 못 끈다 (CT장) ═══════════════════════
# 이 줄이 **탭 밖**이라 여태 아무도 안 보고 있었다. 화폐 자료가 길어지자 조용히
# 메인창을 1,625px 로 벌려 놓았고, 검사 일곱이 한꺼번에 걸렸다 (AP장의 그 함정).
print()
print("── 「전부 팔면」 안내줄 (CT장) ──")
app.geometry("991x679")
app.update()
chk("★ 안내 라벨은 요구 폭이 **한 글자**다 (창을 못 끈다)",
    app.sub.winfo_reqwidth() < 40, "%dpx" % app.sub.winfo_reqwidth())
chk("  그래도 남는 자리를 다 받아 넓게 그려진다", app.sub.winfo_width() > 400,
    "%dpx" % app.sub.winfo_width())
chk("  받은 폭에 맞춰 접는다 (`wraplength`)",
    abs(int(app.sub.cget("wraplength") or 0) - app.sub.winfo_width()) <= 8,
    "wrap %s / 폭 %d" % (app.sub.cget("wraplength"), app.sub.winfo_width()))

_w0, _h0 = app.winfo_reqwidth(), app.winfo_reqheight()
_box_h0 = app.box.winfo_reqheight()

# ── ★ 줄을 만드는 자 (`_tip_line`) ────────────────────────────────────
# ⚠ `refresh()` 는 `self.tips` 를 **다시 만든다** — 넣어 두고 refresh 하면 지워진다.
#   그래서 만드는 자를 바로 부른다.
app.tips = ["아주아주 긴 화폐 이름 %d 12,345:67,890 로 걸면 0 → 9,999" % i
            for i in range(50)]
_line = app._tip_line().lstrip("\n")
chk("🔴 걸 묶음 제안이 쉰 개여도 ★ 줄이 **한 줄 자리**에 든다 (TIP_W)",
    app._f9.measure(_line) <= app.TIP_W + 4,
    "%dpx / %dpx" % (app._f9.measure(_line), app.TIP_W))
chk("  못 담은 것은 「외 N개」로 접는다", "외 " in _line, _line[-20:])
chk("  줄바꿈을 안 넣는다 (세로로도 안 는다)", app._tip_line().count("\n") == 1)
# 하나뿐인데 그것마저 긴 경우 — 버리지 않고 **잘라서라도** 적는다
app.tips = ["엄청나게 긴 화폐 이름이 하나뿐일 때 " * 8]
_line = app._tip_line().lstrip("\n")
chk("  하나뿐이고 그것도 길면 **잘라서라도** 적는다",
    _line.endswith("…") and app._f9.measure(_line) <= app.TIP_W + 4,
    "%dpx" % app._f9.measure(_line))
app.tips = []
chk("  제안이 없으면 줄 자체를 안 만든다", app._tip_line() == "")

# ── 라벨 자체 — 무엇을 넣어도 창을 못 끈다 ────────────────────────────
# 🔴 여기가 진짜 못이다. `_tip_line` 이 접는 것과 **따로**, 라벨이 창을 못 끌어야 한다
app.sub.config(text="\n".join("길고 긴 안내 글 " * 30 for _ in range(4)))
app.update()
chk("🔴 라벨에 아무리 긴 글을 넣어도 메인창 폭이 그대로다",
    app.winfo_reqwidth() == _w0, "%d → %d" % (_w0, app.winfo_reqwidth()))
chk("  넘치는 만큼 **접힌다** (잘리지 않는다)",
    app.sub.winfo_reqheight() > 4 * 13, "%dpx" % app.sub.winfo_reqheight())
app.refresh()                                   # 원래 글로 되돌린다
app.update()
chk("  되돌리면 폭·높이가 그대로다",
    app.winfo_reqwidth() == _w0 and app.box.winfo_reqheight() == _box_h0,
    "%d x 칸 %d" % (app.winfo_reqwidth(), app.box.winfo_reqheight()))

# ══ 🔴 늦게 부르는 모듈이 없나 (DF장 · 얼린 exe 가 죽던 자리) ═════════
# 사용자가 「조건 가져오기」를 눌렀을 때 exe 가 통째로 죽었다 —
#   Error -3 while decompressing data: incorrect header check
# `_seq_cond_copy()` 의 `import copy` 가 **그 단추를 눌러야 처음** 불렸기 때문이다.
# PyInstaller onefile 은 모듈을 exe 안 PYZ(zlib)에서 그때 풀어 읽는데, 거기서 실패하면
# Tk 가 오류를 찍으려고 `import traceback` 을 또 해서 그것마저 터지고 앱이 죽는다.
# 🔴 **파이썬으로 돌리면 PYZ 가 없어 이 길이 아예 안 밟힌다** — 그래서 여태 안 걸렸다.
#    그래서 「얼렸을 때 터지나」가 아니라 **「늦게 부르는 것이 남아 있나」**를 잰다.
print()
print("── 늦게 부르는 모듈 (얼린 exe 가 죽던 자리 · DF장) ──")
import re as _re                                                      # noqa: E402
_src = io.open(os.path.join(tmp, "poe_convert_gui_v02.py"), encoding="utf-8").read()
# 함수 안(=들여쓴 자리)의 import 만 모은다
_late = set()
for _m in _re.finditer(r"^[ 	]+(?:import|from)\s+([A-Za-z_][\w.]*)", _src, _re.M):
    _late.add(_m.group(1).split(".")[0])
_late -= {"poe_convert"}          # 맨 위에서 이미 이름을 가져온다 (settle · load …)
_missing = sorted(m for m in _late if m not in sys.modules)
chk("🔴 함수 안에서 부르는 모듈이 **앱을 띄운 뒤 이미 다 올라와 있다**",
    not _missing, "안 올라온 것: %s" % (_missing or "없다"))
chk("  실제로 세어 보면 %d개" % len(_late), len(_late) >= 5, sorted(_late))

# ══ 🔴 탭마다 다른 도움말 (DN장 · 사용자 지시) ═══════════════════════
print()
print("── 탭별 도움말 (DN장) ──")
import tkinter as _tk                                                 # noqa: E402
_tabs = [app.nbw.tab(i, "text") for i in range(app.nbw.index("end"))]
chk("탭 여덟에 다 도움말이 있다",
    all(t in app.HELP for t in _tabs), sorted(set(_tabs) - set(app.HELP)))
for _t in _tabs:
    _head, _rows = app.HELP[_t]
    ok = bool(_head) and len(_rows) >= 5
    chk("  %s — 줄이 %d개" % (_t, len(_rows)), ok, _head[:30])
# ⚠ **문서 문법·이모지가 새면 안 된다** — Tk 라벨은 그대로 찍는다 (DA장에서 물린 자리)
_bad = [(t, x) for t, (h, rows) in app.HELP.items()
        for x in [h] + [a for pair in rows for a in pair]
        if "**" in x or "🔴" in x or "⚠" in x]
chk("🔴 도움말 글에 **굵게**·이모지가 안 섞였다", not _bad, _bad[:2])

# 🔴🔴 **화면 글에 「클라이언트」가 새면 안 된다** (EM장 · 사용자 지시
#    「요렇게 클라이언트를 암시하는 건 다 빼자」). 자료를 어디서 뽑았나는 우리 사정이지
#    쓰는 사람이 알 바가 아니다 — 「인게임 표기 그대로」처럼 게임 쪽 말로 적는다.
#    ⚠ **주석·독스트링은 그대로 둔다** — 거기는 근거를 적어 두는 자리다.
#      그래서 글자로 훑지 않고 **소스를 파서 문자열 상수만** 본다
import ast                                                            # noqa: E402


def screen_texts(path):
    t = ast.parse(io.open(os.path.join(SRC, path), encoding="utf-8").read())
    docs = set()
    for n in ast.walk(t):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef,
                          ast.AsyncFunctionDef)):
            d = ast.get_docstring(n, clean=False)
            if d:
                docs.add(d)
    return [n.value for n in ast.walk(t)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and n.value not in docs]


# 🔴 **낱말 하나로는 못이 안 됐다** (EU장) — 「클라이언트」만 보고 있었더니
#    "card 표가 없습니다 — <빌더 이름> 으로 만드십시오" 같은 글 여덟이
#    **화면에 그대로 뜨는데도** 검사가 통과하고 있었다. 표 이름도 스크립트
#    이름도 쓰는 사람에게는 뜻이 없다. 안쪽 사정을 짚는 말은 다 막는다.
INSIDE = ("클라이언트", "poe1_data", "build_", "_extract", "표가 없습니다")
_cli = ["%s → %s" % (w, x.replace("\n", " ")[:64])
        for x in screen_texts("poe_convert_gui_v02.py")
        for w in INSIDE if w in x]
chk("🔴 화면 글에 안쪽 사정이 안 새었다 (낱말 %d갈래)" % len(INSIDE), not _cli, _cli[:3])
# ⚠ 「poewiki 자료입니다」는 남는다 — 그건 **우리가 아닌 곳**에서 온 값이라 밝혀야 한다
_wiki = [x for x in screen_texts("poe_convert_gui_v02.py") if "poewiki" in x]
chk("  다만 poewiki 출처 표시는 그대로 있다", len(_wiki) >= 2, len(_wiki))
# 실제로 열어 본다 — 지금 탭 것이 떠야 한다
pick("시뮬레이터")
app.on_tab()
app.update()
_w = app.help()
app.update()
chk("도움말이 **지금 탭** 것으로 열린다", _w.title().endswith("시뮬레이터"), _w.title())
chk("  창이 메인창을 안 끈다 (딴 창이다)", app.winfo_reqwidth() <= 1024,
    app.winfo_reqwidth())
_w.destroy()

app.destroy()
shutil.rmtree(tmp, ignore_errors=True)
print("\n실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
