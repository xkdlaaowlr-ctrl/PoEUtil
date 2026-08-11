# -*- coding: utf-8 -*-
"""PoE 화폐 선택 모달 — 화폐 교환소의 품목 선택창과 같은 모양.

  왼쪽   분류 (즐겨찾기 · 모두 · 인기 + 웹 거래소 API 분류 23종)
  오른쪽 아이콘 + 한글 이름 격자 (스크롤)
  아래   검색창 — 입력하면 전 분류를 통합 검색

데이터는 카카오 웹 거래소 API 의 /api/trade/data/static 을 그대로 쓴다 (1,434종).
  · 목록은  poe_static.json   에 캐시 (7일)
  · 아이콘은 icons/<id>.png    에 캐시 — 화면에 보이는 것만 받는다

사용법
    from poe_picker import pick_currency
    item = pick_currency(parent)          # → {"id": "chaos", "text": "카오스 오브"} 또는 None
"""
import io
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import ttk

BASE = "https://poe.kakaogames.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
FONT = "맑은 고딕"
CACHE_DAYS = 7

if getattr(sys, "frozen", False):
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_FILE = os.path.join(HERE, "poe_static.json")
ICON_DIR = os.path.join(HERE, "icons")
FAV_FILE = os.path.join(HERE, "poe_favorites.json")

# 인게임 「인기」 탭에 해당하는 것들
POPULAR = ["divine", "chaos", "primal-lifeforce", "vivid-lifeforce",
           "wild-lifeforce", "sacred-lifeforce", "exalted", "alch", "gcp"]


# ── 데이터 ─────────────────────────────────────────────────────────────
def _fetch_static():
    req = urllib.request.Request(BASE + "/api/trade/data/static",
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def load_static(force=False):
    """→ [(분류명, [{id, text, image}, ...]), ...]"""
    data = None
    if not force and os.path.exists(STATIC_FILE):
        age = time.time() - os.path.getmtime(STATIC_FILE)
        if age < CACHE_DAYS * 86400:
            try:
                data = json.load(io.open(STATIC_FILE, encoding="utf-8"))
            except Exception:
                data = None
    if data is None:
        try:
            data = _fetch_static()
            io.open(STATIC_FILE, "w", encoding="utf-8").write(
                json.dumps(data, ensure_ascii=False))
        except Exception:
            if os.path.exists(STATIC_FILE):      # 통신 실패 → 오래된 캐시라도
                data = json.load(io.open(STATIC_FILE, encoding="utf-8"))
            else:
                return []

    groups = []
    for g in data.get("result", []):
        entries = [e for e in (g.get("entries") or []) if e.get("text")]
        if entries:
            groups.append((g.get("label") or g.get("id") or "기타", entries))
    return groups


def load_favorites():
    try:
        return json.load(io.open(FAV_FILE, encoding="utf-8"))
    except Exception:
        return []


def save_favorites(ids):
    try:
        io.open(FAV_FILE, "w", encoding="utf-8").write(
            json.dumps(ids, ensure_ascii=False, indent=1))
    except Exception:
        pass


def _icon_path(eid):
    return os.path.join(ICON_DIR, "%s.png" % eid.replace("/", "_"))


def cached_icon(entry):
    """디스크에 이미 있는 아이콘만 읽는다. 없으면 None — 네트워크를 쓰지 않는다."""
    eid = entry.get("id")
    if not eid:
        return None
    p = _icon_path(eid)
    if os.path.exists(p):
        try:
            return io.open(p, "rb").read()
        except Exception:
            return None
    return None


def fetch_icon(entry):
    """아이콘 PNG 바이트. 디스크 캐시 → 없으면 내려받는다. 실패하면 None."""
    eid, url = entry.get("id"), entry.get("image")
    if not eid or not url:
        return None
    p = _icon_path(eid)
    if os.path.exists(p):
        try:
            return io.open(p, "rb").read()
        except Exception:
            return None
    if not url.startswith("http"):
        url = BASE + url
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
        os.makedirs(ICON_DIR, exist_ok=True)
        io.open(p, "wb").write(raw)
        return raw
    except Exception:
        return None


# ── 모달 ───────────────────────────────────────────────────────────────
class CurrencyPicker(tk.Toplevel):
    COLS = 3
    CHUNK = 60          # 한 번에 그리는 개수 (네트워크를 안 쓰므로 크게 잡아도 된다)
    MAX_SHOW = 300      # 한 화면에 그리는 상한 — 「모두」(1,412종)를 다 그리면 5초 넘는다

    def __init__(self, parent):
        super().__init__(parent)
        self.title("화폐 선택")
        self.result = None
        self._imgs = []             # PhotoImage 참조 유지 (안 하면 이미지가 사라진다)
        self._job = None

        # 🔴 아이콘을 그리는 도중에 받으면 분류 하나 넘기는 데 10초씩 걸린다.
        #    (한 분류 100종 = HTTP 100번 직렬). 그래서 받아오는 일은 별도 스레드로 빼고,
        #    화면에는 글자를 먼저 그린 뒤 도착하는 대로 아이콘만 끼워 넣는다.
        #    tkinter 는 스레드 안전하지 않으므로 워커는 네트워크·디스크만 하고,
        #    PhotoImage 생성과 위젯 변경은 메인 스레드(_drain)에서만 한다.
        self._gen = 0               # 렌더 세대 — 분류를 바꾸면 옛 작업을 버린다
        self._btns = {}             # id → 버튼
        self._want = queue.Queue()
        self._done = queue.Queue()
        for _ in range(4):          # 동시에 4개까지 받는다
            threading.Thread(target=self._icon_worker, daemon=True).start()

        self.groups = load_static()
        self.favs = load_favorites()
        self.all_entries = []
        seen = set()
        for _lab, entries in self.groups:
            for e in entries:
                if e["id"] not in seen:
                    seen.add(e["id"])
                    self.all_entries.append(e)
        self.by_id = {e["id"]: e for e in self.all_entries}

        self._build()
        self.transient(parent)
        self.grab_set()
        self.geometry("980x640")
        self.minsize(820, 520)
        self._select_category(0)
        self.search.focus_set()
        self.after(60, self._drain)

    # ── UI ────────────────────────────────────────────────────────────
    def _build(self):
        style = ttk.Style(self)
        style.configure("Pick.TButton", font=(FONT, 10), anchor="w", padding=(6, 4))

        # 아래: 검색줄
        bot = ttk.Frame(self, padding=(10, 6))
        bot.pack(side="bottom", fill="x")
        ttk.Label(bot, text="검색", font=(FONT, 10)).pack(side="left", padx=(0, 6))
        self.q = tk.StringVar()
        self.search = ttk.Entry(bot, textvariable=self.q, font=(FONT, 11))
        self.search.pack(side="left", fill="x", expand=True)
        self.q.trace_add("write", lambda *_: self._on_search())
        ttk.Button(bot, text="✕", width=3,
                   command=lambda: self.q.set("")).pack(side="left", padx=4)
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="left")
        ttk.Label(bot, text="오른쪽 클릭 = 즐겨찾기", font=(FONT, 9),
                  foreground="#888").pack(side="left", padx=(10, 0))
        self.count = ttk.Label(bot, text="", font=(FONT, 9), foreground="#666")
        self.count.pack(side="left", padx=10)

        # 왼쪽: 분류
        left = ttk.Frame(self, padding=(10, 10, 0, 0))
        left.pack(side="left", fill="y")
        self.cats = tk.Listbox(left, width=20, font=(FONT, 10), activestyle="none",
                               exportselection=False, highlightthickness=0)
        self.cats.pack(side="top", fill="y", expand=True)
        self.cat_names = ["즐겨찾기", "모두", "인기"] + [g[0] for g in self.groups]
        for n in self.cat_names:
            self.cats.insert("end", "  " + n)
        self.cats.bind("<<ListboxSelect>>",
                       lambda _e: self._select_category(self.cats.curselection()))

        # 오른쪽: 격자 (캔버스 + 내부 프레임 = 스크롤)
        right = ttk.Frame(self, padding=(8, 10, 10, 0))
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(right, highlightthickness=0, bg="#F5F5F5")
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    # ── 아이콘 비동기 적재 ────────────────────────────────────────────
    def _icon_worker(self):
        while True:
            gen, entry = self._want.get()
            if gen != self._gen:          # 이미 다른 분류로 넘어갔으면 버린다
                continue
            raw = fetch_icon(entry)
            if raw:
                self._done.put((gen, entry["id"], raw))

    def _drain(self):
        n = 0
        try:
            while n < 40:                 # 한 번에 너무 많이 그리면 창이 튄다
                gen, eid, raw = self._done.get_nowait()
                n += 1
                if gen != self._gen:
                    continue
                b = self._btns.get(eid)
                if not b:
                    continue
                try:
                    img = tk.PhotoImage(data=raw)
                except tk.TclError:
                    continue
                self._imgs.append(img)
                try:
                    b.configure(image=img, compound="left")
                    b.image = img
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        self.after(60, self._drain)

    def _wheel(self, e):
        try:
            self.canvas.yview_scroll(int(-e.delta / 120), "units")
        except tk.TclError:
            pass

    # ── 목록 ──────────────────────────────────────────────────────────
    def _entries_for(self, idx):
        if idx == 0:
            return [self.by_id[i] for i in self.favs if i in self.by_id]
        if idx == 1:
            return self.all_entries
        if idx == 2:
            return [self.by_id[i] for i in POPULAR if i in self.by_id]
        return self.groups[idx - 3][1]

    def _select_category(self, sel):
        idx = sel[0] if isinstance(sel, (tuple, list)) and sel else (sel if isinstance(sel, int) else 0)
        self.cur_cat = idx
        self.cats.selection_clear(0, "end")
        self.cats.selection_set(idx)
        if self.q.get().strip():
            self.q.set("")          # 분류를 고르면 검색은 푼다 (trace 가 다시 그린다)
        else:
            self._render(self._entries_for(idx))

    def _on_search(self):
        kw = self.q.get().strip().lower()
        if not kw:
            self._render(self._entries_for(getattr(self, "cur_cat", 1)))
            return
        hit = [e for e in self.all_entries
               if kw in e["text"].lower() or kw in e["id"].lower()]
        self._render(hit, searching=True)

    def _label(self, e):
        return ("★ " if e["id"] in self.favs else "  ") + e["text"]

    def _render(self, entries, searching=False):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        self._gen += 1                  # 이전 분류에 걸린 아이콘 작업을 전부 무효화
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self._imgs.clear()
        self._btns.clear()
        total = len(entries)
        if total > self.MAX_SHOW:
            entries = entries[:self.MAX_SHOW]
            self.count.config(
                text="%d종 중 %d개 — 나머지는 검색으로" % (total, self.MAX_SHOW))
        else:
            self.count.config(text="%s%d종" % ("검색 " if searching else "", total))
        for c in range(self.COLS):
            self.grid_frame.columnconfigure(c, weight=1, uniform="col")
        self.canvas.yview_moveto(0)
        self._draw(entries, 0, self._gen)

    def _draw(self, entries, i, gen):
        """글자를 먼저 그린다.

        아이콘은 디스크에 있으면 그 자리에서 붙이고(빠르다),
        없으면 워커에 맡기고 넘어간다. **여기서 절대 네트워크를 쓰지 않는다.**
        """
        if gen != self._gen:
            return
        end = min(i + self.CHUNK, len(entries))
        # ⚠ 항목마다 프레임+버튼+별 3개를 만들면 468종에서 3초가 넘는다.
        #    버튼 하나로 줄이고 즐겨찾기는 오른쪽 클릭으로 처리한다.
        for n in range(i, end):
            e = entries[n]
            r, c = divmod(n, self.COLS)
            b = ttk.Button(self.grid_frame, style="Pick.TButton",
                           text=self._label(e),
                           command=lambda x=e: self._choose(x))
            b.grid(row=r, column=c, sticky="ew", padx=3, pady=2)
            b.bind("<Button-3>", lambda _ev, x=e: self._toggle_fav(x))
            self._btns[e["id"]] = b
            raw = cached_icon(e)
            if raw:
                try:
                    img = tk.PhotoImage(data=raw)
                    self._imgs.append(img)
                    b.configure(image=img, compound="left")
                    b.image = img
                except tk.TclError:
                    pass
            elif e.get("image"):
                self._want.put((gen, e))
        if end < len(entries):
            self._job = self.after(1, self._draw, entries, end, gen)
        else:
            self._job = None

    # ── 동작 ──────────────────────────────────────────────────────────
    def _choose(self, entry):
        self.result = {"id": entry["id"], "text": entry["text"]}
        self.destroy()

    def _toggle_fav(self, entry):
        if entry["id"] in self.favs:
            self.favs.remove(entry["id"])
        else:
            self.favs.append(entry["id"])
        save_favorites(self.favs)
        b = self._btns.get(entry["id"])
        if b:
            try:
                b.configure(text=self._label(entry))     # 전체 재렌더 없이 그 줄만
            except tk.TclError:
                pass
        if self.cur_cat == 0 and not self.q.get().strip():
            self._render(self._entries_for(0))           # 즐겨찾기 탭은 목록이 바뀌므로


def pick_currency(parent):
    """모달을 띄우고 고른 것을 돌려준다. 취소하면 None."""
    dlg = CurrencyPicker(parent)
    parent.wait_window(dlg)
    return dlg.result


if __name__ == "__main__":
    root = tk.Tk()
    root.title("선택 테스트")
    lab = tk.Label(root, text="(고른 것 없음)", font=(FONT, 12), width=30)
    lab.pack(padx=20, pady=10)

    def go():
        r = pick_currency(root)
        lab.config(text=f"{r['text']}  ({r['id']})" if r else "(취소)")

    tk.Button(root, text="화폐 고르기", command=go, font=(FONT, 11)).pack(pady=(0, 20))
    root.mainloop()
