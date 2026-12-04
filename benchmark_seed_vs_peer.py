"""Compare two sequential, verified downloads with and without peer sources."""

import argparse
from contextlib import ExitStack
import csv
import hashlib
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


PROJECT = Path(__file__).resolve().parent
FILE = "file1.txt"
CONDITIONS = ("seed_only", "peer_assisted")
MODULES = (
    "common.py", "merkle.py", "tracker_server.py", "seed_server.py",
    "network_monitor.py", "peer.py", "peer1.py", "peer2.py",
)

# Both conditions use the real tracker RPCs. Only the set of eligible chunk
# sources changes. Both peers still register, announce chunks, and listen.
PEER_RUNNER = """
import runpy
import sys
import common

condition, peer = sys.argv[1:]
request_tracker = common.tracker

def tracker(request):
    response = request_tracker(request)
    if condition == "seed_only" and request["action"] == "sources":
        response["sources"] = [source for source in response["sources"]
                               if source["role"] == "seed"]
    return response

common.tracker = tracker
sys.argv = [peer + ".py"]
runpy.run_module(peer, run_name="__main__")
"""


def wait_for(process, log, marker):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        output = log.read_text()
        if marker in output:
            return
        if process.poll() is not None or "ERROR:" in output:
            break
        time.sleep(0.005)
    raise RuntimeError(f"{log.name}: expected {marker!r}\n{output}")


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    if process.stdin is not None:
        process.stdin.close()


def run_trial(directory, trial, condition, original, checksum):
    env = dict(os.environ, NETWORK_MODE="local", BIND_HOST="127.0.0.1",
               TRACKER_HOST="127.0.0.1", TRACKER_PORT="5500",
               SEED_HOST="127.0.0.1", SEED_PORT="5001",
               MONITOR_HOST="127.0.0.1", MONITOR_PORT="5002",
               PEER_HOST="127.0.0.1", PEER_PORT_BASE="6100", MERKLE_HASH="md5")
    for module in MODULES:
        shutil.copyfile(PROJECT / module, directory / module)
    seed_folder = directory / "shared_files"
    seed_folder.mkdir()
    (seed_folder / FILE).write_bytes(original)

    with ExitStack() as processes:
        def start(name, marker, args, interactive=False):
            log = directory / f"{name}.log"
            with log.open("w") as output:
                process = subprocess.Popen(
                    [sys.executable, "-u", *args], cwd=directory, env=env,
                    stdin=subprocess.PIPE if interactive else subprocess.DEVNULL,
                    stdout=output, stderr=subprocess.STDOUT, text=True,
                )
            processes.callback(stop_process, process)
            wait_for(process, log, marker)
            return process, log

        for name, marker in (
            ("tracker_server", "TRACKER listening"),
            ("network_monitor", "MONITOR listening"),
            ("seed_server", f"{FILE}:"),
        ):
            start(name, marker, [f"{name}.py"])
        peers = {
            name: start(name, "Commands:", ["-c", PEER_RUNNER, condition, name],
                        interactive=True)
            for name in ("peer1", "peer2")
        }
        for name, (process, log) in peers.items():
            process.stdin.write(f"download {FILE}\n")
            process.stdin.flush()
            wait_for(process, log, "VERIFIED")
            downloaded = directory / "peer_data" / name / "downloads" / FILE
            if downloaded.read_bytes() != original:
                raise RuntimeError(f"{name} did not reproduce the original bytes")

    with (directory / "results" / "network_events.csv").open(newline="") as events:
        rows = list(csv.DictReader(events))
    for name in peers:
        chunks = [r for r in rows if r["event"] == "chunk_download" and r["actor"] == name]
        downloads = [r for r in rows if r["event"] == "file_download" and r["actor"] == name]
        expected_source = "peer1" if condition == "peer_assisted" and name == "peer2" else "seed"
        chunk_count = (len(original) + 16383) // 16384
        source_bytes = sum(int(r["size"]) for r in chunks)
        if (len(downloads) != 1 or source_bytes != len(original)
                or {r["source"] for r in chunks} != {expected_source}
                or sorted(int(r["chunk"]) for r in chunks) != list(range(chunk_count))):
            raise RuntimeError(f"Unexpected transfer events for {condition}, trial {trial}, {name}")
        yield {
            "trial": trial, "condition": condition, "peer": name, "file": FILE,
            "seconds": downloads[0]["seconds"], "chunks": len(chunks),
            "seed_bytes": source_bytes if expected_source == "seed" else 0,
            "peer_bytes": source_bytes if expected_source != "seed" else 0,
            "verified_sha256": checksum, "app_retries": downloads[0]["retries"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10, help="trials per condition")
    parser.add_argument("--output", type=Path, required=True, help="path for a new CSV")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be at least 1")
    if args.output.exists():
        parser.error("--output must point to a new file")

    original = (PROJECT / "shared_files" / FILE).read_bytes()
    checksum = hashlib.sha256(original).hexdigest()
    rows = []
    for trial in range(1, args.trials + 1):
        order = CONDITIONS if trial % 2 else reversed(CONDITIONS)
        for condition in order:
            with TemporaryDirectory(prefix="seed-vs-peer-") as directory:
                rows.extend(run_trial(Path(directory), trial, condition, original, checksum))
            print(f"Trial {trial}: {condition} completed", flush=True)

    with args.output.open("x", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for condition in CONDITIONS:
        selected = [r for r in rows if r["condition"] == condition]
        totals = [
            sum(float(r["seconds"]) for r in selected if r["trial"] == trial) * 1000
            for trial in range(1, args.trials + 1)
        ]
        print(f"{condition}: median {median(totals):.2f} ms "
              f"(range {min(totals):.2f}–{max(totals):.2f} ms), "
              f"seed bytes/trial {sum(r['seed_bytes'] for r in selected) // args.trials:,}, "
              f"peer bytes/trial {sum(r['peer_bytes'] for r in selected) // args.trials:,}, "
              f"{len(selected)} verified downloads")


if __name__ == "__main__":
    main()
