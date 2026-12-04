# LAN Chunk File Sharing System

![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)
![Protocol](https://img.shields.io/badge/Protocol-TCP-007ACC.svg)
![Tests](<https://img.shields.io/badge/Tests-4%20Passed-2EA44F.svg>)
![Status](<https://img.shields.io/badge/Status-Academic%20Project-blue.svg>)

## Project Overview

A Python-based peer-to-peer file sharing system developed for
CS 5710: Computer Networks at SUNY Old Westbury, Fall 2026.

## Team Members

- Darshdeep Singh
- Philip Altidor
- Teshaun Francis

## Key Features

- TCP socket programming
- Peer-to-peer file sharing
- Centralized tracker and seed server
- Five peer clients
- 16 KiB file chunks
- JSON messaging and Base64 encoding
- Merkle tree integrity verification
- SHA-256 file verification
- Tailscale connectivity
- Wireshark packet analysis
- Network performance benchmarking

## System Architecture

```mermaid
flowchart TD
    T[Tracker Server]
    S[Seed Server]
    P1[Peer 1]
    P2[Peer 2]
    P3[Peer 3]
    P4[Peer 4]
    P5[Peer 5]
    M[Network Monitor]

    P1 <--> T
    P2 <--> T
    P3 <--> T
    P4 <--> T
    P5 <--> T

    S --> P1
    P1 --> P2
    P1 --> P3
    P2 --> P4
    P2 --> P5

    S -.-> M
    P1 -.-> M
    P2 -.-> M
```

Illustrative peer-assisted network architecture.

## Experimental Results

Recorded benchmark results from ten trials per configuration
using two peers on one computer.

| Metric                   |   Seed-only | Peer-assisted |
| ------------------------ | ----------: | ------------: |
| Seed chunk transmissions |          10 |             5 |
| Combined download time   | About 11 ms |   About 11 ms |
| Verified downloads       |       20/20 |         20/20 |

Peer-assisted sharing reduced seed chunk transmissions
by 50% in this controlled experiment.

## Unit Testing

All four Merkle tree unit tests passed.

## Limitations

- Supports nonempty text files.
- Supports five configured peer identities.
- Tracker information is stored in memory.
- MD5 Merkle proofs detect corruption, not authentication.
- No application-level encryption or authentication.
- Loopback results do not represent all network conditions.

## Requirements

- Python 3.10 or newer
- macOS, Linux, or Windows
- Tailscale (optional)
- Wireshark (optional)
- Automated unit testing is configured for Python 3.10,
  3.11, 3.12, 3.13, and 3.14 using GitHub Actions.

The core project uses the Python standard library.

### Clone the Repository

```bash
git clone https://github.com/Dsingh35718/LAN-Chunk-File-Sharing-System.git
cd LAN-Chunk-File-Sharing-System
```

### Prepare Sample Files

```bash
python3 setup_files.py
```

### Run on One Computer

Open five terminal tabs in the project folder.

Run the following configuration in each terminal:

```bash
export NETWORK_MODE=local TRACKER_HOST=127.0.0.1 TRACKER_PORT=5500
export BIND_HOST=127.0.0.1 MONITOR_HOST=127.0.0.1
export SEED_HOST=127.0.0.1 PEER_HOST=127.0.0.1
```

Start one program per terminal in the following order:

| Terminal | Component | Command                        |
| -------- | --------- | ------------------------------ |
| 1        | Tracker   | `python3 tracker_server.py`  |
| 2        | Monitor   | `python3 network_monitor.py` |
| 3        | Seed      | `python3 seed_server.py`     |
| 4        | Peer 1    | `python3 peer1.py`           |
| 5        | Peer 2    | `python3 peer2.py`           |

In Peer 1, enter:

```text
download file1.txt
```

Wait for VERIFIED and leave Peer 1 running.

In Peer 2, enter:

```text
download file1.txt
```

With empty caches, Peer 1 should receive chunks from the
seed, while Peer 2 should receive chunks from Peer 1.

### Peer Commands

| Command                | Description                     |
| ---------------------- | ------------------------------- |
| `files`              | List available files            |
| `peers`              | List registered peers           |
| `download file1.txt` | Download a file                 |
| `tree file1.txt`     | Display Merkle tree information |
| `quit`               | Exit the peer                   |

### Run on Separate Computers with Tailscale

Connect all participating computers to the same authorized
Tailscale network.

On the host computer, configure each service terminal:

```bash
printf 'Host Tailscale IPv4: '
read -r HOST_IP
export NETWORK_MODE=tailscale TRACKER_PORT=5500
export BIND_HOST="$HOST_IP" TRACKER_HOST="$HOST_IP"
export SEED_HOST="$HOST_IP" MONITOR_HOST="$HOST_IP"
```

Start the tracker, monitor, and seed.

On each peer computer, configure its terminal:

```bash
printf 'Host Tailscale IPv4: '
read -r TRACKER_HOST
printf 'This peer Tailscale IPv4: '
read -r PEER_HOST
export TRACKER_HOST PEER_HOST NETWORK_MODE=tailscale TRACKER_PORT=5500
export MONITOR_HOST="$TRACKER_HOST" BIND_HOST="$PEER_HOST"
```

Start Peer 1 and Peer 2 on their respective computers.

### Network Ports

| Component                           | TCP Port |
| ----------------------------------- | -------: |
| Tracker (recommended configuration) |     5500 |
| Seed                                |     5001 |
| Monitor                             |     5002 |
| Peer 1                              |     6101 |
| Peer 2                              |     6102 |
| Peer 3                              |     6103 |
| Peer 4                              |     6104 |
| Peer 5                              |     6105 |

### Run Unit Tests

```bash
python3 -m unittest test_merkle.py -v
```

### Network Monitoring

```bash
python3 network_monitor.py --summary
```

### Performance Benchmark

Stop all running project services before starting the benchmark.

```bash
python3 benchmark_seed_vs_peer.py --trials 10 --output seed_vs_peer.csv
```

### Wireshark Analysis

Use the loopback interface for local testing or the
Tailscale tunnel interface for multi-computer testing.

Wireshark display filter:

```text
tcp.port == 5001 || tcp.port == 6101
```

## Project Structure

```text
LAN-Chunk-File-Sharing-System/
├── README.md
├── .gitignore
├── common.py
├── merkle.py
├── tracker_server.py
├── seed_server.py
├── network_monitor.py
├── peer.py
├── peer1.py
├── peer2.py
├── peer3.py
├── peer4.py
├── peer5.py
├── setup_files.py
├── tailscale_check.py
├── test_merkle.py
├── benchmark_seed_vs_peer.py
└├── shared_files/
│   ├── file1.txt
│   ├── file2.txt
│   ├── file3.txt
│   ├── file4.txt
│   └── file5.txt
└── docs/
    ├── Project_Report.pdf
    └── Project_Presentation.pptx
```

## Project Documentation

| Document                                              | Description                                                      |
| ----------------------------------------------------- | ---------------------------------------------------------------- |
| [Project Report](docs/Project_Report.pdf)              | System design, implementation, testing, and experimental results |
| [Project Presentation](docs/Project_Presentation.pptx) | Project architecture, demonstration, and performance evaluation  |

## Technologies Used

- Python
- TCP/IP Socket Programming
- JSON and Base64
- Merkle Trees
- MD5 and SHA-256
- Tailscale
- Wireshark
- Git and GitHub
- Python unittest

This project was developed for educational purposes
to demonstrate computer networking, distributed systems,
peer-to-peer communication, and file integrity verification.

Use only on authorized networks.          

![Python Unit Tests](https://github.com/Dsingh35718/LAN-Chunk-File-Sharing-System/actions/workflows/python-tests.yml/badge.svg)




## Fresh-Clone Reproducibility Verification

The project was independently cloned from GitHub and tested
on December 3, 2026, using macOS.

All four Merkle tree unit tests passed, and 20 benchmark
trials were completed successfully.

### Fresh-Clone Benchmark Results

| Metric                | Seed-only | Peer-assisted |
| --------------------- | --------: | ------------: |
| Trials                |        10 |            10 |
| Median download time  |  21.00 ms |      21.70 ms |
| Minimum download time |  19.10 ms |      19.90 ms |
| Maximum download time |  25.90 ms |      26.80 ms |
| Seed bytes per trial  |   162,680 |        81,340 |
| Peer bytes per trial  |         0 |        81,340 |
| Verified downloads    |     20/20 |         20/20 |
| Verification success  |      100% |          100% |

### Key Findings

- 50% reduction in seed server data transmission.
- 40 out of 40 benchmark downloads verified successfully.
- All four Merkle tree unit tests passed.
- Comparable median download times.
- Successful reproduction from a fresh GitHub clone.

The results demonstrate reduced seed server workload
without a substantial increase in download time in this
controlled local experiment.

[Download Benchmark Results](benchmarks/fresh_clone_benchmark.csv)
