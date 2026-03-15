import os
import math
import queue
import threading
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    DND_AVAILABLE = True
except Exception:
    DND_AVAILABLE = False


def check_ffmpeg():
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        subprocess.run(["ffprobe", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def get_duration_seconds(path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout.strip()
    try:
        return float(out)
    except Exception:
        return 0.0


def format_duration(seconds):
    seconds = max(0, int(round(seconds)))
    hh = seconds // 3600
    mm = (seconds % 3600) // 60
    ss = seconds % 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


def probe_streams(path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        path,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    types = set()
    for line in proc.stdout.splitlines():
        t = line.strip()
        if t:
            types.add(t)
    return ("video" in types, "audio" in types)


def parse_duration_input(s):
    # allow minutes (e.g., 10 or 2.5) or mm:ss / hh:mm:ss
    s = s.strip()
    if not s:
        return None
    if ":" in s:
        parts = s.split(":")
        if len(parts) not in (2, 3):
            return None
        try:
            nums = [int(p) for p in parts]
        except Exception:
            return None
        if any(n < 0 for n in nums):
            return None
        if len(nums) == 2:
            mm, ss = nums
            return mm * 60 + ss
        hh, mm, ss = nums
        return hh * 3600 + mm * 60 + ss
    try:
        minutes = float(s)
        if minutes <= 0:
            return None
        return int(minutes * 60)
    except Exception:
        return None


def default_extension(ext, has_video, has_audio):
    if ext:
        return ext
    if has_video:
        return ".mp4"
    if has_audio:
        return ".m4a"
    return ".bin"


def shorten(text, limit=2000):
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[-limit:]


def run_ffmpeg_segment(cmd, cancel_event):
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    while True:
        if cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
            return "cancelled", ""
        ret = proc.poll()
        if ret is not None:
            break
        time.sleep(0.2)
    _, stderr = proc.communicate()
    if ret == 0:
        return "ok", ""
    return "error", stderr or ""


def worker_split(input_path, out_dir, seg_seconds, duration, reencode, cancel_event, event_q):
    try:
        has_video, has_audio = probe_streams(input_path)
        if not has_video and not has_audio:
            event_q.put(("error", "No audio/video streams found in the input file."))
            return
        n = math.ceil(duration / seg_seconds)
        base, ext = os.path.splitext(os.path.basename(input_path))
        ext = default_extension(ext, has_video, has_audio)
        for i in range(n):
            if cancel_event.is_set():
                event_q.put(("cancelled", i, n))
                return
            start = i * seg_seconds
            length = min(seg_seconds, max(0, duration - start))
            outname = os.path.join(out_dir, f"{base}_{i+1:03d}{ext}")
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                str(start),
                "-i",
                input_path,
                "-t",
                str(length),
            ]
            if reencode:
                if has_video:
                    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
                    if has_audio:
                        cmd += ["-c:a", "aac", "-b:a", "192k"]
                    else:
                        cmd += ["-an"]
                else:
                    cmd += ["-vn", "-c:a", "aac", "-b:a", "192k"]
            else:
                cmd += ["-c", "copy"]
            cmd += [outname]
            event_q.put(("log", f"Segment {i+1}/{n}: {os.path.basename(outname)}"))
            status, stderr = run_ffmpeg_segment(cmd, cancel_event)
            if status == "cancelled":
                event_q.put(("cancelled", i, n))
                return
            if status == "error":
                msg = "ffmpeg failed on segment {}/{}.".format(i + 1, n)
                event_q.put(("log", msg))
                if stderr:
                    event_q.put(("log", shorten(stderr)))
                event_q.put(("error", msg))
                return
            event_q.put(("prog", i + 1, n, outname))
        event_q.put(("done", n))
    except Exception as e:
        event_q.put(("error", str(e)))


def main():
    root = TkinterDnD.Tk() if DND_AVAILABLE else tk.Tk()
    root.title("Video/Audio Cutter")
    root.resizable(False, False)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    bg = "#f4f7fb"
    card_bg = "#ffffff"
    fg = "#1f2937"
    muted = "#6b7280"
    accent = "#2f6fed"
    accent_hover = "#2456c6"
    header_bg = "#1b3a6b"
    header_fg = "#f8fafc"

    root.configure(bg=bg)

    font_title = ("Segoe UI Semibold", 16)
    font_sub = ("Segoe UI", 10)
    font_body = ("Segoe UI", 10)
    font_mono = ("Consolas", 9)

    style.configure("TFrame", background=bg)
    style.configure("Card.TFrame", background=card_bg)
    style.configure("TLabel", background=bg, foreground=fg, font=font_body)
    style.configure("Card.TLabel", background=card_bg, foreground=fg, font=font_body)
    style.configure("Hint.TLabel", background=card_bg, foreground=muted, font=font_sub)
    style.configure("Title.TLabel", background=bg, foreground=fg, font=font_title)
    style.configure("Subtitle.TLabel", background=bg, foreground=muted, font=font_sub)
    style.configure("TButton", font=font_body, padding=(10, 6))
    style.configure("Accent.TButton", font=font_body, padding=(10, 6), foreground="white", background=accent)
    style.map("Accent.TButton", background=[("active", accent_hover)])
    style.configure("TEntry", padding=4)
    style.configure("Accent.Horizontal.TProgressbar", troughcolor="#e8ecf3", background=accent)

    event_q = queue.Queue()
    cancel_event = threading.Event()

    input_var = tk.StringVar()
    out_var = tk.StringVar()
    len_var = tk.StringVar(value="10")
    reencode_var = tk.BooleanVar(value=False)
    status_var = tk.StringVar(value="Idle")
    info_var = tk.StringVar(value="Duration: --:--:--  |  Segments: --")
    clear_logs_var = tk.BooleanVar(value=True)

    def browse_input():
        path = filedialog.askopenfilename(
            title="Select input file",
            filetypes=[("All files", "*.*")],
        )
        if path:
            input_var.set(path)
            if not out_var.get():
                out_var.set(os.path.dirname(path))

    def browse_output():
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            out_var.set(path)

    def start_split():
        input_path = input_var.get().strip()
        out_dir = out_var.get().strip() or os.path.dirname(input_path)
        seg_seconds = parse_duration_input(len_var.get())
        if not input_path or not os.path.exists(input_path):
            messagebox.showerror("Error", "Please choose a valid input file.")
            return
        if not out_dir:
            messagebox.showerror("Error", "Please choose an output folder.")
            return
        if seg_seconds is None or seg_seconds <= 0:
            messagebox.showerror("Error", "Please enter a valid segment length (minutes or mm:ss).")
            return
        if not check_ffmpeg():
            messagebox.showerror("Error", "ffmpeg/ffprobe not found. Please install ffmpeg and add to PATH.")
            return

        duration = get_duration_seconds(input_path)
        if duration <= 0:
            messagebox.showerror("Error", "Could not determine file duration.")
            return
        total_segments = math.ceil(duration / seg_seconds)
        info_var.set(f"Duration: {format_duration(duration)}  |  Segments: {total_segments}")

        if clear_logs_var.get():
            clear_logs()

        cancel_event.clear()
        set_running(True)
        status_var.set("Processing...")
        progress["value"] = 0
        progress["maximum"] = 1

        t = threading.Thread(
            target=worker_split,
            args=(input_path, out_dir, seg_seconds, duration, reencode_var.get(), cancel_event, event_q),
            daemon=True,
        )
        t.start()
        poll_queue()

    def cancel_split():
        if start_btn["state"] == "disabled":
            cancel_event.set()
            log("Cancel requested. Waiting for current segment to stop...")

    def poll_queue():
        try:
            while True:
                evt = event_q.get_nowait()
                if evt[0] == "prog":
                    _, i, n, outname = evt
                    progress["maximum"] = n
                    progress["value"] = i
                    status_var.set(f"Created: {os.path.basename(outname)} ({i}/{n})")
                elif evt[0] == "done":
                    _, total = evt
                    set_running(False)
                    status_var.set(f"Completed: {total} files")
                    messagebox.showinfo("Done", f"Created {total} files in the output folder.")
                    status_var.set("Ready for next job")
                elif evt[0] == "cancelled":
                    _, done, total = evt
                    set_running(False)
                    status_var.set(f"Cancelled: {done}/{total} completed")
                    messagebox.showinfo("Cancelled", f"Stopped after {done} of {total} segments.")
                    status_var.set("Ready for next job")
                elif evt[0] == "error":
                    _, msg = evt
                    set_running(False)
                    status_var.set(f"Error: {msg}")
                    messagebox.showerror("Error", msg)
                    status_var.set("Ready for next job")
                elif evt[0] == "log":
                    _, msg = evt
                    log(msg)
        except queue.Empty:
            pass
        if start_btn["state"] == "disabled":
            root.after(200, poll_queue)

    def set_running(running):
        state = "disabled" if running else "normal"
        start_btn.config(state=state)
        cancel_btn.config(state="normal" if running else "disabled")
        input_entry.config(state=state)
        output_entry.config(state=state)
        len_entry.config(state=state)
        browse_in_btn.config(state=state)
        browse_out_btn.config(state=state)
        reencode_check.config(state=state)
        reset_btn.config(state=state)
        clear_logs_check.config(state=state)

    def log(msg):
        log_text.config(state="normal")
        log_text.insert("end", msg + "\n")
        log_text.see("end")
        log_text.config(state="disabled")

    def clear_logs():
        log_text.config(state="normal")
        log_text.delete("1.0", "end")
        log_text.config(state="disabled")

    def reset_form():
        if start_btn["state"] == "disabled":
            return
        input_var.set("")
        out_var.set("")
        len_var.set("10")
        reencode_var.set(False)
        info_var.set("Duration: --:--:--  |  Segments: --")
        status_var.set("Idle")
        progress["value"] = 0
        progress["maximum"] = 1
        clear_logs()

    def on_drop(event):
        files = root.tk.splitlist(event.data)
        if not files:
            return
        path = files[0]
        input_var.set(path)
        if not out_var.get():
            out_var.set(os.path.dirname(path))

    main = ttk.Frame(root, padding=16)
    main.grid(row=0, column=0, sticky="nsew")

    header_bg_frame = tk.Frame(main, bg=header_bg, height=56)
    header_bg_frame.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    header_bg_frame.grid_propagate(False)
    header_bg_frame.columnconfigure(0, weight=1)
    tk.Label(
        header_bg_frame,
        text="Video/Audio Cutter",
        bg=header_bg,
        fg=header_fg,
        font=("Segoe UI Semibold", 16),
    ).grid(row=0, column=0, sticky="w", padx=14, pady=(8, 0))
    tk.Label(
        header_bg_frame,
        text="Split any media file into fixed-length segments using ffmpeg",
        bg=header_bg,
        fg="#c7d2fe",
        font=("Segoe UI", 10),
    ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))

    padding = {"padx": 10, "pady": 6}

    source_frame = ttk.Frame(main, style="Card.TFrame")
    source_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
    source_border = tk.LabelFrame(
        source_frame, text="Source", bg=card_bg, fg=fg, bd=1, relief="solid", padx=10, pady=8
    )
    source_border.grid(row=0, column=0, sticky="ew")

    ttk.Label(source_border, text="Input file:", style="Card.TLabel").grid(row=0, column=0, sticky="w", **padding)
    input_entry = ttk.Entry(source_border, textvariable=input_var, width=56)
    input_entry.grid(row=0, column=1, sticky="w", **padding)
    browse_in_btn = ttk.Button(source_border, text="Browse", command=browse_input)
    browse_in_btn.grid(row=0, column=2, sticky="w", **padding)
    ttk.Label(
        source_border,
        text="Tip: drag and drop a file into the input box (optional).",
        style="Hint.TLabel",
    ).grid(row=1, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 4))

    output_frame = ttk.Frame(main, style="Card.TFrame")
    output_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
    output_border = tk.LabelFrame(
        output_frame, text="Output", bg=card_bg, fg=fg, bd=1, relief="solid", padx=10, pady=8
    )
    output_border.grid(row=0, column=0, sticky="ew")

    ttk.Label(output_border, text="Output folder:", style="Card.TLabel").grid(row=0, column=0, sticky="w", **padding)
    output_entry = ttk.Entry(output_border, textvariable=out_var, width=56)
    output_entry.grid(row=0, column=1, sticky="w", **padding)
    browse_out_btn = ttk.Button(output_border, text="Browse", command=browse_output)
    browse_out_btn.grid(row=0, column=2, sticky="w", **padding)

    settings_frame = ttk.Frame(main, style="Card.TFrame")
    settings_frame.grid(row=3, column=0, sticky="ew", pady=(0, 10))
    settings_border = tk.LabelFrame(
        settings_frame, text="Settings", bg=card_bg, fg=fg, bd=1, relief="solid", padx=10, pady=8
    )
    settings_border.grid(row=0, column=0, sticky="ew")

    ttk.Label(settings_border, text="Segment length:", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", **padding
    )
    len_entry = ttk.Entry(settings_border, textvariable=len_var, width=12)
    len_entry.grid(row=0, column=1, sticky="w", **padding)
    ttk.Label(settings_border, text="minutes or mm:ss", style="Hint.TLabel").grid(
        row=0, column=2, sticky="w", padx=6, pady=6
    )

    reencode_check = ttk.Checkbutton(
        settings_border, text="Re-encode (slower, more compatible)", variable=reencode_var
    )
    reencode_check.grid(row=1, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 6))

    info_label = ttk.Label(settings_border, textvariable=info_var, style="Hint.TLabel")
    info_label.grid(row=2, column=1, columnspan=2, sticky="w", padx=10, pady=(0, 6))

    action_row = ttk.Frame(main)
    action_row.grid(row=4, column=0, sticky="w", pady=(0, 10))
    start_btn = ttk.Button(action_row, text="Start", style="Accent.TButton", command=start_split)
    start_btn.grid(row=0, column=0, sticky="w")
    cancel_btn = ttk.Button(action_row, text="Cancel", command=cancel_split, state="disabled")
    cancel_btn.grid(row=0, column=1, sticky="w", padx=(8, 0))
    reset_btn = ttk.Button(action_row, text="Reset", command=reset_form)
    reset_btn.grid(row=0, column=2, sticky="w", padx=(8, 0))
    clear_logs_check = ttk.Checkbutton(action_row, text="Clear logs on start", variable=clear_logs_var)
    clear_logs_check.grid(row=0, column=3, sticky="w", padx=(12, 0))

    status_frame = ttk.Frame(main, style="Card.TFrame")
    status_frame.grid(row=5, column=0, sticky="ew", pady=(0, 10))
    status_border = tk.LabelFrame(
        status_frame, text="Status", bg=card_bg, fg=fg, bd=1, relief="solid", padx=10, pady=8
    )
    status_border.grid(row=0, column=0, sticky="ew")

    ttk.Label(status_border, textvariable=status_var, style="Card.TLabel").grid(
        row=0, column=0, sticky="w", padx=10, pady=(0, 6)
    )
    progress = ttk.Progressbar(
        status_border, orient="horizontal", length=520, mode="determinate", style="Accent.Horizontal.TProgressbar"
    )
    progress.grid(row=1, column=0, sticky="w", padx=10, pady=(0, 4))

    logs_frame = ttk.Frame(main, style="Card.TFrame")
    logs_frame.grid(row=6, column=0, sticky="ew")
    logs_border = tk.LabelFrame(
        logs_frame, text="Logs", bg=card_bg, fg=fg, bd=1, relief="solid", padx=10, pady=8
    )
    logs_border.grid(row=0, column=0, sticky="ew")

    log_text = tk.Text(
        logs_border,
        width=68,
        height=9,
        wrap="word",
        state="disabled",
        bg="#f8fafc",
        fg=fg,
        font=font_mono,
        relief="flat",
    )
    log_scroll = tk.Scrollbar(logs_border, command=log_text.yview)
    log_text.configure(yscrollcommand=log_scroll.set)
    log_text.grid(row=0, column=0, sticky="w")
    log_scroll.grid(row=0, column=1, sticky="ns")

    if DND_AVAILABLE:
        input_entry.drop_target_register(DND_FILES)
        input_entry.dnd_bind("<<Drop>>", on_drop)
        log("Drag and drop enabled.")
    else:
        log("Drag and drop not available. Install tkinterdnd2 to enable it.")

    root.mainloop()


if __name__ == "__main__":
    main()
