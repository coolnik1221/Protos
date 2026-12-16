"""Desktop GUI (tkinter, ships with Python on Windows/macOS).  Run:  python -m protos.gui"""
import os, queue, sys, threading, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from . import core


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Protos: Tales of Graces f PS3 save -> PC Remastered")
        self.geometry("820x620")
        self.q = queue.Queue()
        self.games = core.list_games()
        self.v = {k: tk.StringVar() for k in ("game", "install", "ps3", "saved", "template", "out")}
        self.slot = tk.IntVar(value=4)
        self.v["out"].set(os.path.join(core.ROOT, "output"))
        self._build()
        self.v["game"].set(self.games[0][1] if self.games else "")
        self._game_changed()
        self.after(100, self._drain)

    # ---------- layout ----------
    def _row(self, r, label, key, browse=None, extra=None):
        ttk.Label(self.frm, text=label).grid(row=r, column=0, sticky="w", pady=3)
        e = ttk.Entry(self.frm, textvariable=self.v[key], width=78)
        e.grid(row=r, column=1, sticky="we", padx=4)
        if browse:
            ttk.Button(self.frm, text="Browse", command=browse).grid(row=r, column=2)
        if extra:
            extra.grid(row=r, column=3, padx=4)
        return e

    def _build(self):
        self.frm = ttk.Frame(self, padding=10)
        self.frm.pack(fill="both", expand=True)
        self.frm.columnconfigure(1, weight=1)
        ttk.Label(self.frm, text="Game").grid(row=0, column=0, sticky="w")
        cb = ttk.Combobox(self.frm, textvariable=self.v["game"], values=[g[1] for g in self.games], state="readonly")
        cb.grid(row=0, column=1, sticky="we", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._game_changed())

        self.keys_btn = ttk.Button(self.frm, text="Extract keys", command=self._extract)
        self._row(1, "1. PC game folder", "install", lambda: self._dir("install"), self.keys_btn)
        self.keys_lbl = ttk.Label(self.frm, text="")
        self.keys_lbl.grid(row=2, column=1, sticky="w")
        self._row(3, "2. PS3 save folder (decrypted)", "ps3", lambda: self._dir("ps3"))
        scan = ttk.Button(self.frm, text="Scan", command=self._scan)
        self._row(4, "3. PC Saved folder", "saved", lambda: self._dir("saved"), scan)
        self._row(5, "   Template (a PC save of yours)", "template", self._file_template)

        ttk.Label(self.frm, text="4. Target slot (menu no.)").grid(row=6, column=0, sticky="w")
        sf = ttk.Frame(self.frm); sf.grid(row=6, column=1, sticky="w")
        ttk.Spinbox(sf, from_=1, to=31, textvariable=self.slot, width=5, command=self._slot_info).pack(side="left")
        self.slot_lbl = ttk.Label(sf, text=""); self.slot_lbl.pack(side="left", padx=8)
        self._row(7, "5. Output folder", "out", lambda: self._dir("out"))
        self.leave_dlc = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.frm, text="Leave out DLC that this PC install does not have "
                        "(checks the PC game folder; logs each change)",
                        variable=self.leave_dlc).grid(row=8, column=0, columnspan=4, sticky="w")

        bf = ttk.Frame(self.frm); bf.grid(row=9, column=0, columnspan=4, pady=8, sticky="w")
        self.conv_btn = ttk.Button(bf, text="Convert", command=self._convert); self.conv_btn.pack(side="left")
        self.inst_btn = ttk.Button(bf, text="Install into Saved folder...", command=self._install, state="disabled")
        self.inst_btn.pack(side="left", padx=8)

        self.log = tk.Text(self.frm, height=18, wrap="word")
        self.log.grid(row=10, column=0, columnspan=4, sticky="nsew")
        self.frm.rowconfigure(10, weight=1)
        self._say("Steps: extract keys once from your own PC install, pick the decrypted PS3 save folder,\n"
                  "pick your PC Saved folder (a save made by the PC game is used as the container template),\n"
                  "choose a free slot, Convert. Install is optional and always makes a zip backup first.\n")

    # ---------- helpers ----------
    def game(self):
        name = self.v["game"].get()
        for g, d in self.games:
            if d == name:
                return g
        return self.games[0][0]

    def _say(self, s):
        self.log.insert("end", s + ("\n" if not s.endswith("\n") else "")); self.log.see("end")

    def _drain(self):
        try:
            while True:
                self._say(self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _dir(self, key):
        d = filedialog.askdirectory(initialdir=core.expand(self.v[key].get()) or None)
        if d:
            self.v[key].set(d)
            if key == "saved":
                self._scan()

    def _file_template(self):
        f = filedialog.askopenfilename(initialdir=core.expand(self.v["saved"].get()) or None,
                                       filetypes=[("PC save", "*.sav"), ("All", "*.*")])
        if f:
            self.v["template"].set(f)

    def _game_changed(self):
        pl = core.get_plugin(self.game())
        if not self.v["install"].get():
            self.v["install"].set(getattr(pl, "pc_install_hint", ""))
        if not self.v["saved"].get():
            self.v["saved"].set(core.expand(getattr(pl, "pc_save_hint", "")))
        self.keys_lbl.config(text="keys: found (from your install)" if core.have_keys(self.game())
                             else "keys: not extracted yet")

    def _run(self, fn, done=None):
        def work():
            try:
                r = fn()
                if done:
                    self.after(0, lambda: done(r))
            except Exception as e:
                self.q.put(f"ERROR: {e}")
                self.q.put(traceback.format_exc(limit=2))
        threading.Thread(target=work, daemon=True).start()

    # ---------- actions ----------
    def _extract(self):
        g, d = self.game(), core.expand(self.v["install"].get())
        self._run(lambda: core.extract_keys(g, d),
                  lambda p: (self._say(f"keys extracted to {p}"), self._game_changed()))

    def _scan(self):
        if not core.have_keys(self.game()):
            self._say("Extract keys first, then Scan."); return
        g, s = self.game(), self.v["saved"].get()

        def job():
            slots = core.list_slots(g, s)
            t = core.find_template(g, s, log=self.q.put)
            return slots, t

        def done(r):
            slots, t = r
            used = [i + 1 for i, ex, lp in slots if ex]
            self._say(f"slots in use (menu numbers): {used or 'none'}")
            if t:
                self.v["template"].set(t)
                self._say(f"template: {os.path.basename(t)}")
            else:
                self._say("No PC save found to use as a template. Make one save in the PC game first.")
            free = [i + 1 for i, ex, lp in slots if not ex]
            if free and (self.slot.get() in used):
                self.slot.set(free[0])
            self._slots = slots
            self._slot_info()
        self._run(job, done)

    def _slot_info(self):
        i = self.slot.get() - 1
        sl = getattr(self, "_slots", None)
        if sl and 0 <= i < len(sl):
            self.slot_lbl.config(text="in use: will be replaced (backup on install)" if sl[i][1] else "free")

    def _convert(self):
        g = self.game()
        pl = core.get_plugin(g)
        saved = self.v["saved"].get()
        lst = os.path.join(core.expand(saved), pl.list_file) if saved else None
        args = (g, self.v["ps3"].get(), self.v["template"].get(), self.v["out"].get(), self.slot.get() - 1)
        self._files = None

        def done(files):
            self._files = list(files)
            self.inst_btn.config(state="normal")
            self._say("Done. You can copy the files from the output folder yourself, or use Install.")
        opts = {"leave_out_dlc": self.leave_dlc.get(), "game_dir": self.v["install"].get()}
        self._run(lambda: core.convert(*args, list_path=lst, log=self.q.put, **opts), done)

    def _install(self):
        if not self._files:
            return
        saved = core.expand(self.v["saved"].get())
        if not messagebox.askyesno("Install", f"Back up the whole Saved folder to a zip, then copy\n"
                                   f"{', '.join(self._files)}\ninto\n{saved}?\n\nClose the game first."):
            return
        g, out = self.game(), self.v["out"].get()
        self._run(lambda: core.install(g, out, saved, self._files, log=self.q.put), lambda z: self._scan())


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
