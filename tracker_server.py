"""Tracker: catalog of text files, seed/peer endpoints, and available chunks."""
import socketserver
import threading
from common import BIND_HOST, TRACKER_PORT, clean_name, recv_json, send_json
from merkle import validate_manifest

lock = threading.RLock()
nodes = {}      # peer id -> {id, host, port, role}
files = {}      # file name -> manifest with chunk hashes and full-file checksum
owners = {}     # file name -> {chunk index -> set(peer IDs)}


def process(request):
    action = request.get("action")
    with lock:
        if action == "register_seed":
            host, port = request["host"], int(request["port"])
            nodes["seed"] = {"id": "seed", "host": host, "port": port, "role": "seed"}
            for manifest in request["manifests"]:
                filename = clean_name(manifest["name"])
                validate_manifest(manifest)
                files[filename] = manifest
                owners[filename] = {i: {"seed"} for i in range(len(manifest["chunks"]))}
            return {"ok": True, "files": len(files)}

        if action == "register_file":
            peer = request["peer_id"]
            manifest = request["manifest"]
            name = clean_name(manifest["name"])
            if peer not in nodes or nodes[peer]["role"] != "peer":
                raise ValueError("Register this peer before publishing")
            if name in files:
                raise ValueError("A file with this name already exists; choose a new name")
            if not manifest.get("chunks") or not manifest.get("sha256"):
                raise ValueError("Invalid file manifest")
            validate_manifest(manifest)
            files[name] = manifest
            owners[name] = {i: {peer} for i in range(len(manifest["chunks"]))}
            return {"ok": True, "chunks": len(manifest["chunks"])}

        if action == "register_peer":
            peer = request["peer_id"]
            if not (peer.startswith("peer") and peer[4:].isdigit() and 1 <= int(peer[4:]) <= 5):
                raise ValueError("peer_id must be peer1 through peer5")
            nodes[peer] = {"id": peer, "host": request["host"],
                           "port": int(request["port"]), "role": "peer"}
            return {"ok": True}

        if action == "unregister_peer":
            peer = request["peer_id"]
            nodes.pop(peer, None)
            for each_file in owners.values():
                for chunk_owners in each_file.values():
                    chunk_owners.discard(peer)
            return {"ok": True}

        if action == "catalog":
            return {"ok": True, "files": [
                {"name": m["name"], "size": m["size"], "chunks": len(m["chunks"])}
                for m in sorted(files.values(), key=lambda x: x["name"])
            ]}

        if action == "manifest":
            name = clean_name(request["file"])
            if name not in files:
                raise ValueError("File not found")
            return {"ok": True, "manifest": files[name]}

        if action == "announce":
            name = clean_name(request["file"])
            index = int(request["index"])
            peer = request["peer_id"]
            if peer not in nodes or name not in files or not 0 <= index < len(files[name]["chunks"]):
                raise ValueError("Unknown peer, file, or chunk")
            owners[name][index].add(peer)
            return {"ok": True}

        if action == "sources":
            name = clean_name(request["file"])
            index = int(request["index"])
            if name not in files or not 0 <= index < len(files[name]["chunks"]):
                raise ValueError("Unknown file or chunk")
            return {"ok": True, "sources": [nodes[p] for p in sorted(owners[name][index]) if p in nodes]}

        if action == "peers":
            return {"ok": True, "nodes": list(nodes.values())}

    raise ValueError(f"Unknown action: {action}")


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            result = process(recv_json(self.request))
        except (KeyError, ValueError, TypeError, RuntimeError) as exc:
            result = {"ok": False, "error": str(exc)}
        except (OSError, ConnectionError):
            return
        try:
            send_json(self.request, result)
        except OSError:
            pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server((BIND_HOST, TRACKER_PORT), Handler) as server:
        print(f"TRACKER listening on {BIND_HOST}:{TRACKER_PORT}", flush=True)
        server.serve_forever()
