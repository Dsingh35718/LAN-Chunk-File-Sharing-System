"""Show the node IP and example settings for Tailscale networking."""
import os
import subprocess

try:
    ip = subprocess.check_output(["tailscale", "ip", "-4"], text=True, timeout=5).strip()
except (FileNotFoundError, subprocess.SubprocessError) as exc:
    print("Tailscale CLI unavailable or not signed in.")
    print("Install and connect Tailscale on each computer (https://tailscale.com/download).")
    print("If the desktop app is connected but the command is unavailable, copy its 100.x.y.z address.")
    print("Then set PEER_HOST or SEED_HOST manually; details in TAILSCALE_SETUP.md.")
else:
    print(f"This device's Tailscale IPv4: {ip}")
    print("On this computer, before starting a seed: export SEED_HOST=" + ip)
    print("On this computer, before starting a peer: export PEER_HOST=" + ip)
    print("On ALL computers, export TRACKER_HOST=<tracker computer's 100.x.y.z IP>")
    print("On ALL computers, export MONITOR_HOST=<monitor computer's 100.x.y.z IP>")
    print("Optionally export NETWORK_MODE=tailscale to advertise automatically.")
