#!/usr/bin/env python3
"""
VirIoT Pointer to Fabric v3.0
vSiloのエンティティ情報をHyperledger Fabricに送信
Redis統合版: vSilo URLはRedisで管理
"""

import requests
import json
import subprocess
from datetime import datetime
import redis
import sys

class VirIoTPointerManager:
    def __init__(self, silo_id, orion_url):
        """
        VirIoTポインタマネージャーの初期化
        
        Args:
            silo_id (str): vSilo ID
            orion_url (str): OrionのURL（例: http://192.168.49.2:31495）
        """
        self.silo_id = silo_id
        self.orion_url = orion_url
        
        # Redis接続を初期化
        self._init_redis()
        
        # vSiloをRedisに自動登録
        self.register_silo_to_redis()
    
    def _init_redis(self):
        """Redis接続の初期化"""
        try:
            # MinikubeのIPを取得
            result = subprocess.run(['minikube', 'ip'], capture_output=True, text=True)
            minikube_ip = result.stdout.strip()
            
            self.redis_client = redis.Redis(
                host=minikube_ip,
                port=30379,
                decode_responses=True,
                socket_connect_timeout=5
            )
            
            self.redis_client.ping()
            print(f"✅ Redis接続成功 ({minikube_ip}:30379)")
        except redis.ConnectionError as e:
            print(f"❌ Redis接続失敗: {e}")
            print("確認: kubectl get pods -n viriot-redis")
            sys.exit(1)
        except Exception as e:
            print(f"❌ エラー: {e}")
            sys.exit(1)
    
    def register_silo_to_redis(self):
        """vSiloをRedisレジストリに登録"""
        redis_key = f"silo:{self.silo_id}"
        existing_url = self.redis_client.get(redis_key)
        
        if existing_url:
            if existing_url != self.orion_url:
                print(f"🔄 URL更新: {self.silo_id}")
                print(f"   旧: {existing_url}")
                print(f"   新: {self.orion_url}")
            else:
                print(f"✅ 既にレジストリに登録済み: {self.silo_id}")
        else:
            print(f"📝 新規登録: {self.silo_id} -> {self.orion_url}")
        
        self.redis_client.set(redis_key, self.orion_url)
    
    def get_entities_from_vsilo(self):
        """
        vSiloからエンティティ一覧を取得
        
        Returns:
            list: エンティティのリスト
        """
        try:
            # paramsでlimitを指定
            url = f"{self.orion_url}/v2/entities"
            print(f"🔍 vSiloからエンティティ取得: {url}")
            
            response = requests.get(url, params={"limit": 1000}, timeout=30)
            response.raise_for_status()
            
            entities = response.json()
            print(f"✅ {len(entities)}件のエンティティを取得")
            
            return entities
            
        except requests.exceptions.RequestException as e:
            print(f"❌ エンティティ取得エラー: {e}")
            return []
    
    def create_viriot_pointers(self, entities):
        """
        VirIoTポインタを作成（v3.0: siloIdのみ）
        
        Args:
            entities (list): エンティティのリスト
            
        Returns:
            list: ポインタのリスト
        """
        pointers = []
        
        for entity in entities:
            entity_id = entity.get('id', '')
            entity_type = entity.get('type', '')
            timestamp = datetime.now().isoformat() + 'Z'
            
            # v3.0: siloIdのみ（siloUrlは含めない）
            pointer = {
                "entityId": entity_id,
                "siloId": self.silo_id,
                "entityType": entity_type,
                "timestamp": timestamp
            }
            
            pointers.append(pointer)
            print(f"  📌 ポインタ作成: {entity_id} ({entity_type})")
        
        return pointers
    
    def send_pointers_to_fabric(self, pointers):
        """
        Fabricにポインタを送信（v3.0: 4つの引数）
        進捗表示を追加
        
        Args:
            pointers (list): ポインタのリスト
            
        Returns:
            int: 成功した送信数
        """
        success_count = 0
        total = len(pointers)
        
        print(f"\n📤 送信開始: {total}件のポインタ")
        
        for idx, pointer in enumerate(pointers, 1):
            try:
                # peer chaincode invokeコマンドを構築
                # v3.0: Args = [entityId, siloId, entityType, timestamp]
                cmd = [
                    'peer', 'chaincode', 'invoke',
                    '-o', 'localhost:7050',
                    '--ordererTLSHostnameOverride', 'orderer.example.com',
                    '--tls',
                    '--cafile', '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem',
                    '-C', 'mychannel',
                    '-n', 'viriot_pointer',
                    '--peerAddresses', 'localhost:7051',
                    '--tlsRootCertFiles', '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt',
                    '--peerAddresses', 'localhost:9051',
                    '--tlsRootCertFiles', '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt',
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
                
                # 進捗表示（100件ごと、または10件以下なら毎回）
                if total <= 10 or idx % 100 == 0 or idx == total:
                    print(f"  🚀 送信中: {idx}/{total} - {pointer['entityId']}")
                
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result.returncode == 0:
                    success_count += 1
                    if total <= 10:
                        print(f"  ✅ 送信成功: {pointer['entityId']}")
                else:
                    print(f"  ❌ 送信失敗: {pointer['entityId']}")
                    if total <= 10:
                        print(f"     エラー: {result.stderr[:200]}")
                    
            except subprocess.TimeoutExpired:
                print(f"  ❌ タイムアウト: {pointer['entityId']}")
            except Exception as e:
                print(f"  ❌ エラー: {pointer['entityId']} - {e}")
        
        print(f"\n📥 送信完了: {success_count}/{total}件")
        return success_count
    
    def run(self):
        """メイン処理を実行"""
        print(f"\n{'='*60}")
        print(f"VirIoT → Fabric ポインタ送信 v3.0")
        print(f"{'='*60}")
        print(f"vSilo ID: {self.silo_id}")
        print(f"Orion URL: {self.orion_url}")
        print(f"{'='*60}\n")
        
        # 1. vSiloからエンティティ取得
        entities = self.get_entities_from_vsilo()
        
        if not entities:
            print("\n⚠️  エンティティが見つかりません")
            return
        
        # 2. ポインタ作成
        print(f"\n📝 ポインタ作成中...")
        pointers = self.create_viriot_pointers(entities)
        
        # 3. Fabricに送信
        print(f"\n🚀 Fabricに送信中...")
        success_count = self.send_pointers_to_fabric(pointers)
        
        # 4. 結果表示
        print(f"\n{'='*60}")
        print(f"✅ 完了: {success_count}/{len(pointers)} 件のポインタを送信")
        print(f"{'='*60}\n")


def main():
    """
    メイン関数
    使用例: python3 viriot_pointer_to_fabric.py tenant1_silo2 http://192.168.49.2:31495
    """
    if len(sys.argv) != 3:
        print("使用方法:")
        print("  python3 viriot_pointer_to_fabric.py <silo_id> <orion_url>")
        print("\n例:")
        print("  python3 viriot_pointer_to_fabric.py tenant1_silo2 http://192.168.49.2:31495")
        sys.exit(1)
    
    silo_id = sys.argv[1]
    orion_url = sys.argv[2]
    
    # 環境変数を設定
    import os
    os.environ['PATH'] = '/home/sakata/lab/fabric/fabric-samples/bin:' + os.environ.get('PATH', '')
    os.environ['FABRIC_CFG_PATH'] = '/home/sakata/lab/fabric/fabric-samples/config/'
    os.environ['CORE_PEER_TLS_ENABLED'] = 'true'
    os.environ['CORE_PEER_LOCALMSPID'] = 'Org1MSP'
    os.environ['CORE_PEER_TLS_ROOTCERT_FILE'] = '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt'
    os.environ['CORE_PEER_MSPCONFIGPATH'] = '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp'
    os.environ['CORE_PEER_ADDRESS'] = 'localhost:7051'
    
    # ポインタマネージャーを実行
    manager = VirIoTPointerManager(silo_id, orion_url)
    manager.run()


if __name__ == "__main__":
    main()
