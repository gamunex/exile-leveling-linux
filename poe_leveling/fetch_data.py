#!/usr/bin/env python3
"""
Fetches the data files this overlay needs from the exile-leveling repo (MIT).
Run once:  python3 fetch_data.py
Creates ./data/areas.json and ./data/quests.json
"""
import os
import urllib.request

BASE = "https://raw.githubusercontent.com/HeartofPhos/exile-leveling/main/common/data/json"
FILES = ["areas.json", "quests.json"]


def main():
    os.makedirs("data", exist_ok=True)
    for fn in FILES:
        url = f"{BASE}/{fn}"
        dst = os.path.join("data", fn)
        print(f"Downloading {fn} ...")
        try:
            urllib.request.urlretrieve(url, dst)
            print(f"  -> {dst} ({os.path.getsize(dst)} bytes)")
        except Exception as e:
            print(f"  FAILED: {e}")
            print(f"  Manually download {url} into ./data/")


if __name__ == "__main__":
    main()
