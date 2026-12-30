#!/usr/bin/env python3
"""
Hello ThingVisor互換のダミーエンティティを生成してベンチマーク
処理時間分離計測対応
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

# ... (delete_all_entities, create_hello_dummy_entities, verify_entity_countは同じ)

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
        ["python3", "viriot_pointer_with_url-v2.py", SILO_ID, ORION_URL],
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
    
    # 処理時間の内訳を抽出
    viriot_time = 0.0
    pointer_time = 0.0
    fabric_time = 0.0
    
    viriot_match = re.search(r'VirIoT取得:\s+(\d+\.\d+)秒', stdout)
    pointer_match = re.search(r'ポインタ作成:\s+(\d+\.\d+)秒', stdout)
    fabric_match = re.search(r'Fabric書き込み:\s+(\d+\.\d+)秒', stdout)
    
    if viriot_match:
        viriot_time = float(viriot_match.group(1))
    if pointer_match:
        pointer_time = float(pointer_match.group(1))
    if fabric_match:
        fabric_time = float(fabric_match.group(1))
    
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
    print(f"  ├─ VirIoT取得: {viriot_time:.3f}秒 ({viriot_time/elapsed*100:.1f}%)")
    print(f"  ├─ ポインタ作成: {pointer_time:.3f}秒 ({pointer_time/elapsed*100:.1f}%)")
    print(f"  └─ Fabric書き込み: {fabric_time:.3f}秒 ({fabric_time/elapsed*100:.1f}%)")
    print(f"平均処理時間: {avg_time:.6f}秒/entity")
    print(f"スループット: {throughput:.2f} entities/sec")
    print(f"{'='*70}\n")
    
    return {
        "target_count": entity_count,
        "orion_count": actual_count,
        "sent_count": sent_count,
        "fabric_count": fabric_count,
        "elapsed": elapsed,
        "viriot_time": viriot_time,
        "pointer_time": pointer_time,
        "fabric_time": fabric_time,
        "avg_time": avg_time,
        "throughput": throughput
    }

def main():
    print("="*70)
    print("VirIoT→Fabric ベンチマーク (Hello互換ダミーデータ)")
    print("処理時間分離計測版")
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
    
    # 結果サマリー（拡張版）
    print("\n" + "="*90)
    print("ベンチマーク結果サマリー（処理時間内訳付き）")
    print("="*90)
    print(f"{'目標数':<8} {'送信数':<8} {'所要時間':<10} {'VirIoT':<10} {'ポインタ':<10} {'Fabric':<10} {'スループット':<12}")
    print(f"{'':8} {'':8} {'(秒)':<10} {'(秒/%)':<10} {'(秒/%)':<10} {'(秒/%)':<10} {'(ent/sec)':<12}")
    print("-"*90)
    
    for r in results:
        v_pct = r['viriot_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
        p_pct = r['pointer_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
        f_pct = r['fabric_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
        
        print(f"{r['target_count']:<8} "
              f"{r['sent_count']:<8} "
              f"{r['elapsed']:<10.3f} "
              f"{r['viriot_time']:.2f}/{v_pct:.0f}%  "
              f"{r['pointer_time']:.2f}/{p_pct:.0f}%  "
              f"{r['fabric_time']:.2f}/{f_pct:.0f}%  "
              f"{r['throughput']:<12.2f}")
    
    print("="*90)
    
    # ログファイルに保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"/home/sakata/lab/benchmark_detailed_{timestamp}.log"
    
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("VirIoT→Fabric ベンチマーク結果（処理時間内訳版）\n")
        f.write(f"実行日時: {datetime.now().isoformat()}\n")
        f.write("="*90 + "\n\n")
        f.write(f"{'目標数':<8} {'送信数':<8} {'所要時間':<10} {'VirIoT':<15} {'ポインタ':<15} {'Fabric':<15} {'スループット':<12}\n")
        f.write("-"*90 + "\n")
        
        for r in results:
            v_pct = r['viriot_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
            p_pct = r['pointer_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
            f_pct = r['fabric_time']/r['elapsed']*100 if r['elapsed'] > 0 else 0
            
            f.write(f"{r['target_count']:<8} "
                   f"{r['sent_count']:<8} "
                   f"{r['elapsed']:<10.3f} "
                   f"{r['viriot_time']:.3f}s ({v_pct:.1f}%)  "
                   f"{r['pointer_time']:.3f}s ({p_pct:.1f}%)  "
                   f"{r['fabric_time']:.3f}s ({f_pct:.1f}%)  "
                   f"{r['throughput']:<12.2f}\n")
    
    print(f"\n📄 結果を保存: {log_file}")

if __name__ == "__main__":
    main()

==================================================================================
