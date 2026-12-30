#!/usr/bin/env python3
"""
Hello ThingVisor互換のダミーエンティティを生成してベンチマーク
Orionのlimit制限に対応（複数回取得版）
ユニークID対応版
"""

import requests
import json
import subprocess
import time
import re
import os
from datetime import datetime

ORION_URL = "http://192.168.49.2:31079"  # vSiloのOrionポート
SILO_ID = "tenant1_silo2"

def delete_all_entities():
    """Orionの全エンティティを完全に削除（複数回取得対応）"""
    print("🗑️  既存エンティティを削除中...")
    
    max_retries = 10  # 最大10回繰り返し
    for retry in range(max_retries):
        try:
            response = requests.get(
                f"{ORION_URL}/v2/entities",
                params={"limit": 1000},
                timeout=30
            )
            
            if response.status_code != 200:
                print(f"  ⚠️ エンティティ取得失敗: Status {response.status_code}")
                break
            
            entities = response.json()
            
            if not isinstance(entities, list):
                print(f"  ⚠️ 予期しないレスポンス形式: {type(entities)}")
                break
            
            if len(entities) == 0:
                print(f"✅ エンティティは存在しません")
                return
            
            print(f"  バッチ {retry + 1}: {len(entities)}個のエンティティを削除中...")
            
            deleted_count = 0
            for entity in entities:
                entity_id = entity.get('id', '')
                if not entity_id:
                    continue
                    
                try:
                    del_response = requests.delete(
                        f"{ORION_URL}/v2/entities/{entity_id}", 
                        timeout=5
                    )
                    if del_response.status_code == 204:
                        deleted_count += 1
                except Exception as e:
                    if deleted_count <= 3:
                        print(f"  ⚠️ 削除失敗: {entity_id}")
            
            print(f"  バッチ {retry + 1} 削除完了: {deleted_count}個")
            
            # まだ残っているか確認
            if len(entities) < 1000:
                # 1000件未満なら、これが最後のバッチ
                print(f"✅ 全エンティティを削除しました")
                return
                
        except Exception as e:
            print(f"  ❌ 削除エラー: {e}")
            break
    
    print(f"⚠️ 削除処理を完了しました")

def create_hello_dummy_entities(count):
    """Hello ThingVisor互換のダミーエンティティをOrionにPOST（ユニークID版）"""
    print(f"🔨 {count}個のHello互換エンティティを作成中...")
    
    created = 0
    failed = 0
    
    max_failures = min(100, count // 10) if count > 10 else 10
    
    # ユニークな接尾辞（タイムスタンプ）
    batch_id = f"{int(time.time())}"
    
    for i in range(1, count + 1):
        # ユニークIDでエンティティ作成
        entity = {
            "id": f"urn:ngsi-ld:HelloSensor{batch_id}_{i}",
            "type": "my-counter",
            "counter": {
                "type": "Property",
                "value": i * 10
            }
        }
        
        try:
            response = requests.post(
                f"{ORION_URL}/v2/entities",
                headers={"Content-Type": "application/json"},
                json=entity,
                timeout=10
            )
            
            if response.status_code in [201, 204]:
                created += 1
                if created % 1000 == 0 or (count <= 100 and created % 10 == 0):
                    print(f"  ✅ 作成済み: {created}/{count}")
            elif response.status_code == 422:
                pass  # 既に存在する場合はスキップ
            else:
                failed += 1
                if failed <= 5:
                    print(f"  ⚠️ エラー: HelloSensor{batch_id}_{i} - Status {response.status_code}")
                
        except Exception as e:
            failed += 1
            if failed <= 5:
                print(f"  ❌ エラー: HelloSensor{batch_id}_{i} - {e}")
        
        if failed >= max_failures:
            break
    
    if failed >= max_failures:
        print(f"⚠️ 失敗が多すぎます（{failed}回）")
    
    print(f"✅ {created}個のエンティティ作成完了（失敗: {failed}個）")

def verify_entity_count():
    """エンティティ数を確認（複数回取得で正確にカウント）"""
    try:
        total_count = 0
        offset = 0
        limit = 1000
        
        while True:
            response = requests.get(
                f"{ORION_URL}/v2/entities",
                params={"limit": limit, "offset": offset},
                timeout=30
            )
            
            if response.status_code != 200:
                print(f"❌ 確認エラー: Status {response.status_code}")
                return total_count
                
            entities = response.json()
            
            if not isinstance(entities, list):
                print(f"❌ 確認エラー: 予期しない形式")
                return total_count
            
            batch_count = len(entities)
            total_count += batch_count
            
            if batch_count < limit:
                # 最後のバッチ
                break
            
            offset += limit
        
        print(f"📊 現在のエンティティ数: {total_count}")
        
        if total_count > 0 and total_count <= 10:
            # サンプル表示（10件以下の場合のみ）
            response = requests.get(
                f"{ORION_URL}/v2/entities",
                params={"limit": 10},
                timeout=30
            )
            entities = response.json()
            print(f"   サンプル:")
            for entity in entities:
                print(f"     - {entity.get('id', 'N/A')} ({entity.get('type', 'N/A')})")
        
        return total_count
    except Exception as e:
        print(f"❌ 確認エラー: {e}")
        return 0

def setup_fabric_env():
    """Fabric環境変数を設定"""
    fabric_dir = "/home/sakata/lab/fabric/fabric-samples/test-network"
    
    env = os.environ.copy()
    env.update({
        'PATH': f"{fabric_dir}/../bin:{env.get('PATH', '')}",
        'FABRIC_CFG_PATH': f"{fabric_dir}/../config/",
        'CORE_PEER_TLS_ENABLED': 'true',
        'CORE_PEER_LOCALMSPID': 'Org1MSP',
        'CORE_PEER_TLS_ROOTCERT_FILE': f"{fabric_dir}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
        'CORE_PEER_MSPCONFIGPATH': f"{fabric_dir}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp",
        'CORE_PEER_ADDRESS': 'localhost:7051'
    })
    
    return env

def verify_fabric_count():
    """Fabricのポインタ数を確認"""
    try:
        print(f"📊 Fabricのポインタ数を確認中...")
        
        env = setup_fabric_env()
        fabric_dir = "/home/sakata/lab/fabric/fabric-samples/test-network"
        
        result = subprocess.run(
            [
                "peer", "chaincode", "query",
                "-C", "mychannel",
                "-n", "viriot_pointer",
                "-c", '{"function":"GetPointersBySilo","Args":["tenant1_silo2"]}'
            ],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=fabric_dir,
            env=env
        )
        
        if result.returncode == 0:
            pointers = json.loads(result.stdout)
            hello_count = len([p for p in pointers if 'HelloSensor' in p['entityId']])
            print(f"   ✅ Fabric HelloSensor: {hello_count}件")
            return hello_count
        else:
            print(f"   ⚠️ Fabric確認失敗: {result.stderr}")
            return 0
            
    except Exception as e:
        print(f"   ❌ Fabric確認エラー: {e}")
        return 0

def run_fabric_benchmark(entity_count):
    """Fabricベンチマークを実行"""
    print(f"\n{'='*70}")
    print(f"Fabricベンチマーク: {entity_count}エンティティ (Hello互換)")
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
    
    # Fabricにポインタ送信
    print(f"\n🚀 Fabricにポインタ送信中...")
    start_time = time.time()
    
    result = subprocess.run(
        ["python3", "viriot_pointer_with_url.py", SILO_ID, ORION_URL],
        capture_output=True,
        text=True
    )
    
    end_time = time.time()
    elapsed = end_time - start_time
    
    # stdout/stderrを表示
    print(result.stdout)
    
    if result.returncode != 0:
        print(f"❌ サブプロセスエラー (code: {result.returncode})")
        print(f"stderr: {result.stderr}")
    
    # 実際の送信数を抽出
    sent_count = actual_count
    stdout = result.stdout
    match = re.search(r'Fabric送信: (\d+)/\d+ 成功', stdout)
    if match:
        sent_count = int(match.group(1))
    
    # Fabricで確認
    fabric_count = verify_fabric_count()
    
    # 計算
    avg_time = elapsed / sent_count if sent_count > 0 else 0
    throughput = sent_count / elapsed if elapsed > 0 else 0
    
    print(f"\n{'='*70}")
    print(f"✅ 完了")
    print(f"目標エンティティ数: {entity_count}")
    print(f"Orion確認エンティティ数: {actual_count}")
    print(f"実際の送信数: {sent_count}")
    print(f"Fabric確認数: {fabric_count}")
    print(f"所要時間: {elapsed:.3f}秒")
    print(f"平均処理時間: {avg_time:.6f}秒/entity")
    print(f"スループット: {throughput:.2f} entities/sec")
    print(f"{'='*70}\n")
    
    return {
        "target_count": entity_count,
        "orion_count": actual_count,
        "sent_count": sent_count,
        "fabric_count": fabric_count,
        "elapsed": elapsed,
        "avg_time": avg_time,
        "throughput": throughput
    }

def main():
    print("="*70)
    print("VirIoT→Fabric ベンチマーク (Hello互換ダミーデータ)")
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
    
    # 結果サマリー
    print("\n" + "="*70)
    print("ベンチマーク結果サマリー")
    print("="*70)
    print(f"{'目標数':<10} {'Orion数':<10} {'送信数':<10} {'Fabric数':<10} {'所要時間(秒)':<15} {'平均(秒)':<15} {'スループット':<15}")
    print("-"*70)
    
    for r in results:
        print(f"{r['target_count']:<10} {r['orion_count']:<10} {r['sent_count']:<10} {r['fabric_count']:<10} {r['elapsed']:<15.3f} {r['avg_time']:<15.6f} {r['throughput']:<15.2f}")
    
    print("="*70)
    
    # ログファイルに保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"/home/sakata/lab/benchmark_hello_results_{timestamp}.log"
    
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("VirIoT→Fabric ベンチマーク結果（ユニークID版）\n")
        f.write(f"実行日時: {datetime.now().isoformat()}\n")
        f.write("="*70 + "\n\n")
        f.write(f"{'目標数':<10} {'Orion数':<10} {'送信数':<10} {'Fabric数':<10} {'所要時間(秒)':<15} {'平均(秒)':<15} {'スループット':<15}\n")
        f.write("-"*70 + "\n")
        for r in results:
            f.write(f"{r['target_count']:<10} {r['orion_count']:<10} {r['sent_count']:<10} {r['fabric_count']:<10} {r['elapsed']:<15.3f} {r['avg_time']:<15.6f} {r['throughput']:<15.2f}\n")
    
    print(f"\n📄 結果を保存: {log_file}")

if __name__ == "__main__":
    main()
