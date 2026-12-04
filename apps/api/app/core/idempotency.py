import hashlib
import json

from pydantic import BaseModel


def build_request_hash(data: BaseModel) -> str:
    """Hash validated request data with defaults and deterministic key ordering."""
    payload = data.model_dump(mode="json")

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
