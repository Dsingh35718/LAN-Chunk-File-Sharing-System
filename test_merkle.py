"""Run: python3 -m unittest test_merkle.py -v"""
import unittest
from merkle import (build_levels, leaf_hash, make_manifest, proof_for,
                    validate_manifest, verify_chunk, verify_proof)


class MerkleTests(unittest.TestCase):
    def test_odd_number_of_chunks(self):
        for algorithm in ("md5", "sha1", "sha256"):
            manifest = make_manifest("abc.txt", b"abcdefghi", 3, algorithm)
            levels = validate_manifest(manifest)
            self.assertEqual(3, len(manifest["chunks"]))
            for index, piece in enumerate((b"abc", b"def", b"ghi")):
                proof = proof_for(levels, index)
                self.assertTrue(verify_chunk(piece, manifest["chunks"][index], index, proof, manifest))
                self.assertFalse(verify_chunk(piece + b"!", manifest["chunks"][index], index, proof, manifest))

    def test_single_chunk(self):
        manifest = make_manifest("x.txt", b"only chunk", 16384)
        proof = proof_for(validate_manifest(manifest), 0)
        self.assertEqual([], proof)
        self.assertTrue(verify_chunk(b"only chunk", manifest["chunks"][0], 0, proof, manifest))

    def test_forged_manifest_root_rejected(self):
        manifest = make_manifest("x.txt", b"a" * 100, 10)
        manifest["merkle"]["root"] = "0" * 32
        with self.assertRaises(ValueError):
            validate_manifest(manifest)

    def test_bad_proof_rejected(self):
        manifest = make_manifest("x.txt", b"aabbccdd", 2)
        proof = proof_for(validate_manifest(manifest), 1)
        proof[0]["hash"] = "f" * 32
        self.assertFalse(verify_chunk(b"bb", manifest["chunks"][1], 1, proof, manifest))


if __name__ == "__main__":
    unittest.main()
