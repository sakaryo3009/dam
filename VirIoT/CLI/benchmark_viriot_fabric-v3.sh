#!/usr/bin/env python3
"""
VirIoT→Fabric ベンチマーク（Fabric実処理完了時間計測版）
各コンポーネントの処理時間を詳細に測定
"""

import requests
import json
import subprocess
import time
import re
import os
from datetime import datetime

ORION_URL = "http://192.168.49.2:31079"
SILO_ID = "tenant1_silo2"

def delete_all_entities():
    """Orionの全エンティティを削除"""
    try:
        print("🗑️  既存エンティティ削除中...")
        
        # 全エンティティ取得
        response = requests.get(f"{ORION_URL}/v2/entities", timeout=10)
        if response.status_code != 200:
            print(f"⚠️ エンティティ取得失敗: {response.status_code}")
            return
        
        entities = response.json()
        deleted_count = 0
        
        for entity in entities:
            entity_id = entity.get('id')
            if entity_id:
                del_response = requests.delete(
                    f"{ORION_URL}/v2/entities/{entity_id}",
                    timeout=5
                )
                if del_response.status_code in [204, 404]:
                    deleted_count += 1
        
        print(f"✅ {deleted_count}個のエンティティを削除")
        
    except Exception as e:
        print(f"❌ エンティティ削除エラー: {e}")


def create_hello_dummy_entities(count):
    """Helloダミーエンティティを作成"""
    print(f"📝 {count}個のHelloダミーエンティティ作成中...")
    
    created = 0
    failed = 0
    
    for i in range(count):
        entity_id = f"urn:ngsi-ld:HelloSensor{i:010d}_1"
        
        entity = {
            "id": entity_id,
            "type": "my-counter",
            "counter": {
                "type": "Property",
                "value": i
            }
        }
        
        try:
            response = requests.post(
                f"{ORION_URL}/v2/entities",
                json=entity,
                headers={"Content-Type": "application/json"},
                timeout=5
            )
            
            if response.status_code in [201, 204]:
                created += 1
            else:
                failed += 1
                if failed <= 5:
                    print(f"  ⚠️ 作成失敗 [{i}]: {response.status_code}")
        
        except Exception as e:
            failed += 1
            if failed <= 5:
                print(f"  ❌ 例外 [{i}]: {e}")
        
        # 進捗表示
        if (i + 1) % 100 == 0:
            print(f"  進捗: {i+1}/{count} ({created}成功, {failed}失敗)")
    
    print(f"✅ エンティティ作成完了: {created}成功, {failed}失敗")


def verify_entity_count():
    """Orionのエンティティ数を確認"""
    try:
        response = requests.get(f"{ORION_URL}/v2/entities", timeout=10)
        if response.status_code == 200:
            entities = response.json()
            count = len(entities)
            print(f"📊 Orion確認: {count}個のエンティティ")
            return count
        return 0
    except Exception as e:
        print(f"❌ エンティティ数確認エラー: {e}")
        return 0


def verify_fabric_count():
    """Fabricのポインタ数を確認"""
    try:
        fabric_dir = "/home/sakata/lab/fabric/fabric-samples/test-network"
        
        cmd = [
            'peer', 'chaincode', 'query',
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '-c', '{"function":"GetAllPointers","Args":[]}'
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=fabric_dir
        )
        
        if result.returncode == 0:
            pointers = json.loads(result.stdout)
            count = len(pointers)
            print(f"📊 Fabric確認: {count}個のポインタ")
            return count
        
        return 0
        
    except Exception as e:
        print(f"❌ Fabricポインタ数確認エラー: {e}")
        return 0


def run_fabric_benchmark(entity_count):
    """Fabricベンチマークを実行（詳細計測版）"""
    print(f"\n{'='*70}")
    print(f"Fabricベンチマーク: {entity_count}エンティティ（詳細計測版）")
    print(f"{'='*70}\n")
    
    # Orionのエンティティ削除
    delete_all_entities()
    time.sleep(3)
    
    remaining = verify_entity_count()
    if remaining > 0:
        print(f"⚠️ 警告: {remaining}個のエンティティが残っています（続行します）")
    
    # ダミーエンティティ作成
    create_hello_dummy_entities(entity_count)
    time.sleep(5)
    
    actual_count = verify_entity_count()
    
    if actual_count == 0:
        print("⚠️ エンティティが存在しません。スキップします。")
        return None
    
    if actual_count != entity_count:
        print(f"⚠️ 警告: 目標 {entity_count}個 ≠ 実際 {actual_count}個")
    
    # Fabricに詳細計測版でポインタ送信
    print(f"\n🚀 Fabric詳細計測版でポインタ送信中...")
    start_time = time.time()
    
    result = subprocess.run(
        ["python3", "viriot_pointer_with_url-v3.py", SILO_ID, ORION_URL, "5"],
        capture_output=True,
        text=True
    )
    
    end_time = time.time()
    elapsed = end_time - start_time
    
    # 結果を表示
    print(result.stdout)
    
    if result.returncode != 0:
        print(f"❌ サブプロセスエラー (code: {result.returncode})")
        print(f"stderr: {result.stderr}")
        return None
    
    # 処理時間の詳細を抽出
    timings = {
        'viriot_fetch': 0.0,
        'pointer_creation': 0.0,
        'endorsement': 0.0,
        'ordering': 0.0,
        'validation': 0.0,
        'total': 0.0
    }
    
    stdout = result.stdout
    
    # 正規表現で各フェーズの時間を抽出
    patterns = {
        'viriot_fetch': r'VirIoT取得:\s+(\d+\.\d+)秒',
        'pointer_creation': r'ポインタ作成:\s+(\d+\.\d+)秒',
        'endorsement': r'Endorsement:\s+(\d+\.\d+)秒',
        'ordering': r'Ordering:\s+(\d+\.\d+)秒',
        'validation': r'Validation:\s+(\d+\.\d+)秒',
        'total': r'合計:\s+(\d+\.\d+)秒'
    }
    
    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if match:
            timings[key] = float(match.group(1))
    
    # 送信数とブロック数を抽出
    sent_count = actual_count
    blocks_created = 0
    
    sent_match = re.search(r'Fabric送信成功:\s+(\d+)個', stdout)
    if sent_match:
        sent_count = int(sent_match.group(1))
    
    blocks_match = re.search(r'生成ブロック数:\s+(\d+)', stdout)
    if blocks_match:
        blocks_created = int(blocks_match.group(1))
    
    # Fabricで最終確認
    time.sleep(2)
    fabric_count = verify_fabric_count()
    
    # スループット計算
    client_throughput = sent_count / (timings['viriot_fetch'] + timings['pointer_creation'] + timings['endorsement']) if (timings['viriot_fetch'] + timings['pointer_creation'] + timings['endorsement']) > 0 else 0
    
    fabric_throughput = sent_count / timings['total'] if timings['total'] > 0 else 0
    
    ordering_throughput = sent_count / timings['ordering'] if timings['ordering'] > 0 else 0
    
    print(f"\n{'='*70}")
    print(f"✅ ベンチマーク完了")
    print(f"目標エンティティ数: {entity_count}")
    print(f"Orion確認エンティティ数: {actual_count}")
    print(f"実際の送信数: {sent_count}")
    print(f"Fabric確認数: {fabric_count}")
    print(f"生成ブロック数: {blocks_created}")
    print(f"\n処理時間:")
    print(f"  VirIoT取得:      {timings['viriot_fetch']:.3f}秒")
    print(f"  ポインタ作成:    {timings['pointer_creation']:.3f}秒")
    print(f"  Endorsement:    {timings['endorsement']:.3f}秒")
    print(f"  Ordering:       {timings['ordering']:.3f}秒")
    print(f"  Validation:     {timings['validation']:.3f}秒")
    print(f"  {'─'*40}")
    print(f"  合計:           {timings['total']:.3f}秒")
    print(f"\nスループット:")
    print(f"  クライアント側:  {client_throughput:.2f} ent/sec")
    print(f"  Fabric実処理:   {fabric_throughput:.2f} ent/sec")
    print(f"  Ordering実効:   {ordering_throughput:.2f} tx/sec")
    print(f"{'='*70}\n")
    
    return {
        "target_count": entity_count,
        "orion_count": actual_count,
        "sent_count": sent_count,
        "fabric_count": fabric_count,
        "blocks_created": blocks_created,
        "timings": timings,
        "client_throughput": client_throughput,
        "fabric_throughput": fabric_throughput,
        "ordering_throughput": ordering_throughput
    }


def main():
    print("="*70)
    print("VirIoT→Fabric ベンチマーク（Fabric実処理完了時間計測版）")
    print("各コンポーネントの処理時間を詳細に測定")
    print("="*70)
    print(f"Orion URL: {ORION_URL}")
    print(f"Silo ID: {SILO_ID}")
    print("="*70)
    print()
    
    results = []
    test_counts = [1, 10, 100, 1000, 10000]
    
    for count in test_counts:
        result = run_fabric_benchmark(count)
        if result:
            results.append(result)
        
        if count != test_counts[-1]:
            wait_time = 10 if count < 1000 else 30
            print(f"次のテストまで{wait_time}秒待機...\n")
            time.sleep(wait_time)
    
    # 結果サマリー（詳細版）
    print("\n" + "="*100)
    print("ベンチマーク結果サマリー（Fabric実処理完了時間版）")
    print("="*100)
    print(f"{'目標数':>6} {'送信数':>6} {'ブロック':>7} {'合計時間':>9} {'Endorsement':>12} {'Ordering':>11} {'クライアント':>12} {'Fabric実処理':>13}")
    print(f"{'':>6} {'':>6} {'数':>7} {'(秒)':>9} {'(秒)':>12} {'(秒)':>11} {'(ent/sec)':>12} {'(ent/sec)':>13}")
    print("-"*100)
    
    for r in results:
        t = r['timings']
        print(f"{r['target_count']:>6} "
              f"{r['sent_count']:>6} "
              f"{r['blocks_created']:>7} "
              f"{t['total']:>9.3f} "
              f"{t['endorsement']:>12.3f} "
              f"{t['ordering']:>11.3f} "
              f"{r['client_throughput']:>12.2f} "
              f"{r['fabric_throughput']:>13.2f}")
    
    print("="*100)
    
    # CSVファイルに保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_file = f"/home/sakata/lab/benchmark_fabric_detailed_{timestamp}.csv"
    
    with open(csv_file, 'w', encoding='utf-8') as f:
        f.write("target_count,sent_count,blocks_created,viriot_fetch,pointer_creation,endorsement,ordering,validation,total,client_throughput,fabric_throughput,ordering_throughput\n")
        
        for r in results:
            t = r['timings']
            f.write(f"{r['target_count']},{r['sent_count']},{r['blocks_created']},"
                   f"{t['viriot_fetch']:.3f},{t['pointer_creation']:.3f},"
                   f"{t['endorsement']:.3f},{t['ordering']:.3f},{t['validation']:.3f},"
                   f"{t['total']:.3f},"
                   f"{r['client_throughput']:.2f},{r['fabric_throughput']:.2f},"
                   f"{r['ordering_throughput']:.2f}\n")
    
    print(f"\n📄 CSV結果を保存: {csv_file}")
    
    # 詳細JSONログも保存
    json_file = f"/home/sakata/lab/benchmark_fabric_detailed_{timestamp}.json"
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump({
            'timestamp': timestamp,
            'orion_url': ORION_URL,
            'silo_id': SILO_ID,
            'results': results
        }, f, indent=2, ensure_ascii=False)
    
    print(f"📄 JSON詳細ログを保存: {json_file}")


if __name__ == "__main__":
    main()
