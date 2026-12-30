#!/bin/bash

echo "🔧 vThing追加修正"
echo "=" * 50

# Controller URL設定
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
NODE_PORT=$(kubectl get svc f4i-master-controller-svc -o jsonpath='{.spec.ports[0].nodePort}')
CONTROLLER_URL="http://$NODE_IP:$NODE_PORT"

echo "🔗 Controller URL: $CONTROLLER_URL"
echo ""

# ログイン
echo "1️⃣ ログイン..."
python3 f4i.py login -c $CONTROLLER_URL -u admin -p passw0rd

echo ""

# 正確なvSilo名を取得
echo "2️⃣ 正確なvSilo情報取得..."
echo "📋 vSilo詳細:"
python3 f4i.py list-vsilos -c $CONTROLLER_URL

echo ""

# System vSiloの正確な名前確認
echo "3️⃣ System vSilo名確認..."
SYSTEM_VSILO_INFO=$(python3 f4i.py list-vsilos -c $CONTROLLER_URL | grep -A 20 "ngsild-scorpio-f")

# JSONから正確なvSilo名を抽出
CORRECT_VSILO_NAME="systemsilo"  # inspect結果から確認済み

echo "📋 使用するvSilo名: $CORRECT_VSILO_NAME"
echo ""

# 正確な名前でvThing追加試行
echo "4️⃣ 正確な名前でvThing追加..."
VTHING_ID="helloworld/hello"

echo "📍 vThing追加試行1: vSilo名 '$CORRECT_VSILO_NAME'"
python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s $CORRECT_VSILO_NAME -v $VTHING_ID

ADD_RESULT1=$?

if [ $ADD_RESULT1 -ne 0 ]; then
    echo ""
    echo "📍 vThing追加試行2: vSilo名 'SystemSilo'"
    python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s SystemSilo -v $VTHING_ID
    
    ADD_RESULT2=$?
    
    if [ $ADD_RESULT2 -ne 0 ]; then
        echo ""
        echo "📍 vThing追加試行3: 直接vSiloID使用 'admin_systemsilo'"
        python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s admin_systemsilo -v $VTHING_ID
        
        ADD_RESULT3=$?
        
        if [ $ADD_RESULT3 -ne 0 ]; then
            echo ""
            echo "❌ 全ての試行が失敗しました"
            echo ""
            echo "🔍 詳細診断..."
            
            # Master Controllerログ確認
            echo "📄 Master Controllerログ（最新20行）:"
            kubectl logs f4i-master-controller-ss-0 | tail -20
            
            echo ""
            echo "📄 vSilo作成関連ログ:"
            kubectl logs f4i-master-controller-ss-0 | grep -i -A 5 -B 5 "systemsilo"
            
        else
            echo "✅ vThing追加成功（試行3）"
        fi
    else
        echo "✅ vThing追加成功（試行2）"
    fi
else
    echo "✅ vThing追加成功（試行1）"
fi

echo ""

# 結果確認
echo "5️⃣ 最終結果確認..."
python3 f4i.py inspect-tenant -t admin -c $CONTROLLER_URL

echo ""

# System vSilo API動作確認
echo "6️⃣ System vSilo API動作確認..."
SYSTEM_PORT="30123"

echo "🌐 System vSilo API: http://$NODE_IP:$SYSTEM_PORT"

echo ""
echo "📋 API接続テスト:"
curl -s -w "HTTP Status: %{http_code}\n" "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities" || echo "API接続失敗"

echo ""
echo "📋 バージョン情報:"
curl -s "http://$NODE_IP:$SYSTEM_PORT/version" 2>/dev/null || echo "バージョン情報取得失敗"

echo ""

# Scorpioコンテナログ確認
echo "7️⃣ Scorpioコンテナログ確認..."
SCORPIO_POD="scorpio-aaio-admin-systemsilo-6f9d748d97-jbhnx"

echo "📄 Scorpioコンテナログ（最新10行）:"
kubectl logs $SCORPIO_POD -c scorpio | tail -10

echo ""
echo "📄 ngsildsilocontrollerログ（最新10行）:"
kubectl logs $SCORPIO_POD -c ngsildsilocontroller | tail -10

echo ""

# System vSilo内部構造確認
echo "8️⃣ System vSilo内部構造確認..."
echo "📋 コンテナ一覧:"
kubectl get pod $SCORPIO_POD -o jsonpath='{.spec.containers[*].name}' | tr ' ' '\n'

echo ""
echo "📋 環境変数確認:"
kubectl get pod $SCORPIO_POD -o jsonpath='{.spec.containers[0].env[*].name}' | tr ' ' '\n'

echo ""

# 次のステップ
echo "9️⃣ 次のステップ..."

# vThingが追加されているかチェック
VTHING_COUNT=$(python3 f4i.py inspect-tenant -t admin -c $CONTROLLER_URL | grep -c "helloworld/hello")

if [ "$VTHING_COUNT" -gt 0 ]; then
    echo "✅ vThingが追加されています"
    echo ""
    echo "📝 Fabric統合機能確認:"
    echo "1. System vSiloがFabric統合対応版かチェック"
    echo "2. 必要に応じてカスタムコンテナでFabric統合機能を追加"
    echo "3. HelloWorldデータフロー確認"
    
    echo ""
    echo "🔧 確認コマンド:"
    echo "# HelloWorldデータ確認"
    echo "curl http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities | jq ."
    echo ""
    echo "# リアルタイムログ監視"
    echo "kubectl logs -f $SCORPIO_POD -c ngsildsilocontroller"
    
else
    echo "❌ vThingが追加されていません"
    echo ""
    echo "🔧 トラブルシューティング必要"
fi
