import os
import re
import json
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog

# -----------------------
# Shared constants for VideoTool
# -----------------------
VIDEO_EXTS = (".mkv", ".mp4", ".avi", ".ts", ".mov")
SUB_EXTS = ("srt", "sub")

STARTUPINFO = subprocess.STARTUPINFO()
STARTUPINFO.dwFlags |= subprocess.STARTF_USESHOWWINDOW
NO_WIN = subprocess.CREATE_NO_WINDOW

ENV_UTF8 = os.environ.copy()
ENV_UTF8["PYTHONIOENCODING"] = "utf-8"

# -----------------------
# Full-name whitelist: добавяй тук цели имена на папки/шоу (case-insensitive)
# Пример:
# FULLNAME_WHITELIST = {"Mr. Corman", "A Spy Among Friendss"}
FULLNAME_WHITELIST = {"Mr. Corman", "ZeroZeroZero", "Mr. Robot", "HIP - High Intellectual Potential", "Mayans M.C", "MobLand", "P. E. Teacher", "The Kitchen. War For The Hotel"}


# -----------------------
# Token whitelist (for acronyms) — оставяме го за ако искаш да запазим специални токени
# Можеш да го игнорираш ако не се нуждаеш от него.
TOKEN_WHITELIST = {
    "CSI", "NCIS"
}


# ======================================================
# VideoTool original classes (unchanged logic + small UI add for title mismatch)
# ======================================================
class AudioTrack:
    def __init__(self, index, old_lang, old_title):
        self.index = index
        self.delete_var = tk.IntVar(value=0)
        # keep original display for unknown handling
        self.old_lang = old_lang if old_lang != "und" else "Unknown"
        self.old_title = old_title if old_title != "und" else "Unknown"
        # normalize language codes for the Change combobox (ENG/BG/RUS)
        lang_map = {"eng": "ENG", "bg": "BG", "bul": "BG", "rus": "RUS"}
        try:
            lang_lower = self.old_lang.lower()
        except Exception:
            lang_lower = ""
        lang_normalized = lang_map.get(lang_lower, self.old_lang)
        self.new_var = tk.StringVar(value=lang_normalized)

    def create_row(self, parent, row, base_col=0):
        lbl = ttk.Label(parent, text=f"{self.old_title} ({self.old_lang})", anchor="w")
        lbl.grid(row=row, column=base_col, sticky="w", padx=(8,6))
        chk_delete = ttk.Checkbutton(parent, variable=self.delete_var)
        chk_delete.grid(row=row, column=base_col+1, sticky="w", padx=(8,6))
        combo = ttk.Combobox(parent, textvariable=self.new_var,
                             values=["BG", "ENG", "RUS", "Unknown"], width=8)
        combo.grid(row=row, column=base_col+2, sticky="w", padx=(8,6))


class SubtitleTrack:
    def __init__(self, index, old_lang, old_title):
        self.index = index
        self.delete_var = tk.IntVar(value=1)
        self.extract_var = tk.IntVar(value=0)
        self.old_lang = old_lang if old_lang != "und" else "Unknown"
        self.old_title = old_title if old_title != "und" else "Unknown"

    def create_row(self, parent, row, base_col=0):
        lbl = ttk.Label(parent, text=f"{self.old_title} ({self.old_lang})", anchor="w")
        lbl.grid(row=row, column=base_col, sticky="w", padx=(8,6))
        chk_delete = ttk.Checkbutton(parent, variable=self.delete_var)
        chk_delete.grid(row=row, column=base_col+1, sticky="w", padx=(8,6))
        chk_extract = ttk.Checkbutton(parent, variable=self.extract_var)
        chk_extract.grid(row=row, column=base_col+2, sticky="w", padx=(8,6))


class VideoFile:
    def __init__(self, parent, path, audio_streams, subtitle_streams, old_title):
        self.path = path
        self.selected_var = tk.IntVar(value=0)
        self.audio_tracks = [
            AudioTrack(s["index"], s.get("tags", {}).get("language", "und"),
                       s.get("tags", {}).get("title", "und"))
            for s in audio_streams
        ]
        self.subtitle_tracks = [
            SubtitleTrack(s["index"], s.get("tags", {}).get("language", "und"),
                          s.get("tags", {}).get("title", "und"))
            for s in subtitle_streams
        ]
        self.old_title = old_title if old_title != "und" else "Unknown"
        base_name, ext = os.path.splitext(os.path.basename(path))
        # default generated new title string (as per the app's rule)
        self.new_title_str = f"{base_name}.boregepco{ext}"
        self.title_var = tk.IntVar(value=1)
        self.frame = ttk.LabelFrame(parent, text="")
        # these may be set externally before build_ui is called:
        self.expected_title = None
        self.title_mismatch = False

    def build_ui(self):
        f = self.frame

        # Header ред за колоните File Name / To Process
        ttk.Label(f, text="File Name", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", padx=(8,2), pady=(4,0))
        ttk.Label(f, text="To Process", font=("Segoe UI", 10, "bold")).grid(row=0, column=1, sticky="w", padx=(2,8), pady=(4,0))

        # Име на файла и чекбокс за включване в обработката
        lbl_name = ttk.Label(f, text=os.path.basename(self.path), anchor="w", font=("Segoe UI", 12, "bold"))
        lbl_name.grid(row=1, column=0, sticky="w", padx=(8,2))
        chk_selected = ttk.Checkbutton(f, variable=self.selected_var)
        chk_selected.grid(row=1, column=1, sticky="w", padx=(2,8))

        # Разстояние преди секцията Audio
        f.grid_rowconfigure(2, minsize=8)

        # Has Audio Tracks секция
        ttk.Label(f, text="🎵 Has Audio Tracks", font=("Segoe UI", 9, "italic")).grid(row=3, column=0, sticky="w", padx=8, pady=(2,2))
        ttk.Label(f, text="Delete", font=("Segoe UI", 9, "italic")).grid(row=3, column=1, sticky="w", padx=8, pady=(2,2))
        ttk.Label(f, text="Change", font=("Segoe UI", 9, "italic")).grid(row=3, column=2, sticky="w", padx=8, pady=(2,2))
        for i, at in enumerate(self.audio_tracks, 4):
            at.create_row(f, i)
        row_after_audio = 4 + len(self.audio_tracks)

        # Разстояние преди секцията Subtitles
        f.grid_rowconfigure(row_after_audio, minsize=8)

        # Has Subtitles секция
        if self.subtitle_tracks:
            ttk.Label(f, text="💬 Has Subtitles", font=("Segoe UI", 9, "italic")).grid(row=row_after_audio+1, column=0, sticky="w", padx=8, pady=(2,2))
            ttk.Label(f, text="Delete", font=("Segoe UI", 9, "italic")).grid(row=row_after_audio+1, column=1, sticky="w", padx=8, pady=(2,2))
            ttk.Label(f, text="Extract", font=("Segoe UI", 9, "italic")).grid(row=row_after_audio+1, column=2, sticky="w", padx=8, pady=(2,2))
            for i, st in enumerate(self.subtitle_tracks, row_after_audio+2):
                st.create_row(f, i, base_col=0)
            row_after_subs = row_after_audio + 2 + len(self.subtitle_tracks)
        else:
            row_after_subs = row_after_audio + 1

        # Разстояние преди секцията Title
        f.grid_rowconfigure(row_after_subs, minsize=8)

        # Title секция
        ttk.Label(f, text="Old Title:", anchor="w").grid(row=row_after_subs+1, column=0, sticky="w", padx=8, pady=(2,0))
        ttk.Label(f, text=self.old_title, anchor="w").grid(row=row_after_subs+2, column=0, columnspan=2, sticky="w", padx=16, pady=(0,4))
        ttk.Label(f, text="New Title:", anchor="w").grid(row=row_after_subs+3, column=0, sticky="w", padx=8, pady=(4,0))
        self.new_title_entry = ttk.Entry(f)
        # prefill entry with generated default (user can edit)
        self.new_title_entry.insert(0, self.new_title_str)
        self.new_title_entry.grid(row=row_after_subs+4, column=0, columnspan=2, sticky="ew", padx=16)
        self.title_checkbox = ttk.Checkbutton(f, text="Apply New Title", variable=self.title_var)
        self.title_checkbox.grid(row=row_after_subs+5, column=0, sticky="w", padx=16, pady=(2,6))

        # If we know there's a mismatch, show a compact warning and a quick button to use expected title
        if getattr(self, "title_mismatch", False) and getattr(self, "expected_title", None):
            try:
                warn_text = f"⚠️ Title mismatch — current: '{self.old_title}' | expected: '{self.expected_title}'"
            except Exception:
                warn_text = "⚠️ Title mismatch"
            lbl_warn = ttk.Label(f, text=warn_text, foreground="orange")
            lbl_warn.grid(row=row_after_subs+6, column=0, columnspan=3, sticky="w", padx=16, pady=(2,4))
            def _use_expected():
                try:
                    self.new_title_entry.delete(0, "end")
                    self.new_title_entry.insert(0, self.expected_title)
                except Exception:
                    pass
            btn_set = ttk.Button(f, text="Use expected title", command=_use_expected)
            btn_set.grid(row=row_after_subs+7, column=0, sticky="w", padx=16, pady=(0,6))

        f.grid_columnconfigure(0, weight=1)
        f.grid_columnconfigure(1, minsize=20)
        f.grid_columnconfigure(2, minsize=70)


# ======================================================
# VideoToolTab - wrapper (uses same scan/process logic)
# Converted to Frame, uses shared folder_var
# UI adjusted so log (black) contains the progress bar and shows counts + per-file percent lines.
# Added "Title-only" auto-fix group + subtitle groups (BG / No-BG / Unknown)
# ======================================================
class VideoToolTab(ttk.Frame):
    def __init__(self, parent, shared_folder_var):
        super().__init__(parent)
        # Use the shared folder var provided by top bar
        self.folder_var = shared_folder_var

        self.video_files = []
        # store title-only candidates as list of dicts {path, expected_title}
        self.title_only_candidates = []

        # subtitle groups: use dict keyed by path to avoid duplicates
        # BG candidates: path -> {path, bg_indices, all_sub_indices}
        self.subs_bg_candidates = {}
        # No BG candidates: path -> {path, all_sub_indices}
        self.subs_nobg_candidates = {}
        # Unknown: path -> True
        self.subs_unknown = {}

        # visible paths (only files for which UI was created)
        self.visible_paths = set()

        # layout
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        # --- Top area: Title-only auto-fix ---
        top_area = ttk.Frame(self)
        top_area.grid(row=0, column=0, sticky="ew", padx=10, pady=(6,0))
        top_area.columnconfigure(0, weight=1)

        self.title_group_var = tk.StringVar(value="Title-only auto-fix: 0 files")
        ttk.Label(top_area, textvariable=self.title_group_var, font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        self.title_group_btn = ttk.Button(top_area, text="Change Title (0)", command=self.apply_change_titles, state="disabled")
        self.title_group_btn.grid(row=0, column=1, sticky="e")

        # --- Subtitles group area (under title area) ---
        subs_area = ttk.Frame(self)
        subs_area.grid(row=1, column=0, sticky="ew", padx=10, pady=(6,0))
        subs_area.columnconfigure(0, weight=1)

        # BG group info + button
        self.subs_bg_var = tk.StringVar(value="BG-subtitles: 0 files")
        ttk.Label(subs_area, textvariable=self.subs_bg_var, font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        self.subs_bg_btn = ttk.Button(subs_area, text="Process BG Subs (Extract BG) (0)", command=self.apply_process_bg_subs, state="disabled")
        self.subs_bg_btn.grid(row=0, column=1, sticky="e", padx=(6,0))

        # No-BG group info + button
        self.subs_nobg_var = tk.StringVar(value="No-BG (delete all subs): 0 files")
        ttk.Label(subs_area, textvariable=self.subs_nobg_var, font=("Segoe UI", 10, "bold")).grid(row=1, column=0, sticky="w")
        self.subs_nobg_btn = ttk.Button(subs_area, text="Delete All Subs (0)", command=self.apply_delete_all_subs, state="disabled")
        self.subs_nobg_btn.grid(row=1, column=1, sticky="e", padx=(6,0))

        # small note for unknown
        self.subs_unknown_var = tk.StringVar(value="Unknown subs (manual review): 0 files")
        ttk.Label(subs_area, textvariable=self.subs_unknown_var).grid(row=2, column=0, sticky="w", pady=(4,0))

        # container (previously was placed at row=1 in the standalone app)
        container = ttk.Frame(self)
        container.grid(row=2, column=0, sticky="nsew", padx=10)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(container)
        self.v_scroll = ttk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.v_scroll.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scroll.grid(row=0, column=1, sticky="ns")

        self.scrollable_frame = ttk.Frame(self.canvas)
        self.window_id = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")

        self.scrollable_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.window_id, width=e.width))

        # MouseWheel handling: will be enabled/disabled by App when tab is active
        # provide enable/disable methods
        # --- LOG FRAME (black) with embedded progress (this is the requested variant) ---
        log_frame = ttk.LabelFrame(self, text="Scan Log & Progress")
        log_frame.grid(row=3, column=0, sticky="nsew", padx=10, pady=6)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log = tk.Text(log_frame, height=12, bg="black", fg="lime", state="disabled")
        self.log.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        # progressbar inside the same frame (under the log)
        self.progress = ttk.Progressbar(log_frame, orient="horizontal", length=400, mode="determinate")
        self.progress.grid(row=1, column=0, sticky="ew", padx=6, pady=(0,6))

        # original process button area (kept, below log frame)
        btn_frame = ttk.Frame(self)
        btn_frame.grid(row=4, column=0, sticky="ew", padx=10, pady=8)
        # store button reference so we can disable/enable it while processing
        self.process_btn = ttk.Button(btn_frame, text="PROCESS", command=self.start_process)
        self.process_btn.pack()

        # counters for scanning progress
        self._file_set = set()
        self.total_to_scan = 0
        self.scanned_count = 0

    # Mousewheel enable/disable for this tab (binds to canvas; uses bind_all so wheel works even over child widgets)
    def enable_mousewheel(self):
        def _on_mousewheel(event):
            try:
                delta = int(-1*(event.delta/120))
            except Exception:
                delta = 0
            if delta:
                self.canvas.yview_scroll(delta, "units")
        try:
            # bind_all so wheel events are caught while pointer is over inner widgets
            self.canvas.bind_all("<MouseWheel>", _on_mousewheel)
            self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
            self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
        except Exception:
            pass

    def disable_mousewheel(self):
        try:
            self.canvas.unbind_all("<MouseWheel>")
            self.canvas.unbind_all("<Button-4>")
            self.canvas.unbind_all("<Button-5>")
        except Exception:
            pass

    # original logic preserved
    def log_msg(self, msg):
        self.log["state"] = "normal"
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log["state"] = "disabled"

    # build set of files to scan (only video extensions)
    def _prepare_count(self):
        root = self.folder_var.get()
        fs = set()
        for base, _, files in os.walk(root):
            for fname in files:
                if fname.lower().endswith(VIDEO_EXTS):
                    fs.add(os.path.join(base, fname))
        self._file_set = fs
        self.total_to_scan = len(self._file_set)
        self.scanned_count = 0
        # show count in the black log (as requested)
        self.after(0, lambda: self.log_msg(f"To scan: {self.total_to_scan} | Scanned: {self.scanned_count}"))
        self.after(0, self._update_scan_status)

    def _mark_file_scanned(self, path):
        if path in self._file_set:
            self._file_set.remove(path)
            self.scanned_count += 1
            self.after(0, self._update_scan_status)

    def _update_scan_status(self):
        # update progressbar and also update first status line (we append a new line showing counts)
        self.progress["maximum"] = max(1, self.total_to_scan)
        self.progress["value"] = self.scanned_count
        # also show a short summary line in log (not removing previous text; we keep history)
        # But to avoid flooding, we update only a compact line
        self.log_msg(f"Status: Scanned {self.scanned_count}/{self.total_to_scan}")

    # heuristics: determine if subtitle stream looks Bulgarian
    def _is_sub_bg(self, sub_stream):
        # check tag language
        try:
            lang = sub_stream.get("tags", {}).get("language", "")
            title = sub_stream.get("tags", {}).get("title", "") or sub_stream.get("tags", {}).get("handler_name", "") or ""
            if lang:
                l = lang.lower()
                if l in ("bg", "bul", "bgr"):
                    return True
            # check title for 'bg' words (latin & cyrillic)
            t = title.lower()
            if "bg" in t or "bul" in t or "bulg" in t or "бг" in t or "бълг" in t or "bulgar" in t:
                return True
        except Exception:
            pass
        return False

    def scan(self, folder=None):
        # folder is provided by the top bar; update shared var if given
        if folder is not None:
            try:
                self.folder_var.set(folder)
            except Exception:
                pass

        # clear UI list of VideoFile entries (keeps logic unchanged)
        for vf in self.video_files:
            vf.frame.destroy()
        self.video_files.clear()
        # clear title-only candidates
        self.title_only_candidates.clear()
        self._update_title_group_ui()

        # clear subtitle groups
        self.subs_bg_candidates.clear()
        self.subs_nobg_candidates.clear()
        self.subs_unknown.clear()
        self._update_subs_group_ui()

        # clear visible paths
        self.visible_paths.clear()

        # clear log and reset progress
        self.log["state"] = "normal"
        self.log.delete("1.0", "end")
        self.log["state"] = "disabled"
        self.log_msg("🔍 Scanning...")
        # prepare counts (runs in thread)
        threading.Thread(target=self._count_then_scan, daemon=True).start()

    def _count_then_scan(self):
        try:
            self._prepare_count()
        except Exception:
            self._file_set = set()
            self.total_to_scan = 0
            self.scanned_count = 0
            self.after(0, self._update_scan_status)
        # start actual scan (keeps original behavior)
        self.scan_worker()

    def _register_visible_file(self, path, audio_streams, subtitle_streams, old_title, expected_title, title_mismatch):
        """
        This runs in the main/UI thread via self.after(0, ...).
        It:
         - records the path in visible_paths
         - creates the UI (add_file_ui)
         - registers the path in the appropriate subs/title group dicts (so counts only include visible files)
        """
        try:
            # mark visible early
            self.visible_paths.add(path)

            # create UI
            self.add_file_ui(path, audio_streams, subtitle_streams, old_title, expected_title, title_mismatch)

            # determine title-only candidate now (UI visible)
            is_title_only_candidate = (title_mismatch and len(audio_streams) == 1 and len(subtitle_streams) == 0)
            if is_title_only_candidate:
                # avoid duplicates
                if not any(c.get("path") == path for c in self.title_only_candidates):
                    self.title_only_candidates.append({"path": path, "expected": expected_title})
                    self._update_title_group_ui()
                return

            # not title-only: determine subs grouping
            try:
                all_sub_indices = [s.get("index") for s in subtitle_streams]
                bg_indices = [s.get("index") for s in subtitle_streams if self._is_sub_bg(s)]
                if bg_indices:
                    self.subs_bg_candidates[path] = {"path": path, "bg_indices": bg_indices, "all_sub_indices": all_sub_indices}
                else:
                    # No-BG candidate: could be zero subs or subs but none recognized as BG
                    self.subs_nobg_candidates[path] = {"path": path, "all_sub_indices": all_sub_indices}
            except Exception:
                self.subs_unknown[path] = True

            # update UI counters
            self._update_subs_group_ui()
        except Exception:
            # be robust
            try:
                self.log_msg(f"⚠️ Failed to register visible file: {path}")
            except Exception:
                pass

    def scan_worker(self):
        root = self.folder_var.get()
        for base, _, files in os.walk(root):
            for fname in files:
                if not fname.lower().endswith(VIDEO_EXTS):
                    continue
                path = os.path.join(base, fname)
                audio = []
                subs = []
                old_title = ""
                try:
                    r = subprocess.run(
                        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                        capture_output=True,
                        startupinfo=STARTUPINFO,
                        creationflags=NO_WIN,
                    )
                    data = json.loads(r.stdout.decode("utf-8", errors="replace"))
                    streams = data.get("streams", [])
                    audio = [s for s in streams if s.get("codec_type") == "audio"]
                    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
                    old_title = data.get("format", {}).get("tags", {}).get("title", "und")
                except Exception:
                    audio = []
                    subs = []
                    old_title = "und"

                # --- NEW: determine expected title and mismatch ---
                base_name, ext = os.path.splitext(os.path.basename(path))
                expected_title = f"{base_name}.boregepco{ext}"
                title_mismatch = (old_title != expected_title)

                # --- NEW: decide whether to create UI for this file ---
                has_multi_audio = len(audio) > 1
                has_subs = len(subs) > 0

                # strict title validation (kept from earlier)
                def title_valid_for_file(title, path):
                    if not title:
                        return False
                    if title.lower() in ("und", "unknown"):
                        return False
                    filename_no_ext = os.path.splitext(os.path.basename(path))[0]
                    if title != filename_no_ext:
                        return False
                    m = re.search(r'(S\d{2}E\d{2}(?:&E\d{2})?)', title, re.IGNORECASE)
                    if not m:
                        return False
                    # derive show folder name
                    p = os.path.dirname(path)
                    show_candidate = None
                    for _ in range(4):
                        parent = os.path.dirname(p)
                        if not parent or parent == p:
                            break
                        name = os.path.basename(p)
                        if not name.lower().startswith("season"):
                            show_candidate = name
                            break
                        p = parent
                    if not show_candidate:
                        show_candidate = os.path.basename(os.path.dirname(os.path.dirname(path)))
                    expected_prefix = convert_folder_to_file_prefix(show_candidate)
                    prefix_part = title[:m.start()].rstrip('.')
                    return prefix_part == expected_prefix

                title_ok = title_valid_for_file(old_title, path)

                # mark scanned (important for progress) — always do this
                self._mark_file_scanned(path)

                # determine whether UI will be created for this file (visible files)
                will_create_ui = (has_multi_audio or has_subs or title_ok or title_mismatch)

                # if the file won't be visible, skip grouping and UI creation
                if not will_create_ui:
                    continue

                # Register visible file and its grouping in the UI thread to avoid races
                self.after(0, lambda p=path, a=audio, s=subs, o=old_title, et=expected_title, tm=title_mismatch:
                           self._register_visible_file(p, a, s, o, et, tm))

                # log a per-file line with percent and counts inside the black log
                cur = self.scanned_count
                tot = self.total_to_scan
                pct = int(cur / tot * 100) if tot else 0
                if title_mismatch:
                    self.after(0, lambda p=path, c=cur, t=tot, pc=pct, old=old_title, exp=expected_title:
                               self.log_msg(f"[{pc:3}%] Scanned {c}/{t}: {os.path.basename(p)} - ⚠ Title mismatch (current='{old}', expected='{exp}')"))
                else:
                    self.after(0, lambda p=path, c=cur, t=tot, pc=pct: self.log_msg(f"[{pc:3}%] Scanned {c}/{t}: {os.path.basename(p)}"))

        self.after(0, lambda: self.log_msg("✅ Scan complete"))
        # ensure final group UI update
        self.after(0, self._update_subs_group_ui)

    def add_file_ui(self, path, audio_streams, subtitle_streams, old_title, expected_title, title_mismatch):
        vf = VideoFile(self.scrollable_frame, path, audio_streams, subtitle_streams, old_title)
        # attach expected info before building UI so it can display warning/button
        vf.expected_title = expected_title
        vf.title_mismatch = title_mismatch
        vf.frame.pack(fill="x", pady=6, anchor="n")
        vf.build_ui()
        self.video_files.append(vf)

    # ---- Title-only UI helpers ----
    def _update_title_group_ui(self):
        # ensure we count only visible title-only candidates
        self.title_only_candidates = [c for c in self.title_only_candidates if c.get("path") in self.visible_paths]
        cnt = len(self.title_only_candidates)
        self.title_group_var.set(f"Title-only auto-fix: {cnt} file{'s' if cnt!=1 else ''}")
        if cnt > 0:
            self.title_group_btn.config(text=f"Change Title ({cnt})", state="normal")
        else:
            self.title_group_btn.config(text="Change Title (0)", state="disabled")

    def apply_change_titles(self):
        # called on button press; run in thread
        if not self.title_only_candidates:
            return
        # disable UI button to prevent double run
        try:
            self.title_group_btn.config(state="disabled")
        except Exception:
            pass
        threading.Thread(target=self._apply_change_titles_worker, daemon=True).start()

    def _apply_change_titles_worker(self):
        total = len(self.title_only_candidates)
        processed = 0
        failed = 0
        # iterate over a copy since we'll mutate original list
        candidates = list(self.title_only_candidates)
        for item in candidates:
            path = item.get("path")
            expected = item.get("expected")
            if not path or not expected:
                continue
            # double-check file exists and still needs change
            if not os.path.isfile(path):
                self.after(0, lambda p=path: self.log_msg(f"⚠️ Not found: {p}"))
                # remove from candidates
                self._remove_title_candidate(path)
                continue
            # probe current title to avoid unnecessary rewrite
            try:
                r = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_format", "-of", "json", path],
                    capture_output=True,
                    startupinfo=STARTUPINFO,
                    creationflags=NO_WIN,
                )
                data = json.loads(r.stdout.decode("utf-8", errors="replace"))
                cur_title = data.get("format", {}).get("tags", {}).get("title", "und")
            except Exception:
                cur_title = "und"

            if cur_title == expected:
                self.after(0, lambda p=path: self.log_msg(f"ℹ Already correct: {os.path.basename(path)}"))
                self._remove_title_candidate(path)
                continue

            base, ext = os.path.splitext(path)
            tmp = base + ".tmp" + ext
            cmd = ["ffmpeg", "-y", "-i", path, "-map", "0", "-c", "copy", "-metadata", f"title={expected}", tmp]
            try:
                self.after(0, lambda p=path: self.log_msg(f"▶ Changing title: {os.path.basename(p)}"))
                subprocess.run(cmd, startupinfo=STARTUPINFO, creationflags=NO_WIN, check=True, env=ENV_UTF8)
                os.replace(tmp, path)
                processed += 1
                # remove from UI: destroy frame, remove from video_files
                self.after(0, lambda p=path: self._remove_file_ui_and_log_success(p))
            except Exception:
                failed += 1
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                self.after(0, lambda p=path: self.log_msg(f"❌ Failed to change title: {p}"))

        # final summary
        self.after(0, lambda: self.log_msg(f"🎉 Title-change done. Processed: {processed}. Failed: {failed}"))
        # refresh title-only list UI
        self.after(0, self._update_title_group_ui)

    def _remove_file_ui_and_log_success(self, path):
        # destroy file UI and log success; remove from lists
        try:
            # find matching vf in self.video_files
            to_remove = None
            for vf in self.video_files:
                if vf.path == path:
                    to_remove = vf
                    break
            if to_remove:
                to_remove.frame.destroy()
                self.video_files.remove(to_remove)
            # remove from title candidates if present
            self._remove_title_candidate(path)
            # also remove from subtitle candidate lists if present
            self._remove_sub_candidate_from_all(path)
            # remove from visible paths
            if path in self.visible_paths:
                self.visible_paths.remove(path)
            self.log_msg(f"✔ Title changed: {os.path.basename(path)}")
        except Exception as e:
            # best-effort: log
            try:
                self.log_msg(f"⚠️ After-change cleanup failed for: {path}")
            except Exception:
                pass

    def _remove_title_candidate(self, path):
        # remove any candidate entries with this path and update UI
        before = len(self.title_only_candidates)
        self.title_only_candidates = [c for c in self.title_only_candidates if c.get("path") != path]
        after = len(self.title_only_candidates)
        if before != after:
            # update UI
            try:
                self._update_title_group_ui()
            except Exception:
                pass

    # ---- Subtitles UI helpers ----
    def _update_subs_group_ui(self):
        # Ensure we count only visible candidates
        self.subs_bg_candidates = {p:v for p,v in self.subs_bg_candidates.items() if p in self.visible_paths}
        self.subs_nobg_candidates = {p:v for p,v in self.subs_nobg_candidates.items() if p in self.visible_paths}
        self.subs_unknown = {p:v for p,v in self.subs_unknown.items() if p in self.visible_paths}

        bg_cnt = len(self.subs_bg_candidates)
        nobg_cnt = len(self.subs_nobg_candidates)
        unk_cnt = len(self.subs_unknown)
        self.subs_bg_var.set(f"BG-subtitles: {bg_cnt} file{'s' if bg_cnt!=1 else ''}")
        self.subs_bg_btn.config(text=f"Process BG Subs (Extract BG) ({bg_cnt})", state="normal" if bg_cnt>0 else "disabled")
        self.subs_nobg_var.set(f"No-BG (delete all subs): {nobg_cnt} file{'s' if nobg_cnt!=1 else ''}")
        self.subs_nobg_btn.config(text=f"Delete All Subs ({nobg_cnt})", state="normal" if nobg_cnt>0 else "disabled")
        self.subs_unknown_var.set(f"Unknown subs (manual review): {unk_cnt} file{'s' if unk_cnt!=1 else ''}")

    def _remove_sub_candidate_from_all(self, path):
        removed = False
        if path in self.subs_bg_candidates:
            del self.subs_bg_candidates[path]
            removed = True
        if path in self.subs_nobg_candidates:
            del self.subs_nobg_candidates[path]
            removed = True
        if path in self.subs_unknown:
            del self.subs_unknown[path]
            removed = True
        if path in self.visible_paths:
            try:
                self.visible_paths.remove(path)
            except Exception:
                pass
        if removed:
            try:
                self._update_subs_group_ui()
            except Exception:
                pass

    # ---- BG processing: keep BG subs inside file, extract BG to .bg.srt, remove other subs ----
    def apply_process_bg_subs(self):
        if not self.subs_bg_candidates:
            return
        try:
            self.subs_bg_btn.config(state="disabled")
        except Exception:
            pass
        threading.Thread(target=self._apply_process_bg_subs_worker, daemon=True).start()

    def _apply_process_bg_subs_worker(self):
        processed = 0
        failed = 0
        # copy keys to avoid modification during iteration
        candidates = list(self.subs_bg_candidates.values())
        for item in candidates:
            path = item.get("path")
            bg_indices = item.get("bg_indices", []) or []
            all_sub_indices = item.get("all_sub_indices", []) or []
            if not path:
                continue
            if not os.path.isfile(path):
                self.after(0, lambda p=path: self.log_msg(f"⚠️ Not found: {p}"))
                self._remove_sub_candidate_from_all(path)
                continue

            base, ext = os.path.splitext(path)
            tmp = base + ".tmp" + ext

            # Build ffmpeg map command: keep video and audio (all), keep bg subtitle stream(s) by index
            cmd = ["ffmpeg", "-y", "-i", path, "-map", "0:v", "-map", "0:a"]
            # if bg_indices present, map them
            for idx in bg_indices:
                # map specific stream index (global)
                cmd += ["-map", f"0:{idx}"]
            cmd += ["-c", "copy", tmp]

            # First attempt to extract the first BG subtitle to base.bg.srt (if possible)
            try:
                if bg_indices:
                    first_bg = bg_indices[0]
                    out_srt = f"{base}.bg.srt"
                    self.after(0, lambda p=path, o=out_srt: self.log_msg(f"▶ Extracting BG subtitle to: {os.path.basename(o)}"))
                    # this may fail for some codecs; it's okay — we'll log
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", path, "-map", f"0:{first_bg}", out_srt],
                        startupinfo=STARTUPINFO, creationflags=NO_WIN, check=False, env=ENV_UTF8
                    )
            except Exception:
                pass

            # Now create new container with only BG subtitles + audio/video
            try:
                self.after(0, lambda p=path: self.log_msg(f"▶ Processing BG subs (keep BG, remove others): {os.path.basename(p)}"))
                subprocess.run(cmd, startupinfo=STARTUPINFO, creationflags=NO_WIN, check=True, env=ENV_UTF8)
                # replace original
                os.replace(tmp, path)
                processed += 1
                # remove UI, candidate lists etc.
                self.after(0, lambda p=path: self._remove_file_ui_and_log_subs_success(p, action="bg"))
            except Exception:
                failed += 1
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                self.after(0, lambda p=path: self.log_msg(f"❌ Failed processing BG subs for: {p}"))

        self.after(0, lambda: self.log_msg(f"🎉 BG-subs processing done. Processed: {processed}. Failed: {failed}"))
        self.after(0, self._update_subs_group_ui)

    # ---- No-BG processing: delete all subtitle tracks ----
    def apply_delete_all_subs(self):
        if not self.subs_nobg_candidates:
            return
        try:
            self.subs_nobg_btn.config(state="disabled")
        except Exception:
            pass
        threading.Thread(target=self._apply_delete_all_subs_worker, daemon=True).start()

    def _apply_delete_all_subs_worker(self):
        processed = 0
        failed = 0
        candidates = list(self.subs_nobg_candidates.values())
        for item in candidates:
            path = item.get("path")
            if not path:
                continue
            if not os.path.isfile(path):
                self.after(0, lambda p=path: self.log_msg(f"⚠️ Not found: {p}"))
                self._remove_sub_candidate_from_all(path)
                continue

            base, ext = os.path.splitext(path)
            tmp = base + ".tmp" + ext
            # Map only video and audio (all audio)
            cmd = ["ffmpeg", "-y", "-i", path, "-map", "0:v", "-map", "0:a", "-c", "copy", tmp]
            try:
                self.after(0, lambda p=path: self.log_msg(f"▶ Deleting all subtitles: {os.path.basename(p)}"))
                subprocess.run(cmd, startupinfo=STARTUPINFO, creationflags=NO_WIN, check=True, env=ENV_UTF8)
                os.replace(tmp, path)
                processed += 1
                self.after(0, lambda p=path: self._remove_file_ui_and_log_subs_success(p, action="delete"))
            except Exception:
                failed += 1
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                self.after(0, lambda p=path: self.log_msg(f"❌ Failed deleting subs for: {p}"))

        self.after(0, lambda: self.log_msg(f"🎉 Delete-subs done. Processed: {processed}. Failed: {failed}"))
        self.after(0, self._update_subs_group_ui)

    def _remove_file_ui_and_log_subs_success(self, path, action="bg"):
        # destroy file UI and log success; remove from lists
        try:
            to_remove = None
            for vf in self.video_files:
                if vf.path == path:
                    to_remove = vf
                    break
            if to_remove:
                to_remove.frame.destroy()
                self.video_files.remove(to_remove)
            # remove from subtitle candidate lists
            self._remove_sub_candidate_from_all(path)
            # also remove from title-only candidates if present
            self._remove_title_candidate(path)
            # remove from visible paths
            if path in self.visible_paths:
                try:
                    self.visible_paths.remove(path)
                except Exception:
                    pass
            if action == "bg":
                self.log_msg(f"✔ BG-subs processed: {os.path.basename(path)}")
            else:
                self.log_msg(f"✔ Subtitles removed: {os.path.basename(path)}")
        except Exception:
            try:
                self.log_msg(f"⚠️ Cleanup failed for: {path}")
            except Exception:
                pass

    def start_process(self):
        # If there are no visible files: log and exit
        if not self.video_files:
            self.log_msg("⚠️ No visible files to process.")
            return

        # If none selected, auto-select all visible files (so PROCESS actually does something)
        any_selected = any(vf.selected_var.get() for vf in self.video_files)
        if not any_selected:
            self.log_msg("⚠️ No files selected — auto-selecting all visible files.")
            for vf in self.video_files:
                vf.selected_var.set(1)

        # disable process button to prevent double-run
        try:
            self.process_btn.config(state="disabled")
        except Exception:
            pass

        # start processing thread
        threading.Thread(target=self.process_worker, daemon=True).start()

    def update_progress(self, current, total, path):
        # determinate progress across files (current file index / total)
        try:
            self.progress["maximum"] = max(1, total)
            # show progress as (current-1) while the file is being processed,
            # the value will be set to `current` after successful processing
            self.progress["value"] = max(0, current - 1)
        except Exception:
            pass
        # log the currently processing file
        self.log_msg(f"⚙️ Processing {current}/{total}: {os.path.basename(path)}")

    def _post_process_success(self, path, current, total):
        # log success and update progress to include this file
        self.log_msg(f"✔ Processed: {path}")
        try:
            self.progress["maximum"] = max(1, total)
            self.progress["value"] = current
        except Exception:
            pass

    def process_worker(self):
        total = len(self.video_files)
        for idx, vf in enumerate(self.video_files, 1):
            if not vf.selected_var.get():
                self.after(0, lambda p=vf.path: self.log_msg(f"⚠️ Skipped (not selected): {p}"))
                continue
            # update UI to show starting this file (sets progress to idx-1 and logs)
            self.after(0, lambda i=idx, t=total, p=vf.path: self.update_progress(i, t, p))

            keep_audio = [t for t in vf.audio_tracks if not t.delete_var.get()]
            delete_subs = [s for s in vf.subtitle_tracks if s.delete_var.get()]
            extract_subs = [s for s in vf.subtitle_tracks if s.extract_var.get()]
            keep_subs = [s for s in vf.subtitle_tracks if not s.delete_var.get()]

            if not keep_audio:
                self.after(0, lambda p=vf.path: self.log_msg(f"⚠️ Skipped (no audio kept): {p}"))
                continue

            base_name, _ = os.path.splitext(vf.path)

            # --- Екстракт на субтитри преди модификация на видеото ---
            for s in extract_subs:
                lang = s.old_lang.lower()
                out_srt = f"{base_name}.{lang}.srt"
                try:
                    # log extraction start
                    self.after(0, lambda p=out_srt: self.log_msg(f"▶ Extracting subtitle to: {os.path.basename(p)}"))
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", vf.path, "-map", f"0:{s.index}", out_srt],
                        startupinfo=STARTUPINFO, creationflags=NO_WIN, check=False, env=ENV_UTF8
                    )
                except Exception:
                    self.after(0, lambda p=out_srt: self.log_msg(f"❌ Failed extract: {p}"))

            # --- Създаване на нов виде файл без изтритите субтитри ---
            tmp = vf.path + ".tmp.mkv"
            cmd = ["ffmpeg", "-y", "-i", vf.path]
            cmd += ["-map", "0:v"]
            for t in keep_audio:
                cmd += ["-map", f"0:{t.index}"]
            for s in keep_subs:
                cmd += ["-map", f"0:{s.index}"]
            cmd += ["-c", "copy"]

            if vf.title_var.get():
                cmd += ["-metadata", f"title={vf.new_title_entry.get()}"]

            for new_idx, t in enumerate(keep_audio):
                val = t.new_var.get()
                cmd += [f"-metadata:s:a:{new_idx}", f"language={val}"]
                cmd += [f"-metadata:s:a:{new_idx}", f"title={val}"]

            cmd.append(tmp)
            try:
                # log ffmpeg start for this file
                self.after(0, lambda p=vf.path: self.log_msg(f"▶ ffmpeg started: {os.path.basename(p)}"))
                subprocess.run(cmd, startupinfo=STARTUPINFO, creationflags=NO_WIN, check=True, env=ENV_UTF8)
                os.replace(tmp, vf.path)
                # on success, update UI (log + progress)
                self.after(0, lambda p=vf.path, i=idx, t=total: self._post_process_success(p, i, t))
            except Exception:
                if os.path.exists(tmp):
                    os.remove(tmp)
                self.after(0, lambda p=vf.path: self.log_msg(f"❌ Failed: {p}"))

        # re-enable process button and final log
        try:
            self.after(0, lambda: self.process_btn.config(state="normal"))
        except Exception:
            pass
        self.after(0, lambda: self.log_msg("🎉 Processing done"))


# ======================================================
# Helpers for VideoFolderChecker (modified capitalization check)
# ======================================================
def contains_mixed_cyrillic_latin(text: str) -> bool:
    letters = ''.join(c for c in text if c.isalpha())
    has_cyr = any('\u0400' <= c <= '\u04FF' for c in letters)
    has_lat = any('A' <= c <= 'Z' or 'a' <= c <= 'z' for c in letters)
    return has_cyr and has_lat

def _normalize_fullname(s: str) -> str:
    """Normalize full folder name for case-insensitive comparison:
       - strip, collapse spaces, lower-case"""
    if not s:
        return ""
    # collapse whitespace and strip
    parts = s.strip().split()
    return " ".join(parts).lower()

def _normalize_token_for_whitelist(token: str) -> str:
    """
    Normalize a token for token-whitelist comparison:
    - strip surrounding punctuation
    - remove trailing dot(s)
    - keep only letters and dots for processing
    - return uppercase without dots
    """
    if not token:
        return ""
    t = token.strip().strip(" ,;:()[]{}\"'")
    t = t.rstrip('.')
    t_filtered = ''.join(ch for ch in t if ch.isalpha() or ch == '.')
    return t_filtered.replace('.', '').upper()

def check_capitalization(folder_name: str) -> bool:
    """
    Returns True if capitalization is considered incorrect, following:
    - If FULLNAME_WHITELIST contains the full folder name (normalized) -> do not report.
    - Dot-acronyms are still handled (but token whitelist is optional).
    - Numbers-only words are ignored.
    - Single-letter uppercase words like 'A' or 'I' are allowed.
    - Otherwise we apply the strict rules.
    """
    if not folder_name or not folder_name.strip():
        return False

    # If the whole folder (normalized) is in the full-name whitelist -> do not report
    if _normalize_fullname(folder_name) in { _normalize_fullname(x) for x in FULLNAME_WHITELIST }:
        return False

    words = folder_name.split()

    # pre-normalize token whitelist for case-insensitive compare (if you still want token whitelist)
    wl_norm = {w.upper().replace('.', '') for w in TOKEN_WHITELIST}

    for w in words:
        if not w:
            continue

        # If the token contains no letters at all -> ignore (numbers/symbols)
        if not any(c.isalpha() for c in w):
            continue

        # If token contains digits -> ignore (e.g. 'Gossip Girl 2021', 'The 100')
        if any(c.isdigit() for c in w):
            continue

        # single-letter words like 'A' or 'I' should be allowed (common articles / pronouns)
        if len(w) == 1 and w.isalpha() and w.isupper():
            continue

        # Trailing dot is NOT allowed for dot-acronyms per spec (e.g. 'S.W.A.T.' is disallowed)
        if w.endswith('.'):
            return True

        # Dot-acronym handling: must be Letter(.Letter)* and each part is a single uppercase letter
        if '.' in w:
            parts = w.split('.')
            if any(p == "" for p in parts):
                return True
            if all(len(p) == 1 and p.isalpha() and p.isupper() for p in parts):
                # decide: previously we allowed these if in TOKEN_WHITELIST.
                # Now token whitelist is optional — if token is recognized in TOKEN_WHITELIST, allow.
                joined = ''.join(parts)
                if joined in wl_norm:
                    continue
                # otherwise consider it incorrect (to be strict)
                return True
            else:
                return True

        # No dots: check ALL CAPS allowed only if in TOKEN_WHITELIST (optional)
        if w.isupper():
            if w in wl_norm:
                continue
            else:
                return True

        # Regular word: first must be uppercase, rest must be lowercase
        if not w[0].isupper():
            return True
        if any(c.isupper() for c in w[1:]):
            return True

    return False

def normalize_name(name: str) -> str:
    return ' '.join([w.capitalize() for w in name.split()])

def convert_folder_to_file_prefix(name: str) -> str:
    name = name.strip()
    name = name.replace('-', '')
    name = re.sub(r'\s+', '.', name)
    name = re.sub(r'\.{2,}', '.', name)
    return name


# ======================================================
# VideoFolderCheckerTab - wrapper (single common vertical scroll + mousewheel)
# (unchanged from previous working version)
# ======================================================
class VideoFolderCheckerTab(ttk.Frame):
    def __init__(self, parent, shared_folder_var):
        super().__init__(parent)

        # Use the shared folder var provided by top bar
        self.root_dir = shared_folder_var

        # ---------- Data ----------
        self.mixed_dirs = {}
        self.capitalization_issues = []
        self.invalid_season_dirs = {}
        self.files_issues = {}

        # counters for scanning progress
        self._file_set = set()
        self.total_to_scan = 0
        self.scanned_count = 0

        # flag: UI sections revealed after user presses Scan
        self._ui_revealed = False

        # build UI skeleton (but do not show the big result sections yet)
        self.build_ui()

    # Build UI - create widgets but do NOT pack the result sections until scan starts
    def build_ui(self):
        # NOTE: we create a single outer canvas that will contain all report sections
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # outer canvas + scrollbar (will be gridded on reveal)
        self.outer_canvas = tk.Canvas(self)
        self.outer_v_scroll = ttk.Scrollbar(self, orient="vertical", command=self.outer_canvas.yview)
        self.outer_canvas.configure(yscrollcommand=self.outer_v_scroll.set)

        # inner frame placed inside canvas - all sections will be children of this
        self.inner_frame = ttk.Frame(self.outer_canvas)

        # small status frame (will be placed inside inner_frame)
        self.status_frame = ttk.Frame(self.inner_frame)
        self.status_counts_var = tk.StringVar(value="To scan: 0 | Scanned: 0")
        self.status_label_widget = ttk.Label(self.status_frame, textvariable=self.status_counts_var, font=("Segoe UI", 11, "bold"))
        self.progress = ttk.Progressbar(self.status_frame, orient="horizontal", length=300, mode="determinate")

        # create frames but don't pack them now (they will be packed into inner_frame on reveal)
        self.frame_mixed = ttk.LabelFrame(self.inner_frame, text="Mixed Cyrillic/Latin Show Directories")
        self.frame_cap = ttk.LabelFrame(self.inner_frame, text="Capitalization Issues")
        self.frame_season = ttk.LabelFrame(self.inner_frame, text="Invalid Season Directories")
        self.frame_files = ttk.LabelFrame(self.inner_frame, text="File Issues (per Season / Show root)")

    # reveal UI sections (called when user presses Scan)
    def _reveal_ui(self):
        if self._ui_revealed:
            return
        self._ui_revealed = True

        # grid outer canvas + scrollbar into this frame
        self.outer_canvas.grid(row=0, column=0, sticky="nsew")
        self.outer_v_scroll.grid(row=0, column=1, sticky="ns")

        # create window with inner_frame
        self.outer_window_id = self.outer_canvas.create_window((0, 0), window=self.inner_frame, anchor="nw")

        # place status and report frames inside inner_frame
        self.status_frame.pack(fill="x", padx=10, pady=(6,6))
        self.status_label_widget.pack(side="left", padx=6)
        self.progress.pack(side="left", padx=6)

        self.frame_mixed.pack(fill="x", padx=10, pady=6)
        self.frame_cap.pack(fill="x", padx=10, pady=6)
        self.frame_season.pack(fill="x", padx=10, pady=6)
        self.frame_files.pack(fill="both", expand=True, padx=10, pady=6)

        # configure resizing bindings: update scrollregion after inner frame changes (using after_idle)
        self.inner_frame.bind("<Configure>", lambda e: self.outer_canvas.after_idle(lambda: self.outer_canvas.configure(scrollregion=self.outer_canvas.bbox("all"))))
        self.outer_canvas.bind("<Configure>", lambda e: self.outer_canvas.itemconfigure(self.outer_window_id, width=e.width))

        # bind mousewheel globally for this tab so wheel works even when pointer is over child widgets
        try:
            self.outer_canvas.bind_all("<MouseWheel>", lambda e: self.outer_canvas.yview_scroll(int(-1*(e.delta/120)), "units"))
            # optional linux wheel events
            self.outer_canvas.bind_all("<Button-4>", lambda e: self.outer_canvas.yview_scroll(-1, "units"))
            self.outer_canvas.bind_all("<Button-5>", lambda e: self.outer_canvas.yview_scroll(1, "units"))
        except Exception:
            pass

    # prepare set of all files under root (to count)
    def _prepare_count(self):
        root = self.root_dir.get()
        fs = set()
        for base, _, files in os.walk(root):
            for fname in files:
                fs.add(os.path.join(base, fname))
        self._file_set = fs
        self.total_to_scan = len(self._file_set)
        self.scanned_count = 0
        self.after(0, self._update_scan_status)

    def _mark_file_scanned(self, path):
        if path in self._file_set:
            self._file_set.remove(path)
            self.scanned_count += 1
            self.after(0, self._update_scan_status)

    def _update_scan_status(self):
        self.status_counts_var.set(f"To scan: {self.total_to_scan} | Scanned: {self.scanned_count}")
        self.progress["maximum"] = max(1, self.total_to_scan)
        self.progress["value"] = self.scanned_count

    # external scan called by top bar
    def scan(self, folder=None):
        if folder is not None:
            try:
                self.root_dir.set(folder)
            except Exception:
                pass

        # reveal UI when scan is initiated (so initial screen is empty until user presses Scan)
        self._reveal_ui()

        # prepare counts and then run original scan_root in thread
        threading.Thread(target=self._count_then_scan, daemon=True).start()

    def _count_then_scan(self):
        try:
            self._prepare_count()
        except Exception:
            self._file_set = set()
            self.total_to_scan = 0
            self.scanned_count = 0
            self.after(0, self._update_scan_status)
        self.scan_root()

    # ---------- IMPLEMENTED RULES ----------
    def scan_root(self):
        # Clear previous
        self.mixed_dirs.clear()
        self.capitalization_issues.clear()
        self.invalid_season_dirs.clear()
        self.files_issues.clear()

        root = self.root_dir.get()
        if not os.path.isdir(root):
            return

        # Detect if the user scanned a single-show directory (root itself looks like a show: contains Season X dirs)
        try:
            entries_at_root = list(os.scandir(root))
            has_season_dirs = any(entry.is_dir() and entry.name.startswith('Season ') for entry in entries_at_root)
        except Exception:
            has_season_dirs = False

        # If root is a single show (contains Season N), treat that root as the single show to analyze.
        if has_season_dirs:
            show_entries = [(root, os.path.basename(root))]
            is_single_show_scan = True
        else:
            # normal case: root contains multiple shows as children
            show_entries = [(s.path, s.name) for s in os.scandir(root) if s.is_dir() and not s.name.startswith('.')]
            is_single_show_scan = False

        video_exts = ['mkv','mp4','avi','ts','mov']
        sub_exts = ['srt','sub']

        # iterate shows (either single show or children of root)
        for show_path, show_name in show_entries:
            prefix = convert_folder_to_file_prefix(show_name)

            # --- Mixed Cyrillic/Latin ---
            if contains_mixed_cyrillic_latin(show_name):
                self.mixed_dirs[show_path] = []
                for season in os.scandir(show_path):
                    if season.is_dir():
                        for f in os.scandir(season.path):
                            if f.is_file():
                                self._mark_file_scanned(f.path)
                                self.mixed_dirs[show_path].append(f.path)
                continue

            # --- Capitalization Issues ---
            cap_issue = check_capitalization(show_name)
            if cap_issue:
                self.capitalization_issues.append(show_path)

            # Start collecting problems for this show
            problem_files = {}

            # 1) Any file in show root -> report
            root_files = []
            try:
                for entry in os.scandir(show_path):
                    if entry.is_file():
                        root_files.append(entry.path)
                        self._mark_file_scanned(entry.path)
            except Exception:
                root_files = []
            if root_files:
                problem_files[show_path] = root_files

            # 2) Any directory in root that is NOT 'Season ' -> report
            non_season_dirs = []
            try:
                for entry in os.scandir(show_path):
                    if entry.is_dir() and not entry.name.startswith('Season '):
                        non_season_dirs.append(entry.path)
            except Exception:
                non_season_dirs = []
            if non_season_dirs:
                problem_files.setdefault(show_path, []).extend(non_season_dirs)

            # 3) Inspect each Season folder
            try:
                season_iter = [s for s in os.scandir(show_path) if s.is_dir()]
            except Exception:
                season_iter = []

            for season in season_iter:
                if season.name.startswith('.'):
                    continue
                season_name = season.name
                if season_name == 'Season 0' and show_name != 'Spartacus':
                    self.invalid_season_dirs[season.path] = season_name
                if contains_mixed_cyrillic_latin(season_name) or not season_name.startswith('Season '):
                    self.invalid_season_dirs[season.path] = season_name

                m_season = re.match(r'Season (\d+)', season_name)
                season_num_folder = None
                if m_season:
                    try:
                        season_num_folder = int(m_season.group(1))
                    except Exception:
                        season_num_folder = None

                season_problems = []

                # directories inside season -> report
                try:
                    for entry in os.scandir(season.path):
                        if entry.is_dir():
                            season_problems.append(entry.path)
                except Exception:
                    pass

                # files inside season
                try:
                    for f in os.scandir(season.path):
                        if not f.is_file():
                            continue
                        self._mark_file_scanned(f.path)

                        name = f.name
                        base, ext = os.path.splitext(name)
                        ext = ext[1:].lower()

                        # 3.a) If extension not allowed -> issue
                        if ext not in video_exts + sub_exts:
                            season_problems.append(f.path)
                            continue

                        # 3.b) VIDEO files
                        if ext in video_exts:
                            m = re.search(r'(S\d{2}E\d{2}(?:&E\d{2})?)', base, re.IGNORECASE)
                            if not m:
                                season_problems.append(f.path)
                                continue

                            ep_marker = m.group(1).upper()
                            try:
                                season_num_in_file = int(ep_marker[1:3])
                            except Exception:
                                season_num_in_file = None

                            if season_num_folder is not None and season_num_in_file is not None and season_num_folder != season_num_in_file:
                                season_problems.append(f.path)
                                continue

                            prefix_part = base[:m.start()].rstrip('.')
                            expected_prefix = prefix
                            has_bg_audio = '.bg.audio' in base.lower()
                            suffix = ep_marker
                            if has_bg_audio:
                                suffix = suffix + '.BG.Audio'
                            expected_name = f"{expected_prefix}.{suffix}.{ext}"
                            if name.lower() != expected_name.lower():
                                season_problems.append(f.path)
                                continue

                        # 3.c) SUBTITLES
                        elif ext in sub_exts:
                            if not base.lower().endswith('.bg'):
                                season_problems.append(f.path)
                                continue

                            core_no_bg = base[:-3]
                            m = re.search(r'(S\d{2}E\d{2}(?:&E\d{2})?)', core_no_bg, re.IGNORECASE)
                            if not m:
                                season_problems.append(f.path)
                                continue

                            ep_marker = m.group(1).upper()
                            try:
                                season_num_in_file = int(ep_marker[1:3])
                            except Exception:
                                season_num_in_file = None

                            if season_num_folder is not None and season_num_in_file is not None and season_num_folder != season_num_in_file:
                                season_problems.append(f.path)
                                continue

                            prefix_part = core_no_bg[:m.start()].rstrip('.')
                            expected_prefix = prefix
                            expected_name = f"{expected_prefix}.{ep_marker}.bg.{ext}"
                            if name.lower() != expected_name.lower():
                                season_problems.append(f.path)
                                continue
                except Exception:
                    pass

                if season_problems:
                    problem_files[season.path] = season_problems

            # Decide whether to escalate into files_issues.
            # New behavior (Variant 3): when scanning a single-show folder directly,
            # suppress escalation of show-level capitalization issues into file issues
            # unless there are actual file-level problems present.
            if problem_files:
                if is_single_show_scan and cap_issue:
                    # keep only actual file paths (ignore directories) and only escalate if any file paths remain
                    filtered = {}
                    for k, items in problem_files.items():
                        files_only = []
                        for p in items:
                            try:
                                if os.path.isfile(p):
                                    files_only.append(p)
                            except Exception:
                                # conservative: if we can't tell, treat as file problem
                                files_only.append(p)
                        if files_only:
                            filtered[k] = files_only
                    if filtered:
                        self.files_issues.update(filtered)
                    else:
                        # skip escalation (no file-level issues found)
                        pass
                else:
                    self.files_issues.update(problem_files)

        # done scanning all shows
        self.update_ui()

    # UI update and fixes
    def update_ui(self):
        # Clear all frames' children
        for f in [self.frame_mixed, self.frame_cap, self.frame_season, self.frame_files]:
            for widget in f.winfo_children():
                widget.destroy()

        # --- Mixed Cyrillic/Latin ---
        header_font = ("Segoe UI", 12, "bold")
        hdr = ttk.Label(self.frame_mixed, text="Mixed Cyrillic/Latin Show Directories", font=header_font)
        hdr.pack(fill="x", padx=6, pady=(4,2))
        ttk.Separator(self.frame_mixed, orient="horizontal").pack(fill="x", padx=6, pady=(0,6))

        if not self.mixed_dirs:
            ttk.Label(self.frame_mixed, text="No mixed directories ✅", foreground="green").pack(padx=6, pady=6)
        else:
            for path in self.mixed_dirs:
                frame = ttk.Frame(self.frame_mixed)
                frame.pack(fill="x", pady=2)
                ttk.Label(frame, text=path).pack(side="left", padx=6)
                name_var = tk.StringVar(value=path.split(os.sep)[-1])
                ttk.Entry(frame, textvariable=name_var, width=40).pack(side="left", padx=6)
                ttk.Button(frame, text="Fix Name", command=lambda p=path, v=name_var: self.fix_mixed(p, v)).pack(side="left", padx=6)

        # --- Capitalization Issues ---
        hdr2 = ttk.Label(self.frame_cap, text="Capitalization Issues", font=header_font)
        hdr2.pack(fill="x", padx=6, pady=(4,2))
        ttk.Separator(self.frame_cap, orient="horizontal").pack(fill="x", padx=6, pady=(0,6))

        if not self.capitalization_issues:
            ttk.Label(self.frame_cap, text="No capitalization issues ✅", foreground="green").pack(padx=6, pady=6)
        else:
            for path in self.capitalization_issues:
                frame = ttk.Frame(self.frame_cap)
                frame.pack(fill="x", pady=2)
                ttk.Label(frame, text=path).pack(side="left", padx=6)
                name_var = tk.StringVar(value=path.split(os.sep)[-1])
                ttk.Entry(frame, textvariable=name_var, width=40).pack(side="left", padx=6)
                ttk.Button(frame, text="Fix Name", command=lambda p=path, v=name_var: self.fix_capitalization(p, v)).pack(side="left", padx=6)

        # --- Invalid Season Directories ---
        hdr3 = ttk.Label(self.frame_season, text="Invalid Season Directories", font=header_font)
        hdr3.pack(fill="x", padx=6, pady=(4,2))
        ttk.Separator(self.frame_season, orient="horizontal").pack(fill="x", padx=6, pady=(0,6))

        if not self.invalid_season_dirs:
            ttk.Label(self.frame_season, text="No invalid season directories ✅", foreground="green").pack(padx=6, pady=6)
        else:
            for path, old_name in self.invalid_season_dirs.items():
                frame = ttk.Frame(self.frame_season)
                frame.pack(fill="x", pady=2)
                ttk.Label(frame, text=path).pack(side="left", padx=6)
                name_var = tk.StringVar(value=old_name)
                ttk.Entry(frame, textvariable=name_var, width=30).pack(side="left", padx=6)
                ttk.Button(frame, text="Fix Name", command=lambda p=path, v=name_var: self.fix_season(p, v)).pack(side="left", padx=6)

        # --- File Issues ---
        hdr4 = ttk.Label(self.frame_files, text="File Issues (per Season / Show root)", font=header_font)
        hdr4.pack(fill="x", padx=6, pady=(4,2))
        ttk.Separator(self.frame_files, orient="horizontal").pack(fill="x", padx=6, pady=(0,6))

        if not self.files_issues:
            ttk.Label(self.frame_files, text="No file issues ✅", foreground="green").pack(padx=6, pady=6)
        else:
            for dir_path, items in self.files_issues.items():
                frame = ttk.Frame(self.frame_files)
                frame.pack(fill="x", pady=2)
                ttk.Label(frame, text=dir_path).pack(side="left", padx=6)

                # Fix button само за Season директории
                if os.path.basename(dir_path).startswith('Season'):
                    ttk.Button(frame, text="Fix", command=lambda d=dir_path: self.fix_files(d)).pack(side="left", padx=6)

                subframe = ttk.Frame(self.frame_files)
                subframe.pack(fill="x", padx=20)
                for f in items:
                    ttk.Label(subframe, text=f).pack(anchor="w")

        # IMPORTANT: after updating the inner frame, refresh the canvas scrollregion
        try:
            # ensure update runs after layout is complete
            self.outer_canvas.after_idle(lambda: self.outer_canvas.configure(scrollregion=self.outer_canvas.bbox("all")))
        except Exception:
            pass

    # ---------- Fix Actions ----------
    def fix_mixed(self, path, name_var):
        new_name = normalize_name(name_var.get())
        base = os.path.dirname(path)
        new_path = os.path.join(base, new_name)
        try:
            os.rename(path, new_path)
            self.mixed_dirs.pop(path)
            self.scan_root()
        except Exception as e:
            print(e)

    def fix_capitalization(self, path, name_var):
        new_name = normalize_name(name_var.get())
        base = os.path.dirname(path)
        new_path = os.path.join(base, new_name)
        try:
            os.rename(path, new_path)
            if path in self.capitalization_issues:
                self.capitalization_issues.remove(path)
            self.scan_root()
        except Exception as e:
            print(e)

    def fix_season(self, path, name_var):
        new_name = normalize_name(name_var.get())
        base = os.path.dirname(path)
        new_path = os.path.join(base, new_name)
        try:
            os.rename(path, new_path)
            if path in self.invalid_season_dirs:
                self.invalid_season_dirs.pop(path)
            self.scan_root()
        except Exception as e:
            print(e)

    def fix_files(self, season_dir):
        """
        Rename files inside season_dir to:
         - update season number inside Sxx to match the season folder number
         - normalize names according to expected patterns for video and subtitle files
        """
        video_exts = ['mkv','mp4','avi','ts','mov']
        sub_exts = ['srt','sub']
        show_name = os.path.basename(os.path.dirname(season_dir))
        prefix = convert_folder_to_file_prefix(show_name)

        # determine season number from folder name
        season_num = None
        mseason = re.match(r'Season (\d+)', os.path.basename(season_dir))
        if mseason:
            try:
                season_num = int(mseason.group(1))
            except Exception:
                season_num = None

        for f in os.scandir(season_dir):
            if not f.is_file():
                continue
            name = f.name
            base, ext = os.path.splitext(name)
            ext = ext[1:].lower()

            # For video files: find ep marker, replace season number, preserve E numbers and optional &Ezz
            if ext in video_exts:
                m = re.search(r'(S\d{2}E\d{2}(?:&E\d{2})?)', base, re.IGNORECASE)
                if not m:
                    continue
                ep = m.group(1).upper()
                m2 = re.match(r'S(\d{2})E(\d{2})(?:&E(\d{2}))?', ep, re.IGNORECASE)
                if not m2:
                    continue
                e1 = m2.group(2)
                e2 = m2.group(3)
                new_s_num = season_num if season_num is not None else int(m2.group(1))
                new_s = f"S{new_s_num:02d}"
                if e2:
                    new_ep = f"{new_s}E{e1}&E{e2}"
                else:
                    new_ep = f"{new_s}E{e1}"

                # detect bg.audio tag
                has_bg_audio = '.bg.audio' in base.lower()
                suffix = new_ep
                if has_bg_audio:
                    suffix = suffix + '.BG.Audio'
                new_name = f"{prefix}.{suffix}.{ext}"

            # For subtitle files: accept base ending with .bg; ensure ep marker correct season and build new name
            elif ext in sub_exts:
                core = base
                core_lower = core.lower()
                if core_lower.endswith('.bg'):
                    core_no_bg = core[:-3]
                else:
                    core_no_bg = core

                m = re.search(r'(S\d{2}E\d{2}(?:&E\d{2})?)', core_no_bg, re.IGNORECASE)
                if not m:
                    continue
                ep = m.group(1).upper()
                m2 = re.match(r'S(\d{2})E(\d{2})(?:&E(\d{2}))?', ep, re.IGNORECASE)
                if not m2:
                    continue
                e1 = m2.group(2)
                e2 = m2.group(3)
                new_s_num = season_num if season_num is not None else int(m2.group(1))
                new_s = f"S{new_s_num:02d}"
                if e2:
                    new_ep = f"{new_s}E{e1}&E{e2}"
                else:
                    new_ep = f"{new_s}E{e1}"

                new_name = f"{prefix}.{new_ep}.bg.{ext}"

            else:
                continue

            new_path = os.path.join(season_dir, new_name)
            try:
                if f.path != new_path:
                    os.rename(f.path, new_path)
            except Exception as e:
                print(e)

        self.scan_root()


# ======================================================
# Main App with common top bar (folder / browse / scan)
# ======================================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Combined Tool")
        self.geometry("1000x600+50+20")

        # shared folder var used by both tabs
        self.folder_var = tk.StringVar(value="O:/1")

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Top common bar
        top = ttk.Frame(self)
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=6)
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Folder:").grid(row=0, column=0, sticky="w")
        ttk.Entry(top, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(top, text="Browse", command=self.browse).grid(row=0, column=2, padx=6)
        # Scan now triggers only the active tab's scan
        ttk.Button(top, text="Scan", command=self.scan_active_tab).grid(row=0, column=3, padx=6)

        # Notebook and tabs
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)

        # instantiate tabs using shared folder_var
        self.tab1 = VideoToolTab(self.notebook, self.folder_var)
        self.tab2 = VideoFolderCheckerTab(self.notebook, self.folder_var)

        self.notebook.add(self.tab1, text="Video Tool")
        self.notebook.add(self.tab2, text="Folder Checker")

        self.tabs = [self.tab1, self.tab2]

        # Ensure mousewheel bindings are enabled only for active tab.
        # Bind to Notebook tab change to toggle bindings.
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # enable mousewheel for initial selected tab
        try:
            initial_idx = self.notebook.index(self.notebook.select())
        except Exception:
            initial_idx = 0
        self._apply_mousewheel_for_index(initial_idx)

    def _apply_mousewheel_for_index(self, idx):
        # disable both first
        try:
            self.tab1.disable_mousewheel()
        except Exception:
            pass
        try:
            self.tab2.disable_mousewheel()
        except Exception:
            pass
        # enable selected
        if idx == 0:
            try:
                self.tab1.enable_mousewheel()
            except Exception:
                pass
        elif idx == 1:
            try:
                self.tab2.enable_mousewheel()
            except Exception:
                pass

    def _on_tab_changed(self, event):
        try:
            idx = self.notebook.index(self.notebook.select())
        except Exception:
            idx = 0
        self._apply_mousewheel_for_index(idx)

    def browse(self):
        d = filedialog.askdirectory()
        if d:
            self.folder_var.set(d)

    def scan_active_tab(self):
        folder = self.folder_var.get()
        # find index of selected tab and call its scan method only
        try:
            idx = self.notebook.index(self.notebook.select())
        except Exception:
            idx = 0
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        # call tab.scan(folder) (each tab starts its own worker threads internally)
        tab.scan(folder)


if __name__ == "__main__":
    App().mainloop()
