"""Seed server: split initial files into chunks and serve verified chunks."""
import base64
import socketserver
from pathlib import Path
from merkle import make_manifest, build_levels, proof_for, leaf_hash
from common import (BIND_HOST, CHUNK_SIZE, SEED_PORT, clean_name,
                    recv_json, report, send_json, tracker, advertised_host)

BASE = Path(__file__).resolve().parent
SOURCE = BASE / "shared_files"


def build_manifests():
    manifests = []
    for path in sorted(SOURCE.glob("*.txt")):
        raw = path.read_bytes()
        if raw:
            manifests.append(make_manifest(path.name, raw, CHUNK_SIZE))
    return manifests


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            req = recv_json(self.request)
            if req.get("action") != "get_chunk":
                raise ValueError("Use get_chunk")
            name = clean_name(req["file"])
            index = int(req["index"])
            if name not in self.server.manifests:
                raise ValueError("No such file")
            manifest = self.server.manifests[name]
            if not 0 <= index < len(manifest["chunks"]):
                raise ValueError("Invalid chunk index")
            with open(SOURCE / name, "rb") as f:
                f.seek(index * CHUNK_SIZE)
                chunk = f.read(CHUNK_SIZE)
            algo = manifest["merkle"]["algorithm"]
            if leaf_hash(chunk, algo) != manifest["chunks"][index]["leaf_hash"]:
                raise ValueError("Seed file changed: restart seed_server.py")
            proof = proof_for(self.server.levels[name], index)
            send_json(self.request, {"ok": True, "data": base64.b64encode(chunk).decode("ascii"),
                                     "merkle_proof": proof})
            report("chunk_sent", actor="seed", file=name, chunk=index, size=len(chunk), destination=str(self.client_address))
        except (KeyError, ValueError, OSError, ConnectionError) as e:
            try:
                send_json(self.request, {"ok": False, "error": str(e)})
            except OSError:
                pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    SOURCE.mkdir(exist_ok=True)
    manifests = build_manifests()
    if not manifests:
        raise SystemExit("No sample files found. Run: python3 setup_files.py")
    with Server((BIND_HOST, SEED_PORT), Handler) as server:
        server.manifests = {m["name"]: m for m in manifests}
        server.levels = {m["name"]: build_levels([c["leaf_hash"] for c in m["chunks"]],
                         m["merkle"]["algorithm"]) for m in manifests}
        # Set SEED_HOST to this computer's LAN IP when running on different computers.
        seed_address = advertised_host("SEED_HOST")
        tracker({"action": "register_seed", "host": seed_address,
                 "port": SEED_PORT, "manifests": manifests})
        print(f"SEED listening on {BIND_HOST}:{SEED_PORT}; shared {len(manifests)} files", flush=True)
        print(f"  Merkle tree hash: {manifests[0]['merkle']['algorithm']} (SHA-256 whole-file check retained)", flush=True)
        for m in manifests:
            print(f"  {m['name']}: {m['size']:,} bytes / {len(m['chunks'])} chunks", flush=True)
        server.serve_forever()
