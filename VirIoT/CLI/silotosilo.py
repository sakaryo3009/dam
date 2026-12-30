#!/usr/bin/env python3
"""
VirIoT Silo自動ポート発見・データ転送システム
System vSiloのアーキテクチャを参考にした自動送信機能
"""

import requests
import json
import socket
import subprocess
import threading
import time
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass
from enum import Enum
import os
import re

# ログ設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SiloType(Enum):
    """Siloタイプ定義"""
    PRIVATE = "private"
    PUBLIC = "public"
    RESEARCH = "research"
    AUTH = "authenticated"
    SYSTEM = "system"

@dataclass
class SiloInfo:
    """Silo情報クラス"""
    name: str
    silo_type: SiloType
    host: str
    port: int
    url: str
    api_version: str = "v2"
    auth_required: bool = False
    auth_token: Optional[str] = None
    description: str = ""
    status: str = "unknown"
    
    def get_entities_url(self) -> str:
        """エンティティエンドポイントURL取得"""
        if self.api_version == "ngsi-ld":
            return f"{self.url}/ngsi-ld/v1/entities"
        else:
            return f"{self.url}/{self.api_version}/entities"

class VirIoTSiloDiscovery:
    """VirIoT Silo自動発見・管理クラス"""
    
    def __init__(self, base_host="192.168.49.2"):
        self.base_host = base_host
        self.discovered_silos: Dict[str, SiloInfo] = {}
        self.silo_patterns = self._define_silo_patterns()
        self.running = True
        
        # System vSiloのパターンに基づくポート範囲
        self.port_ranges = {
            "orion_context_broker": range(1026, 1030),  # 標準Orion
            "viriot_private": range(31134, 31140),      # プライベートSilo
            "viriot_public": range(30000, 30010),       # パブリックSilo
            "viriot_auth": range(30001, 30020),         # 認証済みSilo
            "viriot_research": range(30002, 30030),     # 研究用Silo
            "viriot_system": range(9090, 9100),         # System vSilo
        }
        
    def _define_silo_patterns(self) -> Dict[str, Dict]:
        """Siloパターン定義（System vSiloの設定を参考）"""
        return {
            "system_vsilo": {
                "type": SiloType.SYSTEM,
                "api_paths": ["/ngsi-ld/v1/entities", "/ngsi-ld/v1/types", "/ngsi-ld/v1/attributes"],
                "expected_responses": ["entities", "types", "attributes"],
                "api_version": "ngsi-ld"
            },
            "orion_context_broker": {
                "type": SiloType.PRIVATE,
                "api_paths": ["/v2/entities", "/version"],
                "expected_responses": ["entities", "orion"],
                "api_version": "v2"
            },
            "custom_ngsi": {
                "type": SiloType.PUBLIC,
                "api_paths": ["/v2/entities", "/v2/types"],
                "expected_responses": ["entities"],
                "api_version": "v2"
            }
        }
    
    def scan_port(self, host: str, port: int, timeout: float = 3.0) -> bool:
        """ポートスキャン実行"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception:
            return False
    
    def identify_silo_type(self, host: str, port: int) -> Optional[Tuple[str, Dict]]:
        """Siloタイプの識別"""
        base_url = f"http://{host}:{port}"
        
        for pattern_name, pattern_info in self.silo_patterns.items():
            try:
                # 各APIパスをテスト
                api_success = False
                
                for api_path in pattern_info["api_paths"]:
                    test_url = f"{base_url}{api_path}"
                    
                    try:
                        response = requests.get(test_url, timeout=5)
                        
                        # ステータスコードチェック
                        if response.status_code in [200, 404]:  # 404も有効なNGSI応答
                            api_success = True
                            
                            # レスポンス内容チェック
                            if response.status_code == 200:
                                try:
                                    content = response.json()
                                    if isinstance(content, list) or isinstance(content, dict):
                                        logger.debug(f"   有効なNGSI応答: {test_url}")
                                        break
                                except:
                                    # JSONでない場合でも、NGSIかもしれない
                                    if "orion" in response.text.lower() or "ngsi" in response.text.lower():
                                        logger.debug(f"   NGSI識別文字列発見: {test_url}")
                                        break
                            
                    except requests.exceptions.RequestException:
                        continue
                
                if api_success:
                    logger.info(f"   ✅ Siloタイプ特定: {pattern_name}")
                    return pattern_name, pattern_info
                    
            except Exception as e:
                logger.debug(f"   パターン '{pattern_name}' テストエラー: {e}")
                continue
        
        return None
    
    def discover_silos(self) -> Dict[str, SiloInfo]:
        """Silo自動発見実行"""
        logger.info(f"🔍 Silo自動発見開始: {self.base_host}")
        discovered = {}
        
        # 全ポート範囲をスキャン
        all_ports = []
        for range_name, port_range in self.port_ranges.items():
            all_ports.extend(list(port_range))
        
        logger.info(f"📊 スキャン対象: {len(all_ports)}ポート")
        
        # ポートスキャン実行
        open_ports = []
        for port in sorted(set(all_ports)):
            if self.scan_port(self.base_host, port, timeout=1.0):
                open_ports.append(port)
                logger.debug(f"   開放ポート発見: {port}")
        
        logger.info(f"🔓 開放ポート: {len(open_ports)}個 {open_ports}")
        
        # 各開放ポートでSilo識別
        for port in open_ports:
            logger.info(f"🔍 ポート {port} のSilo識別中...")
            
            silo_identification = self.identify_silo_type(self.base_host, port)
            
            if silo_identification:
                pattern_name, pattern_info = silo_identification
                
                # SiloInfo作成
                silo_name = f"{pattern_name}_{port}"
                silo_info = SiloInfo(
                    name=silo_name,
                    silo_type=pattern_info["type"],
                    host=self.base_host,
                    port=port,
                    url=f"http://{self.base_host}:{port}",
                    api_version=pattern_info.get("api_version", "v2"),
                    description=f"Auto-discovered {pattern_name} on port {port}",
                    status="active"
                )
                
                discovered[silo_name] = silo_info
                logger.info(f"   ✅ Silo登録: {silo_name} ({silo_info.silo_type.value})")
            else:
                logger.debug(f"   ⚠️ ポート {port} はNGSI Siloではありません")
        
        self.discovered_silos.update(discovered)
        
        logger.info(f"🎉 Silo発見完了: {len(discovered)}個のSilo")
        return discovered
    
    def get_silo_health(self, silo_info: SiloInfo) -> Dict:
        """Siloヘルスチェック"""
        try:
            # エンティティ数取得
            entities_url = silo_info.get_entities_url()
            response = requests.get(entities_url, timeout=5)
            
            if response.status_code == 200:
                entities = response.json()
                entity_count = len(entities) if isinstance(entities, list) else 0
                
                return {
                    "status": "healthy",
                    "response_time_ms": response.elapsed.total_seconds() * 1000,
                    "entity_count": entity_count,
                    "last_check": datetime.now().isoformat()
                }
            else:
                return {
                    "status": "unhealthy",
                    "error": f"HTTP {response.status_code}",
                    "last_check": datetime.now().isoformat()
                }
                
        except Exception as e:
            return {
                "status": "unreachable",
                "error": str(e),
                "last_check": datetime.now().isoformat()
            }
    
    def list_silos(self) -> None:
        """発見されたSilo一覧表示"""
        if not self.discovered_silos:
            print("❌ 発見されたSiloがありません")
            return
        
        print(f"\n📋 発見されたSilo一覧 ({len(self.discovered_silos)}個):")
        print("=" * 80)
        
        for silo_name, silo_info in self.discovered_silos.items():
            health = self.get_silo_health(silo_info)
            status_icon = "✅" if health["status"] == "healthy" else "❌"
            
            print(f"{status_icon} {silo_name}")
            print(f"   タイプ: {silo_info.silo_type.value}")
            print(f"   URL: {silo_info.url}")
            print(f"   API: {silo_info.api_version}")
            print(f"   ステータス: {health['status']}")
            
            if health["status"] == "healthy":
                print(f"   エンティティ数: {health.get('entity_count', 0)}")
                print(f"   応答時間: {health.get('response_time_ms', 0):.1f}ms")
            elif "error" in health:
                print(f"   エラー: {health['error']}")
            print()

class VirIoTAutoTransfer:
    """VirIoT自動転送システム"""
    
    def __init__(self, discovery: VirIoTSiloDiscovery):
        self.discovery = discovery
        self.transfer_stats = {
            "total_transfers": 0,
            "successful_transfers": 0,
            "failed_transfers": 0,
            "start_time": datetime.now()
        }
    
    def fetch_entity(self, source_silo: SiloInfo, entity_id: str) -> Optional[Dict]:
        """指定Siloからエンティティ取得"""
        try:
            url = f"{source_silo.get_entities_url()}/{entity_id}"
            
            headers = {}
            if source_silo.auth_token:
                headers["Authorization"] = f"Bearer {source_silo.auth_token}"
            
            logger.info(f"📥 データ取得: {source_silo.name} → {entity_id}")
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                entity_data = response.json()
                logger.info(f"   ✅ 取得成功: {len(entity_data.keys())}個の属性")
                return entity_data
            else:
                logger.warning(f"   ❌ 取得失敗: HTTP {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"   ❌ 取得エラー: {e}")
            return None
    
    def send_entity(self, target_silo: SiloInfo, entity_data: Dict) -> bool:
        """指定Siloにエンティティ送信"""
        try:
            url = target_silo.get_entities_url()
            
            headers = {"Content-Type": "application/json"}
            if target_silo.auth_token:
                headers["Authorization"] = f"Bearer {target_silo.auth_token}"
            
            entity_id = entity_data.get('id', 'Unknown')
            logger.info(f"📤 データ送信: {target_silo.name} ← {entity_id}")
            
            # POST で新規作成
            response = requests.post(url, headers=headers, json=entity_data, timeout=10)
            
            if response.status_code in [201, 204]:
                logger.info(f"   ✅ 送信成功: HTTP {response.status_code}")
                self.transfer_stats["successful_transfers"] += 1
                return True
            elif response.status_code == 422:
                # エンティティが既存の場合は更新
                logger.info(f"   📝 既存エンティティ更新中...")
                return self.update_entity(target_silo, entity_data)
            else:
                logger.warning(f"   ❌ 送信失敗: HTTP {response.status_code}")
                logger.debug(f"      応答: {response.text}")
                self.transfer_stats["failed_transfers"] += 1
                return False
                
        except Exception as e:
            logger.error(f"   ❌ 送信エラー: {e}")
            self.transfer_stats["failed_transfers"] += 1
            return False
    
    def update_entity(self, target_silo: SiloInfo, entity_data: Dict) -> bool:
        """既存エンティティ更新"""
        try:
            entity_id = entity_data["id"]
            
            if target_silo.api_version == "ngsi-ld":
                url = f"{target_silo.url}/ngsi-ld/v1/entities/{entity_id}/attrs"
            else:
                url = f"{target_silo.url}/v2/entities/{entity_id}/attrs"
            
            # id, type を除いた属性のみ
            attributes = {k: v for k, v in entity_data.items() if k not in ["id", "type"]}
            
            headers = {"Content-Type": "application/json"}
            if target_silo.auth_token:
                headers["Authorization"] = f"Bearer {target_silo.auth_token}"
            
            response = requests.patch(url, headers=headers, json=attributes, timeout=10)
            
            if response.status_code in [204, 200]:
                logger.info(f"   ✅ 更新成功: HTTP {response.status_code}")
                self.transfer_stats["successful_transfers"] += 1
                return True
            else:
                logger.warning(f"   ❌ 更新失敗: HTTP {response.status_code}")
                self.transfer_stats["failed_transfers"] += 1
                return False
                
        except Exception as e:
            logger.error(f"   ❌ 更新エラー: {e}")
            self.transfer_stats["failed_transfers"] += 1
            return False
    
    def transfer_entity(self, source_silo_name: str, target_silo_name: str, entity_id: str) -> bool:
        """エンティティ転送実行"""
        self.transfer_stats["total_transfers"] += 1
        
        logger.info(f"🔄 エンティティ転送開始")
        logger.info(f"   {source_silo_name} → {target_silo_name}")
        logger.info(f"   Entity: {entity_id}")
        
        # Silo情報取得
        source_silo = self.discovery.discovered_silos.get(source_silo_name)
        target_silo = self.discovery.discovered_silos.get(target_silo_name)
        
        if not source_silo:
            logger.error(f"❌ ソースSilo未発見: {source_silo_name}")
            return False
        
        if not target_silo:
            logger.error(f"❌ ターゲットSilo未発見: {target_silo_name}")
            return False
        
        # データ転送実行
        entity_data = self.fetch_entity(source_silo, entity_id)
        if not entity_data:
            return False
        
        success = self.send_entity(target_silo, entity_data)
        
        if success:
            logger.info(f"✅ 転送完了: {source_silo_name} → {target_silo_name}")
        else:
            logger.error(f"❌ 転送失敗: {source_silo_name} → {target_silo_name}")
        
        return success
    
    def transfer_all_entities(self, source_silo_name: str, target_silo_name: str) -> Dict:
        """全エンティティ転送"""
        logger.info(f"📦 全エンティティ転送開始: {source_silo_name} → {target_silo_name}")
        
        source_silo = self.discovery.discovered_silos.get(source_silo_name)
        if not source_silo:
            return {"success": False, "error": f"ソースSilo未発見: {source_silo_name}"}
        
        # 全エンティティ取得
        try:
            entities_url = source_silo.get_entities_url()
            response = requests.get(entities_url, timeout=10)
            
            if response.status_code != 200:
                return {"success": False, "error": f"エンティティ一覧取得失敗: HTTP {response.status_code}"}
            
            entities = response.json()
            if not isinstance(entities, list):
                return {"success": False, "error": "無効なエンティティデータ形式"}
            
            entity_ids = [entity.get("id") for entity in entities if entity.get("id")]
            
            logger.info(f"   転送対象: {len(entity_ids)}個のエンティティ")
            
            # 一括転送
            results = {
                "total": len(entity_ids),
                "success": 0,
                "failed": 0,
                "details": []
            }
            
            for entity_id in entity_ids:
                success = self.transfer_entity(source_silo_name, target_silo_name, entity_id)
                
                results["details"].append({
                    "entity_id": entity_id,
                    "success": success
                })
                
                if success:
                    results["success"] += 1
                else:
                    results["failed"] += 1
            
            logger.info(f"📊 全転送完了: {results['success']}/{results['total']} 成功")
            return results
            
        except Exception as e:
            logger.error(f"❌ 全エンティティ転送エラー: {e}")
            return {"success": False, "error": str(e)}
    
    def auto_sync_setup(self, source_silo_name: str, target_silo_names: List[str], interval_minutes: int = 5):
        """自動同期設定（System vSiloのようなリアルタイム同期）"""
        logger.info(f"🔄 自動同期設定開始")
        logger.info(f"   ソース: {source_silo_name}")
        logger.info(f"   ターゲット: {target_silo_names}")
        logger.info(f"   間隔: {interval_minutes}分")
        
        def sync_loop():
            while self.discovery.running:
                try:
                    logger.info(f"⏰ 自動同期実行: {datetime.now().strftime('%H:%M:%S')}")
                    
                    for target_silo in target_silo_names:
                        result = self.transfer_all_entities(source_silo_name, target_silo)
                        
                        if result.get("success", False):
                            logger.info(f"   ✅ {target_silo}: {result.get('success', 0)}個転送")
                        else:
                            logger.warning(f"   ❌ {target_silo}: {result.get('error', 'Unknown error')}")
                    
                    time.sleep(interval_minutes * 60)
                    
                except Exception as e:
                    logger.error(f"❌ 自動同期エラー: {e}")
                    time.sleep(60)  # エラー時は1分待機
        
        sync_thread = threading.Thread(target=sync_loop, name="AutoSyncWorker", daemon=True)
        sync_thread.start()
        
        return sync_thread
    
    def get_transfer_stats(self) -> Dict:
        """転送統計取得"""
        uptime = datetime.now() - self.transfer_stats["start_time"]
        
        return {
            "uptime_seconds": int(uptime.total_seconds()),
            "total_transfers": self.transfer_stats["total_transfers"],
            "successful_transfers": self.transfer_stats["successful_transfers"],
            "failed_transfers": self.transfer_stats["failed_transfers"],
            "success_rate": (self.transfer_stats["successful_transfers"] / 
                           max(self.transfer_stats["total_transfers"], 1)) * 100
        }

# =============================================================================
# 使用例・デモンストレーション
# =============================================================================

def demonstrate_auto_discovery_transfer():
    """自動発見・転送システムのデモンストレーション"""
    
    print("🚀 VirIoT自動発見・転送システム デモンストレーション")
    print("=" * 80)
    
    # 1. Silo自動発見
    print("🔍 フェーズ1: Silo自動発見")
    discovery = VirIoTSiloDiscovery()
    discovered_silos = discovery.discover_silos()
    
    if not discovered_silos:
        print("❌ Siloが発見されませんでした")
        return
    
    # 2. 発見されたSilo一覧表示
    discovery.list_silos()
    
    # 3. 自動転送システム初期化
    print("🔄 フェーズ2: 自動転送システム初期化")
    transfer_system = VirIoTAutoTransfer(discovery)
    
    # 4. サンプル転送実行
    silo_names = list(discovered_silos.keys())
    
    if len(silo_names) >= 2:
        source_silo = silo_names[0]
        target_silo = silo_names[1]
        
        print(f"🔄 フェーズ3: サンプル転送テスト")
        print(f"   {source_silo} → {target_silo}")
        
        # まず全エンティティ一覧を確認
        source_silo_info = discovery.discovered_silos[source_silo]
        try:
            entities_url = source_silo_info.get_entities_url()
            response = requests.get(entities_url, timeout=10)
            
            if response.status_code == 200:
                entities = response.json()
                if isinstance(entities, list) and entities:
                    # 最初のエンティティで転送テスト
                    test_entity_id = entities[0].get("id")
                    if test_entity_id:
                        success = transfer_system.transfer_entity(source_silo, target_silo, test_entity_id)
                        
                        if success:
                            print("   ✅ サンプル転送成功")
                        else:
                            print("   ❌ サンプル転送失敗")
                    else:
                        print("   ⚠️ エンティティIDが見つかりません")
                else:
                    print("   ⚠️ ソースSiloにエンティティがありません")
            else:
                print(f"   ❌ エンティティ一覧取得失敗: HTTP {response.status_code}")
                
        except Exception as e:
            print(f"   ❌ サンプル転送エラー: {e}")
    
    # 5. 統計情報表示
    print(f"\n📊 フェーズ4: 統計情報")
    stats = transfer_system.get_transfer_stats()
    for key, value in stats.items():
        print(f"   {key}: {value}")
    
    print("\n🎉 デモンストレーション完了!")

# シンプルな使用例
def simple_auto_transfer_example():
    """シンプルな使用例"""
    
    # 1. 自動発見
    discovery = VirIoTSiloDiscovery()
    silos = discovery.discover_silos()
    
    # 2. 転送システム作成
    transfer = VirIoTAutoTransfer(discovery)
    
    # 3. 発見されたSilo間で転送
    silo_names = list(silos.keys())
    if len(silo_names) >= 2:
        # 例: 最初のSiloから2番目のSiloへ全データ転送
        transfer.transfer_all_entities(silo_names[0], silo_names[1])

if __name__ == "__main__":
    demonstrate_auto_discovery_transfer()
