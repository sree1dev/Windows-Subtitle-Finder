import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading, os, json, re
from win10toast import ToastNotifier

# ---------- Subliminal ----------
try:
    from subliminal import Video, download_best_subtitles, save_subtitles, region
    from babelfish import Language
    region.configure("dogpile.cache.memory")
    SUB_OK = True
except Exception as e:
    SUB_OK = False
    SUB_ERR = str(e)

APP_NAME = "Auto Subtitle Downloader"
CFG_PATH = os.path.join(os.path.expanduser("~"), ".subtitle_downloader.json")
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

toaster = ToastNotifier()


class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("920x480")
        self.root.configure(bg="#1f1f1f")

        # state
        self.fullscreen = False
        self.use_root = True  # default ON
        self.video_path = None

        # config
        self.cfg = {"dir": DESKTOP, "lang": "eng"}
        if os.path.exists(CFG_PATH):
            self.cfg.update(json.load(open(CFG_PATH, "r", encoding="utf-8")))

        self._style()
        self._ui()

        if not SUB_OK:
            messagebox.showerror("Missing dependency", SUB_ERR)

    # ---------- UI ----------
    def _ui(self):
        container = ttk.Frame(self.root, padding=14)
        container.pack(fill="both", expand=True)

        ttk.Label(
            container,
            text=APP_NAME,
            font=("Segoe UI Semibold", 16)
        ).pack(anchor="w")

        self.query = tk.StringVar()
        entry = ttk.Entry(
            container,
            textvariable=self.query,
            width=100,
            style="Dark.TEntry"
        )
        entry.pack(pady=10)
        entry.bind("<Return>", lambda _: self.start_from_text())

        btns = ttk.Frame(container)
        btns.pack(anchor="w", pady=6)

        ttk.Button(
            btns, text="Search & Download",
            command=self.start_from_text
        ).pack(side="left")

        ttk.Button(
            btns, text="Pick Video File",
            style="Accent.TButton",
            command=self.pick_video
        ).pack(side="left", padx=6)

        self.root_btn = ttk.Button(
            btns,
            text="Root Folder: ON",
            command=self.toggle_root
        )
        self.root_btn.pack(side="left", padx=6)

        ttk.Button(
            btns, text="Choose Folder",
            command=self.choose_folder
        ).pack(side="left", padx=6)

        ttk.Label(container, text="Log:").pack(anchor="w", pady=(14, 4))
        self.log = tk.Text(
            container,
            height=11,
            bg="#121212",
            fg="#d0d0d0",
            insertbackground="#ffffff",
            relief="flat"
        )
        self.log.pack(fill="x")

        self.status = tk.StringVar(value="Idle")
        ttk.Label(
            container,
            textvariable=self.status,
            foreground="#9cdcfe"
        ).pack(anchor="w", pady=8)

        self.root.bind("<F11>", lambda _: self.toggle_fullscreen())

    # ---------- Styling ----------
    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")

        s.configure(".", background="#1f1f1f", foreground="#e0e0e0")
        s.configure(
            "TButton",
            background="#2b2b2b",
            foreground="#ffffff",
            padding=8
        )
        s.map("TButton", background=[("active", "#3a3a3a")])

        s.configure(
            "Accent.TButton",
            foreground="#00e676",
            bordercolor="#00e676",
            focusthickness=2,
            focuscolor="#00e676"
        )

        s.configure(
            "Dark.TEntry",
            fieldbackground="#000000",
            foreground="#ffffff",
            insertcolor="#ffffff"
        )

    # ---------- Helpers ----------
    def log_msg(self, msg):
        self.root.after(
            0,
            lambda: (
                self.log.insert(tk.END, msg + "\n"),
                self.log.see(tk.END)
            )
        )

    def notify(self, title, msg):
        try:
            toaster.show_toast(title, msg, duration=5, threaded=True)
        except Exception:
            pass

    def save_cfg(self):
        json.dump(self.cfg, open(CFG_PATH, "w", encoding="utf-8"), indent=2)

    # ---------- Folder logic ----------
    def choose_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.cfg["dir"] = d
            self.save_cfg()
            self.log_msg(f"Download folder set: {d}")

    def toggle_root(self):
        self.use_root = not self.use_root
        self.root_btn.config(
            text=f"Root Folder: {'ON' if self.use_root else 'OFF'}"
        )

    def target_dir(self):
        if self.use_root and self.video_path:
            return os.path.dirname(self.video_path)
        return self.cfg.get("dir") or DESKTOP

    # ---------- Actions ----------
    def pick_video(self):
        p = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video files", "*.mkv *.mp4 *.avi *.mov *.wmv")]
        )
        if not p:
            return

        self.video_path = p
        self.query.set(self.clean_name(os.path.basename(p)))
        self.start_worker(Video.fromname(os.path.basename(p)))

    def start_from_text(self):
        q = self.query.get().strip()
        if not q:
            return
        self.video_path = None
        self.start_worker(Video.fromname(q + ".mkv"))

    def start_worker(self, video):
        self.status.set("Searching subtitles...")
        threading.Thread(
            target=self.worker,
            args=(video,),
            daemon=True
        ).start()

    # ---------- Worker ----------
    def worker(self, video):
        try:
            self.log_msg("Searching best subtitles (providers may be slow)...")

            res = download_best_subtitles(
                {video},
                {Language(self.cfg["lang"])},
                providers=None,
                hearing_impaired=False
            )

            subs = res.get(video)
            if not subs:
                self.status.set("No subtitles found")
                self.log_msg("No subtitles found")
                self.notify(APP_NAME, "No subtitles found")
                return

            save_subtitles(video, subs, directory=self.target_dir())

            self.status.set("Subtitle downloaded")
            self.log_msg(f"Subtitle saved to: {self.target_dir()}")
            self.notify(APP_NAME, "Subtitle downloaded successfully")

        except Exception as e:
            self.status.set("Error")
            self.log_msg(f"ERROR: {e}")
            self.notify(APP_NAME, "Subtitle download failed")

    # ---------- Utils ----------
    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def clean_name(self, name):
        name = os.path.splitext(name)[0]
        name = re.sub(r"[._]", " ", name)
        name = re.sub(
            r"\b(720p|1080p|2160p|x264|x265|bluray|webrip|webdl|hdr)\b",
            "",
            name,
            flags=re.I
        )
        return name.strip()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
