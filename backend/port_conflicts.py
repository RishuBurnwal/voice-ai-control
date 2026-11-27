"""Windows port recovery with per-owner consent and stable process handles."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import PureWindowsPath
import subprocess
import sys


def port_owners(port: int, protocol: str) -> set[int]:
    if protocol not in ("tcp", "udp") or not 1 <= port <= 65535:
        raise ValueError("Invalid port or protocol")
    command = ("Get-NetTCPConnection -State Listen" if protocol == "tcp" else "Get-NetUDPEndpoint")
    script = (
        "$ErrorActionPreference='Stop'; "
        f"$owners=@({command} -ErrorAction Stop | Where-Object LocalPort -eq {port} "
        "| Select-Object -ExpandProperty OwningProcess -Unique); "
        "ConvertTo-Json -InputObject $owners -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            check=True,
        )
        return {int(pid) for pid in json.loads(result.stdout)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        raise RuntimeError("Cannot identify the port owner safely. No process was stopped.") from None


class WindowsProcess:
    def __init__(self, pid: int):
        self.pid = pid
        self.handle = None
        if pid in (0, 4, os.getpid(), os.getppid()):
            raise RuntimeError("Protected process owns the port; no process was stopped.")
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self.kernel.IsProcessCritical.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        self.kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        # Hold this exact process object through the dialog, even if its PID is later reused.
        self.handle = self.kernel.OpenProcess(0x1000 | 0x0001 | 0x00100000, False, pid)
        if not self.handle:
            raise RuntimeError("Cannot access the port owner. No process was stopped; close it manually.")
        try:
            critical = wintypes.BOOL()
            if not self.kernel.IsProcessCritical(self.handle, ctypes.byref(critical)) or critical.value:
                raise RuntimeError("Cannot safely stop this system process; close the application manually.")
            size = wintypes.DWORD(32768)
            image = ctypes.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(self.handle, 0, image, ctypes.byref(size)):
                raise RuntimeError("Cannot identify the port owner safely. No process was stopped.")
            self.name = PureWindowsPath(image.value).name
        except Exception:
            self.close()
            raise

    def stop(self):
        if not self.kernel.TerminateProcess(self.handle, 1):
            raise RuntimeError("Could not stop the confirmed port owner. Close it manually and retry.")
        if self.kernel.WaitForSingleObject(self.handle, 5000) != 0:
            raise RuntimeError("The confirmed process has not exited; startup was stopped.")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def confirm_stop(port: int, protocol: str, processes) -> bool:
    owners = "\n".join(f"  {process.name} (PID {process.pid})" for process in processes)
    message = (
        f"{protocol.upper()} port {port} is already occupied by:\n{owners}\n\n"
        "Force stop the listed process(es) and start Voice AI Control?\n\n"
        "This can interrupt active calls or other work in that application.\n"
        "Yes: force stop the listed owner(s), then retry this port.\n"
        "No: leave everything running and cancel this startup."
    )
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    user32.MessageBoxW.restype = ctypes.c_int
    # Yes/No, warning, default No, foreground/topmost. API failure (0) also means No.
    return user32.MessageBoxW(None, message, "Voice AI Control - Port occupied", 0x4 | 0x30 | 0x100 | 0x10000 | 0x40000) == 6


def release_port(port: int, protocol: str):
    if sys.platform != "win32":
        raise RuntimeError(f"Port {port} is occupied. Close its application manually; nothing was stopped.")
    pids = port_owners(port, protocol)
    if not pids:
        raise RuntimeError(f"Port {port} is unavailable but no owner could be identified. Nothing was stopped.")
    processes = []
    try:
        for pid in sorted(pids):
            processes.append(WindowsProcess(pid))
        if not confirm_stop(port, protocol, processes):
            raise RuntimeError(f"Startup cancelled: {protocol.upper()} port {port} was left unchanged.")
        if port_owners(port, protocol) != pids:
            raise RuntimeError("The port owner changed during confirmation. No process was stopped; retry startup.")
        for process in processes:
            process.stop()
    finally:
        for process in processes:
            process.close()
