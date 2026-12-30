#!/usr/bin/env python3
"""
VirIoTポインタをFabricに送信（並列処理版）
処理時間分離計測対応
"""

import requests
import json
import time
import subprocess
import os
import sys
import concurrent.futures
from datetime import datetime

class VirIoTFabricPointerBridge:
    """VirIoTエンティティ→Fabricポインタ送信ブリッジ（並列版）"""
    
    def __init__(self, 
                 orion_url="http://192.168.49.2:31079", 
                 silo_id="tenant1_silo2",
                 fabric_dir="/home/sakata/lab/fabric/fabric-samples/test-network",
                 parallel_workers=20):
        self.orion_url = orion_url
        self.silo_id = silo_id
        self.fabric_dir = fabric_dir
        self.parallel_workers = parallel_workers
        
        # 処理時間記録用
        self.viriot_time = 0.0
        self.fabric_time = 0.0
        self.pointer_creation_time = 0.0
        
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
        """VirIoTからエンティティ一覧を取得（複数回取得対応）"""
        # ⏱️ VirIoT処理時間の計測開始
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
                
                print(f"   バッチ取得: {batch_count}件（累計: {len(all_entities)}件）")
                
                if batch_count < limit:
                    break
                
                offset += limit
            
            # ⏱️ VirIoT処理時間の計測終了
            end_time = time.time()
            self.viriot_time = end_time - start_time
            
            print(f"✅ 取得成功: {len(all_entities)}個のエンティティ")
            print(f"⏱️  VirIoT取得時間: {self.viriot_time:.3f}秒")
            
            # サンプル表示（10件まで）
            for entity in all_entities[:10]:
                print(f"   - {entity.get('id')} ({entity.get('type')})")
            
            if len(all_entities) > 10:
                print(f"   ... 他 {len(all_entities) - 10}個")
            
            return all_entities
            
        except Exception as e:
            end_time = time.time()
            self.viriot_time = end_time - start_time
            print(f"❌ VirIoTエンティティ取得エラー: {e}")
            return None
    
    def create_viriot_pointers(self, entities):
        """VirIoTポインタを作成"""
        # ⏱️ ポインタ作成時間の計測開始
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
        
        # ⏱️ ポインタ作成時間の計測終了
        end_time = time.time()
        self.pointer_creation_time = end_time - start_time
        
        print(f"📝 ポインタ作成完了: {len(pointers)}個")
        print(f"⏱️  ポインタ作成時間: {self.pointer_creation_time:.3f}秒")
        return pointers
    
    def send_single_pointer(self, pointer, index):
        """1件のポインタを送信"""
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
        """ポインタをFabricに並列送信"""
        # ⏱️ Fabric処理時間の計測開始
        start_time = time.time()
        
        success_count = 0
        fail_count = 0
        total_count = len(pointers)
        
        print(f"\n📤 Fabricにポインタ送信開始: {total_count}個（並列処理: {self.parallel_workers}ワーカー）")
        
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
                        print(f"📍 進捗: {completed}/{total_count} ({success_count}成功, {fail_count}失敗)")
        
        finally:
            os.chdir(original_dir)
        
        # ⏱️ Fabric処理時間の計測終了
        end_time = time.time()
        self.fabric_time = end_time - start_time
        
        print(f"\n📊 送信結果: 成功 {success_count}/{total_count}, 失敗 {fail_count}")
        print(f"⏱️  Fabric送信時間: {self.fabric_time:.3f}秒")
        
        return success_count, total_count
    
    def verify_pointers_in_fabric(self):
        """Fabricに送信されたポインタを確認"""
        print("\n🔍 Fabricでポインタ確認中...")
        
        original_dir = os.getcwd()
        os.chdir(self.fabric_dir)
        
        try:
            cmd = [
                'peer', 'chaincode', 'query',
                '-C', 'mychannel',
                '-n', 'viriot_pointer',
                '-c', '{"function":"GetAllPointers","Args":[]}'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                try:
                    pointers = json.loads(result.stdout)
                    print(f"✅ Fabricポインタ確認成功: {len(pointers)}個")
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
    
    def query_pointers_by_silo(self):
        """特定のSilo IDでポインタを検索"""
        print(f"\n🔍 Silo ID '{self.silo_id}' でポインタ検索中...")
        
        original_dir = os.getcwd()
        os.chdir(self.fabric_dir)
        
        try:
            cmd = [
                'peer', 'chaincode', 'query',
                '-C', 'mychannel',
                '-n', 'viriot_pointer',
                '-c', json.dumps({
                    "function": "GetPointersBySilo",
                    "Args": [self.silo_id]
                })
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                try:
                    pointers = json.loads(result.stdout)
                    print(f"✅ Silo '{self.silo_id}' のポインタ: {len(pointers)}個")
                    return len(pointers)
                except json.JSONDecodeError:
                    print(f"❌ 応答解析失敗")
                    return 0
            else:
                print(f"❌ クエリ失敗: {result.stderr}")
                return 0
                
        except Exception as e:
            print(f"❌ クエリエラー: {e}")
            return 0
        finally:
            os.chdir(original_dir)
    
    def run_pointer_transfer(self):
        """完全なポインタ転送プロセスを実行"""
        print("🚀 VirIoT → Fabric ポインタ転送開始")
        print("=" * 60)
        print(f"📍 Silo ID: {self.silo_id}")
        print(f"🌐 VirIoT URL: {self.orion_url}")
        print(f"⚡ 並列度: {self.parallel_workers}")
        print()
        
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
        print("📝 ポインタ作成中...")
        pointers = self.create_viriot_pointers(entities)
        print()
        
        # 4. Fabricに送信
        success_count, total_count = self.send_pointers_to_fabric(pointers)
        
        # 5. 送信結果確認
        confirmed_count = self.verify_pointers_in_fabric()
        
        # 6. Silo別検索テスト
        silo_count = self.query_pointers_by_silo()
        
        # 7. 処理時間の内訳を計算
        total_time = self.viriot_time + self.pointer_creation_time + self.fabric_time
        viriot_percentage = (self.viriot_time / total_time * 100) if total_time > 0 else 0
        pointer_percentage = (self.pointer_creation_time / total_time * 100) if total_time > 0 else 0
        fabric_percentage = (self.fabric_time / total_time * 100) if total_time > 0 else 0
        
        # 8. 結果サマリー
        print("\n" + "=" * 60)
        print("📋 ポインタ転送結果サマリー:")
        print(f"  VirIoTエンティティ: {len(entities)}個")
        print(f"  作成ポインタ: {len(pointers)}個")
        print(f"  Fabric送信: {success_count}/{total_count} 成功")
        print(f"  Fabric確認: {confirmed_count}個")
        print(f"  Silo検索結果: {silo_count}個")
        print()
        print("⏱️  処理時間の内訳:")
        print(f"  VirIoT取得:      {self.viriot_time:>8.3f}秒 ({viriot_percentage:>5.1f}%)")
        print(f"  ポインタ作成:    {self.pointer_creation_time:>8.3f}秒 ({pointer_percentage:>5.1f}%)")
        print(f"  Fabric書き込み:  {self.fabric_time:>8.3f}秒 ({fabric_percentage:>5.1f}%)")
        print(f"  {'─' * 40}")
        print(f"  合計:           {total_time:>8.3f}秒 (100.0%)")
        
        if success_count > 0:
            print("\n🎉 ポインタ転送が成功しました！")
            print(f"💡 Silo ID '{self.silo_id}' でデータを追跡可能です")
        else:
            print("\n😞 ポインタ転送に問題がありました")
        
        return success_count > 0

def main():
    """メイン関数"""
    if len(sys.argv) >= 3:
        silo_id = sys.argv[1]
        orion_url = sys.argv[2]
    else:
        silo_id = "tenant1_silo2"
        orion_url = "http://192.168.49.2:31079"
    
    print(f"📌 受け取った引数:")
    print(f"   Silo ID: {silo_id}")
    print(f"   Orion URL: {orion_url}")
    print()
    
    bridge = VirIoTFabricPointerBridge(
        orion_url=orion_url,
        silo_id=silo_id,
        parallel_workers=5
    )
    
    bridge.run_pointer_transfer()

if __name__ == "__main__":
    main()
