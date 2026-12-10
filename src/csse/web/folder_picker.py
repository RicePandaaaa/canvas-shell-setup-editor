"""
Cross-platform, dependency-free native folder picker.

``pick_folder`` opens the OS-native "choose a folder" dialog:

  - Windows: the Win32 ``IFileOpenDialog`` COM interface (via ``ctypes``),
    the same dialog Explorer uses, sharp on high-DPI displays.
  - Linux:   ``zenity`` or ``kdialog`` depending on the desktop environment.
  - macOS:   ``osascript`` driving AppleScript's ``choose folder``.

If no native backend can run it raises ``_PickerUnavailable`` so the caller can
fall back to tkinter. A user cancelling a native dialog returns ``None`` and is
*never* treated as a failure to fall back on.

Standard library only -- see the project's ``pyproject.toml`` (``dependencies = []``).
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path


class _GUID(ctypes.Structure):
    """A GUID matching the C ``GUID`` layout.

    ``ctypes.GUID`` only exists in Python 3.13+, but this project supports 3.12,
    so we define the 16-byte layout ourselves (used for the COM CLSIDs/IIDs).
    """

    _fields_ = [("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def from_string(cls, s: str) -> "_GUID":
        s = s.strip("{}")
        d1, d2, d3, d4, d5 = s.split("-")
        d4_bytes = bytes.fromhex(d4 + d5)
        return cls(int(d1, 16), int(d2, 16), int(d3, 16), (ctypes.c_ubyte * 8)(*d4_bytes))


class _PickerUnavailable(Exception):
    """Raised when a native OS backend cannot run (binary missing, COM init failed).

    Distinct from a user cancelling: a cancel returns ``None`` and must never be
    turned into this, so the caller does not fall back to tkinter after a real
    dialog was already shown.
    """


def pick_folder(title: str = "Choose a folder", initial_dir: str | Path | None = None) -> str | None:
    """Open the OS-native folder picker and return the chosen directory path.

    Args:
        title: Prompt shown in the dialog title.
        initial_dir: Directory to open the picker in, if given and valid.

    Returns:
        The absolute path of the chosen folder, or ``None`` if the user
        cancelled or no display is available.

    Raises:
        _PickerUnavailable: If no native backend can run (caller may fall back).
    """
    if sys.platform == "win32":
        return _pick_folder_win32(title, initial_dir)
    if sys.platform == "darwin":
        return _pick_folder_macos(title, initial_dir)
    return _pick_folder_linux(title, initial_dir)


def _resolve_initial_dir(initial_dir: str | Path | None) -> str | None:
    """Return an existing absolute directory for ``initial_dir`` (or its parent for a file)."""
    if not initial_dir:
        return None
    p = Path(initial_dir)
    try:
        if p.is_dir():
            return str(p.resolve())
        if p.is_file():
            return str(p.parent.resolve())
    except OSError:
        return None
    return None


# ---------------------------------------------------------------------------
# Windows -- native Win32 IFileOpenDialog via ctypes (no third-party deps)
# ---------------------------------------------------------------------------

# COM CLSIDs / IIDs (verified against shobjidl.h).
_CLSID_FILE_OPEN_DIALOG = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
_IID_I_FILE_OPEN_DIALOG = "{D57C7288-D4AD-4768-BE02-9D969532D960}"
_IID_I_SHELL_ITEM = "{43826D1E-E718-42EE-BC55-A1E261C37BFE}"

# IFileOpenDialog vtable slot indices (IUnknown 0-2, IModalWindow 3, IFileDialog 4-26,
# then IFileOpenDialog's own slots). Verified against the Windows SDK shobjidl_core.h.
_VT_SHOW = 3
_VT_SET_TITLE = 17
_VT_SET_OPTIONS = 9
_VT_GET_OPTIONS = 10
_VT_SET_FOLDER = 12
_VT_GET_FOLDER = 13
_VT_GET_RESULT = 20

# IShellItem::GetDisplayName selector for a filesystem path.
_SIGDN_FILESYSTEM_PATH = 0x80058000

# IFileDialog options: folders only, real filesystem paths, must already exist.
_FOS_PICK_FOLDERS = 0x00000020
_FOS_FORCE_FILESYSTEM = 0x00000040
_FOS_PATH_MUST_EXIST = 0x00000800

# HRESULT codes.
_S_OK = 0
_S_FALSE = 1
_RPC_E_CHANGED_MODE = -2147417850     # 0x80010106: COM already inited in another mode
_HRESULT_FROM_WIN32_ERROR_CANCELLED = -2147023673  # 0x800704C7: user cancelled


class _ComObject(ctypes.Structure):
    """Opaque COM object: its first (only) field is a pointer to the vtable."""

    _fields_ = [("lpVtbl", ctypes.c_void_p)]


def _com_call(this, index, restype, argtypes, *args):
    """Call vtable slot ``index`` of COM object ``this`` (a POINTER(_ComObject))."""
    vtable = ctypes.cast(this.contents.lpVtbl, ctypes.POINTER(ctypes.c_void_p * 256))
    func = ctypes.WINFUNCTYPE(restype, *argtypes)(vtable.contents[index])
    return func(*args)


class _Win32FolderDialog:
    """Owns a configured IFileOpenDialog, an invisible owner HWND, and COM init.

    Construction and configuration happens in ``__enter__`` (which initializes
    COM); nothing shows any UI until :meth:`show` is called, so a headless test
    can drive SetFolder / GetFolder / GetResult without ever displaying a dialog.
    ``__exit__`` releases the folder item, destroys the owner window, releases
    the dialog, and uninitializes COM -- but only if this dialog initialized it
    (never when COM was already inited in another mode by someone else).
    """

    def __init__(self, ole32, shell32, user32, title, initial_dir):
        self._ole32 = ole32
        self._shell32 = shell32
        self._user32 = user32
        self._title = title
        self._initial_dir = _resolve_initial_dir(initial_dir)
        self.dialog: "ctypes.POINTER(_ComObject) | None" = None
        self.owner_hwnd = None
        self._folder_item = None
        self._com_initialized = False

    def __enter__(self):
        self._init_com()
        self._create()
        return self

    def __exit__(self, *exc):
        self._release()
        self._uninit_com()
        return False

    def _init_com(self):
        """Initialize COM for this dialog's lifetime (apartment-threaded)."""
        self._ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self._ole32.CoInitializeEx.restype = ctypes.c_long
        # COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE.
        hr = self._ole32.CoInitializeEx(None, 0x2 | 0x4)
        if hr == _RPC_E_CHANGED_MODE:
            self._com_initialized = False  # COM already inited elsewhere: must NOT uninit.
        elif hr in (_S_OK, _S_FALSE):
            self._com_initialized = True
        else:
            raise _PickerUnavailable(f"CoInitializeEx failed (hr={hr:#x})")

    def _uninit_com(self):
        """Uninitialize COM, but only if _init_com succeeded in owning it."""
        if self._com_initialized:
            self._ole32.CoUninitialize()
            self._com_initialized = False

    def _create(self):
        clsid = _GUID.from_string(_CLSID_FILE_OPEN_DIALOG)
        iid_dialog = _GUID.from_string(_IID_I_FILE_OPEN_DIALOG)

        dialog = ctypes.POINTER(_ComObject)()
        hr = self._ole32.CoCreateInstance(
            ctypes.byref(clsid), None, 0x1, ctypes.byref(iid_dialog), ctypes.byref(dialog)
        )
        if hr != _S_OK:
            raise _PickerUnavailable(f"CoCreateInstance(IFileOpenDialog) failed (hr={hr:#x})")
        self.dialog = dialog

        # Preserve any options already set, then force folder-picking semantics.
        current = ctypes.c_ulong(0)
        _com_call(self.dialog, _VT_GET_OPTIONS, ctypes.c_long,
                  [ctypes.POINTER(_ComObject), ctypes.POINTER(ctypes.c_ulong)], self.dialog, ctypes.byref(current))
        flags = current.value | _FOS_PICK_FOLDERS | _FOS_FORCE_FILESYSTEM | _FOS_PATH_MUST_EXIST
        _com_call(self.dialog, _VT_SET_OPTIONS, ctypes.c_long,
                  [ctypes.POINTER(_ComObject), ctypes.c_ulong], self.dialog, flags)

        _com_call(self.dialog, _VT_SET_TITLE, ctypes.c_long,
                  [ctypes.POINTER(_ComObject), ctypes.c_wchar_p], self.dialog, self._title)

        # Invisible WS_EX_TOPMOST owner window so the dialog grabs foreground focus
        # instead of hiding behind the browser. Never shown with ShowWindow.
        self.owner_hwnd = self._user32.CreateWindowExW(
            0x00000008, "STATIC", "", 0, 0, 0, 0, 0, None, None, None, None
        )

        if self._initial_dir is not None:
            iid_item = _GUID.from_string(_IID_I_SHELL_ITEM)
            folder_item = ctypes.POINTER(_ComObject)()
            hr = self._shell32.SHCreateItemFromParsingName(
                self._initial_dir, None, ctypes.byref(iid_item), ctypes.byref(folder_item)
            )
            if hr == _S_OK:
                _com_call(self.dialog, _VT_SET_FOLDER, ctypes.c_long,
                          [ctypes.POINTER(_ComObject), ctypes.POINTER(_ComObject)], self.dialog, folder_item)
                self._folder_item = folder_item

    def _read_item_path(self, item):
        """Return the filesystem path of an IShellItem, or None."""
        path_ptr = ctypes.c_wchar_p()
        hr = _com_call(
            item, 5, ctypes.c_long,
            [ctypes.POINTER(_ComObject), ctypes.c_ulong, ctypes.POINTER(ctypes.c_wchar_p)],
            item, _SIGDN_FILESYSTEM_PATH, ctypes.byref(path_ptr),
        )
        if hr != _S_OK or not path_ptr.value:
            return None
        try:
            return path_ptr.value
        finally:
            self._ole32.CoTaskMemFree(path_ptr)

    def get_folder_path(self):
        """Read the currently-set folder back (headless-test helper)."""
        item = ctypes.POINTER(_ComObject)()
        hr = _com_call(self.dialog, _VT_GET_FOLDER, ctypes.c_long,
                       [ctypes.POINTER(_ComObject), ctypes.POINTER(ctypes.POINTER(_ComObject))],
                       self.dialog, ctypes.byref(item))
        if hr != _S_OK or not item:
            return None
        try:
            return self._read_item_path(item)
        finally:
            _release(item)

    def show(self):
        """Show the dialog modally; returns the HRESULT from IModalWindow::Show."""
        return _com_call(self.dialog, _VT_SHOW, ctypes.c_long,
                         [ctypes.POINTER(_ComObject), ctypes.c_void_p], self.dialog, self.owner_hwnd)

    def get_result_path(self):
        """After a successful Show, return the chosen folder path."""
        item = ctypes.POINTER(_ComObject)()
        hr = _com_call(self.dialog, _VT_GET_RESULT, ctypes.c_long,
                       [ctypes.POINTER(_ComObject), ctypes.POINTER(ctypes.POINTER(_ComObject))],
                       self.dialog, ctypes.byref(item))
        if hr != _S_OK or not item:
            raise _PickerUnavailable(f"IFileOpenDialog::GetResult failed (hr={hr:#x})")
        try:
            return self._read_item_path(item)
        finally:
            _release(item)

    def _release(self):
        if self._folder_item is not None:
            _release(self._folder_item)
            self._folder_item = None
        if self.owner_hwnd is not None:
            self._user32.DestroyWindow(self.owner_hwnd)
            self.owner_hwnd = None
        if self.dialog is not None:
            _release(self.dialog)
            self.dialog = None


def _release(item):
    """IUnknown::Release (vtable slot 2)."""
    try:
        _com_call(item, 2, ctypes.c_ulong, [ctypes.POINTER(_ComObject)], item)
    except Exception:
        pass


def _pick_folder_win32(title: str, initial_dir) -> str | None:
    from ctypes import wintypes

    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32
    user32 = ctypes.windll.user32

    # Best-effort per-monitor v2 DPI awareness so the dialog is sharp on high-DPI displays.
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass  # Older Windows / no display: ignore, the dialog still works.

    # 64-bit Windows: argtypes/restype are mandatory or pointers truncate to 32-bit.
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.POINTER(_ComObject)),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None
    shell32.SHCreateItemFromParsingName.argtypes = [
        ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.POINTER(_ComObject)),
    ]
    shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = ctypes.c_bool

    # The dialog owns COM init/uninit for its own lifetime (see _Win32FolderDialog).
    with _Win32FolderDialog(ole32, shell32, user32, title, initial_dir) as dlg:
        hr = dlg.show()
        if hr == _HRESULT_FROM_WIN32_ERROR_CANCELLED:
            return None  # User cancelled: do NOT fall back to tkinter.
        if hr != _S_OK:
            raise _PickerUnavailable(f"IFileOpenDialog::Show failed (hr={hr:#x})")
        return dlg.get_result_path()


# ---------------------------------------------------------------------------
# Linux -- zenity / kdialog depending on the desktop environment
# ---------------------------------------------------------------------------

def _pick_folder_linux(title: str, initial_dir) -> str | None:
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    order = ("kdialog", "zenity") if "kde" in desktop else ("zenity", "kdialog")

    for tool in order:
        if not shutil.which(tool):
            continue
        if tool == "zenity":
            result = _run_zenity(title, initial_dir)
        else:
            result = _run_kdialog(title, initial_dir)
        if result is _CANCELLED:
            return None  # User cancelled: do NOT fall back to another backend.
        if result is not None:
            return result
    # No usable native backend found.
    raise _PickerUnavailable("Neither zenity nor kdialog is available")


# Sentinel: a backend ran but the user cancelled (distinct from "backend failed").
_CANCELLED = object()


def _run_zenity(title: str, initial_dir) -> str | None:
    cmd = ["zenity", "--file-selection", "--directory", f"--title={title}"]
    start = _resolve_initial_dir(initial_dir)
    if start is not None:
        # Trailing slash is required by zenity so it opens *inside* the folder.
        # Use "/" (the POSIX separator) explicitly -- os.sep is wrong on non-Linux.
        cmd.append(f"--filename={start}/")

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0:
        return proc.stdout.strip() or None
    if proc.returncode == 1:
        # Exit 1 is either a user cancel or a display failure. A missing display
        # prints "cannot open display" to stderr -- treat that as this backend
        # being unavailable so the next backend (kdialog) gets a chance. Any
        # other exit 1 (including harmless Gtk-Message noise on stderr) is a real
        # user cancel and must NOT fall back to another backend.
        if "cannot open display" in proc.stderr.lower():
            return None
        return _CANCELLED
    if proc.returncode == 5:
        return _CANCELLED  # Closed via the window's close button: treat as cancel.
    return None  # Any other failure (e.g. binary crashed): try the next backend.


def _run_kdialog(title: str, initial_dir) -> str | None:
    start = _resolve_initial_dir(initial_dir) or "."
    cmd = ["kdialog", "--getexistingdirectory", start, "--title", title]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0:
        return proc.stdout.strip() or None
    if proc.returncode == 1:
        # Exit 1 is either a user cancel or a display failure. A missing display
        # prints "could not connect to display" / "cannot connect to X server" to
        # stderr -- treat that as this backend being unavailable so the caller can
        # try another. Any other exit 1 is a real user cancel and must NOT fall back.
        if ("could not connect to display" in proc.stderr.lower()
                or "cannot connect to x server" in proc.stderr.lower()):
            return None
        return _CANCELLED
    return None  # Any other failure: try the next backend.


# ---------------------------------------------------------------------------
# macOS -- osascript driving AppleScript's choose folder
# ---------------------------------------------------------------------------

def _pick_folder_macos(title: str, initial_dir) -> str | None:
    script = (
        "on run argv\n"
        "  set promptText to item 1 of argv\n"
        "  set theFolder to choose folder with prompt promptText\n"
        "  return POSIX path of theFolder\n"
        "end run"
    )
    args = [title]
    start = _resolve_initial_dir(initial_dir)
    if start is not None:
        script = (
            "on run argv\n"
            "  set promptText to item 1 of argv\n"
            "  set startPath to item 2 of argv\n"
            "  set theFolder to choose folder with prompt promptText "
            "default location (POSIX file startPath)\n"
            "  return POSIX path of theFolder\n"
            "end run"
        )
        args.append(start)

    proc = subprocess.run(
        ["osascript", "-e", script, *args], capture_output=True, text=True
    )
    if proc.returncode == 0:
        return os.path.normpath(proc.stdout.strip())
    if "-128" in proc.stderr:
        return None  # User cancelled: do NOT fall back.
    raise _PickerUnavailable(f"osascript failed: {proc.stderr.strip()}")