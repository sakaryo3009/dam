#!/usr/bin/env python3
"""
VirIoTポインタをFabricに送信（Fabric実処理完了時間計測版）
各コンポーネントの処理時間を詳細に測定
"""

import requests
import json
import time
import subprocess
import os
import sys
import re
import concurrent.futures
from datetime import datetime
from collections import defaultdict

class FabricPerformanceMonitor:
    """Fabric性能モニタリングクラス"""
    
    def __init__(self, fabric_dir, channel_name="mychannel"):
        self.fabric_dir = fabric_dir
        self.channel_name = channel_name
        
    def get_block_height(self):
        """現在のブロック高を取得"""
        try:
            cmd = [
                'peer', 'channel', 'getinfo',
                '-c', self.channel_name
            ]
            
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                timeout=10,
                cwd=self.fabric_dir
            )
            
            if result.returncode == 0:
                # "Blockchain info: {"height":123, ...}" から height を抽出
                import re
                match = re.search(r'"height"\s*:\s*(\d+)', result.stdout)
                if match:
                    return int(match.group(1))
            
            return None
            
        except Exception as e:
            print(f"❌ ブロック高取得エラー: {e}")
            return None
    
    def get_block_info(self, block_number):
        """特定ブロックの情報を取得"""
        try:
            cmd = [
                'peer', 'channel', 'fetch', str(block_number),
                f'block_{block_number}.pb',
                '-c', self.channel_name,
                '-o', 'localhost:7050',
                '--ordererTLSHostnameOverride', 'orderer.example.com',
                '--tls',
                '--cafile', f"{self.fabric_dir}/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem"
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self.fabric_dir
            )
            
            if result.returncode == 0:
                # ブロックをデコード
                decode_cmd = [
                    'configtxlator', 'proto_decode',
                    '--input', f'block_{block_number}.pb',
                    '--type', 'common.Block'
                ]
                
                decode_result = subprocess.run(
                    decode_cmd,
                    capture_output=True,
                    text=True,
                    cwd=self.fabric_dir
                )
                
                if decode_result.returncode == 0:
                    block_data = json.loads(decode_result.stdout)
                    
                    # トランザクション数を取得
                    tx_count = len(block_data.get('data', {}).get('data', []))
                    
                    # クリーンアップ
                    os.remove(f"{self.fabric_dir}/block_{block_number}.pb")
                    
                    return {
                        'block_number': block_number,
                        'tx_count': tx_count,
                        'block_data': block_data
                    }
            
            return None
            
        except Exception as e:
            print(f"⚠️ ブロック{block_number}情報取得エラー: {e}")
            return None
    
    def wait_for_block_height(self, target_height, timeout=3600, check_interval=2):
        """指定したブロック高になるまで待機"""
        start_time = time.time()
        last_height = None
        
        print(f"🕐 ブロック高 {target_height} まで待機中...")
        
        while time.time() - start_time < timeout:
            current_height = self.get_block_height()
            
            if current_height is not None:
                if current_height != last_height:
                    elapsed = time.time() - start_time
                    print(f"   現在のブロック高: {current_height} (経過: {elapsed:.1f}秒)")
                    last_height = current_height
                
                if current_height >= target_height:
                    total_time = time.time() - start_time
                    print(f"✅ 目標ブロック高 {target_height} 到達 (所要時間: {total_time:.3f}秒)")
                    return total_time
            
            time.sleep(check_interval)
        
        print(f"❌ タイムアウト: {timeout}秒以内にブロック高 {target_height} に到達しませんでした")
        return None


class VirIoTFabricPointerBridge:
    """VirIoTエンティティ→Fabricポインタ送信ブリッジ（詳細計測版）"""
    
    def __init__(self, 
                 orion_url="http://192.168.49.2:31470", 
                 silo_id="tenant1_silo2",
                 fabric_dir="/home/sakata/lab/fabric/fabric-samples/test-network",
                 parallel_workers=5):
        self.orion_url = orion_url
        self.silo_id = silo_id
        self.fabric_dir = fabric_dir
        self.parallel_workers = parallel_workers
        
        # 処理時間記録用（詳細版）
        self.timings = {
            'viriot_fetch': 0.0,           # VirIoT取得
            'pointer_creation': 0.0,       # ポインタ作成
            'endorsement': 0.0,            # Endorsement（送信完了）
            'ordering_validation': 0.0,    # Ordering + Validation（統合測定）
            'total': 0.0                   # 全体
        }
        
        # Prometheusメトリクス用
        self.peer_metrics_url = "http://localhost:9443"
        self.orderer_metrics_url = "http://localhost:8443"
        self.endorsement_metrics_before = None
        self.endorsement_metrics_after = None
        
        # 性能モニター
        self.monitor = FabricPerformanceMonitor(fabric_dir)
        
        # ブロック情報
        self.initial_block_height = None
        self.final_block_height = None
        self.blocks_created = 0
        
    def get_prometheus_metrics(self, url, metric_name):
        """Prometheusメトリクスを取得"""
        try:
            response = requests.get(f"{url}/metrics", timeout=5)
            if response.status_code == 200:
                metrics_text = response.text
                
                # メトリクスをパース（sum と count を取得）
                sum_pattern = f'{metric_name}_sum{{[^}}]*}} ([0-9.]+)'
                count_pattern = f'{metric_name}_count{{[^}}]*}} ([0-9.]+)'
                
                sum_match = re.search(sum_pattern, metrics_text)
                count_match = re.search(count_pattern, metrics_text)
                
                if sum_match and count_match:
                    return {
                        'sum': float(sum_match.group(1)),
                        'count': float(count_match.group(1))
                    }
        except Exception as e:
            print(f"⚠️ Prometheusメトリクス取得エラー ({url}): {e}")
        
        return None
    
    def setup_fabric_environment(self):
        """Fabric環境変数を設定"""
        env_vars = {
            'PATH': f"{self.fabric_dir}/../bin:{os.environ.get('PATH', '')}",
            'FABRIC_CFG_PATH': f"{self.fabric_dir}/../config/",
            'CORE_PEER_TLS_ENABLED': 'true',
            'CORE_PEER_LOCALMSPID': 'Org1MSP',
            'CORE_PEER_TLS_ROOTCERT_FILE': f"{self.fabric_dir}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
            'CORE_PEER_MSPCONFIGPATH': f"{self.fabric_dir}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp",
            'CORE_PEER_ADDRESS': 'localhost:7051'
        }
        
        for key, value in env_vars.items():
            os.environ[key] = value
        
        print(f"✅ Fabric環境変数設定完了（並列度: {self.parallel_workers}）")
        
    def fetch_viriot_entities(self):
        """VirIoTからエンティティ一覧を取得"""
        start_time = time.time()
        
        try:
            print(f"📍 VirIoTエンティティ取得中... ({self.orion_url})")
            
            all_entities = []
            offset = 0
            limit = 1000
            
            while True:
                response = requests.get(
                    f"{self.orion_url}/v2/entities",
                    params={"limit": limit, "offset": offset},
                    timeout=30
                )
                response.raise_for_status()
                entities = response.json()
                
                if not isinstance(entities, list):
                    print(f"❌ 予期しないレスポンス形式: {type(entities)}")
                    break
                
                batch_count = len(entities)
                all_entities.extend(entities)
                
                if batch_count < limit:
                    break
                
                offset += limit
            
            end_time = time.time()
            self.timings['viriot_fetch'] = end_time - start_time
            
            print(f"✅ 取得成功: {len(all_entities)}個のエンティティ")
            print(f"⏱️  VirIoT取得時間: {self.timings['viriot_fetch']:.3f}秒")
            
            return all_entities
            
        except Exception as e:
            end_time = time.time()
            self.timings['viriot_fetch'] = end_time - start_time
            print(f"❌ VirIoTエンティティ取得エラー: {e}")
            return None
    
    def create_viriot_pointers(self, entities):
        """VirIoTポインタを作成"""
        start_time = time.time()
        
        pointers = []
        
        for entity in entities:
            entity_id = entity.get('id', '')
            entity_type = entity.get('type', '')
            timestamp = datetime.now().isoformat() + 'Z'
            
            pointer = {
                "entityId": entity_id,
                "siloId": self.silo_id,
                "entityType": entity_type,
                "timestamp": timestamp
            }
            
            pointers.append(pointer)
        
        end_time = time.time()
        self.timings['pointer_creation'] = end_time - start_time
        
        print(f"📝 ポインタ作成完了: {len(pointers)}個")
        print(f"⏱️  ポインタ作成時間: {self.timings['pointer_creation']:.3f}秒")
        return pointers
    
    def send_single_pointer(self, pointer, index):
        """1件のポインタを送信（Endorsementまで）"""
        cmd = [
            'peer', 'chaincode', 'invoke',
            '-o', 'localhost:7050',
            '--ordererTLSHostnameOverride', 'orderer.example.com',
            '--tls',
            '--cafile', f"{self.fabric_dir}/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem",
            '-C', 'mychannel',
            '-n', 'viriot_pointer',
            '--peerAddresses', 'localhost:7051',
            '--tlsRootCertFiles', f"{self.fabric_dir}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
            '--peerAddresses', 'localhost:9051',  # ← Org2のPeerを追加
            '--tlsRootCertFiles', f"{self.fabric_dir}/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt",  # ← Org2のTLS証明書を追加
            '-c', json.dumps({
                "function": "CreatePointer",
                "Args": [
                    pointer['entityId'],
                    pointer['siloId'],
                    pointer['entityType'],
                    pointer['timestamp']
                ]
            })
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=self.fabric_dir)
            return (index, result.returncode == 0, result.stderr if result.returncode != 0 else None)
        except Exception as e:
            return (index, False, str(e))


    def send_pointers_to_fabric(self, pointers):
        """ポインタをFabricに並列送信（Endorsementフェーズ）"""
        # 初期ブロック高を記録
        self.initial_block_height = self.monitor.get_block_height()
        print(f"📊 初期ブロック高: {self.initial_block_height}")
        
        # Prometheusメトリクス取得（送信前）
        print(f"📊 Prometheusメトリクス取得中（送信前）...")
        self.endorsement_metrics_before = self.get_prometheus_metrics(
            self.peer_metrics_url,
            'endorser_proposal_duration'
        )
        
        # ⏱️ Endorsement時間の計測開始
        start_time = time.time()
        
        success_count = 0
        fail_count = 0
        total_count = len(pointers)
        
        print(f"\n📤 Fabricにポインタ送信開始: {total_count}個（並列処理: {self.parallel_workers}ワーカー）")
        print(f"   Phase 1: Endorsement（peer chaincode invoke実行）")
        
        original_dir = os.getcwd()
        os.chdir(self.fabric_dir)
        
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.parallel_workers) as executor:
                futures = [
                    executor.submit(self.send_single_pointer, p, i) 
                    for i, p in enumerate(pointers, 1)
                ]
                
                for future in concurrent.futures.as_completed(futures):
                    index, success, error = future.result()
                    
                    if success:
                        success_count += 1
                    else:
                        fail_count += 1
                        if fail_count <= 10:
                            print(f"   ❌ 送信失敗 [{index}]: {error}")
                    
                    completed = success_count + fail_count
                    if completed % 100 == 0 or completed == total_count:
                        elapsed = time.time() - start_time
                        rate = completed / elapsed if elapsed > 0 else 0
                        print(f"   進捗: {completed}/{total_count} ({success_count}成功, {fail_count}失敗) - {rate:.1f} tx/sec")
        
        finally:
            os.chdir(original_dir)
        
        # ⏱️ Endorsement時間の計測終了（クライアント側）
        end_time = time.time()
        client_endorsement_time = end_time - start_time
        
        # Prometheusメトリクス取得（送信後）
        time.sleep(2)  # メトリクス更新待ち
        print(f"📊 Prometheusメトリクス取得中（送信後）...")
        self.endorsement_metrics_after = self.get_prometheus_metrics(
            self.peer_metrics_url,
            'endorser_proposal_duration'
        )
        
        # Prometheusメトリクスから実測値を計算
        if self.endorsement_metrics_before and self.endorsement_metrics_after:
            endorsement_sum_diff = (
                self.endorsement_metrics_after['sum'] - 
                self.endorsement_metrics_before['sum']
            )
            endorsement_count_diff = (
                self.endorsement_metrics_after['count'] - 
                self.endorsement_metrics_before['count']
            )
            
            if endorsement_count_diff > 0:
                self.timings['endorsement'] = endorsement_sum_diff
                print(f"\n✅ Phase 1完了: Endorsement（Prometheus実測）")
                print(f"   成功: {success_count}/{total_count}, 失敗: {fail_count}")
                print(f"⏱️  Endorsement時間（Prometheus実測）: {self.timings['endorsement']:.3f}秒")
                print(f"   処理数: {int(endorsement_count_diff)}個")
                print(f"   平均レート: {success_count / self.timings['endorsement']:.2f} tx/sec")
            else:
                # Prometheusで取得できなかった場合はクライアント側測定
                self.timings['endorsement'] = client_endorsement_time
                print(f"\n✅ Phase 1完了: Endorsement（クライアント測定）")
                print(f"   成功: {success_count}/{total_count}, 失敗: {fail_count}")
                print(f"⏱️  Endorsement時間（クライアント測定）: {self.timings['endorsement']:.3f}秒")
                print(f"   平均レート: {success_count / self.timings['endorsement']:.2f} tx/sec")
        else:
            # Prometheusが使えない場合はクライアント側測定
            self.timings['endorsement'] = client_endorsement_time
            print(f"\n✅ Phase 1完了: Endorsement（クライアント測定）")
            print(f"   成功: {success_count}/{total_count}, 失敗: {fail_count}")
            print(f"⏱️  Endorsement時間（クライアント測定）: {self.timings['endorsement']:.3f}秒")
            print(f"   平均レート: {success_count / self.timings['endorsement']:.2f} tx/sec")
        
        return success_count, total_count
    
    def wait_for_fabric_completion(self, expected_tx_count):
        """Fabricでの処理完了を待機（Ordering + Validation統合測定）"""
        print(f"\n📤 Phase 2: Ordering + Validation（統合測定）")
        print(f"   目標: {expected_tx_count}個のトランザクション処理完了")
        
        # ⏱️ Ordering + Validation開始時刻
        ordering_validation_start = time.time()
        
        # 予想される最終ブロック高を計算
        # MaxMessageCountを取得（デフォルト10）
        estimated_blocks_needed = (expected_tx_count + 9) // 10  # 切り上げ
        target_block_height = self.initial_block_height + estimated_blocks_needed
        
        print(f"   初期ブロック高: {self.initial_block_height}")
        print(f"   予想ブロック数: {estimated_blocks_needed}")
        print(f"   目標ブロック高: {target_block_height}")
        
        # ブロック高が目標に到達するまで待機
        ordering_validation_time = self.monitor.wait_for_block_height(
            target_block_height,
            timeout=3600,  # 最大1時間
            check_interval=2
        )
        
        if ordering_validation_time is None:
            print("❌ Ordering + Validation タイムアウト")
            return False
        
        # ⏱️ Ordering + Validation時間（統合、分離しない）
        self.timings['ordering_validation'] = ordering_validation_time
        
        # 最終ブロック高を記録
        self.final_block_height = self.monitor.get_block_height()
        self.blocks_created = self.final_block_height - self.initial_block_height
        
        print(f"\n✅ Phase 2完了: Ordering + Validation（統合測定）")
        print(f"   最終ブロック高: {self.final_block_height}")
        print(f"   生成ブロック数: {self.blocks_created}")
        print(f"⏱️  Ordering + Validation時間: {self.timings['ordering_validation']:.3f}秒")
        print(f"   （ブロック生成〜台帳コミット完了まで統合測定）")
        
        return True
    
    def analyze_blocks(self):
        """生成されたブロックを分析"""
        print(f"\n🔬 ブロック分析中...")
        
        if self.blocks_created == 0:
            print("   分析するブロックがありません")
            return
        
        # サンプルブロックを分析（最初の5個と最後の5個）
        sample_blocks = []
        
        # 最初の5ブロック
        for i in range(min(5, self.blocks_created)):
            block_num = self.initial_block_height + i
            sample_blocks.append(block_num)
        
        # 最後の5ブロック（重複しないように）
        if self.blocks_created > 10:
            for i in range(5):
                block_num = self.final_block_height - 5 + i
                if block_num not in sample_blocks:
                    sample_blocks.append(block_num)
        
        tx_counts = []
        
        for block_num in sample_blocks:
            block_info = self.monitor.get_block_info(block_num)
            if block_info:
                tx_count = block_info['tx_count']
                tx_counts.append(tx_count)
                print(f"   ブロック #{block_num}: {tx_count} トランザクション")
        
        if tx_counts:
            avg_tx_per_block = sum(tx_counts) / len(tx_counts)
            max_tx = max(tx_counts)
            min_tx = min(tx_counts)
            
            print(f"\n📊 ブロック統計（サンプル: {len(tx_counts)}ブロック）:")
            print(f"   平均トランザクション数/ブロック: {avg_tx_per_block:.1f}")
            print(f"   最大: {max_tx}, 最小: {min_tx}")
            
            # MaxMessageCountの推定
            print(f"   推定MaxMessageCount: {max_tx}")
    
    def verify_pointers_in_fabric(self):
        """Fabricに送信されたポインタを確認"""
        print("\n🔍 Fabricでポインタ最終確認中...")
        
        original_dir = os.getcwd()
        os.chdir(self.fabric_dir)
        
        try:
            cmd = [
                'peer', 'chaincode', 'query',
                '-C', 'mychannel',
                '-n', 'viriot_pointer',
                '-c', '{"function":"GetAllPointers","Args":[]}'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0:
                try:
                    pointers = json.loads(result.stdout)
                    print(f"✅ Fabricポインタ最終確認: {len(pointers)}個")
                    return len(pointers)
                except json.JSONDecodeError as e:
                    print(f"❌ Fabric応答の解析に失敗: {e}")
                    return 0
            else:
                print(f"❌ Fabricクエリ失敗: {result.stderr}")
                return 0
                
        except Exception as e:
            print(f"❌ Fabric確認エラー: {e}")
            return 0
        finally:
            os.chdir(original_dir)
    
    def run_pointer_transfer(self):
        """完全なポインタ転送プロセスを実行（詳細計測版）"""
        print("🚀 VirIoT → Fabric ポインタ転送開始（詳細計測版）")
        print("=" * 70)
        print(f"📍 Silo ID: {self.silo_id}")
        print(f"🌐 VirIoT URL: {self.orion_url}")
        print(f"⚡ 並列度: {self.parallel_workers}")
        print()
        
        # 全体時間の計測開始
        total_start = time.time()
        
        # 1. Fabric環境設定
        self.setup_fabric_environment()
        print()
        
        # 2. VirIoTエンティティ取得
        entities = self.fetch_viriot_entities()
        if not entities:
            print("❌ VirIoTエンティティ取得に失敗しました")
            return False
        print()
        
        # 3. ポインタ作成
        pointers = self.create_viriot_pointers(entities)
        print()
        
        # 4. Fabricに送信（Endorsementフェーズ）
        success_count, total_count = self.send_pointers_to_fabric(pointers)
        
        # 5. Fabric処理完了を待機（Ordering + Validation）
        if not self.wait_for_fabric_completion(success_count):
            print("❌ Fabric処理完了の待機に失敗しました")
            return False
        
        # 6. ブロック分析
        self.analyze_blocks()
        
        # 7. 最終確認
        confirmed_count = self.verify_pointers_in_fabric()
        
        # 全体時間の計測終了
        total_end = time.time()
        self.timings['total'] = total_end - total_start
        
        # 8. 詳細レポート
        self.print_detailed_report(len(entities), success_count, confirmed_count)
        
        return success_count > 0
    
    def print_detailed_report(self, entity_count, sent_count, confirmed_count):
        """詳細レポートを出力（Ordering + Validation統合版）"""
        print("\n" + "=" * 70)
        print("📋 ポインタ転送 詳細レポート（正確性重視版）")
        print("=" * 70)
        
        # 基本情報
        print(f"\n【データ量】")
        print(f"  VirIoTエンティティ: {entity_count}個")
        print(f"  作成ポインタ: {entity_count}個")
        print(f"  Fabric送信成功: {sent_count}個")
        print(f"  Fabric確認: {confirmed_count}個")
        
        # ブロックチェーン情報
        print(f"\n【ブロックチェーン】")
        print(f"  初期ブロック高: {self.initial_block_height}")
        print(f"  最終ブロック高: {self.final_block_height}")
        print(f"  生成ブロック数: {self.blocks_created}")
        if self.blocks_created > 0:
            print(f"  平均 Tx/ブロック: {sent_count / self.blocks_created:.1f}")
        
        # 処理時間の詳細
        print(f"\n【処理時間の詳細】")
        print(f"  ┌─ VirIoT取得:              {self.timings['viriot_fetch']:>10.3f}秒 ({self.timings['viriot_fetch']/self.timings['total']*100:>5.1f}%)")
        print(f"  ├─ ポインタ作成:            {self.timings['pointer_creation']:>10.3f}秒 ({self.timings['pointer_creation']/self.timings['total']*100:>5.1f}%)")
        
        # Prometheusメトリクス使用の表示
        if self.endorsement_metrics_before and self.endorsement_metrics_after:
            print(f"  ├─ Endorsement:            {self.timings['endorsement']:>10.3f}秒 ({self.timings['endorsement']/self.timings['total']*100:>5.1f}%)")
            print(f"  │   └─ Peer内部実処理時間（Prometheus実測）")
            print(f"  │      平均レート: {sent_count/self.timings['endorsement']:.2f} tx/sec")
        else:
            print(f"  ├─ Endorsement:            {self.timings['endorsement']:>10.3f}秒 ({self.timings['endorsement']/self.timings['total']*100:>5.1f}%)")
            print(f"  │   └─ クライアント側測定")
            print(f"  │      平均レート: {sent_count/self.timings['endorsement']:.2f} tx/sec")
        
        print(f"  ├─ Ordering + Validation:  {self.timings['ordering_validation']:>10.3f}秒 ({self.timings['ordering_validation']/self.timings['total']*100:>5.1f}%)")
        print(f"  │   └─ ブロック生成〜台帳コミット完了（統合測定）")
        print(f"  │      実効レート: {sent_count/self.timings['ordering_validation']:.2f} tx/sec")
        print(f"  └─────────────────────────────────────")
        print(f"  合計:                      {self.timings['total']:>10.3f}秒 (100.0%)")
        
        # スループット分析
        print(f"\n【スループット分析】")
        
        # クライアント側（Endorsementまで）
        client_throughput = sent_count / (self.timings['viriot_fetch'] + self.timings['pointer_creation'] + self.timings['endorsement'])
        print(f"  クライアント側スループット:")
        print(f"    {client_throughput:.2f} ent/sec")
        print(f"    （VirIoT取得 + ポインタ作成 + Endorsement）")
        
        # Fabric実処理スループット
        fabric_throughput = sent_count / self.timings['total']
        print(f"\n  Fabric実処理スループット:")
        print(f"    {fabric_throughput:.2f} ent/sec")
        print(f"    （全フェーズ含む エンドツーエンド）")
        
        # Ordering + Validationスループット
        if self.timings['ordering_validation'] > 0:
            ordering_validation_throughput = sent_count / self.timings['ordering_validation']
            print(f"\n  Ordering + Validation実効スループット:")
            print(f"    {ordering_validation_throughput:.2f} tx/sec")
            print(f"    （ブロック生成〜コミット完了レート）")
        
        # ボトルネック分析
        print(f"\n【ボトルネック分析】")
        phase_times = {
            'viriot_fetch': self.timings['viriot_fetch'],
            'pointer_creation': self.timings['pointer_creation'],
            'endorsement': self.timings['endorsement'],
            'ordering_validation': self.timings['ordering_validation']
        }
        max_time_phase = max(phase_times.items(), key=lambda x: x[1])
        print(f"  最大時間フェーズ: {max_time_phase[0]} ({max_time_phase[1]:.3f}秒)")
        print(f"  ボトルネック率: {max_time_phase[1]/self.timings['total']*100:.1f}%")
        
        if max_time_phase[0] == 'ordering_validation':
            print(f"\n  💡 Ordering + Validationがボトルネック！")
            print(f"     改善案: BatchTimeout短縮, MaxMessageCount増加")
        elif max_time_phase[0] == 'endorsement':
            print(f"\n  💡 Endorsementがボトルネック！")
            print(f"     改善案: 並列度増加, Peerノード追加")
        
        # 測定方法の記載
        print(f"\n【測定方法】")
        print(f"  VirIoT取得: クライアント側time.time()測定")
        print(f"  ポインタ作成: クライアント側time.time()測定")
        if self.endorsement_metrics_before and self.endorsement_metrics_after:
            print(f"  Endorsement: Prometheusメトリクス実測")
        else:
            print(f"  Endorsement: クライアント側time.time()測定")
        print(f"  Ordering + Validation: ブロック高監視（統合測定・分離なし）")
        
        print("\n" + "=" * 70)


def main():
    """メイン関数"""
    if len(sys.argv) >= 3:
        silo_id = sys.argv[1]
        orion_url = sys.argv[2]
        parallel_workers = int(sys.argv[3]) if len(sys.argv) >= 4 else 5
    else:
        silo_id = "tenant1_silo2"
        orion_url = "http://192.168.49.2:30188"
        parallel_workers = 5
    
    print(f"📌 設定:")
    print(f"   Silo ID: {silo_id}")
    print(f"   Orion URL: {orion_url}")
    print(f"   並列ワーカー数: {parallel_workers}")
    print()
    
    bridge = VirIoTFabricPointerBridge(
        orion_url=orion_url,
        silo_id=silo_id,
        parallel_workers=parallel_workers
    )
    
    success = bridge.run_pointer_transfer()
    
    if success:
        print("\n🎉 ポインタ転送が成功しました！")
        sys.exit(0)
    else:
        print("\n❌ ポインタ転送に失敗しました")
        sys.exit(1)


if __name__ == "__main__":
    main()