# -*- coding: utf-8 -*-
"""
PoE 화폐 → 기준 화폐 변환기 (Windows GUI)

화면 두 개.
  [계산]  가지고 있는 화폐 → 실제로 얼마 받는지.  평소엔 이것만 본다.
  [환율]  화폐별 기준 화폐와 시장 비율.  시세가 바뀔 때만.

⚠ 화폐 교환소는 유저 호가라 「카오스 대비」와 「디바인 대비」가 서로 일치하지 않는다.
   그래서 화폐마다 **자기 기준 화폐**를 따로 갖는다. 파생 환산으로 비교하지 않는다.

같은 폴더의 poe_convert.py 를 계산 엔진으로 쓴다. 두 파일을 같이 두십시오.
데이터는 poe_currency.json 에 저장된다.

실행:  python poe_convert_gui.py        (콘솔 없이: pythonw poe_convert_gui.py)
"""
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from poe_picker import pick_currency
except ImportError:                      # 피커가 없어도 나머지는 동작하게
    pick_currency = None

try:
    from poe_convert import settle, better_rates, best_bundle, load, save
except ImportError:
    tk.Tk().withdraw()
    messagebox.showerror("파일 없음",
                         "poe_convert.py 를 찾을 수 없습니다.\n"
                         "이 파일과 같은 폴더에 두십시오.\n\n" + HERE)
    raise SystemExit(1)

FONT = "맑은 고딕"

BASE_CHAOS = "카오스"
BASE_DIV = "디바인"
BASES = [BASE_CHAOS, BASE_DIV]
DIV_FALLBACK = 193.0        # 「디바인」 행이 없을 때만 쓰는 기본값

# 계산 탭 — (내부키, 표시명, 폭, 정렬, 편집키)
CALC_COLS = [
    ("name",   "품목",                105, "w", None),
    ("held",   "가지고 있는 화폐",    125, "e", "held"),
    ("bundle", "걸 묶음 (요청:보유)", 150, "e", None),
    ("sell",   "파는 화폐",           105, "e", None),
    ("got",    "받는 값",             180, "e", None),
]

# 환율 탭
RATE_COLS = [
    ("name",        "품목",       105, "w", "name"),
    ("base",        "기준 화폐",   90, "w", "base"),
    ("chaos_ratio", "요청",        75, "e", "chaos"),
    ("rate",        "보유 화폐",   85, "e", "rate"),
    ("per",         "개당 기준",   95, "e", None),
]


def fmt(key, v):
    if key in ("name", "base"):
        return v
    if key == "raw":
        return f"{v:,.2f}"
    if key == "per":
        if v >= 1:
            return f"{v:,.6g}"
        return f"{v:.4f}" if v >= 0.01 else f"{v:.6f}"
    if key in ("rate", "chaos_ratio"):
        return f"{v:g}"
    return f"{v:,}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PoE 화폐 변환기")
        self.rows, self.held = load()   # 환율표 · 보유량(품목→개수) 분리
        for r in self.rows:                    # 옛 데이터 호환
            r.setdefault("base", BASE_CHAOS)
        self._editor = None
        self._commit = None
        self._note_job = None
        self._build()
        self.refresh()

        self.update_idletasks()
        need_w = max(self.winfo_reqwidth(), 640)
        need_h = self.winfo_reqheight()
        self.minsize(need_w, need_h)
        self.geometry(f"{need_w}x{need_h}")

    # ── UI ────────────────────────────────────────────────────────────
    def _build(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=27, font=(FONT, 10))
        style.configure("Treeview.Heading", font=(FONT, 9, "bold"))
        style.configure("TNotebook.Tab", font=(FONT, 10), padding=(18, 6))

        nb = ttk.Notebook(self)

        # ── 맨 아래 고정: 안내줄 ──
        foot = ttk.Frame(self, padding=(12, 0, 12, 8))
        foot.pack(side="bottom", fill="x")
        self.msg = ttk.Label(foot, text="", font=(FONT, 9), foreground="#1F7A1F")
        self.msg.pack(side="left")
        ttk.Button(foot, text="도움말", command=self.help).pack(side="right")

        # ── 결과 패널 ──
        box = tk.Frame(self, bg="#1F3864", padx=14, pady=10)
        box.pack(side="bottom", fill="x", padx=10, pady=(10, 4))
        tk.Label(box, text="전부 팔면", bg="#1F3864", fg="#BDD7EE",
                 font=(FONT, 10)).pack(side="left")
        self.big = tk.Label(box, text="", bg="#1F3864", fg="white",
                            font=(FONT, 18, "bold"), justify="left")
        self.big.pack(side="left", padx=(10, 8))
        self.sub = tk.Label(box, text="", bg="#1F3864", fg="#BDD7EE",
                            font=(FONT, 9), justify="left")
        self.sub.pack(side="left")

        nb.pack(side="top", fill="both", expand=True, padx=10, pady=(10, 0))
        self.tab_calc = ttk.Frame(nb, padding=(0, 8))
        self.tab_rate = ttk.Frame(nb, padding=(0, 8))
        nb.add(self.tab_calc, text="계산")
        nb.add(self.tab_rate, text="환율")

        # ── 계산 탭 ──
        cbar = ttk.Frame(self.tab_calc, padding=(4, 6, 4, 0))
        cbar.pack(side="bottom", fill="x")
        ttk.Label(cbar, foreground="#666", font=(FONT, 9),
                  text="「가지고 있는 화폐」를 더블클릭해서 고치십시오."
                  ).pack(side="left")
        # 값이 이상한 걸 발견하는 곳이 여기라서, 고치는 버튼도 여기 둔다.
        # 인게임 Ctrl 과 같이 품목↔기준 화폐까지 통째로 맞바꾼다.
        ttk.Button(cbar, text="요청↔보유 뒤집기 ⇄",
                   command=self.swap_row).pack(side="right")
        ttk.Label(cbar, text="합계 단위").pack(side="left", padx=(16, 4))
        self.unit_var = tk.StringVar(value=BASE_CHAOS)
        cb = ttk.Combobox(cbar, textvariable=self.unit_var, values=BASES,
                          state="readonly", width=8)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.calc = self._make_tree(self.tab_calc, CALC_COLS)

        # ── 환율 탭 ──
        add = ttk.LabelFrame(self.tab_rate, text="화폐 추가", padding=8)
        add.pack(side="bottom", fill="x", pady=(8, 0))
        self.e_name = self._field(add, "품목", 10)
        ttk.Button(add, text="…", width=3,
                   command=self.pick_into_entry).pack(side="left", padx=(2, 0))
        ttk.Label(add, text="  기준").pack(side="left", padx=(4, 3))
        self.add_base = tk.StringVar(value=BASE_CHAOS)
        ttk.Combobox(add, textvariable=self.add_base, values=BASES,
                     state="readonly", width=7).pack(side="left")
        ttk.Label(add, text="   시장 비율  요청").pack(side="left", padx=(6, 3))
        self.e_chaos = ttk.Entry(add, width=7, justify="right")
        self.e_chaos.pack(side="left")
        ttk.Label(add, text=" : 보유").pack(side="left", padx=3)
        self.e_rate = ttk.Entry(add, width=7, justify="right")
        self.e_rate.pack(side="left")
        ttk.Button(add, text="⇄", width=3, command=self.swap_input).pack(side="left", padx=4)
        self.e_held = self._field(add, " 보유량", 8, "0")
        ttk.Button(add, text="추가", command=self.add).pack(side="left", padx=(8, 0))

        rbar = ttk.Frame(self.tab_rate, padding=(4, 8, 4, 0))
        rbar.pack(side="bottom", fill="x")
        ttk.Label(rbar, foreground="#666", font=(FONT, 9),
                  text="인게임 시장 비율을 그대로 —  요청(기준 화폐) : 보유(파는 화폐)"
                  ).pack(side="left")
        ttk.Button(rbar, text="삭제", command=self.remove).pack(side="right")
        ttk.Button(rbar, text="환율 제안", command=self.suggest).pack(side="right", padx=6)
        ttk.Button(rbar, text="환율 적용", command=self.apply_now).pack(side="right")
        self.rate = self._make_tree(self.tab_rate, RATE_COLS)

    def _make_tree(self, parent, cols):
        wrap = ttk.Frame(parent)
        wrap.pack(side="top", fill="both", expand=True)
        tv = ttk.Treeview(wrap, columns=[c[0] for c in cols],
                          show="headings", selectmode="browse", height=7)
        for key, label, wd, anc, _e in cols:
            tv.heading(key, text=label)
            tv.column(key, width=wd, anchor=anc, stretch=False)
        tv.tag_configure("input", background="#FFFDE7")
        tv.tag_configure("bad", foreground="#C00000")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        tv._cols = cols
        tv.bind("<Double-1>", lambda e, t=tv: self.begin_edit(e, t))
        return tv

    def _field(self, parent, label, width, default=""):
        ttk.Label(parent, text=label).pack(side="left", padx=(6, 3))
        e = ttk.Entry(parent, width=width)
        e.insert(0, default)
        e.pack(side="left")
        return e

    # ── 계산 ───────────────────────────────────────────────────────────
    def divine_rate(self):
        """디바인 1개가 몇 카오스인지.

        두 가지 형태를 다 인정한다. 인게임에서 어느 방향으로 걸어놨든 맞게 읽힌다.
            「디바인」 행 · 기준 카오스   →  per 가 곧 카오스/디바인
            「카오스」 행 · 기준 디바인   →  per 는 디바인/카오스 이므로 역수
        """
        for r in self.rows:
            nm, bs = r["name"].strip(), r.get("base", BASE_CHAOS)
            c = settle(r, 0)            # 비율만 보면 되므로 보유량 무관
            if not c:
                continue
            if nm == BASE_DIV and bs == BASE_CHAOS and c["per"] > 0:
                return c["per"]
            if nm == BASE_CHAOS and bs == BASE_DIV and c["per"] > 0:
                return 1 / c["per"]
        return DIV_FALLBACK

    def refresh(self):
        self.cancel_edit()
        dv = self.divine_rate()
        for tv in (self.calc, self.rate):
            tv.delete(*tv.get_children())

        totals = {BASE_CHAOS: 0.0, BASE_DIV: 0.0}
        t_left = 0
        self.tips = []
        for i, row in enumerate(self.rows):
            h = self.held.get(row["name"], 0)
            c = settle(row, h)
            # 🔴 시장 비율을 그대로 걸면 최소 묶음이 커져 0 이 나오는 일이 잦다.
            #    보유량 안에서 실제로 걸 수 있는 묶음을 직접 찾아 그 값을 보여준다.
            bb = best_bundle(row, h)
            for tv in (self.calc, self.rate):
                if not c:
                    tv.insert("", "end", iid=str(i), tags=("bad",),
                              values=[row["name"]] + ["환율 오류"] * (len(tv._cols) - 1))
                    continue
                vals = []
                for k, *_ in tv._cols:
                    if k == "bundle":
                        vals.append(f"{bb['b']:,} : {bb['a']:,}" if bb else "-")
                    elif k == "sell":
                        vals.append(f"{bb['sell']:,}" if bb else "0")
                    elif k == "got":
                        if not bb:
                            vals.append(f"0 {c['base']}")
                        else:
                            tail = f"   (시세대로면 {c['get']:,})" if bb["get"] > c["get"] else ""
                            vals.append(f"{bb['get']:,} {c['base']}{tail}")
                    else:
                        vals.append(fmt(k, c[k]))
                tv.insert("", "end", iid=str(i), tags=("input",), values=vals)
            if bb:
                totals[c["base"]] = totals.get(c["base"], 0) + bb["get"]
                t_left += bb["left"]
                if bb["get"] > c["get"]:
                    self.tips.append(
                        f"{row['name']} {bb['b']:,}:{bb['a']:,} 로 걸면 "
                        f"{c['get']:,} → {bb['get']:,}")
            elif c:
                t_left += c["left"]

        # 기준별 소계를 그대로 보여주고, 환산값은 따로 표시한다
        parts = [f"{v:,.0f} {b}" for b, v in totals.items() if v]
        unit = self.unit_var.get()
        conv = 0.0
        for b, v in totals.items():
            if not v:
                continue
            if b == unit:
                conv += v
            elif b == BASE_CHAOS and unit == BASE_DIV:
                conv += v / dv
            elif b == BASE_DIV and unit == BASE_CHAOS:
                conv += v * dv
            else:
                conv += v
        self.big.config(text="  +  ".join(parts) if parts else "0")
        self.sub.config(
            text=f"≈ {conv:,.2f} {unit} 환산 (디바인 {dv:,.6g}c 기준 — 유저 호가라 정확하지 않음)\n"
                 f"「걸 묶음」을 인게임 시장 비율 칸에 그대로 넣으십시오 · 남는 화폐 {t_left:,}개"
                 + (("\n★ " + "   ·   ".join(self.tips)) if self.tips else ""))
        save(self.rows, self.held)

    # ── 셀 편집 ────────────────────────────────────────────────────────
    def cancel_edit(self):
        if self._editor:
            self._editor.destroy()
            self._editor = None

    def begin_edit(self, event, tv):
        self.commit_open()
        iid = tv.identify_row(event.y)
        col = tv.identify_column(event.x)
        if not iid or not col:
            return
        try:
            key, label, _w, _a, editkey = tv._cols[int(col[1:]) - 1]
        except (IndexError, ValueError):
            return
        if not editkey:
            return
        x, y, wd, ht = tv.bbox(iid, col)
        row = self.rows[int(iid)]
        name = row["name"]

        if editkey == "name":                       # 품목은 선택 모달로 고른다
            self.cancel_edit()
            self.change_name(int(iid))
            return

        if editkey == "base":                       # 기준 화폐는 콤보로 고른다
            cur_base = row.get("base", BASE_CHAOS)
            # 뒤집기로 카오스·디바인이 아닌 기준(예: 카드묶음)이 될 수 있다.
            # 다른 줄의 품목도 기준이 될 수 있으므로 후보에 넣는다.
            opts = list(BASES)
            for r in self.rows:
                if r["name"] not in opts:
                    opts.append(r["name"])
            if cur_base not in opts:
                opts.insert(0, cur_base)
            var = tk.StringVar(value=cur_base)
            ent = ttk.Combobox(tv, textvariable=var, values=opts,
                               state="readonly", font=(FONT, 10))
            ent.place(x=x, y=y, width=wd, height=ht)
            ent.focus_set()
            done = {"v": False}

            def pick(_=None, quiet=False):
                if done["v"]:
                    return
                done["v"] = True
                old = row.get("base", BASE_CHAOS)
                row["base"] = var.get()
                self.cancel_edit()
                if old != row["base"]:
                    self.note(f"{name} 기준 화폐 {old} → {row['base']}")
                self.refresh()

            ent.bind("<<ComboboxSelected>>", pick)
            ent.bind("<Return>", pick)
            ent.bind("<FocusOut>", lambda e: pick(e, True))
            ent.bind("<Escape>", lambda _: (done.__setitem__("v", True), self.cancel_edit()))
            self._editor = ent
            self._commit = pick
            return

        # 보유량은 환율표(row)가 아니라 held 사전에 있다. row[editkey] 로 읽으면 KeyError.
        cur = self.held.get(name, 0) if editkey == "held" else row[editkey]
        ent = ttk.Entry(tv, justify="right", font=(FONT, 10))
        ent.insert(0, f"{cur:g}")
        ent.select_range(0, "end")
        ent.place(x=x, y=y, width=wd, height=ht)
        ent.focus_set()
        done = {"v": False}

        def commit(_=None, quiet=False):
            if done["v"]:
                return
            try:
                val = float(ent.get().strip().replace(",", ""))
                if val < 0 or (val == 0 and editkey != "held"):
                    raise ValueError
            except ValueError:
                if quiet:
                    done["v"] = True
                    self.cancel_edit()
                    self.note(f"{name} {label} — 값이 잘못돼 되돌렸습니다", warn=True)
                else:
                    messagebox.showwarning(
                        "입력 오류", "0보다 큰 숫자를 넣으십시오. (보유량은 0 가능)")
                return
            done["v"] = True
            if editkey == "held":       # 보유량은 환율표가 아니라 held 사전에 넣는다
                val = int(val)
                old = self.held.get(name, 0)
                self.held[name] = val
            else:
                old = row[editkey]
                row[editkey] = val
            self.cancel_edit()
            if old != val:
                self.note(f"{name} · {label} {old:g} → {val:g} 적용됨")
            self.refresh()

        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", lambda e: commit(e, quiet=True))
        ent.bind("<Escape>", lambda _: (done.__setitem__("v", True), self.cancel_edit()))
        self._editor = ent
        self._commit = commit

    def commit_open(self):
        if self._editor and self._commit:
            self._commit(quiet=True)
        self.cancel_edit()

    def note(self, text, warn=False):
        self.msg.config(text=text, foreground="#C00000" if warn else "#1F7A1F")
        if self._note_job:
            self.after_cancel(self._note_job)
        self._note_job = self.after(5000, lambda: self.msg.config(text=""))

    def apply_now(self):
        self.commit_open()
        self.refresh()
        self.note("환율 적용됨 — 계산 탭에 반영했습니다")

    # ── 비율 뒤집기 (인게임 Ctrl 과 같은 동작) ─────────────────────────
    def swap_input(self):
        a, b = self.e_chaos.get(), self.e_rate.get()
        self.e_chaos.delete(0, "end"); self.e_chaos.insert(0, b)
        self.e_rate.delete(0, "end"); self.e_rate.insert(0, a)

    def swap_row(self):
        """인게임 Ctrl 과 같이 요청↔보유를 통째로 맞바꾼다.

        품목 ↔ 기준 화폐 · 요청 ↔ 보유  네 값이 전부 자리를 바꾼다.
        그래서 「받는 값」의 단위도 반대편 화폐로 바뀐다.
            카드묶음 · 기준 카오스 · 2.77 : 1  →  277 카오스
              ⇄
            카오스 · 기준 카드묶음 ·  1 : 2.77 →  0 카드묶음

        ✅ 보유량은 환율표에 없다. 품목 이름으로 held 사전에서 찾아 쓴다.
        그래서 뒤집어도 보유량이 망가지지 않는다. 뒤집으면 파는 품목이 바뀌므로
        그 품목의 보유량을 자동으로 집어 온다 (없으면 0).
        두 탭 어느 쪽에서 고르든 동작한다 (iid 가 같은 행 번호라서)."""
        self.commit_open()
        sel = self.calc.selection() or self.rate.selection()
        if not sel:
            messagebox.showinfo("선택 없음",
                                "뒤집을 줄을 먼저 고르십시오.\n"
                                "받는 값이 이상한 줄을 클릭하면 됩니다.")
            return
        row = self.rows[int(sel[0])]
        old_name = row["name"]
        old_base = row.get("base", BASE_CHAOS)

        row["name"], row["base"] = old_base, old_name
        row["chaos"], row["rate"] = row["rate"], row["chaos"]
        # 보유량은 건드리지 않는다 — held 사전이 품목 이름으로 따로 들고 있다

        self.refresh()
        h = self.held.get(row["name"], 0)
        self.note(f"{old_name} ⇄ {old_base} 뒤집음 — 이제 {row['name']}을(를) 팔아 "
                  f"{row['base']}을(를) 받습니다. "
                  f"{row['name']} 보유량 {h:,}개로 계산합니다.")

    # ── 화폐 선택 모달 ─────────────────────────────────────────────────
    def _picker(self):
        if pick_currency is None:
            messagebox.showwarning("파일 없음",
                                   "poe_picker.py 를 이 폴더에 두십시오.")
            return None
        return pick_currency(self)

    def pick_into_entry(self):
        """「화폐 추가」의 품목 칸을 모달로 채운다."""
        r = self._picker()
        if r:
            self.e_name.delete(0, "end")
            self.e_name.insert(0, r["text"])
            self.note(f"{r['text']} 선택됨 ({r['id']})")

    def change_name(self, i):
        """이미 있는 줄의 품목을 바꾼다. 보유량도 새 이름으로 같이 옮긴다."""
        r = self._picker()
        if not r:
            return
        row = self.rows[i]
        old = row["name"]
        new = r["text"]
        if new == old:
            return
        if any(x is not row and x["name"] == new for x in self.rows):
            messagebox.showwarning("중복", f"'{new}' 은(는) 이미 있습니다.")
            return
        row["name"] = new
        if old in self.held:                 # 보유량은 이름을 따라간다
            self.held[new] = self.held.pop(old)
        self.refresh()
        self.note(f"품목 {old} → {new}")

    # ── 추가 / 삭제 ────────────────────────────────────────────────────
    def add(self):
        name = self.e_name.get().strip()
        if not name:
            messagebox.showwarning("입력 오류", "품목 이름을 넣으십시오.")
            return
        if any(r["name"] == name for r in self.rows):
            messagebox.showwarning("중복", f"'{name}' 은 이미 있습니다.")
            return
        try:
            chaos = float(self.e_chaos.get())
            rate = float(self.e_rate.get())
            held = int(float(self.e_held.get() or 0))
            if chaos <= 0 or rate <= 0 or held < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "입력 오류",
                "시장 비율 두 칸은 0보다 큰 숫자, 보유량은 0 이상이어야 합니다.\n\n"
                "인게임 화폐 교환의 「시장 비율」을 그대로 옮겨 적으십시오.\n"
                "   요청 = 기준 화폐 쪽 숫자\n"
                "   보유 = 파는 화폐 쪽 숫자")
            return
        base = self.add_base.get()
        self.rows.append({"name": name, "base": base,
                          "chaos": chaos, "rate": rate})
        if held:
            self.held[name] = held
        self.e_name.delete(0, "end")
        self.e_chaos.delete(0, "end"); self.e_rate.delete(0, "end")
        self.e_held.delete(0, "end"); self.e_held.insert(0, "0")
        self.refresh()
        self.note(f"{name} 추가됨 — 개당 {chaos / rate:,.6g} {base}")

    def remove(self):
        sel = self.rate.selection()
        if not sel:
            messagebox.showinfo("선택 없음", "환율 탭에서 지울 줄을 먼저 고르십시오.")
            return
        i = int(sel[0])
        if messagebox.askyesno("삭제", f"'{self.rows[i]['name']}' 을 지울까요?"):
            self.held.pop(self.rows[i]["name"], None)
            self.rows.pop(i)
            self.refresh()

    # ── 도움말 ─────────────────────────────────────────────────────────
    def help(self):
        messagebox.showinfo("도움말", """■ [계산] 탭 — 평소엔 여기만 봅니다
   가지고 있는 화폐  창고에 있는 개수 (더블클릭해서 고침)
   한 번에 팔 양     이 개수 단위로만 거래됩니다
   파는 화폐         그래서 실제로 넘기는 개수
   받는 값           그 대가로 받는 양 + 기준 화폐

   맨 아래 파란 칸이 최종 답입니다.

■ [환율] 탭 — 시세가 바뀔 때만
   기준 화폐   이 화폐가 무엇과 거래되는지 (카오스 / 디바인)
   요청 : 보유  인게임 「시장 비율」 두 숫자를 그대로
       디바인 팔 때   기준 카오스 · 193 : 1
       생기 팔 때     기준 카오스 ·   1 : 52.44
       감시자의 눈    기준 디바인 ·   9 : 1
   개당 기준   화폐 1개가 기준 화폐 몇 개인지. 방향 확인용입니다.

■ 🔴 왜 화폐마다 기준을 따로 두나
   화폐 교환소는 유저 호가라 「카오스 대비」와 「디바인 대비」가
   서로 딱 맞아떨어지지 않습니다. 카오스 값을 디바인으로 나눠서
   비교하면 실제 호가와 어긋납니다.
   그래서 각 화폐를 실제로 거래하는 단위 그대로 기록합니다.
   맨 아래 합계도 기준별로 따로 보여주고, 환산값은 참고용입니다.

■ 「요청↔보유 뒤집기 ⇄」  (계산 탭)
   인게임에서 Ctrl 로 요청/보유 아이템을 맞바꾸는 것과 같습니다.
   품목 ↔ 기준 화폐, 요청 ↔ 보유  네 값이 전부 자리를 바꿉니다.
   그래서 받는 값의 단위도 반대편 화폐로 바뀝니다.

       카드묶음 · 기준 카오스 · 2.77 : 1   →  100개 팔아 277 카오스
         ⇄
       카오스 · 기준 카드묶음 ·  1 : 2.77  →  0 카드묶음 (277개 필요)

   시장 비율을 반대로 넣었을 때도 이걸로 고칩니다.
   예) 1,133 카오스가 219,802 디바인으로 나오면 ⇄ 를 누르십시오.

   ✅ 보유량은 환율표에 들어 있지 않습니다. 품목 이름으로 따로 보관하므로
      뒤집어도 망가지지 않고, 바뀐 품목의 보유량을 자동으로 집어 옵니다.

■ 저장 형식  poe_currency.json
   { "rates": [ 환율만 ],  "held": { 품목: 보유량 } }
   환율과 보유량이 분리돼 있습니다. 옛 형식 파일은 처음 열 때 자동 변환됩니다.""")

    # ── 환율 제안 ──────────────────────────────────────────────────────
    def suggest(self):
        found = []
        for i, row in enumerate(self.rows):
            h = self.held.get(row["name"], 0)
            base = settle(row, h)
            if not base:
                continue
            for c in better_rates(row, h):
                found.append((i, row, base, c))

        win = tk.Toplevel(self)
        win.title("환율 제안")
        win.geometry("640x300")
        win.transient(self)
        ttk.Label(win, padding=10, foreground="#555", font=(FONT, 9),
                  text="환율을 조금 손해 보면 거래 단위가 잘게 쪼개져 오히려 더 받습니다."
                  ).pack(anchor="w")

        cols = ("품목", "지금", "제안", "한 번에 팔 양", "받는 값", "이득")
        tv = ttk.Treeview(win, columns=cols, show="headings", selectmode="browse")
        for c, wd in zip(cols, (95, 65, 65, 130, 125, 65)):
            tv.heading(c, text=c)
            tv.column(c, width=wd, anchor="w" if c == "품목" else "e")
        tv.pack(fill="both", expand=True, padx=10)

        for n, (i, row, base, c) in enumerate(found):
            tv.insert("", "end", iid=str(n), values=(
                row["name"], f"{row['rate']:g}", f"{c['rate']:g}",
                f"{base['u_cur']:,} → {c['u_cur']:,}",
                f"{base['get']:,} → {c['get']:,}",
                f"+{c['get'] - base['get']:,}"))
        if not found:
            ttk.Label(win, padding=10,
                      text="없습니다 — 지금 환율이 이미 단위가 잘게 쪼개져 있습니다."
                      ).pack(anchor="w")

        bar = ttk.Frame(win, padding=10)
        bar.pack(fill="x")

        def apply():
            sel = tv.selection()
            if not sel:
                messagebox.showinfo("선택 없음", "적용할 줄을 고르십시오.", parent=win)
                return
            i, row, base, c = found[int(sel[0])]
            self.rows[i]["rate"] = c["rate"]
            self.refresh()
            win.destroy()

        ttk.Button(bar, text="선택한 환율 적용", command=apply).pack(side="right")
        ttk.Button(bar, text="닫기", command=win.destroy).pack(side="right", padx=(0, 6))


if __name__ == "__main__":
    App().mainloop()
