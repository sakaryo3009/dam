#!/bin/bash

echo "🎯 HelloWorld vThingをSystem vSiloに追加"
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

# System vSilo Pod起動確認
echo "2️⃣ System vSilo Pod起動確認..."
SCORPIO_POD=$(kubectl get pods | grep scorpio | grep admin | head -1 | awk '{print $1}')

if [ -z "$SCORPIO_POD" ]; then
    echo "❌ System vSilo Podが見つかりません"
    echo "先にSystem vSiloを作成してください"
    exit 1
fi

echo "📋 System vSilo Pod: $SCORPIO_POD"

# Pod状態確認
POD_STATUS=$(kubectl get pod $SCORPIO_POD -o jsonpath='{.status.phase}')
echo "📋 Pod状態: $POD_STATUS"

if [ "$POD_STATUS" != "Running" ]; then
    echo "⚠️  Pod がまだ起動していません。起動まで待機します..."
    
    # 最大2分間待機
    for i in {1..24}; do
        sleep 5
        POD_STATUS=$(kubectl get pod $SCORPIO_POD -o jsonpath='{.status.phase}')
        echo "待機中... $((i*5))秒経過 - 状態: $POD_STATUS"
        
        if [ "$POD_STATUS" = "Running" ]; then
            echo "✅ Pod起動完了"
            break
        fi
    done
    
    if [ "$POD_STATUS" != "Running" ]; then
        echo "❌ Pod起動がタイムアウトしました"
        echo "📄 Pod詳細:"
        kubectl describe pod $SCORPIO_POD
        exit 1
    fi
fi

echo ""

# コンテナ起動確認（Readiness確認）
echo "3️⃣ コンテナ準備状態確認..."

# Scorpioサービスが起動するまで少し待機
echo "Scorpioサービス起動を30秒待機中..."
sleep 30

echo "📄 Pod詳細状態:"
kubectl get pod $SCORPIO_POD -o wide

echo ""

# 現在利用可能なvThings確認
echo "4️⃣ 利用可能なvThings確認..."
echo "📋 ThingVisor詳細:"
python3 f4i.py list-thingvisors -c $CONTROLLER_URL

echo ""

# 実際のvThingID確認（診断結果から helloworld/hello が正しい）
VTHING_ID="helloworld/hello"
SYSTEM_SILO_NAME="SystemSilo"

echo "5️⃣ HelloWorld vThingをSystem vSiloに追加..."
echo "📍 追加するvThing: $VTHING_ID"
echo "📍 追加先vSilo: $SYSTEM_SILO_NAME"

python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s $SYSTEM_SILO_NAME -v $VTHING_ID

ADD_RESULT=$?

if [ $ADD_RESULT -eq 0 ]; then
    echo "✅ vThing追加成功"
else
    echo "❌ vThing追加失敗"
    echo ""
    echo "🔍 詳細診断..."
    
    # vSilo状態確認
    echo "📋 vSilo一覧:"
    python3 f4i.py list-vsilos -c $CONTROLLER_URL
    
    echo ""
    echo "📋 ThingVisor状態:"
    python3 f4i.py list-thingvisors -c $CONTROLLER_URL
fi

echo ""

# 結果確認
echo "6️⃣ 結果確認..."
python3 f4i.py inspect-tenant -t admin -c $CONTROLLER_URL

echo ""

# System vSilo API確認
echo "7️⃣ System vSilo API確認..."

# System vSilo Serviceのポート取得
SYSTEM_SVC=$(kubectl get svc | grep admin | grep scorpio | head -1)

if [ ! -z "$SYSTEM_SVC" ]; then
    # NodePortから9090ポートを抽出
    SYSTEM_PORT=$(echo $SYSTEM_SVC | awk '{print $5}' | grep -o '[0-9]*:' | grep '9090' | cut -d: -f2)
    
    if [ -z "$SYSTEM_PORT" ]; then
        # 代替方法でポート取得
        SYSTEM_PORT=$(kubectl get svc | grep admin | grep scorpio | awk '{print $5}' | tr ',' '\n' | grep 9090 | cut -d: -f2 | cut -d/ -f1)
    fi
    
    if [ ! -z "$SYSTEM_PORT" ]; then
        echo "🌐 System vSilo API URL: http://$NODE_IP:$SYSTEM_PORT"
        echo ""
        echo "📋 エンティティ確認（5秒後）:"
        sleep 5
        
        # NGSI-LD APIでエンティティ確認
        curl -s "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities" | jq . 2>/dev/null || \
        curl -s "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities" || \
        echo "API応答なし（起動中の可能性）"
        
    else
        echo "⚠️  System vSilo APIポートが見つかりません"
    fi
else
    echo "⚠️  System vSilo Serviceが見つかりません"
fi

echo ""

# Fabric統合ログ確認
echo "8️⃣ Fabric統合ログ確認..."
echo "📄 System vSilo ログ（Fabric関連）:"
kubectl logs $SCORPIO_POD | grep -E "(Fabric|ポインタ|📍|✅|❌|Hello|初期化|統合)" || echo "Fabric関連ログが見つかりません"

echo ""

echo "🎉 vThing追加完了！"
echo ""
echo "📝 次のステップ:"
echo "1. HelloWorldデータがSystem vSiloに流れているか確認"
echo "2. Fabric統合機能がポインタを作成しているか確認"
echo "3. Hyperledger Fabricにポインタが送信されているか確認"

echo ""
echo "🔧 確認コマンド:"
echo "# System vSilo リアルタイムログ監視"
echo "kubectl logs -f $SCORPIO_POD"
echo ""
echo "# Fabric関連ログのみ"
echo "kubectl logs -f $SCORPIO_POD | grep -E \"(Fabric|ポインタ|📍|✅|❌)\""
echo ""
echo "# API経由でエンティティ確認"
if [ ! -z "$SYSTEM_PORT" ]; then
    echo "curl http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities | jq ."
fi
