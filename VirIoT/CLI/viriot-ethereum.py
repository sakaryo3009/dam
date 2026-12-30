/home/claude/viriot_ethereum_bridge.py
#!/usr/bin/env python3
"""
VirIoTポインタをEthereumに送信（完全版）
使い方:
    python3 viriot_ethereum_bridge.py <silo_id> <orion_url> <contract_address>
    
例:
    python3 viriot_ethereum_bridge.py tenant1_silo2 http://192.168.49.2:32646 0x5FbDB2315678afecb367f032d93F642f64180aa3
"""

import requests
import json
import time
import sys
from datetime import datetime
from web3 import Web3

class VirIoTEthereumBridge:
    """VirIoTエンティティ→Ethereumポインタ送信ブリッジ"""
    
    def __init__(self, 
                 orion_url, 
                 silo_id,
                 ethereum_url="http://localhost:8545",
                 contract_address=None):
        self.orion_url = orion_url
        self.silo_id = silo_id
        self.ethereum_url = ethereum_url
        self.contract_address = contract_address
        
        # Web3接続
        print(f"🔗 Ethereumに接続中: {ethereum_url}")
        self.w3 = Web3(Web3.HTTPProvider(ethereum_url))
        
        # VirIoTPointerコントラクトのABI
        self.contract_abi = [
            {
                "inputs": [
                    {"name": "_entityId", "type": "string"},
                    {"name": "_siloId", "type": "string"},
                    {"name": "_entityType", "type": "string"},
                    {"name": "_timestamp", "type": "string"}
                ],
                "name": "createPointer",
                "outputs": [],
                "stateMutability": "nonpayable",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "getAllPointers",
                "outputs": [
                    {
                        "components": [
                            {"name": "entityId", "type": "string"},
                            {"name": "siloId", "type": "string"},
                            {"name": "entityType", "type": "string"},
                            {"name": "timestamp", "type": "string"},
                            {"name": "submitter", "type": "address"}
                        ],
                        "name": "",
                        "type": "tuple[]"
                    }
                ],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "getPointerCount",
                "outputs": [{"name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [{"name": "_siloId", "type": "string"}],
                "name": "getPointersBySilo",
                "outputs": [
                    {
                        "components": [
                            {"name": "entityId", "type": "string"},
                            {"name": "siloId", "type": "string"},
                            {"name": "entityType", "type": "string"},
                            {"name": "timestamp", "type": "string"},
                            {"name": "submitter", "type": "address"}
                        ],
                        "name": "",
                        "type": "tuple[]"
                    }
                ],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [{"name": "_entityId", "type": "string"}],
                "name": "getPointersByEntity",
                "outputs": [
                    {
                        "components": [
                            {"name": "entityId", "type": "string"},
                            {"name": "siloId", "type": "string"},
                            {"name": "entityType", "type": "string"},
                            {"name": "timestamp", "type": "string"},
                            {"name": "submitter", "type": "address"}
                        ],
                        "name": "",
                        "type": "tuple[]"
                    }
                ],
                "stateMutability": "view",
                "type": "function"
            }
        ]
        
    def setup_ethereum_connection(self):
        """Ethereum接続を確認"""
        try:
            if not self.w3.is_connected():
                print("❌ Ethereumノードに接続できません")
                print(f"   URL: {self.ethereum_url}")
                print("   Hardhatノードが起動していることを確認してください")
                print("   コマンド: npx hardhat node")
                return False
            
            print(f"✅ Ethereum接続成功")
            print(f"   チェーンID: {self.w3.eth.chain_id}")
            
            # アカウント確認
            accounts = self.w3.eth.accounts
            if accounts:
                self.default_account = accounts[0]
                balance = self.w3.eth.get_balance(self.default_account)
                print(f"   アカウント: {self.default_account}")
                print(f"   残高: {self.w3.from_wei(balance, 'ether')} ETH")
            else:
                print("⚠️  利用可能なアカウントがありません")
                return False
            
            # コントラクト設定
            if self.contract_address:
                self.contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(self.contract_address),
                    abi=self.contract_abi
                )
                print(f"   コントラクト: {self.contract_address}")
            else:
                print("❌ コントラクトアドレスが指定されていません")
                return False
            
            return True
            
        except Exception as e:
            print(f"❌ Ethereum接続エラー: {e}")
            return False
    
    def fetch_viriot_entities(self):
        """VirIoTからエンティティ一覧を取得"""
        try:
            print(f"\n📍 VirIoTエンティティ取得中...")
            print(f"   URL: {self.orion_url}")
            
            response = requests.get(
                f"{self.orion_url}/v2/entities",
                params={"limit": 1000},
                timeout=30
            )
            response.raise_for_status()
            entities = response.json()
            
            print(f"✅ 取得成功: {len(entities)}個のエンティティ")
            
            # サンプル表示
            print(f"\n📋 エンティティサンプル:")
            for i, entity in enumerate(entities[:5], 1):
                entity_id = entity.get('id', 'Unknown')
                entity_type = entity.get('type', 'Unknown')
                print(f"   [{i}] {entity_id} ({entity_type})")
            
            if len(entities) > 5:
                print(f"   ... 他 {len(entities) - 5}個")
            
            return entities
            
        except requests.exceptions.ConnectionError:
            print(f"❌ VirIoTに接続できません: {self.orion_url}")
            print("   vSiloが起動していることを確認してください")
            return None
        except Exception as e:
            print(f"❌ VirIoTエンティティ取得エラー: {e}")
            return None
    
    def create_viriot_pointers(self, entities):
        """VirIoTポインタを作成"""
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
        
        print(f"\n📝 ポインタ作成完了: {len(pointers)}個")
        return pointers
    
    def send_single_pointer(self, pointer, index, total):
        """1件のポインタをEthereumに送信"""
        try:
            # トランザクションを構築
            tx = self.contract.functions.createPointer(
                pointer['entityId'],
                pointer['siloId'],
                pointer['entityType'],
                pointer['timestamp']
            ).build_transaction({
                'from': self.default_account,
                'gas': 500000,
                'gasPrice': self.w3.eth.gas_price,
                'nonce': self.w3.eth.get_transaction_count(self.default_account)
            })
            
            # トランザクション送信
            tx_hash = self.w3.eth.send_transaction(tx)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
            
            return receipt['status'] == 1
            
        except Exception as e:
            print(f"   ❌ [{index}/{total}] エラー: {str(e)[:60]}")
            return False
    
    def send_pointers_to_ethereum(self, pointers):
        """ポインタをEthereumに送信"""
        success_count = 0
        fail_count = 0
        total_count = len(pointers)
        
        print(f"\n📤 Ethereumにポインタ送信開始: {total_count}個")
        print("=" * 60)
        
        start_time = time.time()
        
        for i, pointer in enumerate(pointers, 1):
            if self.send_single_pointer(pointer, i, total_count):
                success_count += 1
                if success_count <= 5 or success_count % 10 == 0:
                    print(f"   ✅ [{i}/{total_count}] {pointer['entityId']}")
            else:
                fail_count += 1
            
            # 進捗表示
            if i % 5 == 0 or i == total_count:
                elapsed = time.time() - start_time
                rate = i / elapsed if elapsed > 0 else 0
                print(f"   📊 進捗: {i}/{total_count} ({success_count}成功, {fail_count}失敗) - {rate:.1f} tx/s")
            
            # レート制限
            time.sleep(0.1)
        
        elapsed_total = time.time() - start_time
        print("=" * 60)
        print(f"⏱️  総実行時間: {elapsed_total:.1f}秒")
        print(f"📊 送信結果: 成功 {success_count}/{total_count}, 失敗 {fail_count}")
        
        return success_count, total_count
    
    def verify_pointers_in_ethereum(self):
        """Ethereumに送信されたポインタを確認"""
        print(f"\n🔍 Ethereumでポインタ確認中...")
        
        try:
            count = self.contract.functions.getPointerCount().call()
            print(f"✅ 総ポインタ数: {count}個")
            return count
        except Exception as e:
            print(f"❌ Ethereumクエリ失敗: {e}")
            return 0
    
    def query_pointers_by_silo(self):
        """特定のSilo IDでポインタを検索"""
        print(f"\n🔎 Silo '{self.silo_id}' でポインタ検索中...")
        
        try:
            pointers = self.contract.functions.getPointersBySilo(self.silo_id).call()
            print(f"✅ Silo '{self.silo_id}' のポインタ: {len(pointers)}個")
            
            # サンプル表示
            if pointers:
                print(f"\n📋 ポインタサンプル:")
                for i, pointer in enumerate(pointers[:5], 1):
                    print(f"   [{i}] Entity: {pointer[0]}")
                    print(f"       Type: {pointer[2]}")
                    print(f"       Time: {pointer[3]}")
                    print()
                
                if len(pointers) > 5:
                    print(f"   ... 他 {len(pointers) - 5}個")
            
            return len(pointers)
        except Exception as e:
            print(f"❌ クエリエラー: {e}")
            return 0
    
    def run_pointer_transfer(self):
        """完全なポインタ転送プロセスを実行"""
        print("\n" + "=" * 60)
        print("🚀 VirIoT → Ethereum ポインタ転送システム")
        print("=" * 60)
        print(f"📍 Silo ID: {self.silo_id}")
        print(f"🌐 VirIoT URL: {self.orion_url}")
        print(f"⛓️  Ethereum URL: {self.ethereum_url}")
        print(f"📜 Contract: {self.contract_address}")
        print("=" * 60)
        
        # 1. Ethereum接続確認
        if not self.setup_ethereum_connection():
            print("\n❌ Ethereum接続に失敗しました")
            print("\n💡 確認事項:")
            print("   1. Hardhatノードが起動していますか？")
            print("      コマンド: npx hardhat node")
            print("   2. コントラクトはデプロイ済みですか？")
            print("      コマンド: npx hardhat run scripts/deploy.js --network localhost")
            return False
        
        # 2. VirIoTエンティティ取得
        entities = self.fetch_viriot_entities()
        if not entities:
            print("\n❌ VirIoTエンティティ取得に失敗しました")
            print("\n💡 確認事項:")
            print("   1. vSiloが起動していますか？")
            print("      コマンド: kubectl get pods | grep silo")
            print("   2. vSilo URLは正しいですか？")
            print(f"      URL: {self.orion_url}")
            print("   3. vSiloにデータがありますか？")
            print(f"      確認: curl {self.orion_url}/v2/entities")
            return False
        
        if len(entities) == 0:
            print("\n⚠️  VirIoTにエンティティがありません")
            print("\n💡 テストデータを追加してください:")
            print(f"   curl -X POST {self.orion_url}/v2/entities \\")
            print("     -H 'Content-Type: application/json' \\")
            print("     -d '{{\"id\":\"Sensor1\",\"type\":\"Sensor\",\"value\":{{\"value\":25,\"type\":\"Number\"}}}}'")
            return False
        
        # 3. ポインタ作成
        pointers = self.create_viriot_pointers(entities)
        
        # 4. Ethereumに送信
        success_count, total_count = self.send_pointers_to_ethereum(pointers)
        
        # 5. 送信結果確認
        confirmed_count = self.verify_pointers_in_ethereum()
        
        # 6. Silo別検索テスト
        silo_count = self.query_pointers_by_silo()
        
        # 7. 結果サマリー
        print("\n" + "=" * 60)
        print("📋 ポインタ転送結果サマリー")
        print("=" * 60)
        print(f"  VirIoTエンティティ: {len(entities)}個")
        print(f"  作成ポインタ: {len(pointers)}個")
        print(f"  Ethereum送信: {success_count}/{total_count} 成功")
        print(f"  Ethereum確認: {confirmed_count}個")
        print(f"  Silo検索結果: {silo_count}個")
        print("=" * 60)
        
        if success_count > 0:
            print("\n🎉 ポインタ転送が成功しました！")
            print(f"💡 Silo ID '{self.silo_id}' でデータを追跡可能です")
        else:
            print("\n😞 ポインタ転送に問題がありました")
        
        return success_count > 0

def print_usage():
    """使い方を表示"""
    print("\n使い方:")
    print("  python3 viriot_ethereum_bridge.py <silo_id> <orion_url> <contract_address>")
    print("\n例:")
    print("  python3 viriot_ethereum_bridge.py tenant1_silo2 http://192.168.49.2:32646 0x5FbDB2315678afecb367f032d93F642f64180aa3")
    print("\nデフォルト値:")
    print("  silo_id: tenant1_silo2")
    print("  orion_url: http://192.168.49.2:32646")
    print("  contract_address: deployment.jsonから読み込み")
    print()

def main():
    """メイン関数"""
    import os
    
    # 引数処理
    if len(sys.argv) >= 4:
        silo_id = sys.argv[1]
        orion_url = sys.argv[2]
        contract_address = sys.argv[3]
    else:
        # デフォルト値
        silo_id = "tenant1_silo2"
        orion_url = "http://192.168.49.2:32646"
        
        # deployment.jsonからコントラクトアドレスを読み込み
        try:
            if os.path.exists('deployment.json'):
                with open('deployment.json', 'r') as f:
                    deploy_info = json.load(f)
                    contract_address = deploy_info.get('address')
                    print(f"📄 deployment.jsonからコントラクトアドレスを読み込みました")
            else:
                print("⚠️  deployment.jsonが見つかりません")
                print("   デフォルトアドレスを使用します")
                contract_address = "0x5FbDB2315678afecb367f032d93F642f64180aa3"
        except Exception as e:
            print(f"⚠️  deployment.json読み込みエラー: {e}")
            contract_address = "0x5FbDB2315678afecb367f032d93F642f64180aa3"
    
    # パラメータ表示
    print("\n📌 実行パラメータ:")
    print(f"   Silo ID: {silo_id}")
    print(f"   Orion URL: {orion_url}")
    print(f"   Contract Address: {contract_address}")
    
    # ブリッジ実行
    bridge = VirIoTEthereumBridge(
        orion_url=orion_url,
        silo_id=silo_id,
        contract_address=contract_address
    )
    
    success = bridge.run_pointer_transfer()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()