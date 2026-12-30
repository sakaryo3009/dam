#!/usr/bin/env python3
"""
VirIoT→Fabric ベンチマーク（完全版v4.1）
Fabric環境変数自動設定対応
"""

import requests
import json
import subprocess
import time
import re
import os
import sys
from datetime import datetime
from typing import Optional, Dict, List

ORION_URL = "http://192.168.49.2:30188"
SILO_ID = "tenant1_silo2"
FABRIC_DIR = "/home/sakata/lab/fabric/fabric-samples/test-network"


def load_fabric_env():
    """Fabric環境変数を読み込む（デフォルト値を直接設定）"""
    
    print("📁 Fabric環境変数を設定中...")
    
    # デフォルトのOrg1環境変数を直接設定（最も確実）
    env_vars = {
        'PATH': f"{FABRIC_DIR}/../bin:{os.environ.get('PATH', '')}",
        'FABRIC_CFG_PATH': f"{FABRIC_DIR}/../config/",
        'CORE_PEER_TLS_ENABLED': 'true',
        'CORE_PEER_LOCALMSPID': 'Org1MSP',
        'CORE_PEER_TLS_ROOTCERT_FILE': f'{FABRIC_DIR}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt',
        'CORE_PEER_MSPCONFIGPATH': f'{FABRIC_DIR}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp',
        'CORE_PEER_ADDRESS': 'localhost:7051'
    }
    
    # os.environに直接設定
    for key, value in env_vars.items():
        os.environ[key] = value
    
    print("✅ Fabric環境変数を設定しました")
    
    # 環境変数の確認（デバッグ用）
    print("\n🔍 設定された主要な環境変数:")
    important_vars = ['CORE_PEER_ADDRESS', 'CORE_PEER_LOCALMSPID', 'FABRIC_CFG_PATH', 'CORE_PEER_MSPCONFIGPATH']
    for var in important_vars:
        value = os.environ.get(var, '未設定')
        print(f"   {var}:")
        print(f"      {value}")
    for var in important_vars:
        value = os.environ.get(var, '未設定')
        print(f"   {var}: {value}")


def get_entity_count():
    """エンティティの総数を取得"""
    try:
        response = requests.get(
            f"{ORION_URL}/v2/entities?limit=1&options=count",
            timeout=10
        )
        if response.status_code == 200:
            count = response.headers.get('Fiware-Total-Count')
            if count:
                return int(count)
        
        response = requests.get(f"{ORION_URL}/v2/entities?limit=1000", timeout=10)
        if response.status_code == 200:
            return len(response.json())
        
    except Exception as e:
        print(f"❌ カウント取得エラー: {e}")
    return 0


def delete_batch(limit=1000):
    """バッチでエンティティを削除"""
    try:
        response = requests.get(
            f"{ORION_URL}/v2/entities?limit={limit}",
            timeout=30
        )
        
        if response.status_code != 200:
            return 0
        
        entities = response.json()
        deleted = 0
        
        for entity in entities:
            entity_id = entity.get('id')
            if entity_id:
                del_response = requests.delete(
                    f"{ORION_URL}/v2/entities/{entity_id}",
                    timeout=5
                )
                if del_response.status_code in [204, 404]:
                    deleted += 1
                    
                    if deleted % 100 == 0:
                        print(f"    削除中: {deleted}個...", end='\r')
        
        if deleted > 0:
            print(f"    削除完了: {deleted}個")
        
        return deleted
        
    except Exception as e:
        print(f"❌ バッチ削除エラー: {e}")
        return 0


def delete_all_entities_completely():
    """Orionの全エンティティを完全削除"""
    print("🗑️  既存エンティティ完全削除中...")
    
    initial_count = get_entity_count()
    print(f"   削除前: {initial_count}個のエンティティ")
    
    if initial_count == 0:
        print("   ✅ エンティティは既に存在しません")
        return True
    
    total_deleted = 0
    max_retries = 10
    
    for retry in range(max_retries):
        current_count = get_entity_count()
        
        if current_count == 0:
            print(f"   ✅ 完全削除成功！ 合計 {total_deleted}個を削除")
            return True
        
        print(f"   試行 {retry + 1}/{max_retries}: 残り {current_count}個")
        
        deleted = delete_batch(1000)
        total_deleted += deleted
        
        time.sleep(3)
    
    final_count = get_entity_count()
    
    if final_count == 0:
        print(f"   ✅ 完全削除成功！ 合計 {total_deleted}個を削除")
        return True
    else:
        print(f"   ⚠️  警告: {final_count}個のエンティティが残っています")
        response = input(f"\n   残り{final_count}個ですが、ベンチマークを続行しますか？ (yes/no): ")
        return response.lower() in ['yes', 'y']


def create_hello_dummy_entities(count: int, start_offset: int = 0) -> int:
    """Helloダミーエンティティを作成"""
    print(f"📝 {count}個のHelloダミーエンティティ作成中...")
    
    created = 0
    failed = 0
    batch_size = 50
    
    for i in range(count):
        entity_id = f"urn:ngsi-ld:BenchSensor{(start_offset + i):010d}"
        
        entity = {
            "id": entity_id,
            "type": "benchmark-sensor",
            "counter": {
                "type": "Property",
                "value": start_offset + i
            },
            "timestamp": {
                "type": "Property",
                "value": datetime.now().isoformat()
            }
        }
        
        try:
            response = requests.post(
                f"{ORION_URL}/v2/entities",
                json=entity,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            if response.status_code in [201, 204]:
                created += 1
            else:
                failed += 1
                if failed <= 3:
                    print(f"  ⚠️ 作成失敗 [{i}]: {response.status_code}")
        
        except Exception as e:
            failed += 1
            if failed <= 3:
                print(f"  ❌ 例外 [{i}]: {e}")
        
        if (i + 1) % batch_size == 0:
            print(f"  進捗: {i+1}/{count} ({created}成功, {failed}失敗)")
            time.sleep(0.3)
    
    print(f"✅ エンティティ作成完了: {created}成功, {failed}失敗")
    return created


def verify_entity_count() -> int:
    """Orionのエンティティ数を確認"""
    count = get_entity_count()
    print(f"📊 Orion確認: {count}個のエンティティ")
    return count


def verify_fabric_count() -> int:
    """Fabricのポインタ数を確認（CountPointers関数使用）"""
    try:
        # 環境変数を再確認（念のため）
        if 'FABRIC_CFG_PATH' not in os.environ or not os.environ['FABRIC_CFG_PATH']:
            print("   ⚠️ FABRIC_CFG_PATHが未設定、再設定します")
            os.environ['FABRIC_CFG_PATH'] = f"{FABRIC_DIR}/../config/"
        
        # まずCountPointers関数を試行（軽量・高速）
        cmd_count = [
            'peer', 'chaincode', 'query',
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '-c', '{"function":"CountPointers","Args":[]}'
        ]
        
        print("   Fabricクエリ実行中（CountPointers）...")
        
        result = subprocess.run(
            cmd_count,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=FABRIC_DIR
        )
        
        if result.returncode == 0:
            try:
                count = int(result.stdout.strip())
                print(f"📊 Fabric確認: {count}個のポインタ（CountPointers使用）")
                return count
            except (ValueError, json.JSONDecodeError):
                print(f"⚠️  CountPointers応答の解析失敗、GetAllPointersにフォールバック")
        else:
            print(f"⚠️  CountPointers失敗（関数が存在しない可能性）、GetAllPointersを試行")
        
        # CountPointersが失敗した場合、GetAllPointersにフォールバック
        cmd_getall = [
            'peer', 'chaincode', 'query',
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '-c', '{"function":"GetAllPointers","Args":[]}'
        ]
        
        print("   GetAllPointersで再試行中...")
        
        result = subprocess.run(
            cmd_getall,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=FABRIC_DIR
        )
        
        if result.returncode == 0:
            try:
                pointers = json.loads(result.stdout)
                count = len(pointers)
                print(f"📊 Fabric確認: {count}個のポインタ（GetAllPointers使用）")
                return count
            except json.JSONDecodeError as e:
                print(f"⚠️  JSON解析エラー: {e}")
                print(f"   出力の最初の200文字: {result.stdout[:200]}")
                return 0
        else:
            print(f"⚠️  Fabricクエリ失敗 (code: {result.returncode})")
            if result.stdout:
                print(f"   stdout: {result.stdout[:200]}")
            if result.stderr:
                print(f"   stderr: {result.stderr[:200]}")
            return 0
        
    except subprocess.TimeoutExpired:
        print(f"⚠️  Fabricクエリタイムアウト")
        return 0
    except Exception as e:
        print(f"❌ Fabricポインタ数確認エラー: {e}")
        return 0


def parse_timing_output(stdout: str) -> Dict:
    """処理時間の詳細を抽出（ordering_validation統合版）"""
    timings = {
        'viriot_fetch': 0.0,
        'pointer_creation': 0.0,
        'endorsement': 0.0,
        'ordering_validation': 0.0,
        'total': 0.0
    }
    
    patterns = {
        'viriot_fetch': r'VirIoT取得.*?(\d+\.\d+)秒',
        'pointer_creation': r'ポインタ作成.*?(\d+\.\d+)秒',
        'endorsement': r'Endorsement.*?(\d+\.\d+)秒',
        'ordering_validation': r'Ordering \+ Validation.*?(\d+\.\d+)秒',
        'total': r'合計.*?(\d+\.\d+)秒'
    }
    
    for key, pattern in patterns.items():
        match = re.search(pattern, stdout)
        if match:
            timings[key] = float(match.group(1))
    
    return timings


def run_fabric_benchmark(entity_count: int) -> Optional[Dict]:
    """Fabricベンチマークを実行"""
    print(f"\n{'='*70}")
    print(f"Fabricベンチマーク: {entity_count}エンティティ（完全版v4.2）")
    print(f"{'='*70}\n")
    
    # 完全削除
    if not delete_all_entities_completely():
        print("❌ 削除に失敗しました。ベンチマークをスキップします。")
        return None
    
    time.sleep(5)
    
    # 削除後の確認
    remaining = verify_entity_count()
    if remaining > 100:
        print(f"⚠️ 警告: まだ{remaining}個残っています")
        response = input("続行しますか？ (yes/no): ")
        if response.lower() not in ['yes', 'y']:
            return None
    
    # ダミーエンティティ作成
    timestamp_offset = int(time.time() * 1000) % 100000
    actual_created = create_hello_dummy_entities(entity_count, timestamp_offset)
    
    time.sleep(5)
    
    # 作成確認
    actual_count = verify_entity_count()
    
    if actual_count == 0:
        print("❌ エンティティが存在しません。スキップします。")
        return None
    
    if abs(actual_count - entity_count) > entity_count * 0.1:
        print(f"⚠️ 警告: 目標 {entity_count}個 → 実際 {actual_count}個")
    
    # Fabricにポインタ送信
    print(f"\n🚀 Fabric詳細計測版でポインタ送信中...")
    start_time = time.time()
    
    result = subprocess.run(
        ["python3", "viriot-pointer-with-url-v4.py", SILO_ID, ORION_URL, "5"],
        capture_output=True,
        text=True,
        timeout=600
    )
    
    end_time = time.time()
    elapsed = end_time - start_time
    
    print(result.stdout)
    
    if result.returncode != 0:
        print(f"❌ サブプロセスエラー (code: {result.returncode})")
        print(f"stderr: {result.stderr[:500]}")
        return None
    
    # 処理時間の抽出
    timings = parse_timing_output(result.stdout)
    
    # 送信数とブロック数を抽出
    sent_count = actual_count
    blocks_created = 0
    
    sent_match = re.search(r'Fabric送信成功:\s+(\d+)個', result.stdout)
    if sent_match:
        sent_count = int(sent_match.group(1))
    
    blocks_match = re.search(r'生成ブロック数:\s+(\d+)', result.stdout)
    if blocks_match:
        blocks_created = int(blocks_match.group(1))
    
    # Fabricで最終確認
    print("\n⏳ Fabricコミット完了を待機中...")
    time.sleep(10)
    
    fabric_count = verify_fabric_count()  # fabric_env引数を削除
    
    # スループット計算
    client_time = timings['viriot_fetch'] + timings['pointer_creation'] + timings['endorsement']
    client_throughput = sent_count / client_time if client_time > 0 else 0
    fabric_throughput = sent_count / timings['total'] if timings['total'] > 0 else 0
    ordering_validation_throughput = sent_count / timings['ordering_validation'] if timings['ordering_validation'] > 0 else 0
    
    # 結果表示
    print(f"\n{'='*70}")
    print(f"✅ ベンチマーク完了")
    print(f"目標エンティティ数: {entity_count}")
    print(f"Orion確認エンティティ数: {actual_count}")
    print(f"実際の送信数: {sent_count}")
    print(f"Fabric確認数: {fabric_count}")
    print(f"生成ブロック数: {blocks_created}")
    print(f"\n処理時間:")
    print(f"  VirIoT取得:           {timings['viriot_fetch']:.3f}秒")
    print(f"  ポインタ作成:         {timings['pointer_creation']:.3f}秒")
    print(f"  Endorsement:         {timings['endorsement']:.3f}秒")
    print(f"  Ordering+Validation: {timings['ordering_validation']:.3f}秒")
    print(f"  {'─'*40}")
    print(f"  合計:                {timings['total']:.3f}秒")
    print(f"\nスループット:")
    print(f"  クライアント側:      {client_throughput:.2f} ent/sec")
    print(f"  Fabric実処理:       {fabric_throughput:.2f} ent/sec")
    print(f"  Ordering+Validation: {ordering_validation_throughput:.2f} tx/sec")
    
    if fabric_count > 0 and fabric_count != sent_count:
        print(f"\n⚠️  データ整合性警告:")
        print(f"   送信数 {sent_count} ≠ Fabric確認数 {fabric_count}")
    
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
        "ordering_validation_throughput": ordering_validation_throughput
    }


def main():
    print("="*70)
    print("VirIoT→Fabric ベンチマーク（v4 - Ordering+Validation統合版）")
    print("Fabric環境変数自動設定対応 + Prometheusメトリクス対応")
    print("="*70)
    print(f"Orion URL: {ORION_URL}")
    print(f"Silo ID: {SILO_ID}")
    print("="*70)
    print()
    
    # Fabric環境変数を読み込み（os.environに直接設定）
    load_fabric_env()
    print()
    
    # 初期状態確認
    initial_count = get_entity_count()
    if initial_count > 0:
        print(f"⚠️  警告: 現在 {initial_count}個のエンティティが存在します")
        print(f"   ベンチマーク開始前に全削除します\n")
        
        response = input("ベンチマークを開始しますか？ (yes/no): ")
        if response.lower() not in ['yes', 'y']:
            print("❌ キャンセルしました")
            return
    
    results = []
    test_counts = [10, 100, 1000,10000]
    
    for i, count in enumerate(test_counts):
        print(f"\n{'#'*70}")
        print(f"テスト {i+1}/{len(test_counts)}: {count}エンティティ")
        print(f"{'#'*70}")
        
        result = run_fabric_benchmark(count)  # fabric_env引数を削除
        if result:
            results.append(result)
        else:
            print(f"⚠️  テスト {count}個 をスキップしました")
        
        if count != test_counts[-1] and result:
            wait_time = 30
            print(f"\n⏳ 次のテストまで{wait_time}秒待機...")
            time.sleep(wait_time)
    
    if not results:
        print("\n❌ 有効な結果がありません")
        return
    
    # 結果サマリー
    print("\n" + "="*120)
    print("📊 ベンチマーク結果サマリー（完全版v4 - Ordering+Validation統合版）")
    print("="*120)
    print(f"{'目標数':>7} {'Orion':>7} {'送信数':>7} {'Fabric':>7} {'ブロック':>8} "
          f"{'合計時間':>10} {'Endorsement':>13} {'Ordering+Val':>13} "
          f"{'クライアント':>13} {'Fabric実処理':>14}")
    print(f"{'':>7} {'確認':>7} {'':>7} {'確認':>7} {'数':>8} "
          f"{'(秒)':>10} {'(秒)':>13} {'(秒)':>13} "
          f"{'(ent/sec)':>13} {'(ent/sec)':>14}")
    print("-"*120)
    
    for r in results:
        t = r['timings']
        print(f"{r['target_count']:>7} "
              f"{r['orion_count']:>7} "
              f"{r['sent_count']:>7} "
              f"{r['fabric_count']:>7} "
              f"{r['blocks_created']:>8} "
              f"{t['total']:>10.3f} "
              f"{t['endorsement']:>13.3f} "
              f"{t['ordering_validation']:>13.3f} "
              f"{r['client_throughput']:>13.2f} "
              f"{r['fabric_throughput']:>14.2f}")
    
    print("="*120)
    
    # 結果ディレクトリを作成（存在しない場合）
    result_dir = "/home/sakata/lab/VirIoT/result"  # 大文字のI
    os.makedirs(result_dir, exist_ok=True)
    
    # CSVファイルに保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_file = f"{result_dir}/benchmark_fabric_v4_{timestamp}.csv"
    
    with open(csv_file, 'w', encoding='utf-8') as f:
        f.write("target_count,orion_count,sent_count,fabric_count,blocks_created,"
                "viriot_fetch,pointer_creation,endorsement,ordering_validation,total,"
                "client_throughput,fabric_throughput,ordering_validation_throughput\n")
        
        for r in results:
            t = r['timings']
            f.write(f"{r['target_count']},{r['orion_count']},{r['sent_count']},"
                   f"{r['fabric_count']},{r['blocks_created']},"
                   f"{t['viriot_fetch']:.3f},{t['pointer_creation']:.3f},"
                   f"{t['endorsement']:.3f},{t['ordering_validation']:.3f},"
                   f"{t['total']:.3f},"
                   f"{r['client_throughput']:.2f},{r['fabric_throughput']:.2f},"
                   f"{r['ordering_validation_throughput']:.2f}\n")
    
    print(f"\n📄 CSV結果を保存: {csv_file}")
    
    # JSON詳細ログも保存
    json_file = f"{result_dir}/benchmark_fabric_v4_{timestamp}.json"
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump({
            'version': 'v4_ordering_validation_integrated',
            'timestamp': timestamp,
            'orion_url': ORION_URL,
            'silo_id': SILO_ID,
            'results': results
        }, f, indent=2, ensure_ascii=False)
    
    print(f"📄 JSON詳細ログを保存: {json_file}")
    print("\n✅ ベンチマーク完了！")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ ユーザーによって中断されました")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 予期しないエラー: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)