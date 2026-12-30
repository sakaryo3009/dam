#!/usr/bin/env python3
"""
組織間データアクセススクリプト
他の組織のvSiloからデータを取得
Fabric + Redisを活用
"""

import requests
import json
import subprocess
import redis
import sys

class RemoteDataAccessor:
    def __init__(self):
        """初期化"""
        self._init_redis()
    
    def _init_redis(self):
        """Redis接続の初期化"""
        try:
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
        except Exception as e:
            print(f"❌ Redis接続失敗: {e}")
            sys.exit(1)
    
    def search_pointers_in_fabric(self, silo_id=None):
        """
        Fabricからポインタを検索
        
        Args:
            silo_id (str, optional): 特定のSilo IDで絞り込み
        
        Returns:
            list: ポインタのリスト
        """
        try:
            # 環境変数設定
            import os
            os.environ['PATH'] = '/home/sakata/lab/fabric/fabric-samples/bin:' + os.environ.get('PATH', '')
            os.environ['FABRIC_CFG_PATH'] = '/home/sakata/lab/fabric/fabric-samples/config/'
            os.environ['CORE_PEER_TLS_ENABLED'] = 'true'
            os.environ['CORE_PEER_LOCALMSPID'] = 'Org2MSP'  # 組織2として検索
            os.environ['CORE_PEER_TLS_ROOTCERT_FILE'] = '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt'
            os.environ['CORE_PEER_MSPCONFIGPATH'] = '/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp'
            os.environ['CORE_PEER_ADDRESS'] = 'localhost:9051'
            
            if silo_id:
                print(f"🔍 Fabricから検索中: siloId={silo_id}")
                function = "GetPointersBySilo"
                args = [silo_id]
            else:
                print(f"🔍 Fabricから全ポインタを取得中...")
                function = "GetAllPointers"
                args = []
            
            cmd = [
                'peer', 'chaincode', 'query',
                '-C', 'mychannel',
                '-n', 'viriot_pointer',
                '-c', json.dumps({"function": function, "Args": args})
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                pointers = json.loads(result.stdout)
                print(f"✅ {len(pointers)}件のポインタを取得")
                return pointers
            else:
                print(f"❌ Fabric検索エラー: {result.stderr}")
                return []
                
        except Exception as e:
            print(f"❌ エラー: {e}")
            return []
    
    def get_silo_url_from_redis(self, silo_id):
        """
        RedisからvSiloのURLを取得
        
        Args:
            silo_id (str): vSilo ID
        
        Returns:
            str: vSiloのURL
        """
        try:
            url = self.redis_client.get(f"silo:{silo_id}")
            if url:
                print(f"✅ Redis解決成功: {silo_id} -> {url}")
                return url
            else:
                print(f"❌ Redisに登録なし: {silo_id}")
                return None
        except Exception as e:
            print(f"❌ Redis取得エラー: {e}")
            return None
    
    def fetch_entity_data(self, silo_url, entity_id):
        """
        vSiloから実データを取得
        
        Args:
            silo_url (str): vSiloのURL
            entity_id (str): エンティティID
        
        Returns:
            dict: エンティティデータ
        """
        try:
            url = f"{silo_url}/v2/entities/{entity_id}"
            print(f"📡 データ取得中: {url}")
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            print(f"✅ データ取得成功!")
            return data
            
        except requests.exceptions.RequestException as e:
            print(f"❌ データ取得エラー: {e}")
            return None
    
    def access_remote_entity(self, silo_id, entity_id):
        """
        他組織のエンティティにアクセス（メイン処理）
        
        Args:
            silo_id (str): vSilo ID
            entity_id (str): エンティティID
        
        Returns:
            dict: エンティティデータ
        """
        print(f"\n{'='*60}")
        print(f"組織間データアクセス")
        print(f"{'='*60}")
        print(f"Target Silo: {silo_id}")
        print(f"Target Entity: {entity_id}")
        print(f"{'='*60}\n")
        
        # 1. Fabricでポインタ検索
        pointers = self.search_pointers_in_fabric(silo_id)
        
        if not pointers:
            print("❌ ポインタが見つかりません")
            return None
        
        # 2. 該当するエンティティのポインタを探す
        target_pointer = None
        for pointer in pointers:
            if pointer.get('entityId') == entity_id:
                target_pointer = pointer
                break
        
        if not target_pointer:
            print(f"❌ エンティティ '{entity_id}' のポインタが見つかりません")
            print(f"利用可能なエンティティ:")
            for p in pointers[:5]:  # 最初の5件を表示
                print(f"  - {p.get('entityId')} ({p.get('entityType')})")
            return None
        
        print(f"\n✅ ポインタ発見:")
        print(f"  Entity ID: {target_pointer.get('entityId')}")
        print(f"  Entity Type: {target_pointer.get('entityType')}")
        print(f"  Silo ID: {target_pointer.get('siloId')}")
        print(f"  Timestamp: {target_pointer.get('timestamp')}\n")
        
        # 3. RedisでURL解決
        silo_url = self.get_silo_url_from_redis(silo_id)
        
        if not silo_url:
            return None
        
        # 4. 実データ取得
        print()
        entity_data = self.fetch_entity_data(silo_url, entity_id)
        
        if entity_data:
            print(f"\n{'='*60}")
            print(f"取得データ:")
            print(f"{'='*60}")
            print(json.dumps(entity_data, indent=2, ensure_ascii=False))
            print(f"{'='*60}\n")
        
        return entity_data
    
    def list_available_entities(self, silo_id):
        """指定Siloの利用可能なエンティティを一覧表示"""
        print(f"\n{'='*60}")
        print(f"利用可能なエンティティ一覧")
        print(f"{'='*60}")
        print(f"Silo: {silo_id}")
        print(f"{'='*60}\n")
        
        pointers = self.search_pointers_in_fabric(silo_id)
        
        if not pointers:
            print("❌ ポインタが見つかりません")
            return
        
        print(f"見つかったエンティティ ({len(pointers)}件):\n")
        for i, pointer in enumerate(pointers, 1):
            print(f"{i}. {pointer.get('entityId')}")
            print(f"   Type: {pointer.get('entityType')}")
            print(f"   Timestamp: {pointer.get('timestamp')}\n")


def main():
    """メイン関数"""
    if len(sys.argv) < 2:
        print("使用方法:")
        print("  # エンティティ一覧表示")
        print("  python3 access_remote_data.py list <silo_id>")
        print("\n  # 特定エンティティにアクセス")
        print("  python3 access_remote_data.py access <silo_id> <entity_id>")
        print("\n例:")
        print("  python3 access_remote_data.py list tenant1_silo2")
        print("  python3 access_remote_data.py access tenant1_silo2 urn:ngsi-ld:TemperatureSensor:test001")
        sys.exit(1)
    
    accessor = RemoteDataAccessor()
    command = sys.argv[1]
    
    if command == "list" and len(sys.argv) == 3:
        silo_id = sys.argv[2]
        accessor.list_available_entities(silo_id)
    
    elif command == "access" and len(sys.argv) == 4:
        silo_id = sys.argv[2]
        entity_id = sys.argv[3]
        accessor.access_remote_entity(silo_id, entity_id)
    
    else:
        print("❌ 無効なコマンドです")
        sys.exit(1)


if __name__ == "__main__":
    main()
