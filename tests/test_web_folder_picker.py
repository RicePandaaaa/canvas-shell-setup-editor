"""Tests for the cross-platform native folder picker and its app.py wiring.

The Windows COM test drives the *real* IFileOpenDialog headlessly (it configures
and reads back a folder without ever calling Show), so it only runs on Windows
and never pops a dialog. The rest are cross-platform unit tests that mock the
subprocess / COM / tkinter boundaries so they run anywhere.
"""
import ctypes
import os
import subprocess
import sys
import threading
from unittest import mock

import pytest

from csse.web import app
from csse.web import folder_picker as fp


# ---------------------------------------------------------------------------
# Windows -- real IFileOpenDialog, driven headlessly (no UI shown)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Win32 COM test only runs on Windows")
def test_win32_dialog_configures_and_reads_back_a_folder(tmp_path):
    # The dialog owns CoInitializeEx/CoUninitialize for its own lifetime, so the
    # test must NOT initialize COM itself (that would double-init and unbalance
    # the init/uninit count). _Win32FolderDialog.__enter__ inits, __exit__ uninit.
    #
    # This drives the REAL IFileOpenDialog headlessly (configures a folder and
    # reads it back without ever calling Show), so on Windows it MUST actually
    # pass against real COM -- there is no skip for "COM unavailable" here.
    dlg = fp._Win32FolderDialog(
        ctypes.windll.ole32, ctypes.windll.shell32, ctypes.windll.user32,
        "Test Picker", str(tmp_path),
    )
    with dlg:
        # The invisible owner HWND was created (and will be destroyed on exit).
        assert dlg.owner_hwnd not in (None, 0)

        # SetFolder + GetFolder round-trips back to the same directory.
        assert dlg.get_folder_path() == str(tmp_path)

        # GetResult without Show() must fail cleanly (dialog was never displayed).
        with pytest.raises(fp._PickerUnavailable):
            dlg.get_result_path()

    # After exit the owner window is destroyed, the dialog released, and COM
    # uninitialized by the dialog itself.
    assert dlg.owner_hwnd is None
    assert dlg.dialog is None
    assert dlg._com_initialized is False


# ---------------------------------------------------------------------------
# Windows -- cancel vs. COM failure vs. tkinter fallback (mocked COM)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Win32 COM test only runs on Windows")
def test_win32_cancel_returns_none_without_tkinter_fallback():
    # A user cancelling must return None and must NOT fall back to tkinter.
    with mock.patch.object(app, "_open_folder_dialog_tkinter") as tk_fallback:
        with mock.patch.object(app, "_pick_folder_native", return_value=None):
            result = app._open_folder_dialog()
    assert result is None
    tk_fallback.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 COM test only runs on Windows")
def test_win32_com_failure_falls_back_to_tkinter():
    with mock.patch.object(app, "_open_folder_dialog_tkinter", return_value="/from/tkinter") as tk_fallback:
        with mock.patch.object(app, "_pick_folder_native", side_effect=fp._PickerUnavailable("boom")):
            result = app._open_folder_dialog()
    assert result == "/from/tkinter"
    tk_fallback.assert_called_once()


# ---------------------------------------------------------------------------
# Linux -- zenity / kdialog selection and cancel handling (mocked subprocess)
# ---------------------------------------------------------------------------

def _mock_proc(returncode, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def test_linux_gnome_prefers_zenity_with_trailing_slash(tmp_path, monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd == "zenity")

    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(0, f"{tmp_path}\n")) as run:
        result = fp.pick_folder(initial_dir=str(tmp_path))

    assert result == str(tmp_path)
    args = run.call_args.args[0]
    # zenity opened *inside* the initial dir: trailing slash on --filename is required.
    # The separator is always "/" (POSIX) -- os.sep would be wrong on non-Linux.
    assert f"--filename={tmp_path}/" in args
    assert "--file-selection" in args and "--directory" in args


def test_linux_kde_prefers_kdialog(tmp_path, monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd == "kdialog")

    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(0, f"{tmp_path}\n")) as run:
        result = fp.pick_folder(initial_dir=str(tmp_path))

    assert result == str(tmp_path)
    args = run.call_args.args[0]
    assert args[0] == "kdialog"
    assert "--getexistingdirectory" in args
    assert "--title" in args


def test_linux_zenity_cancel_returns_none_without_fallback(monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd == "zenity")

    # On cancel, pick_folder returns None directly -- it never raises, so the
    # caller (app._open_folder_dialog) never reaches the tkinter fallback.
    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(1)):
        assert fp.pick_folder() is None


def test_linux_zenity_cannot_open_display_falls_back(monkeypatch):
    # A missing display makes zenity exit 1 with "cannot open display" on stderr.
    # That is NOT a user cancel -- it means the zenity backend is unavailable, so
    # pick_folder must try the next backend (kdialog) rather than returning None.
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    # Both zenity and kdialog are on PATH.
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd in ("zenity", "kdialog"))

    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(cmd[0])
        if cmd[0] == "zenity":
            # Exit 1 + "cannot open display" on stderr -> unavailable, not cancel.
            return _mock_proc(1, "", "cannot open display :0")
        # kdialog then succeeds.
        return _mock_proc(0, "/from/kdialog\n")

    with mock.patch.object(fp.subprocess, "run", side_effect=fake_run):
        result = fp.pick_folder()

    assert calls == ["zenity", "kdialog"]  # zenity fell back to kdialog
    assert result == "/from/kdialog"


def test_linux_zenity_gtk_message_on_stderr_is_still_a_cancel(monkeypatch):
    # Harmless "Gtk-Message" warnings on stderr must NOT be mistaken for a missing
    # display: exit 1 with no "cannot open display" is a real user cancel -> None.
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd == "zenity")

    with mock.patch.object(
        fp.subprocess, "run",
        return_value=_mock_proc(1, "", "Gtk-Message: Failed to load module"),
    ):
        assert fp.pick_folder() is None


def test_linux_kdialog_cancel_returns_none_without_fallback(monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: cmd == "kdialog")

    # On cancel, pick_folder returns None directly -- it never raises, so the
    # caller (app._open_folder_dialog) never reaches the tkinter fallback.
    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(1)):
        assert fp.pick_folder() is None


def test_linux_missing_binaries_fall_back_to_tkinter(monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(fp.shutil, "which", lambda cmd: False)  # neither zenity nor kdialog

    # pick_folder itself raises _PickerUnavailable when no backend is available;
    # the app._open_folder_dialog wrapper is what catches it and falls back.
    with pytest.raises(fp._PickerUnavailable):
        fp.pick_folder()

    with mock.patch.object(app, "_open_folder_dialog_tkinter", return_value="/tk") as tk_fallback:
        assert app._open_folder_dialog() == "/tk"
    tk_fallback.assert_called_once()


# ---------------------------------------------------------------------------
# macOS -- osascript arg passing, cancel handling, trailing-slash stripping
# ---------------------------------------------------------------------------

def test_macos_osascript_passes_args_via_argv(tmp_path, monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.sys, "argv", ["python"])
    captured = {}
    expected = str(tmp_path)

    def fake_run(cmd, *a, **k):
        captured["cmd"] = cmd
        return _mock_proc(0, f"{expected}\n")

    with mock.patch.object(fp.subprocess, "run", side_effect=fake_run):
        result = fp.pick_folder(title="Pick one", initial_dir=tmp_path)

    assert result == expected  # trailing slash stripped cleanly
    cmd = captured["cmd"]
    assert cmd[0] == "osascript"
    # Title and initial dir go in as argv, NOT interpolated into the script text.
    assert "Pick one" in cmd
    assert expected in cmd
    assert "on run argv" in cmd[2]


def test_macos_osascript_cancel_returns_none_without_fallback(monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.sys, "argv", ["python"])

    # On cancel, pick_folder returns None directly -- it never raises, so the
    # caller (app._open_folder_dialog) never reaches the tkinter fallback.
    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(1, "", "User canceled. (-128)")):
        assert fp.pick_folder() is None


def test_macos_osascript_failure_raises_unavailable(monkeypatch):
    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.sys, "argv", ["python"])

    with mock.patch.object(fp.subprocess, "run", return_value=_mock_proc(1, "", "some other error")):
        with pytest.raises(fp._PickerUnavailable):
            fp.pick_folder()


# ---------------------------------------------------------------------------
# app.py HTTP wiring -- /pick parsing, and concurrent-request lock behavior
# ---------------------------------------------------------------------------

def test_pick_folder_passes_initial_dir_through_queue():
    # Simulate the main-thread loop: drain the request queue, "open" the dialog,
    # and publish the result back -- proving initial_dir flows through the queue.
    captured = {}

    def fake_open(initial_dir):
        captured["initial_dir"] = initial_dir
        return "/chosen"

    def consume():
        initial_dir = app._dialog_request.get()
        app._dialog_result.put(fake_open(initial_dir))

    consumer = threading.Thread(target=consume, daemon=True)
    consumer.start()

    result = app.pick_folder(initial_dir="/start/here")
    consumer.join(timeout=2.0)

    assert result == "/chosen"
    assert captured["initial_dir"] == "/start/here"


def test_http_pick_parses_initial_query_param():
    captured = {}

    def fake_pick(initial_dir):
        captured["initial_dir"] = initial_dir
        return "/picked/path"

    with mock.patch.object(app, "pick_folder", side_effect=fake_pick):
        handler = app._Handler.__new__(app._Handler)
        body = None

        def fake_send_response(code):
            handler._code = code

        def fake_send_header(k, v):
            pass

        def fake_end_headers():
            pass

        def fake_write(b):
            nonlocal body
            body = b

        handler.send_response = fake_send_response
        handler.send_header = fake_send_header
        handler.end_headers = fake_end_headers
        handler.wfile = mock.Mock()
        handler.wfile.write = fake_write
        handler.path = "/pick?initial=%2Fstart%2Fhere"

        handler.do_GET()

    assert captured["initial_dir"] == "/start/here"
    assert b'{"path": "/picked/path"}' == body


def test_http_pick_parses_nonexistent_initial_and_url_encoded_special_chars():
    # A non-existent initial path is passed through as-is (the picker resolves it
    # itself and ignores it if invalid); URL-encoded spaces/special chars must be
    # decoded correctly by the handler.
    captured = {}

    def fake_pick(initial_dir):
        captured["initial_dir"] = initial_dir
        return None  # no folder chosen

    with mock.patch.object(app, "pick_folder", side_effect=fake_pick):
        handler = app._Handler.__new__(app._Handler)
        body = None

        def fake_send_response(code):
            handler._code = code

        def fake_send_header(k, v):
            pass

        def fake_end_headers():
            pass

        def fake_write(b):
            nonlocal body
            body = b

        handler.send_response = fake_send_response
        handler.send_header = fake_send_header
        handler.end_headers = fake_end_headers
        handler.wfile = mock.Mock()
        handler.wfile.write = fake_write
        # "/My Folder/does not exist" with a literal & and ? in the query value.
        handler.path = "/pick?initial=%2FMy%20Folder%2Fdoes%20not%20exist%3Fa%3Db%26c%3Dd"

        handler.do_GET()

    assert captured["initial_dir"] == "/My Folder/does not exist?a=b&c=d"
    assert b'{"path": null}' == body


def test_pick_folder_releases_lock_after_success():
    # The happy path: a queued dialog returns a result, and the _dialog_lock must
    # be released afterwards so a subsequent request can proceed (non-blocking
    # acquire must succeed).
    def fake_open(initial_dir):
        return "/chosen"

    def consume():
        initial_dir = app._dialog_request.get()
        app._dialog_result.put(fake_open(initial_dir))

    consumer = threading.Thread(target=consume, daemon=True)
    consumer.start()

    result = app.pick_folder(initial_dir="/start/here")
    consumer.join(timeout=2.0)

    assert result == "/chosen"

    # The lock was released by pick_folder's finally block -- a fresh non-blocking
    # acquire must succeed, proving no deadlock/leak for the next request.
    assert app._dialog_lock.acquire(blocking=False)
    app._dialog_lock.release()


def test_http_pick_concurrent_request_while_lock_held_returns_null():
    # Hold the dialog lock, then a /pick request must return null immediately.
    app._dialog_lock.acquire(blocking=False)
    try:
        handler = app._Handler.__new__(app._Handler)
        body = None

        def fake_send_response(code):
            handler._code = code

        def fake_send_header(k, v):
            pass

        def fake_end_headers():
            pass

        def fake_write(b):
            nonlocal body
            body = b

        handler.send_response = fake_send_response
        handler.send_header = fake_send_header
        handler.end_headers = fake_end_headers
        handler.wfile = mock.Mock()
        handler.wfile.write = fake_write
        handler.path = "/pick"

        # Should not block: the lock is held, so pick_folder returns None at once.
        done = threading.Event()

        def run():
            handler.do_GET()
            done.set()

        t = threading.Thread(target=run)
        t.start()
        assert done.wait(timeout=2.0), "do_GET blocked instead of returning immediately"
        t.join(timeout=2.0)
        assert b'{"path": null}' == body
    finally:
        app._dialog_lock.release()