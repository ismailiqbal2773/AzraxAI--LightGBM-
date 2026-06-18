from __future__ import annotations
import json
import hashlib
import os
import logging
import uuid
import platform
import hmac
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("AzraxPro.license")

SECRET_KEY = b"azrax-ai-pro-v5-signature-key-9988"

TIERS = {
    "DEMO":     {"pairs": 2, "max_lot": 0.01, "days": 7},
    "BASIC":    {"pairs": 5, "max_lot": 0.10, "days": 30},
    "PRO":      {"pairs": 10, "max_lot": 1.00, "days": 30},
    "ELITE":    {"pairs": 15, "max_lot": 5.00, "days": 30},
    "LIFETIME": {"pairs": 15, "max_lot": 99.0, "days": 99999},
}


def _hwid() -> str:
    """Get unique hardware fingerprint (MAC + CPU + Arch)."""
    try:
        mac = str(uuid.getnode())
        machine = platform.machine()
        cpu = str(os.cpu_count() or 1)
        raw = f"{mac}-{machine}-{cpu}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16].upper()
    except Exception:
        return "DEFAULT-HWID-AZRX"


def calculate_key_signature(msg: str) -> str:
    return hmac.new(SECRET_KEY, msg.encode(), hashlib.sha256).hexdigest()[:8].upper()


def generate_key_string(tier_code: str, hwid: str, expiry_date_str: str) -> str:
    msg = f"{tier_code}-{hwid}-{expiry_date_str}"
    sig = calculate_key_signature(msg)
    return f"{msg}-{sig}"


@dataclass
class LicenseInfo:
    valid: bool
    tier: str
    max_lot: float
    max_pairs: int
    days_left: int
    key: str
    message: str = ""


class LicenseManager:
    """Manage offline license check, HWID binding, expiry, and signature validation."""

    def __init__(self, license_dir: str = "licenses"):
        self.license_dir = Path(license_dir)
        self.license_dir.mkdir(parents=True, exist_ok=True)
        self._info: Optional[LicenseInfo] = None

    def check(self, key: Optional[str] = None) -> LicenseInfo:
        """Check license validity. Auto-activates if unbound key provided."""
        local_hwid = _hwid()

        # If key is provided via CLI/GUI, check it
        if key:
            info = self._validate_key(key, local_hwid)
            if info.valid:
                self._info = info
                return info

        # Check for existing license file in licenses directory
        # Find first valid signed license
        for f in self.license_dir.glob("*.json"):
            try:
                with open(f) as fh:
                    data = json.load(fh)
                info = self._validate_data(data, local_hwid)
                if info.valid:
                    self._info = info
                    return info
            except Exception:
                continue

        # Look for LICENSE.txt in root directory as fallback
        root_license_txt = Path("LICENSE.txt")
        if root_license_txt.exists():
            try:
                with open(root_license_txt) as fh:
                    txt_key = fh.read().strip()
                if txt_key:
                    info = self._validate_key(txt_key, local_hwid)
                    if info.valid:
                        self._info = info
                        return info
            except Exception:
                pass

        # No valid license found — fallback to demo
        demo = LicenseInfo(
            valid=False, 
            tier="DEMO", 
            max_lot=0.01, 
            max_pairs=2, 
            days_left=7, 
            key="", 
            message="UNLICENSED (Default Demo Active)"
        )
        self._info = demo
        return demo

    def _validate_key(self, key_str: str, local_hwid: str) -> LicenseInfo:
        """Parse, verify signature and activate key locally if Unbound."""
        key_str = key_str.strip().upper()
        parts = key_str.split("-")
        
        if len(parts) != 4:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key_str, "Invalid key format")

        tier_code, key_hwid, expiry_str, key_sig = parts
        
        # Verify key signature
        msg = f"{tier_code}-{key_hwid}-{expiry_str}"
        expected_sig = calculate_key_signature(msg)
        if key_sig != expected_sig:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key_str, "Key signature verification failed")

        # Expiry Check
        try:
            exp_date = datetime.strptime(expiry_str, "%Y%m%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key_str, "Invalid expiry date encoding")
            
        now = datetime.now(timezone.utc)
        days_left = (exp_date - now).days
        
        # 3-day grace period
        if days_left < 0:
            if days_left >= -3:
                message = f"WARNING: License expired, grace period active ({abs(days_left)} days over)"
            else:
                return LicenseInfo(False, "DEMO", 0.01, 2, 0, key_str, "License expired")
        else:
            message = f"License OK ({days_left} days left)"

        # HWID Binding check
        if key_hwid == "UNBOUND":
            # AUTO-ACTIVATION: bind this unbound key to client's local HWID!
            logger.info("Unbound license key detected. Activating and binding to local HWID: %s", local_hwid)
            activated_key = generate_key_string(tier_code, local_hwid, expiry_str)
            key_hwid = local_hwid
            key_str = activated_key
            
            # Recalculate signature for file saving
            parts = activated_key.split("-")
            key_sig = parts[3]
            
            # Write to LICENSE.txt to overwrite the unbound one
            try:
                with open("LICENSE.txt", "w") as fh:
                    fh.write(activated_key)
            except Exception as e:
                logger.warning("Could not write activated key to LICENSE.txt: %s", e)
        
        elif key_hwid != local_hwid:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key_str, "HWID mismatch. License bound to another PC")

        # Resolve tier
        tier_map = {"DEMO": "DEMO", "BASI": "BASIC", "PROO": "PRO", "ELIT": "ELITE", "LIFE": "LIFETIME"}
        tier = tier_map.get(tier_code, "DEMO")
        tier_info = TIERS.get(tier, TIERS["DEMO"])

        # Save signed JSON structure locally
        license_data = {
            "key": key_str,
            "tier": tier,
            "tier_code": tier_code,
            "hwid": key_hwid,
            "expiry": expiry_str,
            "max_lot": tier_info["max_lot"],
            "max_pairs": tier_info["pairs"],
            "days": days_left
        }
        
        # Calculate file structure hmac
        serialized = "".join(f"{k}:{v}" for k, v in sorted(license_data.items()))
        license_data["signature"] = hmac.new(SECRET_KEY, serialized.encode(), hashlib.sha256).hexdigest()

        try:
            filepath = self.license_dir / f"{key_str}.json"
            with open(filepath, "w") as fh:
                json.dump(license_data, fh, indent=4)
        except Exception as e:
            logger.warning("Failed to save license activation file: %s", e)

        return LicenseInfo(
            valid=True,
            tier=tier,
            max_lot=tier_info["max_lot"],
            max_pairs=tier_info["pairs"],
            days_left=days_left,
            key=key_str,
            message=message
        )

    def _validate_data(self, data: dict, local_hwid: str) -> LicenseInfo:
        """Validate license structure from local JSON file (anti-tamper)."""
        key = data.get("key", "")
        tier = data.get("tier", "DEMO")
        hwid = data.get("hwid", "")
        expiry_str = data.get("expiry", "")
        
        # Check file signature
        sig = data.get("signature", "")
        # Remove signature from dictionary to re-serialize
        clean_data = {k: v for k, v in data.items() if k != "signature"}
        serialized = "".join(f"{k}:{v}" for k, v in sorted(clean_data.items()))
        expected_sig = hmac.new(SECRET_KEY, serialized.encode(), hashlib.sha256).hexdigest()
        
        if sig != expected_sig:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key, "License file tampered/corrupted")

        # Expiry Check
        try:
            exp_date = datetime.strptime(expiry_str, "%Y%m%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key, "Invalid expiry date format in file")
            
        now = datetime.now(timezone.utc)
        days_left = (exp_date - now).days
        
        if days_left < 0:
            if days_left >= -3:
                message = f"WARNING: License expired, grace period active ({abs(days_left)} days over)"
            else:
                return LicenseInfo(False, "DEMO", 0.01, 2, 0, key, "License expired")
        else:
            message = f"License file OK ({days_left} days left)"

        # HWID check
        if hwid != local_hwid:
            return LicenseInfo(False, "DEMO", 0.01, 2, 0, key, "HWID mismatch in license file")

        tier_info = TIERS.get(tier, TIERS["DEMO"])

        return LicenseInfo(
            valid=True,
            tier=tier,
            max_lot=tier_info["max_lot"],
            max_pairs=tier_info["pairs"],
            days_left=days_left,
            key=key,
            message=message
        )

    @property
    def info(self) -> LicenseInfo:
        return self._info or LicenseInfo(False, "DEMO", 0.01, 2, 7, "", "Unlicensed")
