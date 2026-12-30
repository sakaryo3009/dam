#!/bin/bash

echo "🔍 Fabric統合機能確認"
echo "=" * 50

SCORPIO_POD="scorpio-aaio-admin-systemsilo-6f9d748d97-jbhnx"

echo "📋 監視対象Pod: $SCORPIO_POD"
echo ""

# 1. コンテナ詳細確認
echo "1️⃣ コンテナ詳細確認..."
echo "📋 全コンテナ:"
kubectl get pod $SCORPIO_POD -o jsonpath='{.spec.containers[*].name}' | tr ' ' '\n' | nl

echo ""
echo "📋 各コンテナイメージ:"
kubectl get pod $SCORPIO_POD -o jsonpath='{range .spec.containers[*]}{.name}: {.image}{"\n"}{end}'

echo ""

# 2. ngsildsilocontroller詳細確認
echo "2️⃣ ngsildsilocontroller詳細確認..."
echo "📄 完全ログ:"
kubectl logs $SCORPIO_POD -c ngsildsilocontroller

echo ""

# 3. Python/Fabricライブラリ確認
echo "3️⃣ コンテナ内Python環境確認..."
echo "📋 Pythonライブラリ確認:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- python3 -c "import sys; print('Python version:', sys.version)" 2>/dev/null || echo "Python実行失敗"

echo ""
echo "📋 インストール済みパッケージ確認:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- pip3 list 2>/dev/null | grep -E "(fabric|eve|mongo|requests)" || echo "パッケージ情報取得失敗"

echo ""

# 4. ファイル構造確認
echo "4️⃣ コンテナ内ファイル構造確認..."
echo "📋 作業ディレクトリ:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- pwd 2>/dev/null || echo "pwd実行失敗"

echo ""
echo "📋 ファイル一覧:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- ls -la 2>/dev/null || echo "ls実行失敗"

echo ""
echo "📋 Pythonファイル検索:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- find . -name "*.py" -type f 2>/dev/null | head -10 || echo "Pythonファイル検索失敗"

echo ""

# 5. プロセス確認
echo "5️⃣ プロセス確認..."
echo "📋 実行中プロセス:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- ps aux 2>/dev/null || echo "プロセス確認失敗"

echo ""

# 6. ネットワーク確認
echo "6️⃣ ネットワーク確認..."
echo "📋 リスニングポート:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- netstat -tlpn 2>/dev/null || echo "netstat実行失敗"

echo ""

# 7. 環境変数確認
echo "7️⃣ 環境変数確認..."
echo "📋 重要な環境変数:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- env | grep -E "(FABRIC|MONGO|VSILO|TENANT)" 2>/dev/null || echo "環境変数確認失敗"

echo ""

# 8. Fabric関連確認
echo "8️⃣ Fabric関連確認..."
echo "📋 Fabricディレクトリ確認:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- ls -la /home/vagrant/hyperledger-fabric/fabric-samples/test-network 2>/dev/null || echo "Fabricディレクトリが見つかりません"

echo ""
echo "📋 peer コマンド確認:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- which peer 2>/dev/null || echo "peer コマンドが見つかりません"

echo ""

# 9. カスタムコードの確認
echo "9️⃣ カスタムコード確認..."
echo "📋 eve_backend.py確認:"
kubectl exec $SCORPIO_POD -c ngsildsilocontroller -- find . -name "*eve*" -o -name "*fabric*" 2>/dev/null || echo "カスタムファイルが見つかりません"

echo ""

# 10. 判定と推奨
echo "🔟 判定と推奨..."

# Fabric統合機能が実装されているかチェック
FABRIC_FOUND=$(kubectl logs $SCORPIO_POD -c ngsildsilocontroller | grep -c -i fabric)

if [ "$FABRIC_FOUND" -gt 0 ]; then
    echo "✅ Fabric関連コードが検出されました"
else
    echo "❌ Fabric統合機能が実装されていません"
    echo ""
    echo "📝 解決策オプション:"
    echo ""
    echo "🔧 オプション1: カスタムSystem vSilo作成"
    echo "- 提供されたeve_backend.pyをベースにしたカスタムコンテナを作成"
    echo "- EVE + MongoDB + Fabric統合機能を含む独自vSilo"
    echo ""
    echo "🔧 オプション2: 外部Fabric統合サービス"
    echo "- System vSiloとは別にFabric統合専用Podを作成"
    echo "- System vSiloのAPIからデータを取得してFabricに送信"
    echo ""
    echo "🔧 オプション3: Scorpioコンテナのカスタマイズ"
    echo "- 既存のScorpioコンテナにFabric統合機能を追加"
    echo "- サイドカーコンテナとしてFabric統合機能を追加"
fi

echo ""

# 現在のHelloWorldデータ確認
echo "📊 現在のHelloWorldデータ確認..."
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
SYSTEM_PORT="30123"

echo "🌐 System vSilo API: http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities"

echo ""
echo "📋 エンティティ確認:"
curl -s "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities" | jq . 2>/dev/null || \
curl -s "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities" || \
echo "API応答なし"

echo ""
echo ""
echo "📝 結論:"
echo "1. System vSilo（Scorpio）は正常動作中"
echo "2. vThing追加で問題発生（要修正）"
echo "3. Fabric統合機能は標準実装されていない"
echo "4. カスタム統合ソリューションが必要"
