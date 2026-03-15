# Video and Audio Cutter (Minimal)

Simple desktop tool to split video/audio files into fixed-length segments using `ffmpeg`.

Prerequisites

- Install `ffmpeg` and `ffprobe` and add them to your PATH.
- Python 3.8+ (uses built-in Tkinter; no extra Python deps).

Quick start

1. (Optional) Create/activate a virtual environment, then:

```powershell
python -m pip install -r requirements.txt
```

2. Run the app:

```powershell
python app.py
```

Usage

- Choose an input file, choose (or leave) output folder, set segment length (minutes or mm:ss), click Start.
- The app will create files named `originalname_001.ext`, `originalname_002.ext`, ...
- Check "Re-encode" for better compatibility (slower).
- Use "Cancel" to stop after the current segment finishes.
- Logs show progress and errors.

Optional drag and drop

- Install drag-and-drop support:

```powershell
python -m pip install tkinterdnd2
```

- Then you can drag a file onto the input field.

Notes

- The tool uses `-c copy` by default to avoid re-encoding; this is fast but may fail for some container/codec combinations. Re-encoding is slower but more compatible.
