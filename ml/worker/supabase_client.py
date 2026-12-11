"""Server-only Supabase data access for acquisition upload and processing."""

import hashlib
import json
import os
from pathlib import Path
import time
from urllib.parse import urlparse

from dotenv import load_dotenv

from .waveform_loader import IncompleteWaveformError

WINDOW_BATCH_SIZE = 5


def create_supabase_client():
    load_dotenv()
    url = os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
    key = os.environ.get("SUPABASE_SECRET_KEY")
    if not url or not key:
        raise RuntimeError("Set NEXT_PUBLIC_SUPABASE_URL and server-only SUPABASE_SECRET_KEY.")
    if not url.startswith("https://"):
        raise RuntimeError("Supabase worker access requires an HTTPS project URL.")
    if urlparse(url).hostname in {"supabase.com", "www.supabase.com"}:
        raise RuntimeError(
            "NEXT_PUBLIC_SUPABASE_URL must be your Supabase project API URL, not supabase.com."
        )
    from supabase import create_client

    return create_client(url, key)


def _execute(query):
    response = query.execute()
    if getattr(response, "error", None):
        raise RuntimeError(f"Supabase request failed: {response.error}")
    data = response.data
    if isinstance(data, str) and data.lstrip().lower().startswith(("<!doctype html", "<html")):
        raise RuntimeError(
            "Supabase returned an HTML page instead of API data. "
            "Check that NEXT_PUBLIC_SUPABASE_URL is the project API URL."
        )
    return data


def _bytea_hex(payload: bytes) -> str:
    return "\\x" + payload.hex()


def _decode_bytea(value: str | bytes) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str) and value.startswith("\\x"):
        try:
            return bytes.fromhex(value[2:])
        except ValueError as error:
            raise IncompleteWaveformError("Cloud bytea waveform is not valid hexadecimal.") from error
    raise IncompleteWaveformError("Cloud waveform is not returned as PostgreSQL hex bytea.")


def _event_row(manifest: dict) -> dict:
    context = manifest["feeding_context"]
    return {
        "id": manifest["event_uuid"],
        "event_id": manifest["event_id"],
        "started_at": manifest["started_at"],
        "baseline_seconds": manifest["baseline_windows"] * manifest["window_seconds"],
        "feeding_seconds": manifest["introduction_windows"] * manifest["window_seconds"],
        "observation_seconds": manifest["post_introduction_windows"] * manifest["window_seconds"],
        "estimated_feed_g": context["estimated_feed_g"],
        "days_after_stocking": context["days_after_stocking"],
        "feeding_minute_of_day": context["feeding_minute_of_day"],
        "source": "generated_demo",
        "generation_metadata": manifest["generation_pattern"],
        "upload_status": "uploading",
        "processing_status": "incomplete",
    }


def _window_row(event_uuid: str, row: dict, event_dir: Path, water_quality: dict) -> dict:
    payload = (event_dir / row["storage_file"]).read_bytes()
    if len(payload) != row["byte_length"] or hashlib.sha256(payload).hexdigest() != row["sha256"]:
        raise ValueError(f"Checksum or length mismatch before upload for {row['storage_file']}.")
    role = row["node_role"]
    node_number = {"feeding": 1, "reference": 2}.get(role)
    if node_number is None:
        raise ValueError(f"Unknown generated node role {role!r}.")
    phase = {"introduction": "feeding"}.get(row["phase"], row["phase"])
    water = water_quality[role]
    return {
        "event_id": event_uuid,
        "node_number": node_number,
        "window_index": row["window_index"],
        "phase": phase,
        "sampled_at": row["started_at"],
        "sample_rate_hz": row["sample_rate_hz"],
        "adc_resolution_bits": row["adc_resolution_bits"],
        "sample_storage_bits": 16,
        "sample_count": row["sample_count"],
        "sample_encoding": "uint16_le",
        "adc_samples": _bytea_hex(payload),
        "temperature_c": water["temperature_c"],
        "ph_value": water["ph"],
        "tds_ppm": water["tds_ppm"],
        "turbidity_ntu": water["turbidity_ntu"],
        "sha256": row["sha256"],
    }


def upload_generated_event(client, event_dir: Path) -> str:
    manifest = json.loads((event_dir / "manifest.json").read_text(encoding="utf-8"))
    event_uuid = manifest["event_uuid"]
    existing = _execute(
        client.table("acquisition_events")
        .select("id,event_id,source,upload_status")
        .eq("id", event_uuid)
        .limit(1)
    )
    if existing:
        record = existing[0]
        if record["event_id"] != manifest["event_id"] or record["source"] != "generated_demo":
            raise ValueError("This acquisition UUID already exists with different provenance.")
        if record["upload_status"] == "complete":
            return event_uuid

    event_payload = _event_row(manifest)
    if existing:
        _execute(client.table("acquisition_events").update(event_payload).eq("id", event_uuid))
    else:
        _execute(client.table("acquisition_events").upsert(event_payload, on_conflict="id"))

    try:
        rows = [
            _window_row(event_uuid, row, event_dir, manifest["water_quality"])
            for row in manifest["windows"]
        ]
        if len(rows) != 100:
            raise ValueError(f"Expected 100 waveform windows for upload; found {len(rows)}.")
        for start in range(0, len(rows), WINDOW_BATCH_SIZE):
            batch = rows[start:start + WINDOW_BATCH_SIZE]
            for attempt in range(3):
                try:
                    _execute(
                        client.table("adc_waveform_windows").upsert(
                            batch, on_conflict="event_id,node_number,window_index"
                        )
                    )
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
    except Exception as error:
        try:
            _execute(client.table("acquisition_events").update({
                "upload_status": "failed",
                "upload_error": str(error)[:1000],
                "processing_status": "incomplete",
            }).eq("id", event_uuid))
        except Exception as update_error:
            raise RuntimeError(
                f"Waveform upload failed and its event status could not be updated: {update_error}"
            ) from error
        raise

    _execute(client.table("acquisition_events").update({
        "upload_status": "complete",
        "upload_error": None,
        "processing_status": "pending",
    }).eq("id", event_uuid))
    return event_uuid


def claim_event(client, worker_id: str, retry_failed: bool = False):
    return _execute(client.rpc("claim_next_acquisition_event", {
        "p_worker_id": worker_id, "p_retry_failed": retry_failed,
    }))


def fetch_cloud_event(client, event_uuid: str) -> dict:
    rows = _execute(
        client.table("acquisition_events").select("*").eq("id", event_uuid).limit(1)
    )
    if not rows:
        raise ValueError(f"Claimed acquisition event {event_uuid} is missing.")
    event = rows[0]
    if event.get("source") != "generated_demo":
        raise ValueError("The demo worker refuses non-generated acquisition events.")
    window_rows = []
    for offset in range(0, 100, WINDOW_BATCH_SIZE):
        batch = _execute(
            client.table("adc_waveform_windows").select("*")
            .eq("event_id", event_uuid)
            .order("node_number")
            .order("window_index")
            .range(offset, offset + WINDOW_BATCH_SIZE - 1)
        )
        window_rows.extend(batch)
    expected = {(node, index) for node in (1, 2) for index in range(50)}
    seen = {(row["node_number"], row["window_index"]) for row in window_rows}
    if len(window_rows) != 100 or seen != expected:
        raise IncompleteWaveformError("Cloud event does not contain 50 distinct windows per node.")

    payloads = {}
    for row in window_rows:
        if (
            row.get("sample_rate_hz") != 16_000
            or row.get("adc_resolution_bits") != 12
            or row.get("sample_storage_bits") != 16
            or row.get("sample_encoding") != "uint16_le"
            or row.get("sample_count") != 80_000
        ):
            raise IncompleteWaveformError(
                f"Invalid cloud sample metadata for node {row['node_number']} window {row['window_index']}."
            )
        payload = _decode_bytea(row["adc_samples"])
        if len(payload) != row["sample_count"] * 2:
            raise IncompleteWaveformError("Cloud waveform byte length does not match sample count.")
        digest = hashlib.sha256(payload).hexdigest()
        if not row.get("sha256") or digest != row["sha256"]:
            raise IncompleteWaveformError("Cloud waveform checksum is missing or invalid.")
        role = {1: "feeding", 2: "reference"}[row["node_number"]]
        payloads[(role, row["window_index"])] = payload
        row["node_role"] = role
        row["started_at"] = row["sampled_at"]
        row["sample_format"] = row["sample_encoding"]
        row["phase"] = {"feeding": "introduction"}.get(row["phase"], row["phase"])

    return {"event": event, "windows": window_rows, "payloads": payloads}


def set_event_status(client, event_uuid: str, worker_id: str, status: str, error: str | None = None):
    return _execute(client.rpc("set_acquisition_event_status", {
        "p_event_id": event_uuid,
        "p_worker_id": worker_id,
        "p_status": status,
        "p_error": error,
    }))
