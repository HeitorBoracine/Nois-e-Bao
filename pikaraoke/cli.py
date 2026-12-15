"""Console-script entry point.

Dispatches subcommands before importing pikaraoke.app, which parses CLI args and
sets up gevent and Flask at module load - too early for an in-server front door.
"""

import sys


def _leave_orphan_console() -> None:
    """Reopen through the hidden launcher when the only thing in this console is us.

    An older updater relaunched the app in a console window of its own, and closing it
    killed the server. The launcher starts it again with no window (and from scratch),
    and this run ends, which closes that console. A console shared with anything else
    (a terminal the user opened, the dev launcher) is left alone.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        import subprocess

        import psutil

        from pikaraoke.lib import updater

        command = updater.relaunch_command()
        if not command[0].lower().endswith("wscript.exe"):
            return
        pids = (ctypes.c_uint * 8)()
        count = ctypes.windll.kernel32.GetConsoleProcessList(pids, 8)
        if not 0 < count <= 8:
            return
        if all(psutil.Process(pids[i]).name().lower().startswith("python") for i in range(count)):
            subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
            sys.exit(0)
    except Exception:  # noqa: BLE001 - cosmetic, must never block startup
        pass


def main() -> None:
    _leave_orphan_console()
    if len(sys.argv) > 1 and sys.argv[1] == "set-admin-password":
        from pikaraoke.lib.set_admin_password import set_admin_password_command

        sys.exit(set_admin_password_command(sys.argv[2:]))

    from pikaraoke.app import main as run_server

    run_server()
