#!/usr/bin/env python3
"""Four-stem separation for SliceLab on a Colab (or any CUDA) GPU, with a result cache in a folder you own.

Runs the same pinned recipe as the SSH worker (scripts/remote_worker.py: run_recipe) and writes each result as
`<out>/<key>/{vocals,drums,bass,other}.wav + manifest.json`, where <key> is the key SliceLab's own cache uses.
A file that was already separated with the same model and settings is skipped. Bring a result into SliceLab with
`python3 scripts/stem_worker.py import --from <out>/<key> --input <the WAV you load>`.

Inputs that are not a mono/stereo WAV are converted to a 24-bit WAV first (`<out>/<key>/source.wav`); load that WAV in
SliceLab so the plugin finds the same key. Used by colab/slicelab_stems.ipynb.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


remote = load("remote_worker")
client = load("stem_worker")
RELEASE = "https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.12/"


def fetch_models(model_dir: Path) -> None:
    """Download the pinned checkpoint and config once (into Drive when the notebook mounts it), then verify SHA-256."""
    model_dir.mkdir(parents=True, exist_ok=True)
    for name, expected in ((remote.MODEL, remote.MODEL_SHA256), (remote.CONFIG, remote.CONFIG_SHA256)):
        path = model_dir / name
        if path.is_file() and remote.sha256(path) == expected:
            continue
        print(f"downloading {name} ...", flush=True)
        partial = path.with_name(path.name + ".part")
        with urllib.request.urlopen(RELEASE + name, timeout=60) as response, partial.open("wb") as stream:
            shutil.copyfileobj(response, stream, 1024 * 1024)
        if remote.sha256(partial) != expected:
            partial.unlink()
            raise RuntimeError(f"{name}: SHA-256 does not match the pinned value; not used")
        os.replace(partial, path)


def as_wav(source: Path, scratch: Path) -> tuple[Path, bool]:
    """The file SliceLab hashes: a mono/stereo WAV as-is (the plugin sends those unchanged), anything else converted
    to 24-bit WAV (the plugin would convert it with its own encoder, so its key could not be predicted here)."""
    import soundfile as sf

    try:
        info = sf.info(source)
        if info.format in ("WAV", "WAVEX") and info.channels in (1, 2) and info.frames > 0:
            return source, False
    except (RuntimeError, OSError):
        pass
    target = scratch / (source.stem + ".wav")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "2", "-c:a", "pcm_s24le", str(target)], check=True, timeout=1800)
    return target, True


def cached(folder: Path, key: str, input_hash: str) -> bool:
    try:
        manifest = json.loads((folder / "manifest.json").read_text())
        client.validate_manifest(manifest, key, input_hash, allow_colab=True)
        client.validate_files(manifest, folder)
        return True
    except (OSError, ValueError, client.WorkerError):
        return False


def separate_one(source: Path, out: Path, model_dir: Path, scratch: Path, versions: dict) -> dict:
    wav, converted = as_wav(source, scratch)
    input_hash = remote.sha256(wav)
    key = client.result_key(input_hash)
    folder = out / key
    if cached(folder, key, input_hash):
        return {"file": source.name, "key": key, "state": "cached", "folder": str(folder)}
    started = time.monotonic()
    job = scratch / key
    files, gains, (rate, channels, frames) = remote.run_recipe(wav, job / "work", job / "output", model_dir, lambda detail: print(f"  {source.name}: {detail}", flush=True))
    manifest = {"schema": 1, "worker_version": remote.VERSION, "job_id": key, "input_sha256": input_hash, "model": remote.MODEL, "model_sha256": remote.MODEL_SHA256, "config_sha256": remote.CONFIG_SHA256, "sample_rate": rate, "channels": channels, "frames": frames, "files": files, "runtime": versions, "settings": remote.SETTINGS, "processing_gain": gains, "provenance": {**remote.PROVENANCE, "source_name": source.name, "converted_to_wav": converted}}
    staged = out / f".{key}.partial"
    if staged.exists():
        shutil.rmtree(staged)
    staged.mkdir(parents=True)
    for stem in remote.STEMS:
        shutil.copyfile(job / "output" / f"{stem}.wav", staged / f"{stem}.wav")
    if converted:
        shutil.copyfile(wav, staged / "source.wav")
    client.validate_files(manifest, staged)
    remote.atomic_json(staged / "manifest.json", manifest)
    if folder.exists():
        shutil.rmtree(folder)
    os.replace(staged, folder)
    shutil.rmtree(job, ignore_errors=True)
    return {"file": source.name, "key": key, "state": "separated", "seconds": round(time.monotonic() - started, 1), "folder": str(folder), "load_in_slicelab": str(folder / "source.wav") if converted else source.name}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="result cache, e.g. /content/drive/MyDrive/SliceLab/stems")
    parser.add_argument("--models", required=True, type=Path, help="model folder, e.g. /content/drive/MyDrive/SliceLab/models")
    args = parser.parse_args()
    import torch

    if not torch.cuda.is_available():
        print("No CUDA GPU. In Colab: Runtime > Change runtime type > T4 GPU, then run again.", file=sys.stderr)
        return 2
    versions = {**remote.runtime_versions(), "runner": "colab", "gpu": torch.cuda.get_device_name(0)}
    if versions["audio_separator"] != remote.RUNTIME["audio_separator"]:
        print(f"audio-separator {versions['audio_separator']} installed; the recipe pins {remote.RUNTIME['audio_separator']}", file=sys.stderr)
        return 2
    fetch_models(args.models)
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix="slicelab-stems-") as scratch:
        for source in args.inputs:
            if not source.is_file():
                continue
            try:
                row = separate_one(source.resolve(), args.out, args.models, Path(scratch), versions)
            except Exception as error:  # one bad file must not stop the batch
                row = {"file": source.name, "state": "error", "detail": f"{type(error).__name__}: {str(error)[:300]}"}
            print(json.dumps(row), flush=True)
            rows.append(row)
    index = args.out / "index.jsonl"
    with index.open("a", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps({**row, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
    return 1 if any(row["state"] == "error" for row in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
