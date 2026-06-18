"""
Lock file management for pipeline.lock.

Prevents concurrent CLI + UI access to the pipeline.
The lock file is created by the web app on startup and removed on shutdown.
CLI operations check for the lock file before proceeding.

Usage:
    from web_app.core.lock import acquire_lock, release_lock, check_lock
"""

import os
import sys
from pathlib import Path


# Lock file location relative to project root
LOCK_FILE = Path("pipeline.lock")


def acquire_lock() -> None:
    """Acquire the pipeline lock.

    Raises RuntimeError if another instance is already running.
    Creates pipeline.lock with the current PID.
    """
    if LOCK_FILE.exists():
        pid = LOCK_FILE.read_text().strip()
        if _process_alive(pid):
            raise RuntimeError(
                f"Web app is already running (PID {pid}).\n"
                f"Stop it first or use the CLI with the web app stopped."
            )
        else:
            # Stale lock file — remove it
            LOCK_FILE.unlink()

    LOCK_FILE.write_text(str(os.getpid()))
    print(f"[+] Lock acquired: {LOCK_FILE} (PID {os.getpid()})")


def release_lock() -> None:
    """Release the pipeline lock.

    Only removes the lock file if it belongs to the current process.
    """
    if LOCK_FILE.exists():
        current_pid = LOCK_FILE.read_text().strip()
        if current_pid == str(os.getpid()):
            LOCK_FILE.unlink()
            print(f"[+] Lock released: {LOCK_FILE}")
        else:
            print(f"[~] Lock belongs to PID {current_pid}, not releasing (we are PID {os.getpid()})")


def check_lock() -> None:
    """Check if the pipeline lock exists.

    If the lock exists and the process is alive, prints an error and exits.
    Used by CLI commands to prevent concurrent access.
    """
    if LOCK_FILE.exists():
        pid = LOCK_FILE.read_text().strip()
        if _process_alive(pid):
            print(f"[Error] Web app is running (PID {pid}).")
            print("        Use the UI or stop the server to use CLI commands.")
            sys.exit(1)
        else:
            # Stale lock — remove it silently
            LOCK_FILE.unlink()


def _process_alive(pid: str) -> bool:
    """Check if a process with the given PID is alive.

    Uses os.kill on Unix/OSError heuristic.
    On Windows, checks via ctypes kernel32 or tasklist.

    Args:
        pid: Process ID as string.

    Returns:
        True if the process exists, False otherwise.
    """
    import platform
    pid_int = int(pid)
    
    if platform.system() == "Windows":
        # Windows: use ctypes OpenProcess + WaitForSingleObject
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_INFORMATION = 0x0400
            handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid_int)
            if handle:
                kernel32.CloseHandle(handle)
                return True
            # If OpenProcess fails, process likely doesn't exist
            return False
        except Exception:
            # Fallback: assume process might be alive (stale check)
            return True
    else:
        # Unix: use os.kill with signal 0
        try:
            os.kill(pid_int, 0)
            return True
        except (OSError, ValueError):
            return False
