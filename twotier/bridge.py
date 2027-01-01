"""Orion の水位を、担当組織として県の Fabric に記録する。実データは history/ に残す。"""
import sys
import time

import requests

import common as c


def register_dams():
    for dam, org in c.OWNERS.items():
        ok, error = c.invoke(1, "RegisterDam", dam, f"Org{org}MSP")
        if not ok and "already registered" not in error:
            raise SystemExit(f"ダムの登録に失敗: {error}")


def run_once(done):
    entities = requests.get(f"{c.ORION_URL}/v2/entities", params={"limit": 1000}, timeout=10).json()
    for e in sorted(entities, key=lambda x: x["id"]):
        dam = e["id"].rsplit(":", 1)[-1]
        if dam not in c.OWNERS:
            continue
        observed = e["dateObserved"]["value"]
        if (dam, observed) in done:
            continue
        data = c.canonical(e)
        location = f"history/{dam}/{observed.replace(':', '')}.json"
        path = c.HERE / location
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():  # 過去の実データは上書きしない
            path.write_bytes(data)
        ok, error = c.invoke(c.OWNERS[dam], "PutRecord", dam, observed, c.sha256_hex(data), location)
        if ok or "already exists" in error:
            done.add((dam, observed))
        print(f"{dam} {observed} 水位={e['waterLevel']['value']} -> {'記録' if ok else error}", flush=True)


if __name__ == "__main__":
    register_dams()
    seen = {(r["damId"], r["observedAt"]) for r in c.query_records()}
    while True:
        run_once(seen)
        if "--once" in sys.argv:
            break
        time.sleep(20)
