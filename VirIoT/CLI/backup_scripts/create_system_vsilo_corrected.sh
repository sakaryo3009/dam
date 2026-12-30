#!/bin/bash

echo "🔧 修正版System vSilo作成"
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

# 失敗したvSiloがあれば削除
echo "2️⃣ 既存の失敗したvSilo削除（存在する場合）..."
python3 f4i.py destroy-vsilo -c $CONTROLLER_URL -t admin -s SystemSiloWithFabric 2>/dev/null || echo "削除対象のvSiloが見つかりません（正常）"

echo ""

# 少し待機
sleep 5

# 新しいSystem vSilo作成（より簡潔な名前で）
echo "3️⃣ 新しいSystem vSilo作成..."
SYSTEM_SILO_NAME="SystemSilo"

echo "📦 System vSilo '$SYSTEM_SILO_NAME' を作成中..."

# まずフレーバー確認
echo "📋 利用可能なフレーバー確認:"
python3 f4i.py list-flavours -c $CONTROLLER_URL

echo ""

# System vSilo作成
python3 f4i.py create-vsilo -c $CONTROLLER_URL -t admin -f ngsild-scorpio-f -s $SYSTEM_SILO_NAME

CREATE_RESULT=$?

if [ $CREATE_RESULT -eq 0 ]; then
    echo "✅ System vSilo作成コマンド実行"
else
    echo "❌ System vSilo作成コマンドでエラー"
fi

echo ""

# Pod起動待機
echo "4️⃣ System vSilo Pod起動待機..."
echo "Pod起動を60秒待機中..."

for i in {1..12}; do
    echo "待機中... $((i*5))秒経過"
    sleep 5
    
    # Scorpio Podの確認
    SCORPIO_POD=$(kubectl get pods | grep scorpio | grep admin | head -1 | awk '{print $1}')
    
    if [ ! -z "$SCORPIO_POD" ]; then
        echo "✅ System vSilo Pod発見: $SCORPIO_POD"
        break
    fi
done

echo ""

# Pod状態確認
echo "5️⃣ Pod状態確認..."
echo "📋 Scorpio関連Pod:"
kubectl get pods | grep scorpio

echo ""
echo "📋 Admin関連Pod（全て）:"
kubectl get pods | grep admin

echo ""

# Service確認
echo "6️⃣ Service確認..."
echo "📋 Admin関連Service:"
kubectl get svc | grep admin

echo ""

# System vSilo Pod詳細確認
SCORPIO_POD=$(kubectl get pods | grep scorpio | grep admin | head -1 | awk '{print $1}')

if [ ! -z "$SCORPIO_POD" ]; then
    echo "7️⃣ System vSilo Pod詳細確認..."
    echo "📋 Pod名: $SCORPIO_POD"
    echo "📋 Pod状態:"
    kubectl get pod $SCORPIO_POD
    
    echo ""
    echo "📄 Pod詳細情報:"
    kubectl describe pod $SCORPIO_POD | grep -A 10 -B 5 -E "(Status|Ready|Conditions|Events)"
    
    echo ""
    echo "📄 初期ログ確認:"
    kubectl logs $SCORPIO_POD | tail -20 || echo "ログ取得失敗（起動中の可能性）"
    
else
    echo "❌ System vSilo Podが見つかりません"
    echo ""
    echo "🔍 詳細診断..."
    
    # 失敗したPod確認
    echo "📋 失敗/Pending状態のPod:"
    kubectl get pods | grep -E "(Error|Failed|Pending|CrashLoop)"
    
    echo ""
    echo "📋 最新のイベント:"
    kubectl get events --sort-by=.metadata.creationTimestamp | tail -10
    
    echo ""
    echo "📋 System vSilo関連のイベント:"
    kubectl get events --field-selector involvedObject.kind=Pod | grep -i scorpio || echo "Scorpio関連イベントなし"
fi

echo ""

# 結果サマリー
echo "8️⃣ 結果サマリー..."
python3 f4i.py list-vsilos -c $CONTROLLER_URL

echo ""

if [ ! -z "$SCORPIO_POD" ]; then
    echo "🎉 System vSilo作成成功！"
    echo ""
    echo "📝 次のステップ:"
    echo "1. System vSilo Pod起動完了まで待機"
    echo "2. HelloWorld vThingをSystem vSiloに追加"
    echo "3. Fabric統合機能のログ確認"
    echo ""
    echo "🔧 実行コマンド例:"
    echo "# Pod起動確認"
    echo "kubectl get pod $SCORPIO_POD"
    echo ""
    echo "# ログ確認"
    echo "kubectl logs -f $SCORPIO_POD"
    echo ""
    echo "# vThing追加（Podが完全に起動後）"
    echo "python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s $SYSTEM_SILO_NAME -v helloworld/hello"
else
    echo "❌ System vSilo作成失敗"
    echo ""
    echo "🔧 トラブルシューティング:"
    echo "1. Master Controllerログ確認:"
    echo "   kubectl logs f4i-master-controller-ss-0 | tail -50"
    echo ""
    echo "2. リソース状況確認:"
    echo "   kubectl top nodes"
    echo "   kubectl top pods"
    echo ""
    echo "3. 手動でのPod作成確認:"
    echo "   kubectl get events --sort-by=.metadata.creationTimestamp"
fi
