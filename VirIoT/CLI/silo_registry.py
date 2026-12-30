#!/usr/bin/env python3
"""
vSilo Registry Manager (Kubernetes版)
vSiloのIDとURLをRedis(K8s)で管理
"""
import redis
import subprocess
import sys

class SiloRegistry:
    def __init__(self):
        """Redis接続初期化（Kubernetes環境）"""
        # MinikubeのIPを取得
        self.minikube_ip = self._get_minikube_ip()
        self.redis_port = 30379
        
        self.redis_client = redis.Redis(
            host=self.minikube_ip,
            port=self.redis_port,
            decode_responses=True,
            socket_connect_timeout=5
        )
        
        try:
            self.redis_client.ping()
            print(f"✅ Redis接続成功 ({self.minikube_ip}:{self.redis_port})")
        except redis.ConnectionError:
            print(f"❌ Redis接続失敗 ({self.minikube_ip}:{self.redis_port})")
            print("確認: kubectl get pods -n viriot-redis")
            sys.exit(1)
    
    def _get_minikube_ip(self):
        """MinikubeのIPアドレスを取得"""
        result = subprocess.run(['minikube', 'ip'], capture_output=True, text=True)
        return result.stdout.strip()
    
    def register_silo(self, silo_id, silo_url):
        """vSiloを登録"""
        self.redis_client.set(f"silo:{silo_id}", silo_url)
        print(f"✅ 登録完了: {silo_id} -> {silo_url}")
    
    def update_silo_url(self, silo_id, new_url):
        """vSiloのURL更新（Kubernetes再起動後）"""
        old_url = self.redis_client.get(f"silo:{silo_id}")
        self.redis_client.set(f"silo:{silo_id}", new_url)
        print(f"✅ URL更新: {silo_id}")
        if old_url:
            print(f"   旧: {old_url}")
        print(f"   新: {new_url}")
    
    def get_silo_url(self, silo_id):
        """vSiloのURLを取得"""
        url = self.redis_client.get(f"silo:{silo_id}")
        if url:
            return url
        else:
            raise KeyError(f"❌ Silo '{silo_id}' がレジストリに見つかりません")
    
    def list_all_silos(self):
        """登録済みの全vSiloを表示"""
        keys = self.redis_client.keys("silo:*")
        if not keys:
            print("📭 登録されているvSiloはありません")
            return
        
        print(f"\n📋 登録済みvSilo一覧 ({len(keys)}件):")
        print("-" * 60)
        for key in sorted(keys):
            silo_id = key.replace("silo:", "")
            silo_url = self.redis_client.get(key)
            print(f"  {silo_id}")
            print(f"    └─ {silo_url}")
        print("-" * 60)
    
    def delete_silo(self, silo_id):
        """vSiloをレジストリから削除"""
        result = self.redis_client.delete(f"silo:{silo_id}")
        if result:
            print(f"✅ 削除完了: {silo_id}")
        else:
            print(f"❌ Silo '{silo_id}' が見つかりません")

# CLI用のメイン関数
if __name__ == "__main__":
    registry = SiloRegistry()
    
    if len(sys.argv) < 2:
        print("使用方法:")
        print("  python3 silo_registry.py register <silo_id> <silo_url>")
        print("  python3 silo_registry.py update <silo_id> <new_url>")
        print("  python3 silo_registry.py get <silo_id>")
        print("  python3 silo_registry.py list")
        print("  python3 silo_registry.py delete <silo_id>")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == "register" and len(sys.argv) == 4:
        registry.register_silo(sys.argv[2], sys.argv[3])
    
    elif command == "update" and len(sys.argv) == 4:
        registry.update_silo_url(sys.argv[2], sys.argv[3])
    
    elif command == "get" and len(sys.argv) == 3:
        try:
            url = registry.get_silo_url(sys.argv[2])
            print(f"📍 {sys.argv[2]} -> {url}")
        except KeyError as e:
            print(e)
    
    elif command == "list":
        registry.list_all_silos()
    
    elif command == "delete" and len(sys.argv) == 3:
        registry.delete_silo(sys.argv[2])
    
    else:
        print("❌ 無効なコマンドまたは引数です")
        sys.exit(1)
