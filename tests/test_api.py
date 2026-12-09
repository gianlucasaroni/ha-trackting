#!/usr/bin/env python3
from __future__ import annotations

"""Diagnostic script to test Trackting authentication and discover API endpoints.

Usage:
    python3 tests/test_api.py --email your_email@example.com --password your_password
    python3 tests/test_api.py (will prompt interactively)
"""

import argparse
import asyncio
import getpass
import json
import logging
import sys
from typing import Any, Optional

try:
    import aiohttp
except ImportError:
    print("Error: 'aiohttp' library is required. Install it using: pip install aiohttp")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("trackting_diag")

DEFAULT_BASE_URL = "https://saapp.azurewebsites.net"

# Verified Trackting API endpoints
ENDPOINT_LOGIN = "/api/token/create"
ENDPOINT_DEVICES = "/api/device/100/1/withlastevent"


async def run_diagnostics(
    email: str,
    password: str,
    base_url: str = DEFAULT_BASE_URL,
    token: str | None = None,
) -> None:
    """Run interactive discovery and diagnostic tests against Trackting backend."""
    base_url = base_url.rstrip("/")
    headers = {
        "User-Agent": "Trackting/3.2.0 (iPhone; iOS 17.5.1; Scale/3.00)",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    print("\n" + "=" * 60)
    print(" TRACKTING CLOUD DIAGNOSTIC TOOL")
    print(f" Target Server: {base_url}")
    print(f" User Account:  {email}")
    print("=" * 60 + "\n")

    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
        # Step 1: Login / Auth Probe
        if not token:
            print(f"[*] Authenticating against {ENDPOINT_LOGIN}...")
            payload = {"email": email, "password": password}
            url = f"{base_url}{ENDPOINT_LOGIN}"
            print(f"    Testing: POST {url} ... ", end="", flush=True)

            try:
                async with session.post(url, json=payload) as resp:
                    status = resp.status
                    text = await resp.text()

                    if status == 200:
                        print("SUCCESS (HTTP 200)!")
                        try:
                            data = json.loads(text)
                            print(f"    Response JSON:\n{json.dumps(data, indent=2)}")
                            for key in ["token", "access_token", "jwt", "id_token", "authToken"]:
                                if key in data:
                                    token = data[key]
                                    break
                            if not token and isinstance(data.get("data"), dict):
                                for key in ["token", "access_token", "jwt"]:
                                    if key in data["data"]:
                                        token = data["data"][key]
                                        break
                        except json.JSONDecodeError:
                            print(f"    Response body (not JSON): {text[:200]}")
                    elif status in (401, 403):
                        print(f"FAILED (HTTP {status}) - Invalid credentials or forbidden.")
                        return
                    else:
                        print(f"FAILED (HTTP {status}): {text[:200]}")
                        return
            except Exception as err:
                print(f"Error ({err})")
                return

            if not token:
                print("\n[-] Could not extract authentication token from response.")
                return

        # Step 2: Fetch Devices
        auth_header = {"Authorization": f"Bearer {token}"} if token else {}
        print(f"\n[*] Fetching devices from {ENDPOINT_DEVICES} with auth token: {token[:15]}...")
        url = f"{base_url}{ENDPOINT_DEVICES}"
        print(f"    Testing: GET {url} ... ", end="", flush=True)
        try:
            async with session.get(url, headers={**headers, **auth_header}) as resp:
                print(f"HTTP {resp.status}")
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    print("\n[+] Devices received successfully!")
                    print(json.dumps(data, indent=2))
                    try:
                        from pathlib import Path
                        import importlib.util

                        comp_dir = Path(__file__).resolve().parent.parent / "custom_components" / "trackting"
                        spec = importlib.util.spec_from_file_location("gps_crypto", comp_dir / "gps_crypto.py")
                        if spec and spec.loader:
                            gps_mod = importlib.util.module_from_spec(spec)
                            spec.loader.exec_module(gps_mod)
                            decryptor = gps_mod.TracktingGpsDecryptor()
                            items = data if isinstance(data, list) else [data]
                            print("\n[*] Decrypted GPS positions:")
                            for entry in items:
                                dev = entry.get("device", entry) if isinstance(entry, dict) else {}
                                telemetries = entry.get("telemetries", []) if isinstance(entry, dict) else []
                                key = dev.get("chiaveGps")
                                name = dev.get("friendlyName") or dev.get("idDevice")
                                for t in telemetries:
                                    enc = t.get("datiCriptati")
                                    if enc and key:
                                        pos = decryptor.decrypt_telemetry(enc, key, t.get("dataTelemetria"))
                                        if pos:
                                            print(f"    {name}: lat={pos.latitude}, lon={pos.longitude}, heading={pos.heading}, speed={pos.speed}, at={pos.timestamp}")
                                            break
                    except Exception as err:
                        print(f"\n[!] Optional GPS decryption preview skipped: {err}")
                    return
                else:
                    text = await resp.text()
                    print(f"    Response: {text[:200]}")
        except Exception as err:
            print(f"Error ({err})")

    print("\n[!] Diagnostic finished.")


def main() -> None:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Trackting API Diagnostic Tool")
    parser.add_argument("--email", "-e", help="Trackting account email")
    parser.add_argument("--password", "-p", help="Trackting account password")
    parser.add_argument("--url", "-u", default=DEFAULT_BASE_URL, help="Backend URL")
    parser.add_argument("--token", "-t", help="Existing JWT/Bearer token (optional)")

    args = parser.parse_args()

    email = args.email
    if not email and not args.token:
        email = input("Trackting Email: ").strip()

    password = args.password
    if not password and not args.token:
        password = getpass.getpass("Trackting Password: ")

    asyncio.run(
        run_diagnostics(
            email=email or "",
            password=password or "",
            base_url=args.url,
            token=args.token,
        )
    )


if __name__ == "__main__":
    main()
