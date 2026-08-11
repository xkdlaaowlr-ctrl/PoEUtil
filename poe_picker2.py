# -*- coding: utf-8 -*-
"""PoE 화폐 선택 모달 v0.2 — SQLite 기반.

v0.1(poe_picker.py) 과 다른 점
  · 목록·아이콘을 전부 poe_items.db 에서 읽는다 → **네트워크를 쓰지 않는다**
    (v0.1 은 아이콘을 그때그때 받느라 분류 하나 넘기는 데 10초씩 걸렸다)
  · 「인기」 탭은 없다. 실제 거래량은 알 수 없어 임의 목록이 되기 때문이다.
  · 왼쪽이 2단 트리다. 대분류를 펴면 하위 분류가 나온다.
        조각, 갑충석, 지도 탐험
          ├ 균열 갑충석
          ├ 칼구르 갑충석
          └ ...
  · 아이콘은 48×48 로 통일돼 있어 줄이 흔들리지 않는다
  · 즐겨찾기도 DB(favorite 표)에 들어간다

사용법
    from poe_picker2 import pick_currency
    item = pick_currency(parent)      # → {"id": ..., "text": ...} 또는 None
"""
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                       else __file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import poe_db as DB

FONT = "맑은 고딕"

# ⚠ 인게임의 「인기」는 실제 거래량으로 정해지는 것이라 우리가 알 수 없다.
#    임의로 목록을 박아두면 근거 없는 추천이 되므로 넣지 않는다.


class CurrencyPicker(tk.Toplevel):
    COLS = 3            # 열 수 상한. 이름이 길면 _render 가 줄인다
    CHUNK = 80          # DB 에서 읽으므로 네트워크가 없다. 크게 잡아도 된다
    PAGE = 300          # 한 번에 올릴 개수. 바닥에 닿으면 이만큼 더 이어 붙인다
    # 🔴 이름이 길면 버튼 글씨가 잘린다 — 「페룰 화염 헬리온 우두머리」 같은 야수 이름이 그렇다.
    #    글자 **수**로 어림잡으면 한글·괄호·꼬리표 때문에 안 맞는다.
    #    그래서 실제 **글자 폭(px)** 을 재서, 지금 창 너비에 몇 열이 들어가는지 계산한다.
    CHROME = 48 + 6 * 2 + 12 * 2    # 아이콘 + grid padx + 버튼 안쪽 여백

    def __init__(self, parent):
        super().__init__(parent)
        self.title("화폐 선택 v0.2")
        self.result = None
        self._imgs = []
        self._job = None
        self._btns = {}
        self._poll_job = None
        self._winids = []       # 캔버스에 얹은 버튼 항목 id (그린 순서)
        self._all = []          # 지금 목록 전체 (아직 안 그린 것 포함)
        self._loaded = 0        # 그 중 몇 개까지 그렸나
        self._drawing = False
        self._searching = False

        if not os.path.exists(DB.DB_FILE):
            messagebox.showerror(
                "DB 없음",
                "poe_items.db 가 없습니다.\n\n"
                "먼저 만들어 주십시오:\n    python poe_db.py")
            self.after(0, self.destroy)
            return
        self.con = DB.connect()
        self.favs = {r[0] for r in self.con.execute("SELECT item_id FROM favorite")}

        self._build()
        self.transient(parent)
        self.grab_set()
        self.geometry("1120x700")
        self.minsize(900, 560)
        self._show_favorites()
        self.search.focus_set()

    # ── UI ────────────────────────────────────────────────────────────
    def _build(self):
        ttk.Style(self).configure("Pick.TButton", font=(FONT, 10),
                                  anchor="w", padding=(6, 4))

        # 아래를 **두 줄**로 나눈다. 한 줄에 다 넣으면 검색 입력칸이 늘어나면서
        # 오른쪽 안내 글씨가 잘려 나간다 (실제로 잘렸다).
        hint = ttk.Frame(self, padding=(10, 0, 10, 6))
        hint.pack(side="bottom", fill="x")
        # 🔴 삭제된 아이템은 **말없이 빠진다.** 체크박스도 표시도 없다.
        #    사실 기록은 DB 의 item.removed / item.removed_version 에만 있고,
        #    목록에서 빼는 판단은 poe_db._hide_sql() 이 한다.
        # 🔴 화폐 교환소가 생긴 뒤로 **거기서 바뀌는 것은 거기서만** 거래된다.
        #    그래서 목록의 대다수가 화폐 교환소고, 웹 거래소로 가야 하는 것이 소수다.
        #    소수 쪽을 찾기 어려우니 그쪽만 남기는 체크를 둔다.
        # 왼쪽 트리 개수와는 무관하므로 지금 보고 있는 목록만 다시 그린다.
        self.only_web = tk.BooleanVar(value=False)
        ttk.Checkbutton(hint, text="웹 거래소에서 거래하는 것만", variable=self.only_web,
                        command=self._on_search).pack(side="left")
        ttk.Label(hint, text="오른쪽 클릭 = 즐겨찾기  ·  〔웹 거래소〕 = 화폐 교환소에 없음",
                  font=(FONT, 9), foreground="#888").pack(side="left", padx=(14, 0))
        self.count = ttk.Label(hint, text="", font=(FONT, 9), foreground="#666")
        self.count.pack(side="right")

        bot = ttk.Frame(self, padding=(10, 6, 10, 0))
        bot.pack(side="bottom", fill="x")
        ttk.Label(bot, text="검색", font=(FONT, 10)).pack(side="left", padx=(0, 6))
        self.q = tk.StringVar()
        self.search = ttk.Entry(bot, textvariable=self.q, font=(FONT, 11))
        self.search.pack(side="left", fill="x", expand=True)
        self.q.trace_add("write", lambda *_: self._on_search())
        ttk.Button(bot, text="✕", width=3, command=lambda: self.q.set("")).pack(side="left", padx=4)
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="left")

        left = ttk.Frame(self, padding=(10, 10, 0, 0))
        left.pack(side="left", fill="y")
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.column("#0", width=215, stretch=False)
        vsb1 = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb1.set)
        self.tree.pack(side="left", fill="y", expand=True)
        vsb1.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree)
        self._fill_tree()

        right = ttk.Frame(self, padding=(8, 10, 10, 0))
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(right, highlightthickness=0, bg="#F5F5F5")
        self.vsb = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        # 스크롤 위치를 우리도 봐야 한다 — 바닥에 닿으면 다음 쪽을 올린다
        self.canvas.configure(yscrollcommand=self._on_yscroll)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        # 🔴 예전에는 캔버스 안에 큰 프레임 하나를 넣고 거기에 버튼을 grid 로 쌓았다.
        #    그런데 **Tk/Win32 는 위젯 좌표가 32,767 px 를 못 넘는다.**
        #    한 줄 68px 이라 481줄(=2열이면 962개)까지만 그려지고 그 뒤는
        #    위젯이 멀쩡히 만들어져 있는데도 **화면에 안 나온다.**
        #    「모두」 1,308종에서 봉쇄의 매복 갑충석(963번)에서 끊긴 게 정확히 이 경계였다.
        #    → 프레임을 없애고 버튼을 **캔버스 항목으로 직접** 얹는다.
        #      캔버스 좌표계는 그 한계를 안 받고, 화면 밖 항목은 Tk 가 알아서 안 띄운다.
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _fill_tree(self):
        t = self.tree
        t.insert("", "end", iid="fav", text="⭐ 즐겨찾기")
        t.insert("", "end", iid="all", text="모두")
        for c in DB.categories(self.con):
            node = "c%d" % c["id"]
            t.insert("", "end", iid=node, text=c["name"])
            subs = DB.subcategories(self.con, c["id"])
            if len(subs) > 1:                    # 하위가 하나뿐이면 굳이 안 편다
                t.insert(node, "end", iid=node + "_all", text="모두")
                for s in subs:
                    t.insert(node, "end", iid="s%d" % s["id"],
                             text="%s (%d)" % (s["name"], s["n"]))

    def _wheel(self, e):
        try:
            self.canvas.yview_scroll(int(-e.delta / 120), "units")
        except tk.TclError:
            return
        # 🔴 **바닥에 붙으면 yview_scroll 이 아무것도 안 한다 → yscrollcommand 도 안 불린다.**
        #    그 상태로는 이어 붙이기가 영영 안 걸린다. 휠에서 직접도 한 번 본다.
        self._maybe_more()

    # ── 목록 ──────────────────────────────────────────────────────────
    def _on_tree(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if self.q.get().strip():
            self.q.set("")                      # trace 가 다시 그린다
            return
        if iid == "fav":
            self._show_favorites()
        elif iid == "all":
            self._render(DB.items(self.con))
        elif iid.startswith("s"):
            self._render(DB.items(self.con, sid=int(iid[1:])))
        elif iid.endswith("_all"):
            self._render(DB.items(self.con, cid=int(iid[1:-4])))
        elif iid.startswith("c"):
            self._render(DB.items(self.con, cid=int(iid[1:])))

    def _show_favorites(self):
        self._render(DB.items(self.con, fav=True))

    def _on_search(self):
        kw = self.q.get().strip()
        if kw:
            self._render(DB.items(self.con, q=kw), searching=True)
        elif self.tree.selection():
            self._on_tree()
        else:
            self._show_favorites()      # 처음 열었을 때는 트리 선택이 비어 있다

    @classmethod
    def cols_for(cls, labels, canvas_w):
        """이 글씨들을 안 자르고 넣을 수 있는 열 수 (1 ~ COLS).

        가장 긴 글씨 하나가 기준이다. 한 줄만 길어도 그 줄이 잘리기 때문이다.
        """
        from tkinter import font as tkfont
        f = tkfont.Font(family=FONT, size=10)
        worst = max((f.measure(x) for x in labels), default=0)
        need = worst + cls.CHROME
        return max(1, min(cls.COLS, int(canvas_w // need) if need else cls.COLS))

    @staticmethod
    def _venue(r):
        """행의 거래처. items() 가 venue 열을 못 주는 옛 DB 에서도 터지지 않게 한다."""
        try:
            return r["venue"]
        except (IndexError, KeyError):
            return None

    def _render(self, rows, searching=False):
        """목록을 새로 그린다. **한 번에 다 안 그리고 PAGE 만큼만** 올린다.

        나머지는 스크롤이 바닥에 닿을 때마다 이어 붙는다 (`_on_yscroll` → `_more`).
        예전에는 300개에서 끊고 「나머지는 검색으로」라고만 적어서 나머지를 볼 길이 없었다.
        """
        if self.only_web.get():
            rows = [r for r in rows if self._venue(r) == "market"]
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if getattr(self, "_poll_job", None):
            self.after_cancel(self._poll_job)
            self._poll_job = None
        self.canvas.delete("all")
        for b in self._btns.values():
            b.destroy()
        self._imgs.clear()
        self._btns.clear()
        self._winids = []
        self._all = rows
        self._loaded = 0
        self._drawing = False
        self._searching = searching
        # 열 수는 **전체 목록**으로 정한다 — 페이지마다 달라지면 줄이 흔들린다
        labs = [self._label(r["id"], r["name"], self._venue(r)) for r in rows]
        self._cols = self.cols_for(labs, self._cw())
        self.canvas.yview_moveto(0)
        self._scrollregion()
        self._count()
        self._more()
        self._poll()            # 남은 게 있으면 스스로 확인하며 이어 붙인다

    # ── 배치 ──────────────────────────────────────────────────────────
    ROWH = 68           # 한 줄 높이(아이콘 48 + 여백). 첫 버튼을 만들 때 실측으로 갱신한다

    def _cw(self):
        """지금 캔버스 너비. 아직 배치 전이면 창 너비에서 어림잡는다."""
        w = self.canvas.winfo_width()
        return w if w > 1 else max(400, self.winfo_width() or 1120) - 277

    def _cell(self, n):
        """n 번째 항목의 (x, y, 폭)."""
        cw = self._cw()
        w = max(60, cw // max(1, self._cols))
        r, c = divmod(n, max(1, self._cols))
        return c * w, r * self.ROWH, w

    def _scrollregion(self):
        rows = -(-max(1, self._loaded) // max(1, self._cols))   # 올림 나눗셈
        self.canvas.configure(scrollregion=(0, 0, self._cw(), rows * self.ROWH))

    def _on_canvas_resize(self, _e=None):
        """창 폭이 바뀌면 열 수를 다시 정하고 통째로 다시 앉힌다."""
        if not self._winids:
            return
        labs = [self._label(r["id"], r["name"], self._venue(r)) for r in self._all]
        cols = self.cols_for(labs, self._cw())
        self._cols = cols
        for n, wid in enumerate(self._winids):
            x, y, w = self._cell(n)
            self.canvas.coords(wid, x, y)
            self.canvas.itemconfigure(wid, width=w - 6, height=self.ROWH - 4)
        self._scrollregion()

    def _count(self):
        n, tot = self._loaded, len(self._all)
        head = "검색 " if getattr(self, "_searching", False) else ""
        if n < tot:
            self.count.config(text="%s%d / %d종 · 아래로 내리면 더" % (head, n, tot))
        else:
            self.count.config(text="%s%d종" % (head, tot))

    NEAR = 0.90         # 바닥에서 이만큼 안쪽에 들어오면 미리 이어 붙인다

    def _more(self):
        """다음 한 쪽을 이어 붙인다. 그리는 중이거나 다 그렸으면 아무것도 안 한다."""
        if self._drawing or self._loaded >= len(self._all):
            return
        end = min(self._loaded + self.PAGE, len(self._all))
        self._drawing = True
        self._draw(self._all, self._loaded, end)
        self._loaded = end

    def _maybe_more(self):
        """지금 보이는 위치가 바닥 가까우면 이어 붙인다."""
        if self._drawing or self._loaded >= len(self._all):
            return
        try:
            if float(self.canvas.yview()[1]) >= self.NEAR:
                self._more()
        except (tk.TclError, ValueError, IndexError):
            pass

    def _on_yscroll(self, first, last):
        """스크롤바를 움직이면서 **바닥 가까이 왔는지** 같이 본다."""
        try:
            self.vsb.set(first, last)
            if float(last) >= self.NEAR:
                self._more()
        except (tk.TclError, ValueError):
            pass

    def _poll(self):
        """🔴 마지막 안전장치 — 0.3초마다 스스로 확인한다.

        이어 붙이기를 **스크롤 이벤트에만 기대면 안 된다.** 바닥에 붙어 있으면
        휠을 굴려도 뷰가 안 움직여서 콜백이 아예 안 오고, 그리는 중에 들어온 요청은
        버려진다. 그 둘이 겹치면 영영 멈춘다 — 실제로 갑충석 언저리에서 멈췄다.
        남은 게 있을 때만 도니 다 올리고 나면 저절로 멎는다.
        """
        try:
            # 굳은 `_drawing` 을 스스로 푼다. 그릴 게 남아 있으면 `_job` 이 잡혀 있어야 하는데
            # 없다는 건 중간에 끊겼다는 뜻이다. 이게 없으면 폴링도 같이 막힌다.
            if self._drawing and self._job is None:
                self._drawing = False
            self._maybe_more()
        finally:
            if self.winfo_exists() and self._loaded < len(self._all):
                self._poll_job = self.after(300, self._poll)
            else:
                self._poll_job = None

    def _draw(self, rows, i, stop):
        # ⚠ 여기서 예외가 나면 `_drawing` 이 True 로 굳어 **이어 붙이기가 영영 멈춘다.**
        #    windowed exe 는 stderr 도 안 보이니 조용히 죽는다. 그래서 통째로 감싼다.
        try:
            self._draw_chunk(rows, i, stop)
        except Exception:
            import traceback
            traceback.print_exc()
            self._drawing = False
            self._job = None

    def _draw_chunk(self, rows, i, stop):
        end = min(i + self.CHUNK, stop)
        for n in range(i, end):
            r = rows[n]
            b = ttk.Button(self.canvas, style="Pick.TButton",
                           text=self._label(r["id"], r["name"], self._venue(r)),
                           command=lambda x=r: self._choose(x))
            b.bind("<Button-3>", lambda _e, x=r: self._toggle_fav(x))
            self._btns[r["id"]] = b
            if r["image"]:
                try:
                    img = tk.PhotoImage(data=r["image"])
                    self._imgs.append(img)
                    b.configure(image=img, compound="left")
                    b.image = img
                except tk.TclError:
                    pass
            if n == 0:                      # 한 줄 높이를 실제 버튼으로 한 번 재둔다
                b.update_idletasks()
                self.ROWH = max(40, b.winfo_reqheight() + 4)
            x, y, w = self._cell(n)
            # 🔴 캔버스 **항목**으로 얹는다. 큰 프레임에 grid 로 쌓으면 32,767 px 에서 잘린다.
            wid = self.canvas.create_window(x, y, anchor="nw", window=b,
                                            width=w - 6, height=self.ROWH - 4)
            self._winids.append(wid)
        self._scrollregion()
        if end < stop:
            self._job = self.after(1, self._draw, rows, end, stop)
        else:
            self._job = None
            self._drawing = False
            self._count()
            # 한 쪽을 다 채웠는데도 스크롤바가 안 생겼으면(창이 커서 다 보이면) 바로 다음 쪽
            self.after(1, self._fill_if_short)

    def _fill_if_short(self):
        """내용이 창보다 짧으면 스크롤이 안 생겨 다음 쪽을 못 부른다. 그때는 바로 이어 붙인다."""
        try:
            first, last = self.canvas.yview()
        except tk.TclError:
            return
        if float(last) >= self.NEAR:
            self._more()

    def _label(self, iid, name, venue=None):
        """★ 즐겨찾기 · 이름 · 거래처.

        〔웹 거래소〕는 **화폐 교환소 목록에 없어 홈페이지에서 직접 거래해야 한다**는 뜻이다.
        1,465종 중 1,070종이 화폐 교환소라 그쪽이 기본값이고, 표시는 소수 쪽에만 붙인다.
        """
        tail = "   〔웹 거래소〕" if venue == "market" else ""
        return ("★ " if iid in self.favs else "  ") + name + tail

    # ── 동작 ──────────────────────────────────────────────────────────
    def _choose(self, r):
        self.result = {"id": r["id"], "text": r["name"]}
        self.destroy()

    def _toggle_fav(self, r):
        iid = r["id"]
        if iid in self.favs:
            self.favs.discard(iid)
            self.con.execute("DELETE FROM favorite WHERE item_id=?", (iid,))
        else:
            self.favs.add(iid)
            self.con.execute("INSERT OR IGNORE INTO favorite(item_id) VALUES(?)", (iid,))
        self.con.commit()
        b = self._btns.get(iid)
        if b:
            try:
                b.configure(text=self._label(iid, r["name"], self._venue(r)))
            except tk.TclError:
                pass
        if self.tree.selection() and self.tree.selection()[0] == "fav":
            self._show_favorites()


def pick_currency(parent):
    dlg = CurrencyPicker(parent)
    parent.wait_window(dlg)
    return getattr(dlg, "result", None)


if __name__ == "__main__":
    root = tk.Tk()
    root.title("v0.2 선택 테스트")
    lab = tk.Label(root, text="(고른 것 없음)", font=(FONT, 12), width=34)
    lab.pack(padx=20, pady=10)

    def go():
        r = pick_currency(root)
        lab.config(text=f"{r['text']}  ({r['id']})" if r else "(취소)")

    tk.Button(root, text="화폐 고르기", command=go, font=(FONT, 11)).pack(pady=(0, 20))
    root.mainloop()
