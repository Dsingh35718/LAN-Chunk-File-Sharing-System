"""Small, length-prefixed JSON protocol shared by all project processes."""
import json
import os
import socket
import subprocess
import ipaddress
import struct
import time

TRACKER_HOST = os.getenv("TRACKER_HOST", "127.0.0.1")
TRACKER_PORT = int(os.getenv("TRACKER_PORT", "5000"))
SEED_PORT = int(os.getenv("SEED_PORT", "5001"))
MONITOR_HOST = os.getenv("MONITOR_HOST", TRACKER_HOST)
MONITOR_PORT = int(os.getenv("MONITOR_PORT", "5002"))
BIND_HOST = os.getenv("BIND_HOST", "0.0.0.0")
NETWORK_MODE = os.getenv("NETWORK_MODE", "local").lower()


def advertised_host(env_name):
    """Use explicitly provided IP; otherwise Tailscale IP when NETWORK_MODE=tailscale."""
    explicit = os.getenv(env_name)
    if explicit:
        return explicit
    if NETWORK_MODE != "tailscale":
        return "127.0.0.1"
    try:
        address = subprocess.check_output(
            ["tailscale", "ip", "-4"], stderr=subprocess.STDOUT,
            text=True, timeout=5).strip()
        ipaddress.IPv4Address(address)
        return address
    except (FileNotFoundError, subprocess.SubprocessError, ValueError) as exc:
        raise RuntimeError(
            f"Cannot discover Tailscale IP: {exc}. "
            f"Install/sign in to Tailscale or export {env_name}=YOUR_TAILSCALE_IP"
        ) from exc


PEER_HOST = os.getenv("PEER_HOST", "127.0.0.1")
PEER_PORT_BASE = int(os.getenv("PEER_PORT_BASE", "6100"))
CHUNK_SIZE = 16 * 1024  # 16 KiB = multiple pieces in each demo text file
MAX_MESSAGE_BYTES = 4 * 1024 * 1024


def recv_exact(sock, size):
    if size < 0 or size > MAX_MESSAGE_BYTES:
        raise ValueError("Invalid message size")
    chunks = []
    remaining = size
    while remaining:
        data = sock.recv(min(remaining, 65536))
        if not data:
            raise ConnectionError("Connection closed")
        chunks.append(data)
        remaining -= len(data)
    return b"".join(chunks)


def send_json(sock, obj):
    raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ValueError("Message too large")
    sock.sendall(struct.pack("!I", len(raw)) + raw)


def recv_json(sock):
    length = struct.unpack("!I", recv_exact(sock, 4))[0]
    if length > MAX_MESSAGE_BYTES:
        raise ValueError("Message too large")
    return json.loads(recv_exact(sock, length).decode("utf-8"))


def rpc(host, port, obj, timeout=8):
    with socket.create_connection((host, int(port)), timeout=timeout) as conn:
        conn.settimeout(timeout)
        send_json(conn, obj)
        return recv_json(conn)


def tracker(obj):
    result = rpc(TRACKER_HOST, TRACKER_PORT, obj)
    if not result.get("ok"):
        raise RuntimeError(result.get("error", "Tracker request failed"))
    return result


def clean_name(filename):
    """Only bare .txt names are supported by this teaching demo."""
    if (not isinstance(filename, str) or not filename or
            os.path.basename(filename) != filename or
            filename in (".", "..") or not filename.endswith(".txt") or
            any(c in filename for c in ("/", "\\", "\0"))):
        raise ValueError("Use a bare .txt name such as file1.txt")
    return filename


def report(event, **fields):
    """Best effort: transfers still work when the monitor isn't running."""
    try:
        rpc(MONITOR_HOST, MONITOR_PORT, {"event": event, "timestamp": time.time(), **fields}, timeout=0.8)
    except (OSError, ValueError, ConnectionError):
        pass
