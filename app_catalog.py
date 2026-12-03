"""Read Windows application entries without requiring their EXE paths."""

import json
import os
from pathlib import Path
import subprocess
import time
from app_activation import activate_existing_wechat


def shortcut_roots():
    home = Path.home()
    return [
        home / "Desktop",
        Path(os.environ.get("PUBLIC", "C:\\Users\\Public")) / "Desktop",
        Path(os.environ.get("APPDATA", str(home / "AppData/Roaming")))
        / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData"))
        / "Microsoft/Windows/Start Menu/Programs",
        home / "OneDrive/Desktop",
    ]


def catalog_from_entries(shortcuts, apps):
    entries = {}
    for path in shortcuts:
        path = Path(path)
        name = path.stem.removesuffix(" - 快捷方式").removesuffix(" - Shortcut")
        if name.casefold().startswith(("uninstall", "卸载")):
            continue
        entries.setdefault(
            name.casefold(),
            {"label": name, "type": "program", "path": str(path), "args": [], "icon": "auto"},
        )
    for app in apps:
        name, app_id = app.get("Name"), app.get("AppID")
        if not isinstance(name, str):
            continue
        if not name:
            continue
        if not isinstance(app_id, str):
            continue
        if app_id:
            entries.setdefault(
                name.casefold(),
                {
                    "label": name,
                    "type": "program",
                    "path": "shell:AppsFolder\\" + app_id,
                    "args": [],
                    "icon": "auto",
                },
            )
    return sorted(entries.values(), key=(lambda x: x["label"].casefold()))


def start_apps(cancelled=None):
    process = subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); @(Get-StartApps) | ConvertTo-Json -Compress",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8-sig",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    deadline = time.monotonic() + 4
    try:
        while True:
            if cancelled is not None and cancelled.is_set():
                return []
            try:
                output, _ = process.communicate(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    return []
        if process.returncode:
            return []
        apps = json.loads(output or "[]")
        if isinstance(apps, dict):
            return [apps]
        return apps if isinstance(apps, list) else []
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()


def discover_apps(cancelled=None):
    shortcuts = []
    for root in shortcut_roots():
        if cancelled is not None and cancelled.is_set():
            return []
        try:
            paths = root.glob("*") if root.name == "Desktop" else root.rglob("*")
            shortcuts.extend(
                (
                    path
                    for path in paths
                    if path.suffix.lower() in (".lnk", ".url")
                    if path.is_file()
                )
            )
        except OSError:
            continue
    apps = []
    try:
        apps = start_apps(cancelled)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return catalog_from_entries(shortcuts, apps)


def launch_program(path, args):
    path = os.path.expandvars(os.path.expanduser(path))
    if not args:
        if activate_existing_wechat(path):
            return
    if path.lower().startswith("shell:appsfolder\\"):
        os.startfile(path)
        return
    if Path(path).suffix.lower() in (".lnk", ".url"):
        if args:
            os.startfile(path, arguments=subprocess.list2cmdline(args))
            return
        os.startfile(path)
        return
    subprocess.Popen([path, *args], shell=False)
