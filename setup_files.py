"""Create five sample .txt files so students can demonstrate chunk sharing."""
from pathlib import Path

BASE = Path(__file__).resolve().parent
for folder in ("shared_files", "peer_data", "results"):
    (BASE / folder).mkdir(exist_ok=True)

for number in range(1, 6):
    file = BASE / "shared_files" / f"file{number}.txt"
    if file.exists():
        print(f"Already exists (preserved): {file.name}")
        continue
    line = (f"File {number}: LAN peer-to-peer chunk sharing demonstration. "
            f"TCP sockets, tracker, seed, and five peers.\n")
    # ~50-150 KB each, enough to create several 16-KiB chunks
    content = line * (650 + number * 180)
    file.write_text(content, encoding="utf-8")
    print(f"Created {file.name}: {file.stat().st_size:,} bytes")
