"""Tests for AirMes password hashing."""

import unittest

from backend.passwords import hash_password, verify_password


class PasswordTests(unittest.TestCase):
    def test_random_salts_produce_different_hashes(self) -> None:
        first_hash = hash_password("correct horse battery staple")
        second_hash = hash_password("correct horse battery staple")

        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password("correct horse battery staple", first_hash))
        self.assertTrue(verify_password("correct horse battery staple", second_hash))

    def test_incorrect_password_fails_verification(self) -> None:
        stored_hash = hash_password("correct password")

        self.assertFalse(verify_password("incorrect password", stored_hash))

    def test_malformed_hashes_fail_safely(self) -> None:
        malformed_hashes = [
            "",
            "not-a-password-hash",
            "pbkdf2_sha256$not-a-number$salt$hash",
            "pbkdf2_sha256$600000$not-hex$not-hex",
            "unknown$600000$0011$0011",
        ]

        for malformed_hash in malformed_hashes:
            with self.subTest(malformed_hash=malformed_hash):
                self.assertFalse(verify_password("password", malformed_hash))


if __name__ == "__main__":
    unittest.main()
