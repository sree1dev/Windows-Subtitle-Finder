import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading, os, json

# ---------- Subliminal ----------
try:
    from subliminal import Video, download_best_subtitles, save_subtitles, region
    from babelfish import Language
    region.configure("dogpile.cache.memory")
    OK = True
except Exception as e:
    OK = False
    ERR = str(e)

CFG = os.path.join(os.path.expanduser("~"), ".subtitle_downloader.json")


class App:
    def __init__(self, r):
        self.r = r
        self.r.title("Subtitle Downloader")
        self.r.geometry("900x440")
        self.r.configure(bg="#1e1e1e")
        self.full = False

        self.cfg = {"dir": "", "lang": "eng"}
        if os.path.exists(CFG):
            self.cfg.update(json.load(open(CFG, "r", encoding="utf-8")))

        self.style()
        self.ui()

        if not OK:
            messagebox.showerror("Missing dependency", ERR)

    # ---------- UI ----------
    def ui(self):
        f = ttk.Frame(self.r, padding=12)
        f.pack(fill="both", expand=True)

        ttk.Label(
            f, text="Auto Subtitle Downloader",
            font=("Segoe UI", 14, "bold")
        ).pack(anchor="w")

        self.q = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.q, width=100, style="Dark.TEntry")
        e.pack(pady=8)
        e.bind("<Return>", lambda _: self.start_from_text())

        b = ttk.Frame(f)
        b.pack(anchor="w", pady=4)

        ttk.Button(b, text="Search & Download",
                   command=self.start_from_text).pack(side="left")

        pick = ttk.Button(b, text="Pick Video File",
                          command=self.pick_video,
                          style="Green.TButton")
        pick.pack(side="left", padx=6)

        ttk.Button(b, text="Choose Folder",
                   command=self.choose).pack(side="left", padx=6)

        ttk.Button(b, text="Fullscreen (F11)",
                   command=self.toggle_full).pack(side="left")

        self.r.bind("<F11>", lambda _: self.toggle_full())

        ttk.Label(f, text="Log:").pack(anchor="w", pady=(12, 2))
        self.log = tk.Text(f, height=10, bg="#0e0e0e", fg="#cfcfcf")
        self.log.pack(fill="x")

        self.status = tk.StringVar(value="Idle")
        ttk.Label(f, textvariable=self.status).pack(anchor="w", pady=6)

    # ---------- Style ----------
    def style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background="#1e1e1e", foreground="#dcdcdc")

        s.configure("TButton", background="#2d2d2d", foreground="#ffffff")
        s.map("TButton", background=[("active", "#3a3a3a")])

        s.configure("Green.TButton",
                    background="#1e1e1e",
                    foreground="#00ff6a",
                    bordercolor="#00ff6a",
                    lightcolor="#00ff6a",
                    darkcolor="#00ff6a",
                    focusthickness=2,
                    focuscolor="#00ff6a")

        s.configure("Dark.TEntry",
                    fieldbackground="#000000",
                    foreground="#ffffff",
                    insertcolor="#ffffff")

    # ---------- Helpers ----------
    def logmsg(self, m):
        self.r.after(0, lambda:
            (self.log.insert(tk.END, m + "\n"),
             self.log.see(tk.END))
        )

    def save_cfg(self):
        json.dump(self.cfg, open(CFG, "w", encoding="utf-8"), indent=2)

    def choose(self):
        d = filedialog.askdirectory()
        if d:
            self.cfg["dir"] = d
            self.save_cfg()
            self.logmsg(f"Download folder set: {d}")

    def toggle_full(self):
        self.full = not self.full
        self.r.attributes("-fullscreen", self.full)

    # ---------- Actions ----------
    def pick_video(self):
        path = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video files", "*.mkv *.mp4 *.avi *.mov *.wmv")]
        )
        if not path:
            return

        if not self.cfg["dir"]:
            self.choose()
            if not self.cfg["dir"]:
                return

        self.status.set("Searching...")
        threading.Thread(
            target=self.worker_from_file,
            args=(path,),
            daemon=True
        ).start()

    def start_from_text(self):
        q = self.q.get().strip()
        if not q:
            return

        if not self.cfg["dir"]:
            self.choose()
            if not self.cfg["dir"]:
                return

        self.status.set("Searching...")
        threading.Thread(
            target=self.worker_from_text,
            args=(q,),
            daemon=True
        ).start()

    # ---------- Workers ----------
    def worker_from_file(self, path):
        try:
            self.logmsg("Using video file hash for perfect sync")
            video = Video.fromname(os.path.basename(path))


            self.search_and_save(video)

        except Exception as e:
            self.status.set("Error")
            self.logmsg(f"ERROR: {e}")

    def worker_from_text(self, q):
        try:
            self.logmsg("Using name-based search (less accurate)")
            video = Video.fromname(q + ".mkv")

            self.search_and_save(video)

        except Exception as e:
            self.status.set("Error")
            self.logmsg(f"ERROR: {e}")

    def search_and_save(self, video):
        self.logmsg("Searching best subtitles (hash-aware)")
        res = download_best_subtitles(
            {video},
            {Language(self.cfg["lang"])},
            providers=None,
            hearing_impaired=False
        )

        subs = res.get(video)
        if not subs:
            self.status.set("No subtitles found")
            self.logmsg("No subtitles found")
            return

        save_subtitles(video, subs, directory=self.cfg["dir"])
        self.status.set("Subtitle downloaded")
        self.logmsg("Subtitle downloaded successfully")


def main():
    r = tk.Tk()
    App(r)
    r.mainloop()


if __name__ == "__main__":
    main()
