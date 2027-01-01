# ダム水位 ThingVisor

- ダム1基 = vThing 1つ。既定は 13-001, 13-002, 14-001, 14-002（vThingID は `damtv/13-001` の形）
- 送る項目: waterLevel, dateObserved, location, prefecture（値と位置は架空）
- パラメータ（-p の JSON）: rate（秒, 既定60）, seed, prefectures, dams_per_prefecture
- 洪水: updateTV の params に {"flood_now": "13"}

## 起動（Ubuntu, VirIoT の venv で。port-forward を起動しておく）

    cd /mnt/c/java/soft/dam/VirIoT/Thingvisors/DockerThingVisor/ThingVisor_DamWaterLevel
    minikube image build -t fed4iot/helloworld-tv:dam-1.0 .

    cd /mnt/c/java/soft/dam/VirIoT/CLI
    python3 f4i.py add-thingvisor -c http://127.0.0.1:8090 -n damTV -d "dam water level" \
      -p '{"rate":60}' -y ../Thingvisors/DockerThingVisor/ThingVisor_DamWaterLevel/thingVisor-dam.yaml

    for d in 13-001 13-002 14-001 14-002; do
      python3 f4i.py add-vthing -c http://127.0.0.1:8090 -t tenant1 -s silo2 -v damtv/$d
    done
