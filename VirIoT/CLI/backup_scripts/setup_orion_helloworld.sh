#!/usr/bin/env python3
"""
VirIoT Orion vSilo → Hyperledger Fabric 統合サービス
OrionのNGSIv2 APIを監視してHelloWorldデータをFabricに送信
"""

import json
import time
import requests
import subprocess
import hashlib
import threading
import logging
from datetime import datetime
from queue import Queue, Empty
from collections import namedtuple
import os
import signal
import sys

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 設定
class Config:
    # VirIoT Orion vSilo設定
    ORION_VSILO_URL = os.getenv("ORION_VSILO_URL", "http://192.168.49.2:30184")  # neworionsilo
    POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "10"))  # 秒
    
    # Fabric設定
    FABRIC_DIR = os.getenv("FABRIC_DIR", "/home/vagrant/hyperledger-fabric/fabric-samples/test-network")
    FABRIC_CHANNEL = os.getenv("FABRIC_CHANNEL", "mychannel")
    FABRIC_CHAINCODE = os.getenv("FABRIC_CHAINCODE", "iot_chaincode")
    
    # 再試行設定
    MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_DELAY = int(os.getenv("RETRY_DELAY", "5"))
    
    # キュー設定
    QUEUE_SIZE = int(os.getenv("QUEUE_SIZE", "100"))

# ポインタデータ構造
FabricPointer = namedtuple('FabricPointer', [
    'id', 'data', 'created_at', 'retry_count', 'error_message'
])

class OrionDataMonitor:
    """Orion vSiloデータ監視クラス"""
    
    def __init__(self):
        self.last_seen_data = {}
        self.running = True
        
    def get_helloworld_entities(self):
        """Orion vSiloからHelloWorldエンティティを取得"""
        try:
            # FIWARE Orion NGSIv2 API
            url = f"{Config.ORION_VSILO_URL}/v2/entities"
            
            # HelloSensorエンティティのみ取得
            params = {
                'type': 'my-counter,my-double-counter',  # HelloWorldのエンティティタイプ
                'options': 'values'
            }
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                entities = response.json()
                
                # HelloSensorエンティティのフィルタ
                helloworld_entities = [
                    entity for entity in entities 
                    if ('HelloSensor' in entity.get('id', '') or 
                        entity.get('type') in ['my-counter', 'my-double-counter'])
                ]
                
                logger.info(f"取得したHelloWorldエンティティ数: {len(helloworld_entities)}")
                return helloworld_entities
                
            elif response.status_code == 404:
                logger.warning("HelloWorldエンティティが見つかりません")
                return []
                
            else:
                logger.warning(f"Orion vSilo API エラー: {response.status_code}")
                return []
                
        except requests.exceptions.ConnectionError:
            logger.warning("Orion vSilo接続エラー")
            return []
            
        except requests.exceptions.Timeout:
            logger.warning("Orion vSilo API タイムアウト")
            return []
            
        except Exception as e:
            logger.error(f"HelloWorldエンティティ取得エラー: {e}")
            return []
    
    def has_data_changed(self, entity):
        """データが変更されたかチェック"""
        entity_id = entity.get('id')
        
        # 現在のデータのハッシュ計算
        data_str = json.dumps(entity, sort_keys=True)
        current_hash = hashlib.md5(data_str.encode()).hexdigest()
        
        # 前回のハッシュと比較
        if entity_id not in self.last_seen_data:
            self.last_seen_data[entity_id] = current_hash
            logger.info(f"新しいエンティティ検出: {entity_id}")
            return True
            
        if self.last_seen_data[entity_id] != current_hash:
            self.last_seen_data[entity_id] = current_hash
            logger.info(f"エンティティ更新検出: {entity_id}")
            return True
            
        return False
    
    def test_orion_connection(self):
        """Orion接続テスト"""
        try:
            url = f"{Config.ORION_VSILO_URL}/version"
            response = requests.get(url, timeout=5)
            
            if response.status_code == 200:
                version_info = response.json()
                logger.info(f"✅ Orion接続成功: {version_info}")
                return True
            else:
                logger.warning(f"⚠️ Orion応答エラー: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Orion接続テスト失敗: {e}")
            return False

class FabricSender:
    """Fabric送信クラス"""
    
    def __init__(self):
        self.queue = Queue(maxsize=Config.QUEUE_SIZE)
        self.stats = {
            'total_sent': 0,
            'success_count': 0,
            'error_count': 0,
            'last_success': None,
            'last_error': None
        }
        
        # ワーカースレッド開始
        self.worker_thread = threading.Thread(target=self._process_queue, daemon=True)
        self.worker_thread.start()
        
    def setup_fabric_env(self):
        """Fabric環境設定"""
        try:
            fabric_env = {
                "PATH": f"{Config.FABRIC_DIR}/../bin:{os.environ.get('PATH', '')}",
                "FABRIC_CFG_PATH": f"{Config.FABRIC_DIR}/../config/",
                "CORE_PEER_TLS_ENABLED": "true",
                "CORE_PEER_LOCALMSPID": "Org1MSP",
                "CORE_PEER_TLS_ROOTCERT_FILE": f"{Config.FABRIC_DIR}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
                "CORE_PEER_MSPCONFIGPATH": f"{Config.FABRIC_DIR}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp",
                "CORE_PEER_ADDRESS": "localhost:7051"
            }
            
            os.environ.update(fabric_env)
            logger.info("✅ Fabric環境設定完了")
            
            # Fabric接続テスト
            return self._test_fabric_connection()
            
        except Exception as e:
            logger.error(f"❌ Fabric環境設定エラー: {e}")
            return False
    
    def _test_fabric_connection(self):
        """Fabric接続テスト"""
        try:
            cmd = ["peer", "version"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            
            if result.returncode == 0:
                logger.info("✅ Fabric peer接続テスト成功")
                return True
            else:
                logger.error(f"❌ Fabric peer接続テスト失敗: {result.stderr}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Fabric接続テスト例外: {e}")
            return False
    
    def create_pointer(self, entity_data):
        """エンティティからFabricポインタを作成"""
        try:
            entity_id = entity_data.get('id', '')
            entity_type = entity_data.get('type', 'unknown')
            
            # ポインタID生成
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S_%f")
            safe_id = entity_id.replace("urn:ngsi-ld:", "").replace(":", "_")
            pointer_id = f"orion_helloworld_ptr_{safe_id}_{timestamp}"
            
            # データハッシュ計算
            json_str = json.dumps(entity_data, sort_keys=True, separators=(',', ':'))
            data_hash = hashlib.sha256(json_str.encode('utf-8')).hexdigest()
            
            # ポインタデータ構造
            pointer_data = {
                "id": pointer_id,
                "docType": "VirIoTOrionHelloWorldPointer",
                "originalEntityId": entity_id,
                "originalEntityType": entity_type,
                "dataLocation": f"{Config.ORION_VSILO_URL}/v2/entities/{entity_id}",
                "dataHash": data_hash,
                "timestamp": datetime.now().isoformat() + "Z",
                "source": "VirIoT-Orion-HelloWorld-ThingVisor",
                "vSiloType": "FIWARE-Orion"
            }
            
            # ポインタオブジェクト作成
            pointer = FabricPointer(
                id=pointer_id,
                data=pointer_data,
                created_at=datetime.now(),
                retry_count=0,
                error_message=None
            )
            
            # キューに追加
            try:
                self.queue.put(pointer, timeout=1)
                logger.info(f"📍 ポインタ作成: {entity_id}")
                return True
            except:
                logger.warning(f"⚠️ キュー満杯のため破棄: {entity_id}")
                return False
                
        except Exception as e:
            logger.error(f"❌ ポインタ作成エラー: {e}")
            return False
    
    def _process_queue(self):
        """キュー処理ワーカー"""
        logger.info("🔄 Fabric送信ワーカー開始")
        
        while True:
            try:
                pointer = self.queue.get(timeout=1)
                self._send_to_fabric(pointer)
                self.queue.task_done()
                
            except Empty:
                continue
            except Exception as e:
                logger.error(f"❌ キュー処理エラー: {e}")
    
    def _send_to_fabric(self, pointer):
        """Fabricにポインタを送信"""
        try:
            self.stats['total_sent'] += 1
            
            # JSON文字列をエスケープ
            json_str = json.dumps(pointer.data).replace('"', '\\"')
            
            # peer chaincodeコマンド構築
            cmd = [
                "peer", "chaincode", "invoke",
                "-o", "localhost:7050",
                "--ordererTLSHostnameOverride", "orderer.example.com",
                "--tls",
                "--cafile", f"{Config.FABRIC_DIR}/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem",
                "-C", Config.FABRIC_CHANNEL,
                "-n", Config.FABRIC_CHAINCODE,
                "--peerAddresses", "localhost:7051",
                "--tlsRootCertFiles", f"{Config.FABRIC_DIR}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
                "--peerAddresses", "localhost:9051",
                "--tlsRootCertFiles", f"{Config.FABRIC_DIR}/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt",
                "-c", f'{{"function":"CreateAsset","Args":["{json_str}"]}}'
            ]
            
            # コマンド実行
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=Config.FABRIC_DIR,
                timeout=30
            )
            
            if result.returncode == 0:
                logger.info(f"✅ Fabric送信成功: {pointer.data['originalEntityId']}")
                self.stats['success_count'] += 1
                self.stats['last_success'] = datetime.now()
            else:
                error_msg = f"peer chaincode エラー: {result.stderr}"
                logger.error(f"❌ Fabric送信失敗: {pointer.data['originalEntityId']} - {error_msg}")
                self.stats['error_count'] += 1
                self.stats['last_error'] = datetime.now()
                
        except subprocess.TimeoutExpired:
            logger.error(f"❌ Fabric送信タイムアウト: {pointer.data['originalEntityId']}")
            self.stats['error_count'] += 1
            
        except Exception as e:
            logger.error(f"❌ Fabric送信例外: {pointer.data['originalEntityId']} - {e}")
            self.stats['error_count'] += 1
    
    def get_stats(self):
        """統計情報取得"""
        return self.stats.copy()

class OrionFabricIntegrationService:
    """Orion-Fabric統合サービス"""
    
    def __init__(self):
        self.monitor = OrionDataMonitor()
        self.fabric_sender = FabricSender()
        self.running = True
        
        # シグナルハンドラー設定
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
    def _signal_handler(self, signum, frame):
        """シグナルハンドラー"""
        logger.info(f"シグナル {signum} 受信 - 終了処理開始")
        self.running = False
        
    def start(self):
        """サービス開始"""
        logger.info("🎉 VirIoT Orion-Fabric統合サービス開始")
        
        # Orion接続テスト
        if not self.monitor.test_orion_connection():
            logger.error("Orion vSilo接続テストに失敗しました")
            return
        
        # Fabric環境設定
        if not self.fabric_sender.setup_fabric_env():
            logger.error("Fabric環境設定に失敗しました")
            return
        
        logger.info(f"📋 設定:")
        logger.info(f"  Orion vSilo URL: {Config.ORION_VSILO_URL}")
        logger.info(f"  ポーリング間隔: {Config.POLL_INTERVAL}秒")
        logger.info(f"  Fabric DIR: {Config.FABRIC_DIR}")
        
        # メインループ
        while self.running:
            try:
                self._process_cycle()
                time.sleep(Config.POLL_INTERVAL)
                
            except KeyboardInterrupt:
                logger.info("キーボード割り込み受信")
                break
            except Exception as e:
                logger.error(f"❌ メインループエラー: {e}")
                time.sleep(Config.POLL_INTERVAL)
        
        logger.info("🛑 VirIoT Orion-Fabric統合サービス終了")
        
        # 最終統計表示
        stats = self.fabric_sender.get_stats()
        logger.info(f"📊 最終統計: {stats}")
    
    def _process_cycle(self):
        """1サイクルの処理"""
        # HelloWorldエンティティ取得
        entities = self.monitor.get_helloworld_entities()
        
        if not entities:
            logger.debug("HelloWorldエンティティが見つかりません")
            return
        
        # 変更されたエンティティをFabricに送信
        changed_count = 0
        for entity in entities:
            if self.monitor.has_data_changed(entity):
                if self.fabric_sender.create_pointer(entity):
                    changed_count += 1
        
        if changed_count > 0:
            logger.info(f"📤 {changed_count}個のエンティティをFabricに送信")
        
        # 統計情報表示（10回に1回）
        if self.fabric_sender.stats['total_sent'] % 10 == 0 and self.fabric_sender.stats['total_sent'] > 0:
            stats = self.fabric_sender.get_stats()
            logger.info(f"📊 統計: {stats}")

def main():
    """メイン関数"""
    print("=" * 50)
    print("🚀 VirIoT Orion → Hyperledger Fabric 統合サービス")
    print("=" * 50)
    
    # 設定表示
    print(f"Orion vSilo URL: {Config.ORION_VSILO_URL}")
    print(f"ポーリング間隔: {Config.POLL_INTERVAL}秒")
    print(f"Fabric DIR: {Config.FABRIC_DIR}")
    print("-" * 50)
    
    try:
        service = OrionFabricIntegrationService()
        service.start()
    except Exception as e:
        logger.error(f"❌ サービス起動エラー: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
