"""Unit tests for Trackting API response normalization."""
from __future__ import annotations

import base64
import importlib.util
from pathlib import Path
import sys
import types
import unittest

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent / "custom_components" / "trackting"
)

# Register package namespace so relative imports inside custom_components.trackting work without HA
if "custom_components" not in sys.modules:
    pkg = types.ModuleType("custom_components")
    pkg.__path__ = [str(_COMPONENT_DIR.parent)]
    sys.modules["custom_components"] = pkg

if "custom_components.trackting" not in sys.modules:
    subpkg = types.ModuleType("custom_components.trackting")
    subpkg.__path__ = [str(_COMPONENT_DIR)]
    sys.modules["custom_components.trackting"] = subpkg

if "custom_components.trackting.const" not in sys.modules:
    const_mod = types.ModuleType("custom_components.trackting.const")
    const_mod.DEFAULT_BASE_URL = "https://saapp.azurewebsites.net"
    sys.modules["custom_components.trackting.const"] = const_mod


def _load_submodule(subname: str):
    full_name = f"custom_components.trackting.{subname}"
    if full_name in sys.modules:
        return sys.modules[full_name]
    spec = importlib.util.spec_from_file_location(
        full_name,
        _COMPONENT_DIR / f"{subname}.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


gps_crypto_mod = _load_submodule("gps_crypto")
normalizer_mod = _load_submodule("normalizer")
api_mod = _load_submodule("api")


def _encrypt_blob(lat: str, lon: str, heading: str, speed: str, gps_key: str) -> str:
    """Encrypt 4 telemetry fields into Trackting's datiCriptati wire format."""
    key, iv = gps_crypto_mod.derive_aes_key_and_iv(gps_key)
    out = []
    for text in (lat, lon, heading, speed):
        padder = padding.PKCS7(128).padder()
        padded = padder.update(text.encode("utf-16-le")) + padder.finalize()
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        out.append(base64.b64encode(enc.update(padded) + enc.finalize()).decode("ascii"))
    return ";".join(out)


class TestTracktingNormalization(unittest.TestCase):
    """Test suite verifying device normalization against real Trackting API schema."""

    def setUp(self) -> None:
        self.client = api_mod.TracktingApiClient("user@example.com", "secret")
        self.sample_payload = {
            "idDevice": "70AA11BB22CC",
            "idUtente": 99999,
            "statoDevice": 2,
            "tipoAbbonamento": "1",
            "chiaveGps": "dummyKey123",
            "firmwareVersion": "1.1.5",
            "friendlyName": "Scooter Test",
            "targa": "AB123CD",
            "modelloTipo": 2,
            "dataProvisioning": "2025-02-25T13:40:35.703",
            "dataPrimoPairing": "2025-03-07T09:33:48.487",
            "dataUltimaChiamata": "2026-06-21T16:59:36.203",
            "dataUltimoMessaggio": "2026-10-20T16:54:29.057",
            "dataUltimoPairing": "2025-03-07T09:33:48.487",
            "dataUltimaRicarica": None,
            "dataScadenzaAbbonamento": "2525-03-07T09:33:48.487",
            "batteriaStatus": None,
            "batteriaLevel": 31,
            "batteriaBeaconLow": False,
            "segnaleGsm": 26,
            "operatoreGsm": None,
            "sottoSopra": False,
            "nRicaricaEffettuate": 0,
            "nParcheggi": 976,
            "nAllarmi": 171,
            "nTotaleMessaggi": 1147,
            "nChiamateRimanenti": 5,
            "isNotificheParkingOn": False,
            "isAttivo": True,
            "isDatiCriptati": True,
            "isAllarme": False,
            "hwVersion": "1.0",
            "richiamamiOnRestart": False,
            "nAllarmiConsecutivi": 0,
            "fotoUrl": None,
            "deviceTipo": "SAV3",
            "chiaveBle": "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
            "isArmed": True,
            "sku": "8055112970606",
            "dataScadenzaPiano": None,
            "idPiano": 4,
            "tipologiaPiano": 6,
            "idBrand": None,
            "idAbbonamento": None,
            "schedaTipo": "SingleCountry",
            "lucchetto": 1,
        }

    def test_single_dict_normalization(self) -> None:
        devices = self.client._normalize_devices(self.sample_payload)
        self.assertEqual(len(devices), 1)
        dev = devices[0]

        self.assertEqual(dev["device_id"], "70AA11BB22CC")
        self.assertEqual(dev["name"], "Scooter Test")
        self.assertEqual(dev["plate"], "AB123CD")
        self.assertEqual(dev["model"], "SAV3")
        self.assertEqual(dev["firmware_version"], "1.1.5")
        self.assertEqual(dev["hw_version"], "1.0")
        self.assertEqual(dev["battery"], 31)
        self.assertFalse(dev["beacon_battery_low"])
        self.assertEqual(dev["gsm_signal"], 26)
        self.assertEqual(dev["remaining_calls"], 5)
        self.assertFalse(dev["is_alarm"])
        self.assertTrue(dev["is_armed"])
        self.assertTrue(dev["online"])
        self.assertEqual(dev["last_seen"], "2026-10-20T16:54:29.057Z")
        self.assertEqual(dev["subscription_expiry"], "2525-03-07T09:33:48.487Z")
        self.assertEqual(dev["parking_count"], 976)
        self.assertEqual(dev["alarms_count"], 171)
        self.assertEqual(dev["total_messages"], 1147)
        self.assertEqual(dev["sim_type"], "SingleCountry")
        self.assertEqual(dev["lock_state"], 1)
        self.assertIsNone(dev["latitude"])
        self.assertIsNone(dev["longitude"])
        # Ensure per-device cryptographic keys are not retained in coordinator data
        self.assertNotIn("gps_key", dev)
        self.assertNotIn("ble_key", dev)
        self.assertNotIn("chiaveGps", dev["raw"])
        self.assertNotIn("chiaveBle", dev["raw"])

    def test_list_normalization(self) -> None:
        devices = self.client._normalize_devices([self.sample_payload])
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["device_id"], "70AA11BB22CC")

    def test_wrapped_items_normalization(self) -> None:
        wrapped = {"items": [self.sample_payload]}
        devices = self.client._normalize_devices(wrapped)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["device_id"], "70AA11BB22CC")

    def test_withlastevent_encrypted_telemetry_normalization(self) -> None:
        encrypted = _encrypt_blob(
            lat="45.464211",
            lon="9.191383",
            heading="180.0",
            speed="12.5",
            gps_key="dummyKey123",
        )
        envelope = [
            {
                "device": self.sample_payload,
                "lastevent": {
                    "idEventodevice": 123456,
                    "anno": 2026,
                    "idDevice": "70AA11BB22CC",
                    "idAllarme": None,
                    "tipoMessaggio": 2,
                },
                "telemetries": [
                    {
                        "idTelemetry": 987654,
                        "anno": 2026,
                        "idDevice": "70AA11BB22CC",
                        "idEventodevice": 123456,
                        "dataTelemetria": "2026-10-20T16:54:29.057",
                        "latitudine": -12345,
                        "longitudine": -12345,
                        "velocita": 0,
                        "direzione": 0,
                        "datiCriptati": encrypted,
                    }
                ],
            }
        ]

        devices = self.client._normalize_devices(envelope)
        self.assertEqual(len(devices), 1)
        dev = devices[0]
        self.assertAlmostEqual(dev["latitude"], 45.464211, places=6)
        self.assertAlmostEqual(dev["longitude"], 9.191383, places=6)
        self.assertAlmostEqual(dev["heading"], 180.0, places=3)
        self.assertAlmostEqual(dev["speed"], 12.5, places=3)
        self.assertTrue(dev["is_moving"])
        self.assertEqual(dev["last_telemetry_at"], "2026-10-20T16:54:29.057Z")
        self.assertEqual(dev["last_event_type"], 2)
        self.assertNotIn("chiaveGps", dev["raw"]["device"])
        self.assertNotIn("chiaveBle", dev["raw"]["device"])

    def test_withlastevent_plaintext_telemetry_normalization(self) -> None:
        envelope = [
            {
                "device": {**self.sample_payload, "isDatiCriptati": False},
                "lastevent": {"tipoMessaggio": 1, "idAllarme": 55},
                "telemetries": [
                    {
                        "dataTelemetria": "2026-10-20T17:00:00",
                        "latitudine": 41.902782,
                        "longitudine": 12.496366,
                        "velocita": 0.0,
                        "direzione": 90.0,
                        "datiCriptati": "",
                    }
                ],
            }
        ]

        devices = self.client._normalize_devices(envelope)
        dev = devices[0]
        self.assertAlmostEqual(dev["latitude"], 41.902782, places=6)
        self.assertAlmostEqual(dev["longitude"], 12.496366, places=6)
        self.assertEqual(dev["heading"], 90.0)
        self.assertEqual(dev["speed"], 0.0)
        self.assertEqual(dev["last_alarm_id"], 55)

    def test_withlastevent_falls_back_to_next_valid_telemetry(self) -> None:
        valid_encrypted = _encrypt_blob(
            lat="44.494887",
            lon="11.342616",
            heading="45",
            speed="0",
            gps_key="dummyKey123",
        )
        invalid_encrypted = _encrypt_blob(
            lat="-12345",
            lon="-12345",
            heading="0",
            speed="0",
            gps_key="dummyKey123",
        )
        envelope = [
            {
                "device": self.sample_payload,
                "lastevent": None,
                "telemetries": [
                    {
                        "dataTelemetria": "2026-10-20T18:00:00",
                        "latitudine": -12345,
                        "longitudine": -12345,
                        "datiCriptati": invalid_encrypted,
                    },
                    {
                        "dataTelemetria": "2026-10-20T17:30:00",
                        "latitudine": -12345,
                        "longitudine": -12345,
                        "datiCriptati": valid_encrypted,
                    },
                ],
            }
        ]

        devices = self.client._normalize_devices(envelope)
        dev = devices[0]
        self.assertAlmostEqual(dev["latitude"], 44.494887, places=6)
        self.assertAlmostEqual(dev["longitude"], 11.342616, places=6)
        self.assertFalse(dev["is_moving"])
        self.assertEqual(dev["last_telemetry_at"], "2026-10-20T17:30:00Z")

    def test_is_armed_falls_back_to_lock_state_when_missing(self) -> None:
        payload_locked = {**self.sample_payload, "isArmed": None, "lucchetto": 1}
        payload_unlocked = {**self.sample_payload, "isArmed": None, "lucchetto": 0}
        self.assertTrue(self.client._normalize_devices(payload_locked)[0]["is_armed"])
        self.assertFalse(self.client._normalize_devices(payload_unlocked)[0]["is_armed"])


if __name__ == "__main__":
    unittest.main()
