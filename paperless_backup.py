"""Paperless Backup: small desktop program (German and English)."""
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core
from texts import LANGUAGES, partial_hints, system_language, text

CONFIG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config"), "PaperlessBackup")
KNOWN_HOSTS = os.path.join(CONFIG_DIR, "known_hosts")
SETTINGS = os.path.join(CONFIG_DIR, "settings.json")


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        saved = load_settings()
        lang = saved.get("language")
        self.lang = lang if lang in LANGUAGES else system_language()
        self.queue = queue.Queue()
        self.running = False
        self.labels = []  # (widget, text key)
        self.controls = []  # disabled while a task is running

        self.ip = tk.StringVar(value=str(saved.get("ip", "")))
        self.port = tk.StringVar(value=str(saved.get("port", "22")))
        self.user = tk.StringVar(value=str(saved.get("user", "")))
        self.password = tk.StringVar()
        self.parts = {p: tk.BooleanVar(value=True) for p in core.PARTS}
        self.copy = tk.BooleanVar(value=True)
        self.folder = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Documents", "Paperless-Backup"))

        r = ttk.Frame(self, padding=16)
        r.pack(fill="both", expand=True)
        r.columnconfigure(1, weight=1)

        row = ttk.Frame(r)
        row.grid(row=0, column=0, columnspan=3, sticky="e", pady=(0, 6))
        self.label(ttk.Label(row), "language").pack(side="left", padx=(0, 6))
        self.lang_box = ttk.Combobox(row, values=list(LANGUAGES.values()), state="readonly", width=10)
        self.lang_box.set(LANGUAGES[self.lang])
        self.lang_box.bind("<<ComboboxSelected>>", self.change_language)
        self.lang_box.pack(side="left")

        for i, (key, var, show) in enumerate([("ip", self.ip, ""), ("port", self.port, ""), ("user", self.user, ""), ("password", self.password, "•")], 1):
            self.label(ttk.Label(r), key).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 12))
            entry = ttk.Entry(r, textvariable=var, show=show)
            entry.grid(row=i, column=1, columnspan=2, sticky="ew", pady=4)
            self.controls.append(entry)
        self.label(ttk.Label(r, foreground="#666", wraplength=600), "account_hint").grid(row=5, column=0, columnspan=3, sticky="w", pady=(2, 8))

        box = ttk.LabelFrame(r, padding=8)
        self.label(box, "parts").grid(row=6, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        for part, var in self.parts.items():
            check = self.label(ttk.Checkbutton(box, variable=var, command=self.update_hint), "part_" + part)
            check.pack(anchor="w")
            self.controls.append(check)
        self.hint = ttk.Label(box, foreground="#b45309", wraplength=600)
        self.hint.pack(anchor="w", pady=(4, 0))

        copy = self.label(ttk.Checkbutton(r, variable=self.copy), "copy")
        copy.grid(row=7, column=0, columnspan=3, sticky="w")
        folder = ttk.Entry(r, textvariable=self.folder)
        folder.grid(row=8, column=0, columnspan=2, sticky="ew", pady=4)
        choose = self.label(ttk.Button(r, command=self.choose_folder), "choose")
        choose.grid(row=8, column=2, padx=(8, 0))
        row = ttk.Frame(r)
        row.grid(row=9, column=0, columnspan=3, sticky="w", pady=8)
        test = self.label(ttk.Button(row, command=lambda: self.start(True)), "test")
        test.pack(side="left")
        start = self.label(ttk.Button(row, command=lambda: self.start(False)), "start")
        start.pack(side="left", padx=8)
        self.controls += [copy, folder, choose, test, start]
        self.bar = ttk.Progressbar(r)
        self.bar.grid(row=10, column=0, columnspan=3, sticky="ew")
        self.log = tk.Text(r, height=11, state="disabled", wrap="word", font="TkDefaultFont")
        self.log.grid(row=11, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        r.rowconfigure(11, weight=1)

        self.apply_language()
        self.update_idletasks()
        self.minsize(max(660, self.winfo_reqwidth()), self.winfo_reqheight())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.pump)

    # --- language ---
    def t(self, key, **values):
        return text(self.lang, key, **values)

    def label(self, widget, key):
        self.labels.append((widget, key))
        return widget

    def apply_language(self):
        self.title(self.t("title"))
        for widget, key in self.labels:
            widget.configure(text=self.t(key))
        self.update_hint()

    def change_language(self, _event=None):
        self.lang = next(k for k, v in LANGUAGES.items() if v == self.lang_box.get())
        self.lang_box.selection_clear()
        self.apply_language()
        self.save_settings()

    def update_hint(self):
        self.hint.configure(text=partial_hints(self.lang, self.selected()))

    def selected(self):
        return [p for p, v in self.parts.items() if v.get()]

    def save_settings(self):
        """Never contains the password."""
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump({"language": self.lang, "ip": self.ip.get().strip(), "port": self.port.get().strip(), "user": self.user.get().strip()}, f)
        except OSError:
            pass

    # --- window ---
    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.folder.get())
        if d:
            self.folder.set(d)

    def close(self):
        if self.running and not messagebox.askyesno(self.t("title"), self.t("close_running")):
            return
        self.destroy()

    def write(self, line):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def pump(self):
        while not self.queue.empty():
            self.queue.get()()
        self.after(100, self.pump)

    def ask_key(self, host, fingerprint):
        done, answer = threading.Event(), []

        def show():
            answer.append(messagebox.askyesno(self.t("first_title"), self.t("first_connect", host=host, fingerprint=fingerprint)))
            done.set()
        self.queue.put(show)
        done.wait()
        return answer[0]

    # --- work ---
    def start(self, only_test):
        try:
            port = int(self.port.get())
        except ValueError:
            port = 0
        host, user, password = self.ip.get().strip(), self.user.get().strip(), self.password.get()
        parts = self.selected()
        if not (host and user and password and 0 < port < 65536):
            messagebox.showwarning(self.t("title"), self.t("missing_input"))
            return
        if not only_test and not parts:
            messagebox.showwarning(self.t("title"), self.t("missing_parts"))
            return
        self.save_settings()
        self.running = True
        for w in self.controls:
            w.configure(state="disabled")
        self.lang_box.configure(state="disabled")
        self.bar.configure(mode="indeterminate")
        self.bar.start(15)
        args = (host, port, user, password, only_test, parts, self.copy.get(), self.folder.get())
        threading.Thread(target=self.work, args=args, daemon=True).start()

    def progress(self, received, total):
        def show():
            self.bar.stop()
            self.bar.configure(mode="determinate", maximum=max(total, received, 1), value=received)
        self.queue.put(show)

    def work(self, host, port, user, password, only_test, parts, copy, folder):
        def log(line):
            self.queue.put(lambda: self.write(line))
        nas, ok, message = None, False, ""
        try:
            log(self.t("connecting", host=host))
            nas = core.Nas(host, port, user, password, KNOWN_HOSTS, self.ask_key)
            nas.check_root()
            message = self.t("connected")
            if not only_test:
                log(message)
                nas.install()
                backup = nas.backup(parts, self.lang, log)
                message = self.t("backup_done")
                if len(parts) < len(core.PARTS):
                    message += "\n\n" + self.t("partial_done") + "\n" + partial_hints(self.lang, parts)
                if copy:
                    log(self.t("copying"))
                    file, count = nas.download(backup, parts, folder, self.progress)
                    message += "\n\n" + self.t("copy_done", count=count, file=file)
            ok = True
        except core.BackupError as e:
            message = self.t(e.key, **e.values)
        except Exception as e:
            message = self.t("unexpected", error=f"{type(e).__name__}: {e}")
        finally:
            if nas:
                nas.close()
        self.queue.put(lambda: self.finish(ok, message))

    def finish(self, ok, message):
        self.running = False
        self.bar.stop()
        self.bar.configure(mode="determinate", value=0)
        for w in self.controls:
            w.configure(state="normal")
        self.lang_box.configure(state="readonly")
        self.write(message)
        (messagebox.showinfo if ok else messagebox.showerror)(self.t("title"), message)


if __name__ == "__main__":
    if {"--selftest", "--selbsttest"} & set(sys.argv):  # only checks that the program is packed completely
        w = Window()
        w.update()
        w.destroy()
        sys.exit(0 if core.script_content().startswith(b"#!/bin/bash") else 1)
    Window().mainloop()
