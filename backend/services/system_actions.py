import asyncio
import datetime
import os
import platform
import sys

from services.action_policy import validate_terminal_command


async def _communicate(proc: asyncio.subprocess.Process, timeout: int) -> tuple[bytes, bytes]:
    try:
        return await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
        raise


async def _run_osascript(script: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        "osascript", "-e", script,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await _communicate(proc, timeout=15)
    except asyncio.TimeoutError as exc:
        raise RuntimeError("AppleScript timed out") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"AppleScript error: {stderr.decode(errors='replace').strip()}")
    return stdout.decode(errors="replace").strip()


async def _run_osascript_with_args(script_lines: list[str], *args: str) -> str:
    argv: list[str] = ["osascript"]
    for line in script_lines:
        argv.extend(["-e", line])
    if args:
        argv.append("--")
        argv.extend(args)
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await _communicate(proc, timeout=15)
    except asyncio.TimeoutError as exc:
        raise RuntimeError("AppleScript timed out") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"AppleScript error: {stderr.decode(errors='replace').strip()}")
    return stdout.decode(errors="replace").strip()


async def _run_exec(argv: list[str], timeout: int = 60) -> dict:
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await _communicate(proc, timeout=timeout)
    except asyncio.TimeoutError:
        return {"success": False, "stdout": "", "stderr": "Command timed out"}
    return {
        "success": proc.returncode == 0,
        "stdout": stdout.decode(errors="replace").strip(),
        "stderr": stderr.decode(errors="replace").strip(),
    }


async def _run_binary(*args: str, timeout: int = 15) -> str:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await _communicate(proc, timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise RuntimeError(f"Command timed out: {' '.join(args[:2])}") from exc
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode(errors="replace").strip())
    return stdout.decode(errors="replace").strip()


async def run_applescript(script: str) -> str:
    return await _run_osascript(script)


async def execute_terminal(command: str) -> dict:
    argv = validate_terminal_command(command)
    if sys.platform == "win32":
        if argv == ["date"]:
            return {"success": True, "stdout": datetime.date.today().isoformat(), "stderr": ""}
        if argv == ["uptime"]:
            import ctypes

            tick_count = ctypes.windll.kernel32.GetTickCount64
            tick_count.restype = ctypes.c_ulonglong
            elapsed = datetime.timedelta(seconds=tick_count() // 1000)
            return {"success": True, "stdout": str(elapsed), "stderr": ""}
        if argv != ["whoami"]:
            raise ValueError("Unsupported Windows command")
        return await _run_exec([os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")], timeout=10)
    directory = "/bin" if argv[0] in {"date", "df"} else "/usr/bin"
    argv[0] = os.path.join(directory, argv[0])
    return await _run_exec(argv, timeout=10)


async def open_app(app_name: str) -> str:
    app_name = app_name.strip()
    if not app_name or app_name.startswith("-"):
        raise RuntimeError("Invalid application name")
    try:
        await _run_osascript_with_args(
            ["on run argv", "tell application (item 1 of argv) to activate", "end run"],
            app_name,
        )
    except RuntimeError:
        await _run_binary("open", "-a", app_name)
    return f"Opened {app_name}."


async def get_active_app() -> str:
    result = await _run_osascript(
        'tell app "System Events" to get name of first process whose frontmost is true'
    )
    return result or "Unknown"


async def quit_app(app_name: str) -> str:
    try:
        await _run_osascript_with_args(
            ["on run argv", "tell application (item 1 of argv) to quit", "end run"],
            app_name,
        )
        return f"Closed {app_name}."
    except RuntimeError:
        return f"Could not close {app_name}."


async def show_desktop() -> str:
    await _run_osascript('tell app "System Events" to key code 103')
    return "Showing desktop."


async def take_screenshot() -> str:
    path = f"{os.path.expanduser('~')}/Desktop/screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    try:
        await _run_binary("screencapture", "-x", path)
        return f"Screenshot saved to {path}"
    except RuntimeError:
        return "Failed to take screenshot. Check Screen Recording permission for your terminal."


async def get_system_info() -> dict:
    mem_result, load_result, uptime_result, disk_result = await asyncio.gather(
        _run_binary("/usr/sbin/sysctl", "-n", "hw.memsize"),
        _run_binary("/usr/sbin/sysctl", "-n", "vm.loadavg"),
        _run_exec(["/usr/bin/uptime"], timeout=10),
        _run_exec(["/bin/df", "-h", "/"], timeout=10),
    )
    mem_bytes = int(mem_result.strip()) if mem_result.strip().isdigit() else 0

    disk_line = disk_result["stdout"].split("\n")[-1] if disk_result["stdout"] else ""
    disk_parts = disk_line.split()
    if len(disk_parts) >= 5:
        disk_used = f"{disk_parts[2]} used ({disk_parts[4]})"
    else:
        disk_used = "?"

    cpu = "?"
    try:
        cpu_result = await _run_exec(["/bin/ps", "-A", "-o", "%cpu"], timeout=10)
        lines = cpu_result["stdout"].split("\n")[1:]
        vals = [float(line.strip()) for line in lines if line.strip().replace(".", "", 1).isdigit()]
        cpu = f"{sum(vals):.1f}% total" if vals else "?"
    except Exception:
        pass

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "memory_gb": round(mem_bytes / (1024 ** 3), 1),
        "cpu_load": load_result.strip() if load_result else "?",
        "uptime": uptime_result["stdout"].strip() if uptime_result["stdout"] else "?",
        "disk_used": disk_used,
        "cpu_usage": cpu,
    }


async def find_files(query: str, limit: int = 10) -> list[dict]:
    query = query.strip()
    if not query:
        return []
    proc = await asyncio.create_subprocess_exec(
        "mdfind", "-name", query,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    files: list[dict] = []
    try:
        while len(files) < limit:
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=10)
            except asyncio.TimeoutError:
                break
            if not line:
                break
            path = line.decode(errors="replace").strip()
            if path:
                files.append({"name": path.split("/")[-1], "path": path})
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return files


async def _find_files_text(query: str) -> str:
    files = await find_files(query)
    if not files:
        return f"No files found matching '{query}'."
    return "\n".join(f"• {f['name']}" for f in files[:10])
