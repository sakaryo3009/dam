#!/usr/bin/env python3
"""
VirIoT→Fabric ポインタ送信（10000件対応・複数回取得版）
"""

import requests
import json
import time
import subprocess
import os
import sys
from datetime import datetime

class VirIoTFabricBridge:
    """VirIoT→Fabricポインタ送信ブリッジ（10000件対応）"""
    
    def __init__(self, silo_id, orion_url):
        self.silo_id = silo_id
        self.orion_url = orion_url
        self.fabric_dir = "/home/sakata/lab/fabric/fabric-samples/test-network"
        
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
    
    def get_entities_from_vsilo(self):
        """vSiloからエンティティ一覧を取得（複数回取得対応）"""
        try:
            url = f"{self.orion_url}/v2/entities"
            print(f"🔍 vSiloからエンティティ取得: {url}")
            
            all_entities = []
            offset = 0
            limit = 1000
            
            while True:
                response = requests.get(
                    url,
                    params={"limit": limit, "offset": offset},
                    timeout=30
                )
                response.raise_for_status()
                
                entities = response.json()
                batch_count = len(entities)
                all_entities.extend(entities)
                
                if batch_count > 0 and batch_count % 1000 == 0:
                    print(f"  取得中: {len(all_entities)}件...")
                
                if batch_count < limit:
                    # 最後のバッチ
                    break
                
                offset += limit
            
            print(f"✅ {len(all_entities)}件のエンティティを取得")
            
            return all_entities
            
        except requests.exceptions.RequestException as e:
            print(f"❌ エンティティ取得エラー: {e}")
            return []
    
    def create_pointer_from_entity(self, entity):
        """エンティティからポインタ情報を作成"""
        entity_id = entity.get('id', '')
        entity_type = entity.get('type', '')
        
        # 完全URLを構築
        complete_url = f"{self.orion_url}/v2/entities/{entity_id}"
        
        pointer = {
            "siloId": self.silo_id,
            "entityId": entity_id,
            "entityType": entity_type,
            "url": complete_url,
            "timestamp": datetime.now().isoformat() + 'Z'
        }
        
        return pointer
    
    def send_pointer_to_fabric(self, pointer):
        """ポインタをFabricに送信"""
        try:
            # Fabricディレクトリに移動
            original_dir = os.getcwd()
            os.chdir(self.fabric_dir)
            
            try:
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
                    '--peerAddresses', 'localhost:9051',
                    '--tlsRootCertFiles', f"{self.fabric_dir}/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt",
                    '-c', json.dumps({
                        "function": "CreatePointer",
                        "Args": [
                            pointer['siloId'],
                            pointer['entityId'],
                            pointer['entityType'],
                            pointer['url'],
                            pointer['timestamp']
                        ]
                    })
                ]
                
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                return result.returncode == 0
                
            finally:
                os.chdir(original_dir)
                
        except Exception as e:
            print(f"  ❌ 送信エラー: {e}")
            return False
    
    def run(self):
        """ポインタ送信を実行"""
        print(f"🚀 VirIoT → Fabric ポインタ送信開始")
        print(f"Silo ID: {self.silo_id}")
        print(f"Orion URL: {self.orion_url}")
        print()
        
        # 1. Fabric環境設定
        self.setup_fabric_environment()
        
        # 2. エンティティ取得
        entities = self.get_entities_from_vsilo()
        
        if not entities:
            print("❌ エンティティが取得できませんでした")
            return
        
        total = len(entities)
        print(f"\n📤 Fabricにポインタ送信中: {total}件")
        
        # 3. ポインタ送信
        success = 0
        failed = 0
        
        for i, entity in enumerate(entities, 1):
            pointer = self.create_pointer_from_entity(entity)
            
            if self.send_pointer_to_fabric(pointer):
                success += 1
            else:
                failed += 1
            
            # 進捗表示（100件ごと、または最後）
            if i % 100 == 0 or i == total:
                print(f"  進捗: {i}/{total} (成功: {success}, 失敗: {failed})")
        
        print(f"\n✅ 完了: {success}/{total} 件のポインタを送信")
        
        if failed > 0:
            print(f"⚠️  失敗: {failed}件")

def main():
    if len(sys.argv) != 3:
        print("使用方法: python3 viriot_pointer_to_fabric.py <silo_id> <orion_url>")
        print("例: python3 viriot_pointer_to_fabric.py tenant1_silo2 http://192.168.49.2:31558")
        sys.exit(1)
    
    silo_id = sys.argv[1]
    orion_url = sys.argv[2]
    
    bridge = VirIoTFabricBridge(silo_id, orion_url)
    bridge.run()

if __name__ == "__main__":
    main()
