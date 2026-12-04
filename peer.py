"""One reusable peer implementation; peer1.py ... peer5.py launch this class."""
import argparse
import base64
import random
import socketserver
import threading
import time
from pathlib import Path

from common import (BIND_HOST, CHUNK_SIZE, PEER_PORT_BASE, advertised_host, clean_name,
                    recv_json, report, rpc, send_json, tracker)
from merkle import make_manifest, validate_manifest, leaf_hash, proof_for, verify_chunk, build_levels
import hashlib

BASE = Path(__file__).resolve().parent


class ChunkHandler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            req = recv_json(self.request)
            if req.get("action") != "get_chunk":
                raise ValueError("Use get_chunk")
            name = clean_name(req["file"])
            index = int(req["index"])
            if index < 0:
                raise ValueError("Invalid chunk")
            path = self.server.peer.chunk_path(name, index)
            if not path.is_file():
                raise FileNotFoundError("Peer does not have that chunk")
            data = path.read_bytes()
            manifest, levels = self.server.peer.get_manifest_and_levels(name)
            item = manifest["chunks"][index]
            algo = manifest["merkle"]["algorithm"]
            if leaf_hash(data, algo) != item["leaf_hash"]:
                raise ValueError("Local chunk failed Merkle leaf hash")
            send_json(self.request, {"ok": True, "data": base64.b64encode(data).decode("ascii"),
                                     "merkle_proof": proof_for(levels, index)})
            report("chunk_sent", actor=self.server.peer.peer_id, file=name,
                   chunk=index, size=len(data), destination=str(self.client_address))
        except (ValueError, KeyError, FileNotFoundError, OSError, ConnectionError) as e:
            try:
                send_json(self.request, {"ok": False, "error": str(e)})
            except OSError:
                pass


class ChunkServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class Peer:
    def __init__(self, number):
        self.peer_id = f"peer{number}"
        self.port = PEER_PORT_BASE + number
        self.folder = BASE / "peer_data" / self.peer_id
        self.chunk_folder = self.folder / "chunks"
        self.download_folder = self.folder / "downloads"
        self.chunk_folder.mkdir(parents=True, exist_ok=True)
        self.download_folder.mkdir(parents=True, exist_ok=True)
        self.manifest_cache = {}  # file -> manifest and tree levels
        self.server = ChunkServer((BIND_HOST, self.port), ChunkHandler)
        self.server.peer = self
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        tracker({"action": "register_peer", "peer_id": self.peer_id,
                 "host": advertised_host("PEER_HOST"), "port": self.port})
        print(f"{self.peer_id} listening on {BIND_HOST}:{self.port}", flush=True)
        self.announce_saved_chunks()

    def get_manifest_and_levels(self, name):
        if name not in self.manifest_cache:
            manifest = tracker({"action": "manifest", "file": name})["manifest"]
            levels = validate_manifest(manifest)
            self.manifest_cache[name] = (manifest, levels)
        return self.manifest_cache[name]

    def chunk_path(self, name, index):
        name = clean_name(name)
        return self.chunk_folder / f"{name}.part{index:04d}"

    def announce_saved_chunks(self):
        """After restarting, tell tracker which valid cached chunks we still own."""
        try:
            entries = tracker({"action": "catalog"})["files"]
            for entry in entries:
                name = entry["name"]
                manifest, _ = self.get_manifest_and_levels(name)
                for item in manifest["chunks"]:
                    index = item["index"]
                    chunk = self.chunk_path(name, index)
                    if chunk.is_file() and leaf_hash(chunk.read_bytes(), manifest["merkle"]["algorithm"]) == item["leaf_hash"]:
                        tracker({"action": "announce", "peer_id": self.peer_id,
                                 "file": name, "index": index})
        except (OSError, RuntimeError) as exc:
            print(f"Cache registration skipped: {exc}")

    def publish(self, filepath):
        """Make a local .txt file available directly from this peer to other peers."""
        source_path = Path(filepath).expanduser()
        if not source_path.is_file():
            raise ValueError("Local file not found")
        name = clean_name(source_path.name)
        raw = source_path.read_bytes()
        if not raw:
            raise ValueError("For this demo, publish a nonempty text file")
        manifest = make_manifest(name, raw, CHUNK_SIZE)
        chunks = [raw[i:i + CHUNK_SIZE] for i in range(0, len(raw), CHUNK_SIZE)]
        # Keep complete local verified copy. Don't overwrite files registered by others.
        tracker({"action": "register_file", "peer_id": self.peer_id, "manifest": manifest})
        self.manifest_cache[name] = (manifest, validate_manifest(manifest))
        for i, data in enumerate(chunks):
            self.chunk_path(name, i).write_bytes(data)
        print(f"PUBLISHED {name}: {len(raw):,} bytes / {len(chunks)} chunks", flush=True)
        report("file_published", actor=self.peer_id, file=name, size=len(raw))

    def show_tree(self, name):
        name = clean_name(name)
        manifest, levels = self.get_manifest_and_levels(name)
        print(f"Merkle tree: {name}")
        print(f"  algorithm: {manifest['merkle']['algorithm']}")
        print(f"  chunks/leaves: {len(levels[0])}")
        for i, level in enumerate(levels):
            print(f"  level {i}: {len(level)} node(s)")
        print(f"  root: {manifest['merkle']['root']}")
        print(f"  proof length for first chunk: {len(proof_for(levels, 0))}")
        print("  file also checked with SHA-256 after download")

    def list_files(self):
        entries = tracker({"action": "catalog"})["files"]
        if not entries:
            print("No files registered; start seed_server.py")
        for item in entries:
            print(f"  {item['name']}: {item['size']:,} bytes ({item['chunks']} chunks)")

    def list_peers(self):
        for node in tracker({"action": "peers"})["nodes"]:
            print(f"  {node['id']}: {node['host']}:{node['port']} ({node['role']})")

    def download(self, name):
        name = clean_name(name)
        manifest, _ = self.get_manifest_and_levels(name)
        started = time.perf_counter()
        retries = 0
        peer_chunks = 0
        total_chunks = len(manifest["chunks"])
        print(f"Downloading {name}: {total_chunks} chunks", flush=True)

        for item in manifest["chunks"]:
            index = item["index"]
            path = self.chunk_path(name, index)
            if path.is_file() and leaf_hash(path.read_bytes(), manifest["merkle"]["algorithm"]) == item["leaf_hash"]:
                tracker({"action": "announce", "peer_id": self.peer_id,
                         "file": name, "index": index})
                continue

            sources = tracker({"action": "sources", "file": name, "index": index})["sources"]
            # Prefer other peers to the seed, proving real peer-to-peer transfers.
            peers = [s for s in sources if s["role"] == "peer" and s["id"] != self.peer_id]
            seeds = [s for s in sources if s["role"] == "seed"]
            random.shuffle(peers)
            successful = False
            for source in peers + seeds:
                try:
                    t0 = time.perf_counter()
                    response = rpc(source["host"], source["port"],
                                   {"action": "get_chunk", "file": name, "index": index}, timeout=10)
                    if not response.get("ok"):
                        raise RuntimeError(response.get("error", "Peer returned error"))
                    raw = base64.b64decode(response["data"], validate=True)
                    if not verify_chunk(raw, item, index, response.get("merkle_proof"), manifest):
                        raise ValueError("Chunk failed MD5/SHA Merkle verification")
                    # Atomic replacement: incomplete chunks should never be shared.
                    temp = path.with_suffix(path.suffix + ".tmp")
                    temp.write_bytes(raw)
                    temp.replace(path)
                    tracker({"action": "announce", "peer_id": self.peer_id,
                             "file": name, "index": index})
                    seconds = time.perf_counter() - t0
                    if source["role"] == "peer":
                        peer_chunks += 1
                    report("chunk_download", actor=self.peer_id, file=name, chunk=index,
                           source=source["id"], size=len(raw), seconds=round(seconds, 5))
                    print(f"  chunk {index + 1}/{total_chunks} <- {source['id']}", flush=True)
                    successful = True
                    break
                except (OSError, RuntimeError, ValueError, KeyError, ConnectionError) as exc:
                    retries += 1
                    print(f"  chunk {index} failed from {source['id']}: {exc}", flush=True)
            if not successful:
                raise RuntimeError(f"Could not download chunk {index} of {name}")

        output = self.download_folder / name
        with output.open("wb") as dest:
            for item in manifest["chunks"]:
                dest.write(self.chunk_path(name, item["index"]).read_bytes())
        full = output.read_bytes()
        if len(full) != manifest["size"] or hashlib.sha256(full).hexdigest() != manifest["sha256"]:
            output.unlink(missing_ok=True)
            raise RuntimeError("Downloaded file checksum mismatch")

        elapsed = time.perf_counter() - started
        mbps = (len(full) * 8 / elapsed / 1_000_000) if elapsed else 0
        report("file_download", actor=self.peer_id, file=name,
               size=len(full), seconds=round(elapsed, 4),
               throughput_mbps=round(mbps, 3), retries=retries, peer_chunks=peer_chunks)
        print(f"VERIFIED (Merkle-{manifest['merkle']['algorithm']} + SHA-256 file) {output}\n  {len(full):,} bytes in {elapsed:.3f}s "
              f"({mbps:.3f} Mbps), from peers: {peer_chunks} chunks, retries: {retries}", flush=True)
        return output

    def interactive(self):
        print("Commands: files | peers | tree file1.txt | download file1.txt | publish myfile.txt | quit")
        while True:
            try:
                command = input(f"{self.peer_id}> ").strip().split(maxsplit=1)
                if not command:
                    continue
                if command[0] == "quit":
                    return
                if command[0] == "files":
                    self.list_files()
                elif command[0] == "peers":
                    self.list_peers()
                elif command[0] == "tree" and len(command) == 2:
                    self.show_tree(command[1])
                elif command[0] == "download" and len(command) == 2:
                    self.download(command[1])
                elif command[0] == "publish" and len(command) == 2:
                    self.publish(command[1])
                else:
                    print("Use: files | peers | download file1.txt | publish myfile.txt | quit")
            except (RuntimeError, OSError, ValueError) as exc:
                print(f"ERROR: {exc}")
            except (KeyboardInterrupt, EOFError):
                print()
                return

    def close(self):
        try:
            tracker({"action": "unregister_peer", "peer_id": self.peer_id})
        except (OSError, RuntimeError):
            pass
        self.server.shutdown()
        self.server.server_close()


def main(number):
    parser = argparse.ArgumentParser(description=f"LAN file-sharing peer {number}")
    parser.add_argument("--download", action="append", metavar="FILE", help="Download without typing commands")
    parser.add_argument("--publish", action="append", metavar="PATH", help="Publish local text files without typing commands")
    parser.add_argument("--hold-seconds", type=float, default=0,
                        help="Keep sharing after --download for a given number of seconds")
    args = parser.parse_args()
    peer = Peer(number)
    try:
        if args.download or args.publish:
            for filepath in args.publish or []:
                peer.publish(filepath)
            for filename in args.download or []:
                peer.download(filename)
            if args.hold_seconds > 0:
                print(f"Sharing for {args.hold_seconds}s...")
                time.sleep(args.hold_seconds)
        else:
            peer.interactive()
    finally:
        peer.close()


if __name__ == "__main__":
    raise SystemExit("Launch with peer1.py, peer2.py, ... peer5.py")
