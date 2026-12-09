"""Unit tests for Trackting GPS telemetry decryption."""
from __future__ import annotations

import base64
import importlib.util
from pathlib import Path
import sys
import unittest

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent / "custom_components" / "trackting"
)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gps_crypto = _load_module(
    "custom_components.trackting.gps_crypto",
    _COMPONENT_DIR / "gps_crypto.py",
)


def _encrypt_trackting_field(plaintext: str, gps_key: str) -> str:
    """Encrypt a plaintext string using AES-128-CBC PKCS#7 UTF-16LE."""
    key, iv = gps_crypto.derive_aes_key_and_iv(gps_key)
    raw = plaintext.encode("utf-16-le")
    padder = padding.PKCS7(128).padder()
    padded = padder.update(raw) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(ciphertext).decode("ascii")


def _encrypt_telemetry_blob(
    latitude: str,
    longitude: str,
    heading: str,
    speed: str,
    gps_key: str,
) -> str:
    """Build a Trackting 4-part ';' encrypted datiCriptati payload."""
    parts = [
        _encrypt_trackting_field(latitude, gps_key),
        _encrypt_trackting_field(longitude, gps_key),
        _encrypt_trackting_field(heading, gps_key),
        _encrypt_trackting_field(speed, gps_key),
    ]
    return ";".join(parts)


class TestTracktingGpsCrypto(unittest.TestCase):
    """Tests for key derivation, AES-128-CBC decryption, and coordinate validation."""

    def setUp(self) -> None:
        self.decryptor = gps_crypto.TracktingGpsDecryptor()
        self.gps_key = "SampleTracktingGpsKey2026"

    def test_key_and_iv_derivation_lengths_and_determinism(self) -> None:
        key1, iv1 = gps_crypto.derive_aes_key_and_iv(self.gps_key)
        key2, iv2 = gps_crypto.derive_aes_key_and_iv(self.gps_key)
        self.assertEqual(len(key1), 16)
        self.assertEqual(len(iv1), 16)
        self.assertEqual(key1, key2)
        self.assertEqual(iv1, iv2)
        self.assertNotEqual(key1, iv1)

    def test_decrypt_telemetry_roundtrip_and_field_order(self) -> None:
        blob = _encrypt_telemetry_blob(
            latitude="45.464211",
            longitude="9.191383",
            heading="275.5",
            speed="42.3",
            gps_key=self.gps_key,
        )
        pos = self.decryptor.decrypt_telemetry(
            blob,
            self.gps_key,
            timestamp="2026-12-09T10:00:00Z",
        )
        self.assertIsNotNone(pos)
        assert pos is not None
        self.assertAlmostEqual(pos.latitude, 45.464211, places=6)
        self.assertAlmostEqual(pos.longitude, 9.191383, places=6)
        # Verify parts[2] -> heading, parts[3] -> speed
        self.assertAlmostEqual(pos.heading, 275.5, places=3)
        self.assertAlmostEqual(pos.speed, 42.3, places=3)
        self.assertEqual(pos.timestamp, "2026-12-09T10:00:00Z")

    def test_decrypt_telemetry_integer_and_empty_values(self) -> None:
        blob = _encrypt_telemetry_blob(
            latitude="45",
            longitude="9",
            heading="",
            speed="0",
            gps_key=self.gps_key,
        )
        pos = self.decryptor.decrypt_telemetry(blob, self.gps_key)
        self.assertIsNotNone(pos)
        assert pos is not None
        self.assertEqual(pos.latitude, 45.0)
        self.assertEqual(pos.longitude, 9.0)
        self.assertEqual(pos.heading, 0.0)
        self.assertEqual(pos.speed, 0.0)

    def test_decrypt_telemetry_rejects_sentinel_coordinates(self) -> None:
        blob = _encrypt_telemetry_blob(
            latitude="-12345",
            longitude="-12345",
            heading="0",
            speed="0",
            gps_key=self.gps_key,
        )
        self.assertIsNone(self.decryptor.decrypt_telemetry(blob, self.gps_key))

    def test_decrypt_telemetry_handles_wrong_key_or_malformed_input(self) -> None:
        blob = _encrypt_telemetry_blob(
            latitude="45.4642",
            longitude="9.1900",
            heading="10",
            speed="0",
            gps_key=self.gps_key,
        )
        self.assertIsNone(self.decryptor.decrypt_telemetry(blob, "WrongKey"))
        self.assertIsNone(self.decryptor.decrypt_telemetry("only;three;parts", self.gps_key))
        self.assertIsNone(self.decryptor.decrypt_telemetry("not-b64;a;b;c", self.gps_key))
        self.assertIsNone(self.decryptor.decrypt_telemetry("", self.gps_key))
        self.assertIsNone(self.decryptor.decrypt_telemetry(blob, ""))

    def test_coordinate_validation(self) -> None:
        self.assertTrue(gps_crypto.is_valid_gps_coordinates(45.4642, 9.19))
        self.assertTrue(gps_crypto.is_valid_gps_coordinates(-33.8688, 151.2093))
        self.assertFalse(gps_crypto.is_valid_gps_coordinates(-12345, -12345))
        self.assertFalse(gps_crypto.is_valid_gps_coordinates(91.0, 9.19))
        self.assertFalse(gps_crypto.is_valid_gps_coordinates(45.0, 181.0))
        self.assertFalse(gps_crypto.is_valid_gps_coordinates(None, 9.19))


if __name__ == "__main__":
    unittest.main()
