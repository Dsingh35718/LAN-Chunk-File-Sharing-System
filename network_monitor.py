"""Network monitor: receive transfer events, write CSV, print/download metrics."""
import argparse
import csv
import datetime
import socketserver
import threading
from collections import defaultdict
from pathlib import Path
from common import BIND_HOST, MONITOR_PORT, recv_json, send_json

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "results" / "network_events.csv"
FIELDS = ["timestamp", "event", "actor", "file", "chunk", "source", "size",
        "seconds", "throughput_mbps", "retries", "peer_chunks", "destination"]
write_lock = threading.Lock()


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            event = recv_json(self.request)
            if not isinstance(event, dict) or "event" not in event:
                raise ValueError("Invalid event")
            with write_lock:
                with OUTPUT.open("a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
                    writer.writerow(event)
            if event.get("event") == "file_download":
                print(f"DOWNLOAD {event.get('actor')} {event.get('file')} "
                    f"{event.get('seconds')}s {event.get('throughput_mbps')} Mbps "
                    f"peer chunks={event.get('peer_chunks')} retries={event.get('retries')}", flush=True)
            send_json(self.request, {"ok": True})
        except (OSError, ValueError, ConnectionError):
            pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def summarize():
    if not OUTPUT.exists():
        print("No monitor data yet. Run a download first.")
        return
    with OUTPUT.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    downloads = [r for r in rows if r["event"] == "file_download"]
    if not downloads:
        print("No completed download events yet.")
        return
    print("\nCOMPLETED DOWNLOADS")
    for r in downloads:
        print(f"{r['actor']:6} {r['file']:12} "
            f"{r['seconds']:>8}s  {r['throughput_mbps']:>8} Mbps  "
            f"peer chunks={r['peer_chunks']}  retries={r['retries']}")
    print("\nNote: 'retries' counts failed chunk fetch attempts, NOT TCP packet retransmissions.")
    print("TCP retransmissions need OS packet capture (Wireshark/tcpdump).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", action="store_true", help="Print completed transfers from CSV")
    args = parser.parse_args()
    if args.summary:
        summarize()
    else:
        OUTPUT.parent.mkdir(exist_ok=True)
        if not OUTPUT.exists() or OUTPUT.stat().st_size == 0:
            with OUTPUT.open("w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=FIELDS).writeheader()
        with Server((BIND_HOST, MONITOR_PORT), Handler) as server:
            print(f"MONITOR listening on {BIND_HOST}:{MONITOR_PORT} -> {OUTPUT}", flush=True)
            server.serve_forever()