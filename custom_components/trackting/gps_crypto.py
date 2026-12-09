"""Cryptographic utilities for decrypting Trackting GPS telemetry payloads."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import logging
import math
from typing import Protocol

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_LOGGER = logging.getLogger(__name__)

# Telemetry encryption parameters: PBKDF2-HMAC-SHA1 (100 iterations, UTF-16LE salt)
# deriving a 16-byte AES-128 key and 16-byte CBC IV.
DEFAULT_PBKDF2_SALT = "Xa7Hks98"
GPS_PBKDF2_ITERATIONS = 100
GPS_AES_KEY_LENGTH = 16
GPS_AES_IV_LENGTH = 16
GPS_PBKDF2_DERIVED_LENGTH = GPS_AES_KEY_LENGTH + GPS_AES_IV_LENGTH
AES_BLOCK_BITS = 128

INVALID_GPS_SENTINEL = -12345
ENCRYPTED_FIELD_SEPARATOR = ";"
ENCRYPTED_FIELD_COUNT = 4


@dataclass(frozen=True, slots=True)
class GpsPosition:
    """Immutable GPS position extracted from a Trackting telemetry record."""

    latitude: float
    longitude: float
    heading: float | None = None
    speed: float | None = None
    timestamp: str | None = None


class GpsDecryptor(Protocol):
    """Protocol for decrypting encrypted Trackting GPS telemetry strings."""

    def decrypt_telemetry(
        self,
        encrypted_data: str,
        gps_key: str,
        timestamp: str | None = None,
    ) -> GpsPosition | None:
        """Decrypt an encrypted Trackting telemetry payload into a GpsPosition."""


def is_valid_gps_coordinates(
    latitude: float | None,
    longitude: float | None,
) -> bool:
    """Return True if latitude and longitude represent a valid WGS84 fix."""
    if latitude is None or longitude is None:
        return False
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        return False
    if latitude == INVALID_GPS_SENTINEL or longitude == INVALID_GPS_SENTINEL:
        return False
    return -90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0


@lru_cache(maxsize=64)
def derive_aes_key_and_iv(
    gps_key: str,
    salt: str = DEFAULT_PBKDF2_SALT,
) -> tuple[bytes, bytes]:
    """Derive the 16-byte AES-128 key and 16-byte CBC IV from a device key."""
    derived = hashlib.pbkdf2_hmac(
        "sha1",
        gps_key.encode("utf-8"),
        salt.encode("utf-16-le"),
        GPS_PBKDF2_ITERATIONS,
        dklen=GPS_PBKDF2_DERIVED_LENGTH,
    )
    return derived[:GPS_AES_KEY_LENGTH], derived[GPS_AES_KEY_LENGTH:]


def _parse_decrypted_float(value: str) -> float:
    """Parse a decrypted numeric string into a float, treating empty as 0.0."""
    cleaned = value.strip().strip("\x00")
    if not cleaned:
        return 0.0
    return float(cleaned)


class TracktingGpsDecryptor:
    """Decrypts AES-128-CBC (PKCS#7, UTF-16LE) telemetry payload fields."""

    def __init__(self, salt: str = DEFAULT_PBKDF2_SALT) -> None:
        """Initialize decryptor with an optional PBKDF2 salt override."""
        self._salt = salt

    def decrypt_field(self, encrypted_b64: str, gps_key: str) -> str:
        """Decrypt a single Base64-encoded AES-128-CBC UTF-16LE field."""
        key, iv = derive_aes_key_and_iv(gps_key, self._salt)
        ciphertext = base64.b64decode(encrypted_b64.strip())
        if not ciphertext or len(ciphertext) % GPS_AES_KEY_LENGTH != 0:
            raise ValueError("Invalid AES-CBC ciphertext length")

        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        padded_plaintext = decryptor.update(ciphertext) + decryptor.finalize()

        unpadder = padding.PKCS7(AES_BLOCK_BITS).unpadder()
        plaintext_bytes = unpadder.update(padded_plaintext) + unpadder.finalize()
        return plaintext_bytes.decode("utf-16-le")

    def decrypt_telemetry(
        self,
        encrypted_data: str,
        gps_key: str,
        timestamp: str | None = None,
    ) -> GpsPosition | None:
        """Decrypt a ';'-separated 4-part encrypted telemetry payload.

        Expected segment order: latitude, longitude, heading, speed.
        """
        if not encrypted_data or not gps_key:
            return None

        parts = encrypted_data.split(ENCRYPTED_FIELD_SEPARATOR)
        if len(parts) != ENCRYPTED_FIELD_COUNT:
            _LOGGER.debug(
                "Unexpected encrypted telemetry segment count: %s", len(parts)
            )
            return None

        try:
            latitude = _parse_decrypted_float(self.decrypt_field(parts[0], gps_key))
            longitude = _parse_decrypted_float(self.decrypt_field(parts[1], gps_key))
            heading = _parse_decrypted_float(self.decrypt_field(parts[2], gps_key))
            speed = _parse_decrypted_float(self.decrypt_field(parts[3], gps_key))
        except (ValueError, TypeError, UnicodeDecodeError) as err:
            _LOGGER.warning("Failed to decrypt Trackting GPS telemetry: %s", err)
            return None

        if not is_valid_gps_coordinates(latitude, longitude):
            return None

        return GpsPosition(
            latitude=latitude,
            longitude=longitude,
            heading=heading,
            speed=speed,
            timestamp=timestamp,
        )
