"""ダム水位の模擬データ（MQTT に依存しない）。

水位は (seed, ダムID, step) と洪水の指定だけで決まるので、同じ設定なら同じ系列になる。
値・位置はすべて架空。
"""
import hashlib
import math
from datetime import datetime, timezone

# 県コードごとの架空の代表位置 (経度, 緯度)
PREF_CENTER = {"13": (139.10, 35.80), "14": (139.20, 35.50)}


def _unit(*parts) -> float:
    """引数から 0〜1 の決定的な値を作る"""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def dam_ids(prefectures, dams_per_prefecture):
    return [f"{p}-{n:03d}" for p in prefectures for n in range(1, dams_per_prefecture + 1)]


def flood_rise(step, start, height=8.0, rise_steps=6, decay_steps=12.0) -> float:
    """start 以降、rise_steps かけて上昇し、その後ゆっくり下がる"""
    t = step - start
    if t < 0:
        return 0.0
    if t <= rise_steps:
        return height * t / rise_steps
    return height * math.exp(-(t - rise_steps) / decay_steps)


def water_level(seed, dam_id, step, flood_starts=()) -> float:
    base = 80.0 + 60.0 * _unit(seed, dam_id, "base")
    wave = 1.5 * math.sin(step / 30.0 + 2 * math.pi * _unit(seed, dam_id, "phase"))
    noise = 0.2 * (_unit(seed, dam_id, step) - 0.5)
    flood = sum(flood_rise(step, s) for s in flood_starts)
    return round(base + wave + noise + flood, 2)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def location(seed, dam_id):
    lon, lat = PREF_CENTER.get(dam_id.split("-")[0], (139.0, 36.0))
    return [round(lon + 0.2 * (_unit(seed, dam_id, "lon") - 0.5), 5),
            round(lat + 0.2 * (_unit(seed, dam_id, "lat") - 0.5), 5)]


def entity(seed, dam_id, step, observed, flood_starts=()) -> dict:
    """NGSI-LD エンティティ（1ダム分）"""
    return {
        "id": f"urn:ngsi-ld:Dam:{dam_id}",
        "type": "WaterLevel",
        "waterLevel": {"type": "Property", "value": water_level(seed, dam_id, step, flood_starts)},
        "dateObserved": {"type": "Property", "value": observed},
        "location": {"type": "GeoProperty",
                     "value": {"type": "Point", "coordinates": location(seed, dam_id)}},
        "prefecture": {"type": "Property", "value": dam_id.split("-")[0]},
    }
