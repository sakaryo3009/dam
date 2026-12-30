#!/usr/bin/env python3
"""
VirIoT_Fabric Integration Benchmark
複数vSiloから一斉にFabricへデータ送信するスケーラビリティテスト
"""

import subprocess
import time
import json
import sys
import os
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import yaml

class VirIoTFabricBenchmark:
    def __init__(self, config_file):
        """設定ファイルを読み込んで初期化"""
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.tenants = self.config['tenants']
        self.fabric_config = self.config['benchmark_config']['fabric']
        
        # 環境変数設定
        self.setup_fabric_env()
        
        # 結果保存用
        self.results = {
            'timestamp': datetime.now().isoformat(),
            'scenarios': []
        }
        
        # スレッドセーフなカウンタ
        self.lock = threading.Lock()
        self.success_count = 0
        self.error_count = 0
        
    def setup_fabric_env(self):
        """Fabric環境変数を設定"""
        os.environ['PATH'] = f"{self.fabric_config['bin_path']}:{os.environ.get('PATH', '')}"
        os.environ['FABRIC_CFG_PATH'] = self.fabric_config['config_path']
        os.environ['CORE_PEER_TLS_ENABLED'] = 'true'
        os.environ['CORE_PEER_LOCALMSPID'] = 'Org1MSP'
        os.environ['CORE_PEER_TLS_ROOTCERT_FILE'] = self.fabric_config['tls_rootcert']
        os.environ['CORE_PEER_MSPCONFIGPATH'] = self.fabric_config['msp_config_path']
        os.environ['CORE_PEER_ADDRESS'] = 'localhost:7051'
    
    def fetch_orion_entity(self, orion_url):
        """Orionから最新のエンティティデータを取得"""
        import requests
        
        try:
            response = requests.get(
                f"{orion_url}/v2/entities",
                headers={"Accept": "application/json"},
                timeout=10
            )
            
            if response.status_code == 200:
                entities = response.json()
                if entities and len(entities) > 0:
                    return entities[0]  # 最初のエンティティを返す
            
            return None
            
        except Exception as e:
            print(f"    ⚠️  Orion取得エラー ({orion_url}): {e}")
            return None
    
    def create_pointer_on_fabric(self, tenant_id, silo_id, entity_data):
        """
        Fabricチェーンコードを呼び出してポインタを作成
        CreatePointer(ctx, entityId, siloId, entityType, timestamp)
        """
        if not entity_data:
            return False, "No entity data"
        
        entity_id = entity_data.get('id', 'unknown')
        entity_type = entity_data.get('type', 'unknown')
        timestamp = datetime.now().isoformat()
        
        # peer chaincodeコマンドを構築
        cmd = [
            'peer', 'chaincode', 'invoke',
            '-o', 'localhost:7050',
            '--ordererTLSHostnameOverride', 'orderer.example.com',
            '--tls',
            '--cafile', self.fabric_config['orderer_ca'],
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '--peerAddresses', 'localhost:7051',
            '--tlsRootCertFiles', self.fabric_config['peer0_org1_tls'],
            '--peerAddresses', 'localhost:9051',
            '--tlsRootCertFiles', self.fabric_config['peer0_org2_tls'],
            '-c', json.dumps({
                "function": "CreatePointer",
                "Args": [entity_id, silo_id, entity_type, timestamp]
            })
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                return True, f"Success: {entity_id}"
            else:
                return False, f"Error: {result.stderr[:100]}"
                
        except subprocess.TimeoutExpired:
            return False, "Timeout"
        except Exception as e:
            return False, str(e)
    
    def worker_send_data(self, tenant_info, worker_id):
        """
        ワーカースレッド: 1テナントのデータをFabricに送信
        """
        tenant_id = tenant_info['tenant_id']
        silo_id = tenant_info['silo_id']
        orion_url = tenant_info['orion_url']
        
        start_time = time.time()
        
        # 1. Orionからデータ取得
        entity_data = self.fetch_orion_entity(orion_url)
        fetch_time = time.time() - start_time
        
        if not entity_data:
            with self.lock:
                self.error_count += 1
            return {
                'tenant_id': tenant_id,
                'worker_id': worker_id,
                'success': False,
                'fetch_time': fetch_time,
                'fabric_time': 0,
                'total_time': fetch_time,
                'error': 'No data from Orion'
            }
        
        # 2. Fabricにポインタ作成
        fabric_start = time.time()
        success, message = self.create_pointer_on_fabric(tenant_id, silo_id, entity_data)
        fabric_time = time.time() - fabric_start
        
        total_time = time.time() - start_time
        
        if success:
            with self.lock:
                self.success_count += 1
        else:
            with self.lock:
                self.error_count += 1
        
        return {
            'tenant_id': tenant_id,
            'worker_id': worker_id,
            'success': success,
            'fetch_time': fetch_time,
            'fabric_time': fabric_time,
            'total_time': total_time,
            'entity_id': entity_data.get('id', 'unknown'),
            'message': message
        }
    
    def run_concurrent_test(self, num_tenants, description=""):
        """
        指定数のテナントから並行してデータ送信
        測定指標: スループット、レイテンシ、成功率、スループット分散
        """
        print(f"\n{'='*80}")
        print(f"📊 テスト開始: {description}")
        print(f"   テナント数: {num_tenants}")
        print(f"{'='*80}\n")
        
        # カウンタリセット
        with self.lock:
            self.success_count = 0
            self.error_count = 0
        
        # 使用するテナントを選択
        selected_tenants = self.tenants[:num_tenants]
        
        test_start = time.time()
        results = []
        
        # 並行実行
        with ThreadPoolExecutor(max_workers=num_tenants) as executor:
            futures = []
            
            for idx, tenant_info in enumerate(selected_tenants):
                future = executor.submit(
                    self.worker_send_data,
                    tenant_info,
                    idx + 1
                )
                futures.append(future)
            
            # 進捗表示
            completed = 0
            for future in as_completed(futures):
                completed += 1
                result = future.result()
                results.append(result)
                
                status = "✅" if result['success'] else "❌"
                print(f"  [{completed}/{num_tenants}] {status} {result['tenant_id']:12} "
                      f"取得:{result['fetch_time']:.2f}s "
                      f"Fabric:{result['fabric_time']:.2f}s "
                      f"合計:{result['total_time']:.2f}s")
        
        test_duration = time.time() - test_start
        
        # 統計計算
        successful_results = [r for r in results if r['success']]
        
        # 基本統計
        success_count = len(successful_results)
        success_rate = (success_count / num_tenants * 100) if num_tenants > 0 else 0
        
        # スループット計算 (entities/sec)
        throughput_entities_per_sec = success_count / test_duration if test_duration > 0 else 0
        
        # 平均レイテンシ計算 (ms)
        if successful_results:
            avg_latency_ms = (sum(r['total_time'] for r in successful_results) / len(successful_results)) * 1000
            avg_fetch_latency_ms = (sum(r['fetch_time'] for r in successful_results) / len(successful_results)) * 1000
            avg_fabric_latency_ms = (sum(r['fabric_time'] for r in successful_results) / len(successful_results)) * 1000
            
            # レイテンシの分散・標準偏差
            mean_latency = sum(r['total_time'] for r in successful_results) / len(successful_results)
            variance = sum((r['total_time'] - mean_latency) ** 2 for r in successful_results) / len(successful_results)
            std_dev_latency_ms = (variance ** 0.5) * 1000
            
            # パーセンタイル計算
            sorted_latencies = sorted([r['total_time'] * 1000 for r in successful_results])
            p50_latency = sorted_latencies[len(sorted_latencies) // 2]
            p95_latency = sorted_latencies[int(len(sorted_latencies) * 0.95)] if len(sorted_latencies) > 1 else sorted_latencies[0]
            p99_latency = sorted_latencies[int(len(sorted_latencies) * 0.99)] if len(sorted_latencies) > 1 else sorted_latencies[0]
            
            max_latency_ms = max(r['total_time'] for r in successful_results) * 1000
            min_latency_ms = min(r['total_time'] for r in successful_results) * 1000
        else:
            avg_latency_ms = 0
            avg_fetch_latency_ms = 0
            avg_fabric_latency_ms = 0
            std_dev_latency_ms = 0
            p50_latency = 0
            p95_latency = 0
            p99_latency = 0
            max_latency_ms = 0
            min_latency_ms = 0
        
        # テナント別スループット計算（公平性評価）
        tenant_throughputs = {}
        for result in successful_results:
            tenant_id = result['tenant_id']
            # 各テナントの処理時間からスループットを計算
            if result['total_time'] > 0:
                tenant_throughputs[tenant_id] = 1.0 / result['total_time']
            else:
                tenant_throughputs[tenant_id] = 0
        
        # スループット分散の計算（テナント間公平性）
        if len(tenant_throughputs) > 0:
            throughput_values = list(tenant_throughputs.values())
            mean_tenant_throughput = sum(throughput_values) / len(throughput_values)
            throughput_variance = sum((t - mean_tenant_throughput) ** 2 for t in throughput_values) / len(throughput_values)
            throughput_std_dev = throughput_variance ** 0.5
            
            # 変動係数（CV: Coefficient of Variation）= 標準偏差 / 平均
            # 低いほど公平
            if mean_tenant_throughput > 0:
                throughput_cv = throughput_std_dev / mean_tenant_throughput
            else:
                throughput_cv = 0
            
            # Jainの公平性指数（0-1, 1が完全に公平）
            sum_throughputs = sum(throughput_values)
            sum_squared_throughputs = sum(t ** 2 for t in throughput_values)
            if sum_squared_throughputs > 0:
                jain_fairness_index = (sum_throughputs ** 2) / (len(throughput_values) * sum_squared_throughputs)
            else:
                jain_fairness_index = 0
        else:
            mean_tenant_throughput = 0
            throughput_std_dev = 0
            throughput_cv = 0
            jain_fairness_index = 0
        
        stats = {
            'num_tenants': num_tenants,
            'description': description,
            'total_time': test_duration,
            'success_count': success_count,
            'error_count': self.error_count,
            
            # 成功率 (%)
            'success_rate': success_rate,
            
            # スループット (entities/sec)
            'throughput_entities_per_sec': throughput_entities_per_sec,
            
            # 平均レイテンシ (ms)
            'avg_latency_ms': avg_latency_ms,
            'avg_fetch_latency_ms': avg_fetch_latency_ms,
            'avg_fabric_latency_ms': avg_fabric_latency_ms,
            
            # レイテンシの統計
            'std_dev_latency_ms': std_dev_latency_ms,
            'min_latency_ms': min_latency_ms,
            'max_latency_ms': max_latency_ms,
            'p50_latency_ms': p50_latency,
            'p95_latency_ms': p95_latency,
            'p99_latency_ms': p99_latency,
            
            # スループット分散（テナント間公平性）
            'mean_tenant_throughput': mean_tenant_throughput,
            'throughput_std_dev': throughput_std_dev,
            'throughput_cv': throughput_cv,
            'jain_fairness_index': jain_fairness_index,
            
            # テナント別詳細
            'tenant_throughputs': tenant_throughputs
        }
        
        # 結果表示
        print(f"\n{'='*80}")
        print(f"📈 テスト結果: {description}")
        print(f"{'='*80}")
        print(f"総実行時間:              {stats['total_time']:.2f}秒")
        print(f"成功:                    {stats['success_count']}/{num_tenants} ({stats['success_rate']:.1f}%)")
        print(f"\n【スループット】")
        print(f"  処理能力:              {stats['throughput_entities_per_sec']:.2f} entities/sec")
        print(f"\n【平均レイテンシ】")
        print(f"  合計:                  {stats['avg_latency_ms']:.2f} ms")
        print(f"  データ取得:            {stats['avg_fetch_latency_ms']:.2f} ms")
        print(f"  Fabric送信:            {stats['avg_fabric_latency_ms']:.2f} ms")
        print(f"  標準偏差:              {stats['std_dev_latency_ms']:.2f} ms")
        print(f"  最小/最大:             {stats['min_latency_ms']:.2f} / {stats['max_latency_ms']:.2f} ms")
        print(f"  P50/P95/P99:           {stats['p50_latency_ms']:.2f} / {stats['p95_latency_ms']:.2f} / {stats['p99_latency_ms']:.2f} ms")
        print(f"\n【テナント間公平性】")
        print(f"  平均テナントTP:        {stats['mean_tenant_throughput']:.3f} entities/sec")
        print(f"  スループット標準偏差:  {stats['throughput_std_dev']:.3f}")
        print(f"  変動係数(CV):          {stats['throughput_cv']:.3f} (低いほど公平)")
        print(f"  Jain公平性指数:        {stats['jain_fairness_index']:.3f} (1.0が完全公平)")
        print(f"{'='*80}\n")
        
        self.results['scenarios'].append({
            'stats': stats,
            'details': results
        })
        
        return stats
    
    def run_scalability_tests(self, tenant_counts=[2, 5, 10, 20, 40]):
        """
        スケーラビリティテストを実行
        """
        print(f"\n{'#'*80}")
        print(f"🚀 VirIoT_Fabric スケーラビリティベンチマーク開始")
        print(f"   日時: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"   利用可能テナント数: {len(self.tenants)}")
        print(f"   テストケース: {tenant_counts}")
        print(f"{'#'*80}\n")
        
        all_stats = []
        
        for num_tenants in tenant_counts:
            if num_tenants > len(self.tenants):
                print(f"⚠️  スキップ: {num_tenants}テナント (利用可能: {len(self.tenants)})")
                continue
            
            stats = self.run_concurrent_test(
                num_tenants,
                f"{num_tenants}テナント並行送信"
            )
            all_stats.append(stats)
            
            # 次のテストまで待機
            if num_tenants != tenant_counts[-1]:
                print(f"⏳ 次のテストまで10秒待機...\n")
                time.sleep(10)
        
        # 最終サマリー
        self.print_summary(all_stats)
        
        # 結果をJSONで保存
        self.save_results()
    
    def print_summary(self, all_stats):
        """全テストのサマリーを表示"""
        print(f"\n{'#'*80}")
        print(f"📊 総合サマリー")
        print(f"{'#'*80}\n")
        
        print(f"{'テナント数':>10} | {'成功率':>8} | {'スループット':>14} | {'平均レイテンシ':>14} | {'公平性指数':>10}")
        print(f"{'-'*10}-+-{'-'*8}-+-{'-'*14}-+-{'-'*14}-+-{'-'*10}")
        
        for stats in all_stats:
            print(f"{stats['num_tenants']:>10} | "
                  f"{stats['success_rate']:>7.1f}% | "
                  f"{stats['throughput_entities_per_sec']:>11.2f}/s | "
                  f"{stats['avg_latency_ms']:>11.2f}ms | "
                  f"{stats['jain_fairness_index']:>10.3f}")
        
        print(f"\n{'指標の説明':}")
        print(f"  スループット:     entities/sec - 1秒あたりの処理エンティティ数")
        print(f"  平均レイテンシ:   ms - データ取得からFabric書き込みまでの平均時間")
        print(f"  成功率:           % - データ整合性（正常に処理された割合）")
        print(f"  公平性指数:       0-1 - Jain's Fairness Index（1が完全公平）")
        
        print(f"\n{'詳細統計':}")
        print(f"\n{'テナント数':>10} | {'CV':>8} | {'P50':>10} | {'P95':>10} | {'P99':>10}")
        print(f"{'-'*10}-+-{'-'*8}-+-{'-'*10}-+-{'-'*10}-+-{'-'*10}")
        
        for stats in all_stats:
            print(f"{stats['num_tenants']:>10} | "
                  f"{stats['throughput_cv']:>8.3f} | "
                  f"{stats['p50_latency_ms']:>9.2f}ms | "
                  f"{stats['p95_latency_ms']:>9.2f}ms | "
                  f"{stats['p99_latency_ms']:>9.2f}ms")
        
        print(f"\n{'指標の説明':}")
        print(f"  CV:               変動係数 - スループット分散（低いほど公平）")
        print(f"  P50/P95/P99:      レイテンシのパーセンタイル値")
        
        print(f"\n{'#'*80}\n")
    
    def save_results(self):
        """結果をJSONファイルに保存"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"benchmark_results_{timestamp}.json"
        
        with open(filename, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        print(f"💾 結果を保存しました: {filename}\n")
    
    def verify_fabric_connection(self):
        """Fabric接続を確認"""
        print("🔍 Fabric接続確認中...\n")
        
        cmd = [
            'peer', 'chaincode', 'query',
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '-c', '{"function":"GetAllPointers","Args":[]}'
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=15
            )
            
            if result.returncode == 0:
                print("✅ Fabric接続: 正常\n")
                return True
            else:
                print(f"❌ Fabric接続エラー: {result.stderr}\n")
                return False
                
        except Exception as e:
            print(f"❌ Fabric接続確認失敗: {e}\n")
            return False


def main():
    if len(sys.argv) < 2:
        print("使用方法: python3 viriot_fabric_benchmark.py <設定ファイル>")
        print("例: python3 viriot_fabric_benchmark.py benchmark_config_47tenants.yaml")
        sys.exit(1)
    
    config_file = sys.argv[1]
    
    if not os.path.exists(config_file):
        print(f"❌ 設定ファイルが見つかりません: {config_file}")
        sys.exit(1)
    
    # ベンチマーク実行
    benchmark = VirIoTFabricBenchmark(config_file)
    
    # Fabric接続確認
    if not benchmark.verify_fabric_connection():
        print("⚠️  Fabric接続に問題がありますが、続行しますか? (y/n): ", end="")
        response = input().strip().lower()
        if response != 'y':
            sys.exit(1)
    
    # スケーラビリティテスト実行
    benchmark.run_scalability_tests(tenant_counts=[2, 5, 10, 20, 40])


if __name__ == "__main__":
    main()
