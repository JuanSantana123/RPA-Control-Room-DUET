import base64
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from cryptography.fernet import Fernet

from auth.mfa_security import (
    IdentitySecurityError,
    consume_recovery_code,
    decrypt_identity_secret,
    encrypt_identity_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    provisioning_uri,
    verify_totp,
)


class MfaSecurityTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")

    def test_rfc6238_sha1_vector_is_supported(self):
        secret = base64.b32encode(b"12345678901234567890").decode("ascii")
        self.assertTrue(verify_totp(secret, "94287082", at_time=59, digits=8, window=0))
        self.assertFalse(verify_totp(secret, "94287081", at_time=59, digits=8, window=0))

    def test_totp_accepts_only_configured_time_window(self):
        secret = generate_totp_secret()
        from auth.mfa_security import totp_code

        adjacent = totp_code(secret, at_time=90)
        self.assertTrue(verify_totp(secret, adjacent, at_time=60, window=1))
        self.assertFalse(verify_totp(secret, adjacent, at_time=30, window=1))

    def test_identity_secret_requires_a_valid_dedicated_key(self):
        with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": self.key}, clear=False):
            encrypted = encrypt_identity_secret("mfa-secret")
            self.assertNotIn("mfa-secret", encrypted)
            self.assertEqual(decrypt_identity_secret(encrypted), "mfa-secret")

        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(IdentitySecurityError):
                encrypt_identity_secret("mfa-secret")

    def test_recovery_code_is_single_use_and_only_hashes_are_stored(self):
        codes = generate_recovery_codes(count=4)
        hashes = [hash_recovery_code(code) for code in codes]
        self.assertEqual(len(set(codes)), 4)
        self.assertTrue(all(code not in hashes for code in codes))

        remaining = consume_recovery_code(codes[1], hashes)
        self.assertIsNotNone(remaining)
        self.assertEqual(len(remaining), 3)
        self.assertIsNone(consume_recovery_code(codes[1], remaining))

    def test_provisioning_uri_is_offline_and_scoped_to_savannaz(self):
        uri = provisioning_uri("JBSWY3DPEHPK3PXP", "superadmin")
        self.assertTrue(uri.startswith("otpauth://totp/SAVANNAZ%20Lion%3Asuperadmin?"))
        self.assertIn("issuer=SAVANNAZ+Lion", uri)
        self.assertIn("algorithm=SHA1", uri)


if __name__ == "__main__":
    unittest.main()
