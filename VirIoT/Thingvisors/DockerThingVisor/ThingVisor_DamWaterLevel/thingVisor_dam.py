"""ダム水位 ThingVisor。ダム1基につき1つの vThing を作り、一定間隔で水位を送る。

制御の手順は付属の ThingVisor_HelloWorld と同じ。
"""
import json
import os
import threading
import time
import traceback

import dam_sim

DEFAULTS = {"rate": 60, "seed": 1, "prefectures": ["13", "14"], "dams_per_prefecture": 2}


def parse_params(raw) -> dict:
    if isinstance(raw, str):
        raw = json.loads(raw) if raw.strip() else {}
    return {**DEFAULTS, **(raw or {})}


class DamThingVisor:
    def __init__(self, tv_id, params, control, data):
        self.tv_id = tv_id
        self.params = parse_params(params)
        self.control = control  # 制御用 MQTT クライアント
        self.data = data        # データ用 MQTT クライアント
        self.dams = {f"{tv_id}/{d}": d for d in dam_sim.dam_ids(
            self.params["prefectures"], int(self.params["dams_per_prefecture"]))}
        self.step = 0
        self.floods = {}        # 県コード -> 洪水の開始 step の一覧
        self.latest = {}        # vThingID -> 最新のエンティティ
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = False

    def _entity(self, dam_id, observed):
        pref = dam_id.split("-")[0]
        return dam_sim.entity(self.params["seed"], dam_id, self.step, observed,
                              tuple(self.floods.get(pref, ())))

    def tick(self):
        """全ダムの水位を1回更新して送る"""
        observed = dam_sim.utc_now()
        with self.lock:
            for vthing_id, dam_id in self.dams.items():
                item = self._entity(dam_id, observed)
                self.latest[vthing_id] = item
                self.data.publish(f"vThing/{vthing_id}/data_out",
                                  json.dumps({"data": [item], "meta": {"vThingID": vthing_id}}))
            print(f"step={self.step} {observed} " + " ".join(
                f"{self.dams[v]}={e['waterLevel']['value']}" for v, e in self.latest.items()), flush=True)
            self.step += 1

    # ---- 制御 ----
    def subscribe(self):
        self.control.subscribe(f"TV/{self.tv_id}/c_in")
        for vthing_id in self.dams:
            self.control.subscribe(f"vThing/{vthing_id}/c_in")

    def create_vthings(self):
        for vthing_id, dam_id in self.dams.items():
            self.control.publish(f"TV/{self.tv_id}/c_out", json.dumps({
                "command": "createVThing",
                "thingVisorID": self.tv_id,
                "vThing": {"id": vthing_id, "label": f"dam {dam_id}",
                           "description": f"water level of dam {dam_id}"},
            }))

    def handle(self, topic, payload):
        msg = json.loads(payload)
        command = msg.get("command")
        if command == "getContextRequest":
            vthing_id = topic[len("vThing/"):-len("/c_in")]
            with self.lock:
                item = self.latest.get(vthing_id)
            self.control.publish(f"vSilo/{msg['vSiloID']}/c_in", json.dumps({
                "command": "getContextResponse", "data": [item] if item else [],
                "meta": {"vThingID": vthing_id}}))
        elif command == "updateTV":
            update = msg.get("params")
            if isinstance(update, str):
                update = json.loads(update) if update.strip() else {}
            update = update or {}
            with self.lock:
                if "rate" in update:
                    self.params["rate"] = update["rate"]
                if "flood_now" in update:
                    self.floods.setdefault(str(update["flood_now"]), []).append(self.step)
            self.wake.set()
        elif command == "destroyTV":
            for vthing_id in self.dams:
                self.control.publish(f"vThing/{vthing_id}/c_out", json.dumps(
                    {"command": "deleteVThing", "vThingID": vthing_id, "vSiloID": "ALL"}))
            self.control.publish(f"TV/{self.tv_id}/c_out", json.dumps(
                {"command": "destroyTVAck", "thingVisorID": self.tv_id}))
            self.stopped = True
            self.wake.set()

    def on_message(self, client, userdata, message):
        try:
            self.handle(message.topic, message.payload.decode("utf-8"))
        except Exception:
            traceback.print_exc()

    def run(self):
        next_time = time.monotonic()
        while not self.stopped:
            if time.monotonic() >= next_time:
                self.tick()
                next_time = time.monotonic() + float(self.params["rate"])
            woken = self.wake.wait(max(0.0, next_time - time.monotonic()))
            if woken:
                self.wake.clear()
                next_time = time.monotonic()  # 設定変更はすぐ反映する


def main():
    import paho.mqtt.client as mqtt
    from pymongo import MongoClient

    tv_id = os.environ["thingVisorID"]
    db = MongoClient("mongodb://%s:%s/" % (os.environ["systemDatabaseIP"],
                                           os.environ["systemDatabasePort"]))["viriotDB"]
    entry = None
    for _ in range(10):
        time.sleep(2)
        entry = db["thingVisorC"].find_one({"thingVisorID": tv_id})
        if entry:
            break
    if not entry:
        raise SystemExit(f"ThingVisor entry not found: {tv_id}")

    control, data = mqtt.Client(), mqtt.Client()
    tv = DamThingVisor(tv_id, entry.get("params"), control, data)
    control.on_message = tv.on_message
    control.on_connect = lambda client, userdata, flags, rc: tv.subscribe()

    control.connect(entry["MQTTControlBroker"]["ip"], int(entry["MQTTControlBroker"]["port"]), 30)
    data.connect(entry["MQTTDataBroker"]["ip"], int(entry["MQTTDataBroker"]["port"]), 30)
    control.loop_start()
    data.loop_start()

    def register():
        # Master Controller の準備が遅れる場合に備えて数回送る（重複は無視される）
        for delay in (2, 8, 20):
            time.sleep(delay)
            tv.create_vthings()

    threading.Thread(target=register, daemon=True).start()
    tv.run()
    time.sleep(1)  # 終了通知を送り切る


if __name__ == "__main__":
    main()
