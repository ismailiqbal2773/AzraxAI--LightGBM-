import sys
import hmac
import hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json

SECRET_KEY = b"azrax-ai-pro-v5-signature-key-9988"

TIERS = {
    "1": ("DEMO", "DEMO", 7, 0.01, 2, "FREE"),
    "2": ("BASIC", "BASI", 30, 0.10, 5, "$49/mo"),
    "3": ("PRO", "PROO", 30, 1.00, 10, "$99/mo"),
    "4": ("ELITE", "ELIT", 30, 5.00, 15, "$199/mo"),
    "5": ("LIFETIME", "LIFE", 99999, 99.0, 15, "$999 one-time"),
}


def calculate_signature(msg: str) -> str:
    return hmac.new(SECRET_KEY, msg.encode(), hashlib.sha256).hexdigest()[:8].upper()


def gen_key(tier_code: str, hwid: str, expiry_date_str: str) -> str:
    """Generate a tamper-proof key: TIER-HWID-EXPIRY-SIGNATURE."""
    msg = f"{tier_code}-{hwid}-{expiry_date_str}"
    sig = calculate_signature(msg)
    return f"{msg}-{sig}"


def main():
    print("\n" + "=" * 60)
    print("      AZRAX AI PRO v5.0 — LICENSE KEY GENERATOR")
    print("=" * 60)
    
    print("\n  Available Tiers:")
    for k, (name, code, days, max_lot, pairs, price) in TIERS.items():
        print(f"    {k}. {name:10s} [Code: {code}] | {pairs:2d} pairs | {max_lot:5.2f} lots | {days:5d} days | Price: {price}")
        
    choice = input("\n  Select Tier (1-5): ").strip()
    if choice not in TIERS:
        print("  Invalid choice! Exiting...")
        return
        
    tier_name, tier_code, default_days, max_lot, max_pairs, price = TIERS[choice]
    
    # Customize duration
    days_input = input(f"  Enter key duration in days (default: {default_days}): ").strip()
    days = int(days_input) if days_input.isdigit() else default_days
    
    # Calculate expiry date
    expiry_date = datetime.now(timezone.utc) + timedelta(days=days)
    expiry_str = expiry_date.strftime("%Y%m%d")
    
    # Machine HWID binding option
    hwid_input = input("  Enter client HWID to bind (press Enter for Unbound/Activation key): ").strip().upper()
    if not hwid_input:
        hwid_input = "UNBOUND"
        
    # Generate Key
    key = gen_key(tier_code, hwid_input, expiry_str)
    
    # Create licenses directory and save details
    lic_dir = Path("licenses")
    lic_dir.mkdir(exist_ok=True)
    
    license_data = {
        "key": key,
        "tier": tier_name,
        "tier_code": tier_code,
        "hwid": hwid_input,
        "expiry": expiry_str,
        "max_lot": max_lot,
        "max_pairs": max_pairs,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "days": days
    }
    
    # Create file signature
    serialized = "".join(f"{k}:{v}" for k, v in sorted(license_data.items()))
    license_data["signature"] = hmac.new(SECRET_KEY, serialized.encode(), hashlib.sha256).hexdigest()
    
    lic_file = lic_dir / f"{key}.json"
    with open(lic_file, "w") as f:
        json.dump(license_data, f, indent=4)
        
    print("\n" + "=" * 60)
    print("  LICENSE KEY GENERATED SUCCESSFULLY!")
    print("=" * 60)
    print(f"  License Key:   {key}")
    print(f"  Tier Name:     {tier_name}")
    print(f"  Expiry Date:   {expiry_date.strftime('%Y-%m-%d %H:%M:%S UTC')} ({days} days)")
    print(f"  HWID Binding:  {hwid_input}")
    print(f"  License File:  {lic_file}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
