import os
import json
import struct
import threading
import requests
import tkinter as tk
from tkinter import ttk, filedialog

# ================= CONFIG =================
APP_NAME = "Auto Subtitle Downloader"
CFG_FILE = os.path.join(os.path.expanduser("~"), ".subtitle_downloader.json")
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

OPENSUB_API = "https://api.opensubtitles.com/api/v1"
API_KEY = "PEJ2DISy4rtr0JCQNZDgqwAdz9BG7IOy"   # ← keep your key here
# =========================================


# ---------- OpenSubtitles hash ----------
def compute_hash(path):
    size = os.path.getsize(path)
    h = size
    with open(path, "rb") as f:
        for _ in range(65536 // 8):
            h += struct.unpack("<Q", f.read(8))[0]
        f.seek(max(0, size - 65536))
        for _ in range(65536 // 8):
            h += struct.unpack("<Q", f.read(8))[0]
    return f"{h & 0xFFFFFFFFFFFFFFFF:016x}", size


def safe_json(resp):
    if "application/json" not in resp.headers.get("Content-Type", ""):
        return None
    try:
        return resp.json()
    except Exception:
        return None


# ================= APP ===================
class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("940x500")
        root.configure(bg="#1f1f1f")

        self.video_path = None
        self.use_root = True

        self.cfg = {"dir": DESKTOP}
        if os.path.exists(CFG_FILE):
            self.cfg.update(json.load(open(CFG_FILE, "r", encoding="utf-8")))

        self._style()
        self._ui()

    # ---------- UI ----------
    def _ui(self):
        f = ttk.Frame(self.root, padding=14)
        f.pack(fill="both", expand=True)

        ttk.Label(f, text=APP_NAME,
                  font=("Segoe UI Semibold", 16)).pack(anchor="w")

        self.entry = ttk.Entry(f, width=100, style="Dark.TEntry")
        self.entry.pack(pady=10)
        self.entry.bind("<Return>", self.manual_search)

        btns = ttk.Frame(f)
        btns.pack(anchor="w", pady=4)

        ttk.Button(btns, text="Pick Video File",
                   style="Accent.TButton",
                   command=self.pick_video).pack(side="left")

        self.root_btn = ttk.Button(btns, text="Root Folder: ON",
                                   command=self.toggle_root)
        self.root_btn.pack(side="left", padx=6)

        self.choose_btn = ttk.Button(btns, text="Choose Folder",
                                     command=self.choose_folder)
        self.choose_btn.pack(side="left", padx=6)

        ttk.Label(f, text="Log:").pack(anchor="w", pady=(14, 4))
        self.log = tk.Text(f, height=12,
                           bg="#121212", fg="#d0d0d0",
                           insertbackground="#ffffff")
        self.log.pack(fill="x")

        self.status = tk.StringVar(value="Idle")
        ttk.Label(f, textvariable=self.status,
                  foreground="#9cdcfe").pack(anchor="w", pady=8)

    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background="#1f1f1f", foreground="#e0e0e0")
        s.configure("TButton", background="#2b2b2b", foreground="#ffffff")
        s.map("TButton", background=[("active", "#3a3a3a")])
        s.configure("Accent.TButton",
                    foreground="#00e676",
                    bordercolor="#00e676")
        s.configure("Dark.TEntry",
                    fieldbackground="#000000",
                    foreground="#ffffff",
                    insertcolor="#ffffff")

    # ---------- Helpers ----------
    def log_msg(self, msg):
        self.root.after(0, lambda:
            (self.log.insert(tk.END, msg + "\n"),
             self.log.see(tk.END))
        )

    def toggle_root(self):
        self.use_root = not self.use_root
        self.root_btn.config(
            text=f"Root Folder: {'ON' if self.use_root else 'OFF'}"
        )

    def choose_folder(self):
        if self.use_root:
            self.log_msg("Disable Root Folder to choose a custom directory.")
            return
        d = filedialog.askdirectory(initialdir=self.cfg.get("dir", DESKTOP))
        if d:
            self.cfg["dir"] = d
            json.dump(self.cfg, open(CFG_FILE, "w", encoding="utf-8"), indent=2)
            self.log_msg(f"Download folder set to: {d}")

    def target_dir(self):
        if self.use_root and self.video_path:
            return os.path.dirname(self.video_path)
        return self.cfg.get("dir", DESKTOP)

    # ---------- Actions ----------
    def pick_video(self):
        p = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video files", "*.mkv *.mp4 *.avi *.mov *.wmv")]
        )
        if not p:
            return
        self.video_path = p
        self.entry.delete(0, tk.END)
        self.entry.insert(0, os.path.splitext(os.path.basename(p))[0])
        self.status.set("Searching…")
        threading.Thread(target=self.hash_worker, daemon=True).start()

    def manual_search(self, _):
        q = self.entry.get().strip()
        if not q:
            return
        self.status.set("Searching…")
        threading.Thread(target=self.query_worker, args=(q,), daemon=True).start()

    # ---------- Core logic ----------
    def headers(self):
        return {
            "Api-Key": API_KEY,
            "User-Agent": APP_NAME,
            "Accept": "application/json"
        }

    def hash_worker(self):
        try:
            self.log_msg("Computing video hash (fast)…")
            h, size = compute_hash(self.video_path)

            self.log_msg("Searching subtitles by hash…")
            r = requests.get(
                f"{OPENSUB_API}/subtitles",
                headers=self.headers(),
                params={"moviehash": h, "moviebytesize": size, "languages": "en"},
                timeout=10
            )

            data = safe_json(r)
            if not data or not data.get("data"):
                self.log_msg("No hash match found, falling back to title search.")
                title = self.entry.get().strip()
                self.query_worker(title)
                return

            self.download_file(data["data"][0])

        except Exception as e:
            self.status.set("Error")
            self.log_msg(str(e))

    def query_worker(self, query):
        try:
            self.log_msg(f"Searching subtitles by title: {query}")
            r = requests.get(
                f"{OPENSUB_API}/subtitles",
                headers=self.headers(),
                params={
                    "query": query,
                    "languages": "en",
                    "order_by": "download_count",
                    "order_direction": "desc"
                },
                timeout=10
            )

            data = safe_json(r)
            if not data or not data.get("data"):
                self.status.set("No subtitles found")
                self.log_msg("No subtitles found.")
                return

            self.download_file(data["data"][0])

        except Exception as e:
            self.status.set("Error")
            self.log_msg(str(e))

    def download_file(self, item):
        try:
            file_id = item["attributes"]["files"][0]["file_id"]
            self.log_msg("Downloading subtitle…")

            r = requests.post(
                f"{OPENSUB_API}/download",
                headers=self.headers(),
                json={"file_id": file_id},
                timeout=10
            )

            data = safe_json(r)
            if not data or "link" not in data:
                self.status.set("Download failed")
                self.log_msg("Download failed.")
                return

            content = requests.get(data["link"], timeout=10).content
            name = os.path.splitext(
                os.path.basename(self.video_path or self.entry.get())
            )[0]

            out = os.path.join(self.target_dir(), name + ".srt")
            open(out, "wb").write(content)

            self.status.set("Subtitle downloaded")
            self.log_msg(f"Saved to: {out}")

        except Exception as e:
            self.status.set("Error")
            self.log_msg(str(e))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
