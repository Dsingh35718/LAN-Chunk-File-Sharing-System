"""Merkle tree made from lists of leaf hashes and their parent levels.

MD5 is the default ONLY for quick accidental-corruption checks in this class demo.
It must not be used to authenticate untrusted data. The file SHA-256 is retained.
"""
import hashlib
import os

ALGORITHMS = {"md5", "sha1", "sha256"}
DEFAULT_ALGORITHM = os.getenv("MERKLE_HASH", "md5").lower()


def digest(data, algorithm):
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unsupported Merkle hash: {algorithm}")
    # usedforsecurity=False permits teaching use of MD5 on some Python builds.
    return hashlib.new(algorithm, data, usedforsecurity=False).digest()



def leaf_hash(data, algorithm):
    # Distinguish leaves from interior nodes using different prefixes.
    return digest(b"\x00" + data, algorithm).hex()


def parent_hash(left, right, algorithm):
    return digest(b"\x01" + bytes.fromhex(left) + bytes.fromhex(right), algorithm).hex()


def build_levels(leaves, algorithm):
    """List-of-lists tree: level 0 is leaf hashes; final level is root.

    An odd final node is duplicated to make the level pairable.
    """
    if not leaves:
        raise ValueError("Merkle tree requires at least one leaf")
    level = list(leaves)
    levels = [level]
    while len(level) > 1:
        level = [parent_hash(level[i], level[i + 1] if i + 1 < len(level) else level[i], algorithm)
                 for i in range(0, len(level), 2)]
        levels.append(level)
    return levels


def proof_for(levels, index):
    """Return a path of sibling hashes and their positions from a leaf to root."""
    if not 0 <= index < len(levels[0]):
        raise ValueError("Invalid Merkle leaf index")
    path = []
    for level in levels[:-1]:
        sibling = index ^ 1
        if sibling >= len(level):
            sibling = index  # duplicate the unmatched node
        path.append({"side": "left" if sibling < index else "right", "hash": level[sibling]})
        index //= 2
    return path


def verify_proof(data, index, path, expected_root, algorithm):
    """Check chunk against a manifest's Merkle root using its sibling path."""
    if index < 0 or not isinstance(path, list):
        return False
    value = leaf_hash(data, algorithm)
    for step in path:
        expected_side = "left" if index % 2 else "right"
        if step.get("side") != expected_side:
            return False
        try:
            if expected_side == "left":
                value = parent_hash(step["hash"], value, algorithm)
            else:
                value = parent_hash(value, step["hash"], algorithm)
        except (KeyError, ValueError, TypeError):
            return False
        index //= 2
    return value == expected_root


def make_manifest(name, raw, chunk_size, algorithm=DEFAULT_ALGORITHM):
    if not raw:
        raise ValueError("This demo only shares nonempty text files")
    pieces = [raw[i:i + chunk_size] for i in range(0, len(raw), chunk_size)]
    leaves = [leaf_hash(piece, algorithm) for piece in pieces]
    levels = build_levels(leaves, algorithm)
    return {
        "name": name,
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "chunk_size": chunk_size,
        "merkle": {"algorithm": algorithm, "root": levels[-1][0]},
        "chunks": [{"index": i, "size": len(piece), "leaf_hash": leaves[i]}
                   for i, piece in enumerate(pieces)]
    }


def validate_manifest(manifest):
    """Recompute the advertised root from the ordered leaf-hash list."""
    metadata = manifest["merkle"]
    algorithm = metadata["algorithm"]
    leaves = []
    if not manifest.get("chunks"):
        raise ValueError("Manifest has no chunks")
    digest_length = len(digest(b"", algorithm).hex())
    for index, item in enumerate(manifest["chunks"]):
        leaf = item["leaf_hash"]
        if item["index"] != index or len(leaf) != digest_length:
            raise ValueError("Malformed chunk entry")
        bytes.fromhex(leaf)
        leaves.append(leaf)
    levels = build_levels(leaves, algorithm)
    if levels[-1][0] != metadata["root"]:
        raise ValueError("Merkle root does not match manifest leaves")
    return levels


def verify_chunk(data, item, index, path, manifest):
    algo = manifest["merkle"]["algorithm"]
    return (len(data) == item["size"] and
            leaf_hash(data, algo) == item["leaf_hash"] and
            isinstance(path, list) and
            len(path) == ((len(manifest["chunks"]) - 1).bit_length()) and
            verify_proof(data, index, path, manifest["merkle"]["root"], algo))
