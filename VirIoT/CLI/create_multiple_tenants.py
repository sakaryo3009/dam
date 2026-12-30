#!/usr/bin/env python3
"""
VirIoT Multiple Tenants Creator - HelloWorld Version
helloWorld ThingVisorを使用してダミーデータで実験
"""

import subprocess
import time
import sys
import json
import re

class TenantCreatorHelloWorld:
    def __init__(self, controller_url, num_tenants):
        self.controller_url = controller_url
        self.num_tenants = num_tenants
        self.cli_path = "/home/sakata/lab/VirIoT/CLI"
        
    def run_command(self, cmd, description=""):
        """コマンドを実行"""
        if description:
            print(f"  {description}")
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=self.cli_path
            )
            
            if result.returncode != 0:
                return False, result.stderr
            
            return True, result.stdout
            
        except subprocess.TimeoutExpired:
            print(f"    ❌ タイムアウト")
            return False, "Timeout"
        except Exception as e:
            print(f"    ❌ エラー: {e}")
            return False, str(e)
    
    def register_tenants(self):
        """複数のテナントを登録"""
        print(f"\n{'='*60}")
        print(f"📝 {self.num_tenants}個のテナントを登録")
        print(f"{'='*60}\n")
        
        success_count = 0
        
        for i in range(1, self.num_tenants + 1):
            tenant_id = f"tenant{i}"
            password = f"password{i}"
            
            cmd = [
                "python3", "f4i.py", "register",
                "-c", self.controller_url,
                "-u", tenant_id,
                "-p", password,
                "-r", "user"
            ]
            
            success, output = self.run_command(
                cmd, 
                f"[{i}/{self.num_tenants}] テナント登録: {tenant_id}"
            )
            
            if success:
                success_count += 1
                print(f"    ✅ 成功")
            
            if i % 10 == 0:
                time.sleep(1)
        
        print(f"\n✅ テナント登録完了: {success_count}/{self.num_tenants}")
        return success_count
    
    def add_flavour_if_needed(self):
        """Orion Flavourを追加"""
        print(f"\n{'='*60}")
        print(f"🔧 Flavour確認・追加")
        print(f"{'='*60}\n")
        
        cmd = ["python3", "f4i.py", "list-flavours", "-c", self.controller_url]
        success, output = self.run_command(cmd, "既存Flavour確認")
        
        if "orion-f" in output:
            print("  ✅ orion-f は既に存在します")
            return True
        
        cmd = [
            "python3", "f4i.py", "add-flavour",
            "-c", self.controller_url,
            "-y", "../yaml/flavours-orion.yaml",
            "-f", "orion-f",
            "-s", "",
            "-d", "FIWARE Orion broker"
        ]
        
        success, output = self.run_command(cmd, "orion-f Flavour追加")
        
        if success:
            print("  ✅ Flavour追加成功")
            return True
        else:
            print("  ⚠️  Flavour追加に問題あり")
            return False
    
    def add_helloworld_thingvisor(self):
        """HelloWorld ThingVisorを追加"""
        print(f"\n{'='*60}")
        print(f"🔧 HelloWorld ThingVisor追加")
        print(f"{'='*60}\n")
        
        cmd = ["python3", "f4i.py", "list-thingvisors", "-c", self.controller_url]
        success, output = self.run_command(cmd, "既存ThingVisor確認")
        
        if "helloWorld" in output:
            print("  ✅ helloWorld ThingVisor は既に存在します")
            return True
        
        cmd = [
            "python3", "f4i.py", "add-thingvisor",
            "-c", self.controller_url,
            "-n", "helloWorld",
            "-d", "hello thingVisor for benchmark",
            "-y", "../yaml/thingVisor-helloWorld.yaml"
        ]
        
        success, output = self.run_command(cmd, "helloWorld ThingVisor追加")
        
        if success:
            print("  ✅ ThingVisor追加成功")
            print("  ⏳ データ生成を待機中（30秒）...")
            time.sleep(30)
            return True
        else:
            print("  ⚠️  ThingVisor追加に問題あり")
            return False
    
    def create_vsilos(self):
        """各テナントにvSiloを作成"""
        print(f"\n{'='*60}")
        print(f"🏗️  {self.num_tenants}個のvSiloを作成")
        print(f"{'='*60}\n")
        
        success_count = 0
        
        for i in range(1, self.num_tenants + 1):
            tenant_id = f"tenant{i}"
            silo_name = "silo1"
            
            cmd = [
                "python3", "f4i.py", "create-vsilo",
                "-c", self.controller_url,
                "-t", tenant_id,
                "-f", "orion-f",
                "-s", silo_name
            ]
            
            success, output = self.run_command(
                cmd,
                f"[{i}/{self.num_tenants}] vSilo作成: {tenant_id}/{silo_name}"
            )
            
            if success:
                success_count += 1
                print(f"    ✅ 成功")
            
            time.sleep(2)
            
            if i % 10 == 0:
                print(f"  ⏳ システム安定化のため待機中（5秒）...")
                time.sleep(5)
        
        print(f"\n✅ vSilo作成完了: {success_count}/{self.num_tenants}")
        return success_count
    
    def add_vthings(self):
        """各vSiloにhelloWorld vThingを追加"""
        print(f"\n{'='*60}")
        print(f"📊 各vSiloにhelloWorld vThingを追加")
        print(f"{'='*60}\n")
        
        success_count = 0
        
        for i in range(1, self.num_tenants + 1):
            tenant_id = f"tenant{i}"
            silo_name = "silo1"
            
            print(f"  [{i}/{self.num_tenants}] {tenant_id} にvThing追加:")
            
            # HelloSensor1を追加
            cmd = [
                "python3", "f4i.py", "add-vthing",
                "-c", self.controller_url,
                "-t", tenant_id,
                "-s", silo_name,
                "-v", "helloWorld/HelloSensor1"
            ]
            
            success, output = self.run_command(cmd, f"    - helloWorld/HelloSensor1")
            
            if success:
                success_count += 1
                print(f"      ✅")
            
            # HelloSensor2を追加
            cmd = [
                "python3", "f4i.py", "add-vthing",
                "-c", self.controller_url,
                "-t", tenant_id,
                "-s", silo_name,
                "-v", "helloWorld/HelloSensor2"
            ]
            
            success, output = self.run_command(cmd, f"    - helloWorld/HelloSensor2")
            
            if success:
                success_count += 1
                print(f"      ✅")
            
            time.sleep(0.5)
        
        total_expected = self.num_tenants * 2
        print(f"\n✅ vThing追加完了: {success_count}/{total_expected}")
        return success_count
    
    def get_vsilo_urls(self):
        """全vSiloのOrion URLを取得"""
        print(f"\n{'='*60}")
        print(f"🔍 全vSiloのOrion URL取得")
        print(f"{'='*60}\n")
        
        vsilo_urls = []
        
        for i in range(1, self.num_tenants + 1):
            tenant_id = f"tenant{i}"
            
            cmd = [
                "python3", "f4i.py", "inspect-tenant",
                "-t", tenant_id,
                "-c", self.controller_url
            ]
            
            success, output = self.run_command(cmd, f"[{i}/{self.num_tenants}] {tenant_id}")
            
            if success:
                # デバッグ用に出力を確認
                # print(f"    DEBUG output: {output}")
                
                # ポート番号を複数のパターンで抽出を試行
                port = None
                
                # パターン1: Docker形式 "1026/tcp": "32000"
                match = re.search(r'"1026/tcp":\s*"(\d+)"', output)
                if match:
                    port = match.group(1)
                
                # パターン2: Kubernetes nodePort形式
                if not port:
                    match = re.search(r'"nodePort":\s*(\d+)', output)
                    if match:
                        port = match.group(1)
                
                # パターン3: port: 32000 形式
                if not port:
                    match = re.search(r'port["\s:]+(\d{5})', output)
                    if match:
                        port = match.group(1)
                
                # パターン4: "port": 1026 と "nodePort": 32000 の組み合わせ
                if not port:
                    # "port": 1026 の行を探して、その近くのnodePortを探す
                    if '"port": 1026' in output or '"port":1026' in output:
                        match = re.search(r'nodePort["\s:]+(\d+)', output)
                        if match:
                            port = match.group(1)
                
                if port:
                    # vSiloIDを抽出
                    silo_id_match = re.search(r'"vSiloID":\s*"([^"]+)"', output)
                    silo_id = silo_id_match.group(1) if silo_id_match else f"{tenant_id}_silo1"
                    
                    # IPアドレスを抽出
                    ip_match = re.search(r'"ipAddress":\s*"([^"]+)"', output)
                    ip_address = ip_match.group(1) if ip_match else "192.168.49.2"
                    
                    orion_url = f"http://{ip_address}:{port}"
                    vsilo_urls.append({
                        "tenant_id": tenant_id,
                        "silo_id": silo_id,
                        "orion_url": orion_url
                    })
                    print(f"    ✅ {orion_url}")
                else:
                    print(f"    ⚠️  Port情報が見つかりません")
                    # デバッグのために生の出力を保存
                    debug_file = f"/tmp/inspect_tenant_{tenant_id}_debug.txt"
                    with open(debug_file, 'w') as f:
                        f.write(output)
                    print(f"    💡 デバッグ用出力: {debug_file}")
            
            time.sleep(0.3)
        
        print(f"\n✅ URL取得完了: {len(vsilo_urls)}/{self.num_tenants}")
        return vsilo_urls
    
    def generate_config_file(self, vsilo_urls, filename="benchmark_config_helloworld.yaml"):
        """ベンチマーク設定ファイルを生成"""
        print(f"\n{'='*60}")
        print(f"📝 設定ファイル生成: {filename}")
        print(f"{'='*60}\n")
        
        config_content = f"""# VirIoT Benchmark Configuration - HelloWorld Version
# Generated for {len(vsilo_urls)} tenants

benchmark_config:
  master_controller_url: "{self.controller_url}"
  
  fabric:
    bin_path: "/home/sakata/lab/fabric/fabric-samples/bin"
    config_path: "/home/sakata/lab/fabric/fabric-samples/config/"
    orderer_ca: "/home/sakata/lab/fabric/fabric-samples/test-network/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem"
    peer0_org1_tls: "/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
    peer0_org2_tls: "/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
    tls_rootcert: "/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
    msp_config_path: "/home/sakata/lab/fabric/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"

tenants:
"""
        
        for info in vsilo_urls:
            config_content += f"""  - tenant_id: "{info['tenant_id']}"
    silo_id: "{info['silo_id']}"
    orion_url: "{info['orion_url']}"
    
"""
        
        # テナント数に応じたシナリオ設定
        max_tenants = len(vsilo_urls)
        if max_tenants >= 100:
            tenant_counts = [1, 2, 5, 10, 20, 50, 100]
        elif max_tenants >= 50:
            tenant_counts = [1, 2, 5, 10, 20, 50]
        elif max_tenants >= 20:
            tenant_counts = [1, 2, 5, 10, 20]
        elif max_tenants >= 10:
            tenant_counts = [1, 2, 5, 10]
        else:
            tenant_counts = [1, 2, min(5, max_tenants)]
        
        config_content += f"""
scenarios:
  single_tenant:
    enabled: false
    workers_per_tenant: [1, 2, 5]
    
  scalability:
    enabled: true
    tenant_counts: {tenant_counts}
    workers_per_tenant: 3
    
  isolation:
    enabled: false
    heavy_load_tenant: "tenant1"
    heavy_load_workers: 10
    normal_tenants_workers: 3
    
  integrity:
    enabled: true
    verify_all_pointers: true
    check_duplicates: true
    
  fault_tolerance:
    enabled: false
"""
        
        output_path = f"{self.cli_path}/{filename}"
        with open(output_path, 'w') as f:
            f.write(config_content)
        
        print(f"✅ 設定ファイル生成完了: {output_path}")
        print(f"   テナント数: {len(vsilo_urls)}")
        print(f"   スケーラビリティテスト: {tenant_counts}")
        return output_path
    
    def run_full_setup(self):
        """全セットアップを実行"""
        print(f"\n{'='*80}")
        print(f"🚀 VirIoT Multi-Tenant Setup - HelloWorld Version")
        print(f"   テナント数: {self.num_tenants}")
        print(f"{'='*80}\n")
        
        start_time = time.time()
        
        # 1. テナント登録
        self.register_tenants()
        
        # 2. Flavour追加
        self.add_flavour_if_needed()
        
        # 3. HelloWorld ThingVisor追加
        self.add_helloworld_thingvisor()
        
        # 4. vSilo作成
        self.create_vsilos()
        
        # 5. vThing追加
        self.add_vthings()
        
        # 6. URL取得
        vsilo_urls = self.get_vsilo_urls()
        
        # 7. 設定ファイル生成
        config_file = self.generate_config_file(vsilo_urls)
        
        elapsed_time = time.time() - start_time
        
        print(f"\n{'='*80}")
        print(f"✅ セットアップ完了！")
        print(f"   総実行時間: {elapsed_time:.1f}秒 ({elapsed_time/60:.1f}分)")
        print(f"   作成テナント数: {len(vsilo_urls)}/{self.num_tenants}")
        print(f"   設定ファイル: {config_file}")
        print(f"{'='*80}\n")
        
        print("次のステップ:")
        print(f"1. データ確認: curl {vsilo_urls[0]['orion_url']}/v2/entities")
        print(f"2. ベンチマーク実行準備")
        print("")


def main():
    if len(sys.argv) < 2:
        print("使用方法: python3 create_tenants_helloworld.py <テナント数>")
        print("例: python3 create_tenants_helloworld.py 100")
        sys.exit(1)
    
    num_tenants = int(sys.argv[1])
    
    if num_tenants < 1 or num_tenants > 100:
        print("❌ テナント数は1〜100の範囲で指定してください")
        sys.exit(1)
    
    controller_url = "http://192.168.49.2:30638"
    
    creator = TenantCreatorHelloWorld(controller_url, num_tenants)
    creator.run_full_setup()


if __name__ == "__main__":
    main()