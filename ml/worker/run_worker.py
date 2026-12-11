"""Generate, upload, and process generated ADC waveform demonstration events."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import time
import uuid

from .config import DEFAULT_GENERATED_DIR
from .event_fusion import build_event_features
from .model_runner import load_model, predict_features
from .result_publisher import publish_local_result, upsert_supabase_result
from .supabase_client import (
    _execute, claim_event, create_supabase_client, fetch_cloud_event, set_event_status,
    upload_generated_event,
)
from .visualizations import publish_missing_visualizations
from .waveform_generator import generate_event
from .waveform_loader import (
    IncompleteWaveformError, LoadedEvent, WaveformWindow, decode_adc_samples,
    load_local_event, validate_paired_windows,
)


def process_loaded_event(event: LoadedEvent, pipeline, metadata) -> dict:
    if event.manifest.get("data_provenance") != "generated_demo":
        raise ValueError("The saved V2 classifier is restricted to generated-demo inputs.")
    features, details = build_event_features(event)
    prediction = predict_features(pipeline, metadata, features)
    quality = details["signal_quality"]
    max_clip = max(
        quality[role]["clipped_sample_fraction"] for role in ("feeding", "reference")
    )
    if max_clip > 0.01:
        raise IncompleteWaveformError("Signal clipping exceeds the 1% demo quality limit.")
    if prediction["model_provenance"] != "synthetic-only":
        raise ValueError("Synthetic model provenance was not preserved.")
    return {
        "acquisition_event_id": event.manifest["event_uuid"],
        "event_id": event.manifest["event_id"],
        "event_at": event.manifest["started_at"],
        "data_provenance": "generated_demo",
        "processing_status": "completed",
        "processing_timestamp": datetime.now(timezone.utc).isoformat(),
        "signal_quality_status": "usable_generated_demo",
        "signal_quality": quality,
        "feature_mapping_status": quality["feeding"]["feature_mapping_status"],
        "features": features,
        "node_features": {"feeding": details["feeding"], "reference": details["reference"]},
        **prediction,
    }


def _event_from_cloud(payload: dict) -> LoadedEvent:
    event, rows = payload["event"], payload["windows"]
    indexed = {"feeding": {}, "reference": {}}
    water_quality = {}
    for row in rows:
        role, index = row["node_role"], row["window_index"]
        samples = decode_adc_samples(payload["payloads"][(role, index)], row["sample_count"])
        indexed[role][index] = WaveformWindow(
            role, index, row["phase"], datetime.fromisoformat(row["started_at"]), samples
        )
    for role, node_number in (("feeding", 1), ("reference", 2)):
        node_rows = [row for row in rows if row["node_number"] == node_number]
        water_quality[role] = {}
        for key, field in (
            ("temperature_c", "temperature_c"),
            ("ph", "ph_value"),
            ("tds_ppm", "tds_ppm"),
            ("turbidity_ntu", "turbidity_ntu"),
        ):
            values = [row[field] for row in node_rows if row.get(field) is not None]
            if not values:
                raise IncompleteWaveformError(
                    f"Cloud event has no {field} measurements for the {role} node."
                )
            water_quality[role][key] = sum(values) / len(values)
    if any(len(indexed[role]) != 50 for role in indexed):
        raise IncompleteWaveformError("Cloud event does not contain 50 windows per node.")
    windows = {role: tuple(indexed[role][i] for i in range(50)) for role in indexed}
    validate_paired_windows(datetime.fromisoformat(event["started_at"]), windows, 100)
    manifest = {
        "event_uuid": event["id"],
        "event_id": event["event_id"],
        "started_at": event["started_at"],
        "data_provenance": event["source"],
        "water_quality": water_quality,
        "feeding_context": {
            "feeding_minute_of_day": event["feeding_minute_of_day"],
            "estimated_feed_g": event["estimated_feed_g"],
            "days_after_stocking": event["days_after_stocking"],
        },
    }
    return LoadedEvent(manifest, windows)


def process_local(event_dir: Path) -> Path:
    event = load_local_event(event_dir)
    pipeline, metadata, _ = load_model()
    result = process_loaded_event(event, pipeline, metadata)
    path = publish_local_result(event_dir, result)
    print(json.dumps({"result_path": str(path), "prediction": result["predicted_response"],
                      "class_scores": result["class_scores"]}, indent=2))
    return path


def process_one(retry_failed: bool = False) -> int:
    client = create_supabase_client()
    pipeline, metadata, _ = load_model()
    worker_id = f"{socket.gethostname()}:{uuid.uuid4()}"
    claimed = claim_event(client, worker_id, retry_failed)
    event_uuid = claimed if isinstance(claimed, str) else (claimed[0] if claimed else None)
    if not event_uuid:
        print("No eligible acquisition event.")
        return 0
    try:
        payload = fetch_cloud_event(client, event_uuid)
        event = _event_from_cloud(payload)
        result = process_loaded_event(event, pipeline, metadata)
        result["processing_status"] = "completed"
        upsert_supabase_result(client, result)
        set_event_status(client, event_uuid, worker_id, "completed")
        print(f"Completed generated event {event.manifest['event_id']}.")
        return 1
    except IncompleteWaveformError as error:
        set_event_status(client, event_uuid, worker_id, "incomplete", str(error))
        raise
    except Exception as error:
        set_event_status(client, event_uuid, worker_id, "failed", str(error)[:1000])
        raise


def visualize_completed_events(event_key: str | None = None) -> None:
    client = create_supabase_client()
    query = (client.table("acquisition_events").select("id,event_id")
             .eq("source", "generated_demo").eq("processing_status", "completed")
             .eq("upload_status", "complete").order("started_at"))
    if event_key:
        query = query.eq("event_id", event_key)
    events = _execute(query)
    if event_key and not events:
        raise ValueError(f"Completed acquisition event {event_key} was not found.")
    for event in events:
        count = publish_missing_visualizations(client, event["id"], _event_from_cloud)
        print(f"{event['event_id']}: {count} visualization summaries written.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    generate = subparsers.add_parser("generate-one")
    generate.add_argument("--output-dir", type=Path, default=DEFAULT_GENERATED_DIR)
    generate.add_argument("--pattern-index", type=int, default=0)
    generate.add_argument("--seed", type=int, default=20261211)
    batch = subparsers.add_parser("generate-batch")
    batch.add_argument("--output-dir", type=Path, default=DEFAULT_GENERATED_DIR)
    batch.add_argument("--start-pattern-index", type=int, default=0)
    batch.add_argument("--count", type=int, default=40)
    batch.add_argument("--seed", type=int, default=20261211)
    batch.add_argument(
        "--available-database-capacity-mb", type=float, required=True,
        help="Measured free database capacity, checked before generation.",
    )
    local = subparsers.add_parser("process-local")
    local.add_argument("event_dir", type=Path)
    upload = subparsers.add_parser("upload")
    upload.add_argument("event_dir", type=Path)
    for name in ("process-one", "retry-failed"):
        subparsers.add_parser(name)
    subparsers.add_parser("process-all")
    visualize = subparsers.add_parser("visualize")
    visualize.add_argument("--event-id", help="Summarize just this completed acquisition event.")
    poll = subparsers.add_parser("poll")
    poll.add_argument("--interval-seconds", type=int, default=30)
    args = parser.parse_args()
    if args.action == "generate-one":
        print(generate_event(args.output_dir, pattern_index=args.pattern_index, seed=args.seed))
    elif args.action == "generate-batch":
        from .waveform_generator import generate_batch
        paths = generate_batch(
            args.output_dir, args.start_pattern_index, args.count, args.seed,
            args.available_database_capacity_mb,
        )
        print("\n".join(str(path) for path in paths))
    elif args.action == "process-local":
        process_local(args.event_dir)
    elif args.action == "upload":
        event_uuid = upload_generated_event(create_supabase_client(), args.event_dir)
        print(f"Uploaded event {event_uuid}; awaiting worker.")
    elif args.action in ("process-one", "retry-failed"):
        process_one(retry_failed=args.action == "retry-failed")
    elif args.action == "process-all":
        while process_one():
            pass
    elif args.action == "visualize":
        visualize_completed_events(args.event_id)
    else:
        while True:
            if not process_one():
                time.sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
