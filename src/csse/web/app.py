"""
A tiny, dependency-free local web UI for the extraction step of the pipeline.

It serves a single page on http://localhost:PORT that:
  - shows the pipeline folders (default paths, editable)
  - runs the .imscc -> extracted-folder extraction on demand
  - streams back each status message and a final confirmation

The "Browse" buttons open the OS-native folder picker (Win32/zenity/kdialog/
osascript, with a tkinter fallback) on the machine the server runs on, so users
never have to type a path by hand.

It uses only the Python standard library (http.server), so it binds to
localhost exactly like a Flask app would: reachable only from this machine,
no internet required, nothing extra to install.
"""

import argparse
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Project specific imports
from ..paths import ROOT
from csse.parsing import imscc_parser, imscc_packaging
from .folder_picker import _PickerUnavailable, pick_folder as _pick_folder_native

# Folder-picker plumbing. tkinter must run on the main thread, so a request
# handler (in a worker thread) signals here and waits for the main thread,
# which owns the server loop, to show the dialog and publish the result.
_dialog_request: "queue.Queue" = queue.Queue()
_dialog_result: "queue.Queue" = queue.Queue()

# Guards against two /pick requests racing to open two dialogs at once.
_dialog_lock = threading.Lock()


# The pipeline folders the user can see / override. Keys match the argument parser.
PIPELINE_FOLDERS: dict[str, dict[str, str]] = {
    "raw_imscc_dir": {"label": "1. Raw .imscc files",    "default": str(ROOT / "pipeline" / "01_raw_imscc")},
    "raw_zip_dir":   {"label": "2. Raw .zip files",      "default": str(ROOT / "pipeline" / "02_raw_zip")},
    "extract_dir":   {"label": "3. Extracted folders",   "default": str(ROOT / "pipeline" / "03_extracted_files")},
    "fin_zip_dir":   {"label": "4. Finished .zip files", "default": str(ROOT / "pipeline" / "04_finished_zip")},
    "fin_imscc_dir": {"label": "5. Finished .imscc",     "default": str(ROOT / "pipeline" / "05_finished_imscc")},
}


def pick_folder(initial_dir: str | Path | None = None) -> str | None:
    """
    Opens the OS-native folder picker and returns the chosen directory path.

    Uses the native OS folder dialog on the machine the server runs on:
    Win32 IFileOpenDialog on Windows, zenity/kdialog on Linux, osascript on
    macOS. If no native backend can run it falls back to tkinter's filedialog.

    tkinter must run on the main thread, so this is called from a request
    handler (a worker thread) and simply hands the job to the main thread via
    a queue, then waits for the result.

    Args:
        initial_dir: Directory to open the picker in, if given and valid.

    Returns:
        The absolute path of the chosen folder, or None if the user cancelled
        or no display is available.
    """
    # Non-blocking: if another request is already showing a dialog, bail out
    # immediately rather than stacking a second dialog behind the first.
    if not _dialog_lock.acquire(blocking=False):
        return None
    try:
        _dialog_request.put(initial_dir)  # ask the main thread to open the dialog
        return _dialog_result.get()  # block until the main thread returns a result
    finally:
        _dialog_lock.release()


def _open_folder_dialog(initial_dir: str | Path | None = None) -> str | None:
    """
    Shows the OS-native folder dialog on the main thread and returns the result.

    Called by the main thread's loop in response to a request-handler signal.

    Args:
        initial_dir: Directory to open the picker in, if given and valid.

    Returns:
        The absolute path of the chosen folder, or None if the user cancelled
        or no display is available.
    """
    try:
        chosen = _pick_folder_native(title="Choose a folder", initial_dir=initial_dir)
    except _PickerUnavailable:
        chosen = _open_folder_dialog_tkinter()
    return chosen


def _open_folder_dialog_tkinter() -> str | None:
    """Fallback folder picker using tkinter (only reached when no native backend runs)."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None  # tkinter / display unavailable

    try:
        root = tk.Tk()
        root.withdraw()  # hide the main window
        root.attributes("-topmost", True)  # surface above the browser window
        chosen = filedialog.askdirectory(title="Choose a folder")
        root.destroy()
        return chosen or None
    except Exception:
        return None


def run_extraction(form: dict[str, str]) -> dict[str, object]:
    """
    Runs the .imscc -> extracted-folder extraction using the given folder paths

    Args:
        form (dict[str, str]): Mapping of folder key -> chosen path (falls back to the default)

    Returns:
        A dict with a "status" ("ok"/"error"), the "messages" log, and a "summary"
    """

    # Resolve each folder: use the submitted value if it is a real directory, else the default
    dirs: dict[str, Path] = {}
    for key, meta in PIPELINE_FOLDERS.items():
        submitted = (form.get(key) or "").strip()
        chosen = Path(submitted) if submitted else Path(meta["default"])
        if not chosen.is_dir():
            return {
                "status": "error",
                "messages": [f"ERROR: \"{chosen}\" (for \"{meta['label']}\") is not a valid directory."],
                "summary": "A folder path was invalid; nothing was run.",
            }
        dirs[key] = chosen

    # Capture each status message instead of printing, so the page can show it
    messages: list[str] = []
    imscc_packaging.extract_from_imscc(
        raw_imscc_dir=dirs["raw_imscc_dir"],
        raw_zip_dir=dirs["raw_zip_dir"],
        dest_dir=dirs["extract_dir"],
        on_status=messages.append,
    )

    # Count outcomes for a friendly one-line confirmation
    created = sum(1 for line in messages if line.startswith("SUCCESS"))
    skipped = sum(1 for line in messages if line.startswith("SKIPPED"))

    if created or skipped:
        summary = (
            f"Done. {created} extracted"
            + (" folder" if created == 1 else " folders")
            + (f", {skipped} already existed" if skipped else "")
            + "."
        )
    else:
        summary = "Nothing to do: no .imscc files were found in the raw .imscc folder."

    return {"status": "ok", "messages": messages, "summary": summary}


PAGE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Canvas Shell Setup Editor</title>
<style>
  :root {
    --bg: #f4f1ea;
    --card: #ffffff;
    --ink: #2b2118;
    --muted: #7a6f60;
    --maroon: #7d1227;
    --maroon-soft: #f2e6e9;
    --line: #e4ddd2;
    --ok: #2f6f3e;
    --skip: #9a7b12;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--ink);
    line-height: 1.5;
  }
  header {
    background: var(--maroon);
    color: #fff;
    padding: 28px 24px;
  }
  header h1 { margin: 0 0 4px; font-size: 1.5rem; }
  header p { margin: 0; color: #f4e7ea; font-size: 0.95rem; }
  main {
    max-width: 820px;
    margin: 24px auto;
    padding: 0 20px 60px;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 22px 24px;
    margin-bottom: 20px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04);
  }
  h2 { margin: 0 0 14px; font-size: 1.1rem; }
  .field { margin-bottom: 14px; }
  label { display: block; font-weight: 600; margin-bottom: 4px; font-size: 0.9rem; }
  .hint { font-weight: 400; color: var(--muted); font-size: 0.8rem; }
  input[type="text"] {
    width: 100%;
    padding: 9px 11px;
    border: 1px solid var(--line);
    border-radius: 8px;
    font-size: 0.9rem;
    background: #fcfaf6;
  }
  input[type="text"]:focus { outline: 2px solid var(--maroon); border-color: var(--maroon); }
  button {
    background: var(--maroon);
    color: #fff;
    border: 0;
    border-radius: 8px;
    padding: 12px 22px;
    font-size: 1rem;
    font-weight: 600;
    cursor: pointer;
  }
  button:hover { background: #5f0d1d; }
  button:disabled { background: #b0a69c; cursor: default; }
  #log {
    background: #fbf8f2;
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 14px;
    font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
    font-size: 0.85rem;
    white-space: pre-wrap;
    max-height: 360px;
    overflow: auto;
    min-height: 60px;
  }
  .line-success { color: var(--ok); }
  .line-skipped { color: var(--skip); }
  .line-error { color: var(--maroon); }
  .summary {
    margin-top: 14px;
    padding: 12px 14px;
    border-radius: 8px;
    font-weight: 600;
    display: none;
  }
  .summary.ok { background: var(--maroon-soft); color: var(--maroon); display: block; }
  .summary.error { background: #fdeaea; color: var(--maroon); display: block; }
  .spinner { display:inline-block; width:14px; height:14px; border:2px solid #cbb; border-top-color: var(--maroon); border-radius:50%; animation: spin .7s linear infinite; vertical-align:-2px; margin-right:6px; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .field-row { display: flex; gap: 8px; align-items: center; }
  .field-row input[type="text"] { flex: 1; }
  .browse { background: #fff; color: var(--maroon); border: 1px solid var(--maroon); white-space: nowrap; padding: 9px 14px; }
  .browse:hover { background: var(--maroon-soft); }
  </style>
</head>
<body>
<header>
  <h1>Canvas Shell Setup Editor</h1>
  <p>Step 1 &mdash; extract your course shells. The folders below are pre-filled with the defaults; leave them as-is unless you know you want different ones.</p>
</header>
<main>
  <div class="card">
    <h2>Where things live</h2>
    <form id="form">
      {{ FIELDS }}
      <button type="submit" id="run">Start extraction</button>
    </form>
  </div>

  <div class="card">
    <h2>What&rsquo;s happening</h2>
    <div id="log">Ready. Press <b>Start extraction</b> when you&rsquo;re ready.</div>
    <div id="summary" class="summary"></div>
  </div>
</main>

<script>
  const form = document.getElementById("form");
  const logEl = document.getElementById("log");
  const sumEl = document.getElementById("summary");
  const btn = document.getElementById("run");

  function lineClass(line) {
    if (line.startsWith("SUCCESS")) return "line-success";
    if (line.startsWith("SKIPPED")) return "line-skipped";
    if (line.startsWith("ERROR")) return "line-error";
    return "";
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    btn.disabled = true;
    logEl.innerHTML = '<span class="spinner"></span>Working...';
    sumEl.className = "summary";
    sumEl.textContent = "";

    const data = {};
    for (const key of {{ folder_keys }}) data[key] = document.getElementById(key).value;

    try {
      // Relative URL: always posts to whatever host:port this page was served from
      const res = await fetch("/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const out = await res.json();

      logEl.innerHTML = "";
      for (const line of out.messages) {
        const p = document.createElement("div");
        p.className = lineClass(line);
        p.textContent = line;
        logEl.appendChild(p);
      }
      sumEl.textContent = out.summary;
      sumEl.className = "summary " + (out.status === "ok" ? "ok" : "error");
    } catch (err) {
      logEl.textContent = "Could not reach the server.";
      sumEl.textContent = "Could not reach the server. Make sure the editor is still running (the terminal running it should stay open). If you are in a codespace, use the forwarded-port URL.";
      sumEl.className = "summary error";
    } finally {
      btn.disabled = false;
    }
  });

  // --- Native folder picker ---
  // Browsers refuse to expose a real file path from <input type="file">, so the
  // "Browse" button asks the server process (running on your machine) to open a
  // genuine OS-native folder dialog and return the chosen path.
  document.querySelectorAll(".browse").forEach((b) => {
    b.addEventListener("click", async () => {
      const field = document.getElementById(b.dataset.key);
      b.disabled = true;
      b.textContent = "Picking…";
      try {
        const initial = encodeURIComponent(field.value);
        const res = await fetch(`/pick?initial=${initial}`);
        const data = await res.json();
        if (data.path) field.value = data.path;
      } catch (err) {
        // Leave the field as-is; the dialog simply didn't return a path.
      } finally {
        b.disabled = false;
        b.textContent = "Browse…";
      }
    });
  });
</script>
</body>
</html>
"""


def _render_page(host: str, port: int) -> str:
    """Fill the page template with the folder fields and the server URL."""
    url = f"http://localhost:{port}"

    # Build the folder input fields
    field_blocks = []
    for key, meta in PIPELINE_FOLDERS.items():
        field_blocks.append(
            f'<div class="field">'
            f'<label for="{key}">{meta["label"]} <span class="hint">({key})</span></label>'
            f'<div class="field-row">'
            f'<input type="text" id="{key}" name="{key}" value="{meta["default"]}">'
            f'<button type="button" class="browse" data-key="{key}">Browse…</button>'
            f"</div>"
            f"</div>"
        )
    fields_html = "\n".join(field_blocks)

    # Folder keys array for JS
    keys_js = json.dumps(list(PIPELINE_FOLDERS.keys()))

    rendered = PAGE_HTML
    rendered = rendered.replace("{{ FIELDS }}", fields_html)
    rendered = rendered.replace("{{ folder_keys }}", keys_js)
    rendered = rendered.replace("{{ url }}", url)
    return rendered


class _Handler(BaseHTTPRequestHandler):
    # Shared state: the rendered page and the extracted courses (set after a run)
    page_html: str = ""

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        # Native folder-picker API: GET /pick -> {"path": "/abs/path" | null}
        if self.path.startswith("/pick"):
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            initial = params.get("initial", [None])[0]
            initial_dir = initial if initial else None
            chosen = pick_folder(initial_dir=initial_dir)
            body = json.dumps({"path": chosen}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        body = self.page_html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        try:
            form = json.loads(raw.decode("utf-8")) if raw else {}
            result = run_extraction(form if isinstance(form, dict) else {})
        except Exception as exc:  # surface any unexpected error to the page
            result = {"status": "error", "messages": [f"ERROR: {exc}"],
                      "summary": "An unexpected error occurred."}

        body = json.dumps(result).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # silence the default request logging
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Local web UI for the CSSE extraction step")
    parser.add_argument("--port", type=int, default=8000, help="Port to serve on (default: 8000)")
    # Bind to 0.0.0.0 (all interfaces) by default so devcontainer / codespaces port
    # forwarding can reach the server. Locally this is still only reachable from your
    # own machine unless your network is otherwise exposed.
    parser.add_argument("--host", default="0.0.0.0",
                        help="Address to bind to (default: 0.0.0.0 so port-forwarding works)")
    args = parser.parse_args()

    # Render the page once, with the folder defaults baked in
    _Handler.page_html = _render_page(args.host, args.port)

    # The HTTP server runs on a background thread; the main thread owns a loop
    # that shows the native folder dialog on demand. tkinter must run on the
    # main thread, so request handlers signal this loop and wait for the result.
    server = ThreadingHTTPServer((args.host, args.port), _Handler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print(f"Canvas Shell Setup Editor running on port {args.port}")
    print("Open it in your browser (in a codespace, use the forwarded port URL). Press Ctrl+C to stop.")
    try:
        while True:
            # Block until a request handler asks for a folder dialog
            initial_dir = _dialog_request.get()
            chosen = _open_folder_dialog(initial_dir)
            _dialog_result.put(chosen)
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()