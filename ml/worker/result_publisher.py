"""Idempotently save local demo results or publish them to Supabase."""

import json
import os
from pathlib import Path
import tempfile


def publish_local_result(event_dir: Path, result: dict) -> Path:
    destination = event_dir / "processed_result.json"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=event_dir, prefix=".result-", suffix=".tmp", delete=False
    ) as temporary:
        json.dump(result, temporary, indent=2, allow_nan=False)
        temporary.write("\n")
        temp_path = Path(temporary.name)
    os.replace(temp_path, destination)
    return destination


def upsert_supabase_result(client, result: dict) -> None:
    response = (
        client.table("acoustic_processing_results")
        .upsert(result, on_conflict="acquisition_event_id,model_version")
        .execute()
    )
    if getattr(response, "error", None):
        raise RuntimeError(f"Supabase result upsert failed: {response.error}")
