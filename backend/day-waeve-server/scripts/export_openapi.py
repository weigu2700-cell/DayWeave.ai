"""Export FastAPI's OpenAPI schema without running lifespan or connecting to the DB."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 直接执行脚本时 Python 只会把 scripts/ 放进 sys.path，这里补上后端根目录。
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.main import app


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="Write schema JSON to this file. Defaults to stdout.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"

    if args.out is None:
        print(payload, end="")
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
