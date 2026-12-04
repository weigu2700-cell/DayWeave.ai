"""在同一个终端启动 Next.js 和 FastAPI 开发服务。"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVICES = (
    ("FastAPI", ROOT / "apps/api", ["uv", "run", "--locked", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"]),
    ("Next.js", ROOT / "apps/web", ["pnpm", "dev"]),
)


def main() -> int | None:
    processes: list[subprocess.Popen[bytes]] = []
    try:
        for name, directory, command in SERVICES:
            print(f"正在启动 {name}…", flush=True)
            processes.append(subprocess.Popen(command, cwd=directory, start_new_session=True))
        while True:
            for (name, _, _), process in zip(SERVICES, processes, strict=True):
                code = process.poll()
                if code is not None:
                    print(f"{name} 已退出（退出码 {code}），正在停止其他服务。", flush=True)
                    return code if code else 1
            time.sleep(0.2)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"启动失败：{error}", file=sys.stderr)
        return 1
    finally:
        for process in processes:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
