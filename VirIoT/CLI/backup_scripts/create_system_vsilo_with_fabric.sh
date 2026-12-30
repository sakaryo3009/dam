#!/bin/bash

echo "🏗️ Fabric統合System vSilo作成"
echo "=" * 50

# Master Controller情報取得
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
NODE_PORT=$(kubectl get svc f4i-master-controller-svc -o jsonpath='{.spec.ports[0].nodePort}')
CONTROLLER_URL="http://$NODE_IP:$NODE_PORT"

echo "🔗 Controller URL: $CONTROLLER_URL"
echo ""

# ログイン
echo "1️⃣ ログイン中..."
python3 f4i.py login -c $CONTROLLER_URL -u admin -p passw0rd

if [ $? -ne 0 ]; then
    echo "❌ ログインに失敗しました"
    exit 1
fi

echo "✅ ログイン成功"
echo ""

# 現在の状態確認
echo "2️⃣ 現在の状態確認..."
echo "📋 既存のフレーバー:"
python3 f4i.py list-flavours -c $CONTROLLER_URL

echo ""
echo "📋 既存のvSilo:"
python3 f4i.py list-vsilos -c $CONTROLLER_URL

echo ""

# System vSilo用フレーバー確認・追加
echo "3️⃣ System vSilo用フレーバー確認..."

# NGSI-LD Scorpioフレーバーが存在するかチェック
SCORPIO_EXISTS=$(python3 f4i.py list-flavours -c $CONTROLLER_URL | grep -c "ngsild-scorpio-f")

if [ "$SCORPIO_EXISTS" -eq 0 ]; then
    echo "📦 NGSI-LD Scorpioフレーバーを追加中..."
    
    # YAMLファイル確認
    if [ -f "../yaml/flavours-ngsild-scorpio-multicontainer.yaml" ]; then
        python3 f4i.py add-flavour -c $CONTROLLER_URL \
            -y "../yaml/flavours-ngsild-scorpio-multicontainer.yaml" \
            -f ngsild-scorpio-f \
            -d "System vSilo with Scorpio NGSI-LD broker and Fabric integration" \
            -s '{"brokerport":9090}'
        
        if [ $? -eq 0 ]; then
            echo "✅ Scorpioフレーバー追加成功"
        else
            echo "❌ Scorpioフレーバー追加失敗"
        fi
    else
        echo "❌ YAMLファイルが見つかりません: ../yaml/flavours-ngsild-scorpio-multicontainer.yaml"
        echo "Orion-LDフレーバーを試行します..."
        
        if [ -f "../yaml/flavours-ngsild-orionld-multicontainer.yaml" ]; then
            python3 f4i.py add-flavour -c $CONTROLLER_URL \
                -y "../yaml/flavours-ngsild-orionld-multicontainer.yaml" \
                -f ngsild-orionld-f \
                -d "System vSilo with OrionLD NGSI-LD broker and Fabric integration" \
                -s '{"brokerport":1026}'
            
            if [ $? -eq 0 ]; then
                echo "✅ Orion-LDフレーバー追加成功"
                FLAVOR_NAME="ngsild-orionld-f"
            else
                echo "❌ Orion-LDフレーバー追加失敗"
                exit 1
            fi
        else
            echo "❌ NGSI-LDフレーバーのYAMLファイルが見つかりません"
            exit 1
        fi
    fi
else
    echo "✅ NGSI-LD Scorpioフレーバーが既に存在します"
    FLAVOR_NAME="ngsild-scorpio-f"
fi

echo ""

# System vSilo作成
echo "4️⃣ System vSilo作成..."
SYSTEM_SILO_NAME="SystemSiloWithFabric"

echo "📦 System vSilo '$SYSTEM_SILO_NAME' を作成中..."
python3 f4i.py create-vsilo -c $CONTROLLER_URL \
    -t admin \
    -f ${FLAVOR_NAME:-ngsild-scorpio-f} \
    -s $SYSTEM_SILO_NAME

if [ $? -eq 0 ]; then
    echo "✅ System vSilo作成成功"
else
    echo "❌ System vSilo作成失敗"
    exit 1
fi

echo ""

# 少し待機してPodの起動を待つ
echo "5️⃣ System vSilo起動待機..."
echo "Pod起動を30秒待機中..."
sleep 30

# System vSilo Pod確認
echo "📋 System vSilo Pod確認:"
kubectl get pods | grep -E "(system|scorpio|orionld)" | grep -v "orionsilo"

echo ""

# HelloWorld vThingsをSystem vSiloに追加
echo "6️⃣ HelloWorld vThingsをSystem vSiloに追加..."

echo "📍 HelloSensor1を追加中..."
python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s $SYSTEM_SILO_NAME -v helloWorld/HelloSensor1

if [ $? -eq 0 ]; then
    echo "✅ HelloSensor1追加成功"
else
    echo "❌ HelloSensor1追加失敗"
fi

echo ""

echo "📍 HelloSensor2を追加中..."
python3 f4i.py add-vthing -c $CONTROLLER_URL -t admin -s $SYSTEM_SILO_NAME -v helloWorld/HelloSensor2

if [ $? -eq 0 ]; then
    echo "✅ HelloSensor2追加成功"
else
    echo "❌ HelloSensor2追加失敗"
fi

echo ""

# 結果確認
echo "7️⃣ 結果確認..."
python3 f4i.py inspect-tenant -t admin -c $CONTROLLER_URL

echo ""

# System vSilo Pod名取得
SYSTEM_POD=$(kubectl get pods | grep -E "(system|scorpio|orionld)" | grep -v "orionsilo" | grep admin | head -1 | awk '{print $1}')

if [ ! -z "$SYSTEM_POD" ]; then
    echo "🎉 System vSilo作成完了！"
    echo ""
    echo "📊 Fabric統合ログ確認コマンド:"
    echo "kubectl logs $SYSTEM_POD | grep -E \"(Fabric|ポインタ|📍|✅|❌|Hello)\""
    echo ""
    echo "📈 リアルタイム監視:"
    echo "kubectl logs -f $SYSTEM_POD | grep -E \"(Fabric|ポインタ|📍|✅|❌|Hello)\""
    echo ""
    
    # System vSilo Service確認
    SYSTEM_SVC=$(kubectl get svc | grep -E "(system|scorpio|orionld)" | grep admin | head -1)
    if [ ! -z "$SYSTEM_SVC" ]; then
        SYSTEM_PORT=$(echo $SYSTEM_SVC | awk '{print $5}' | cut -d: -f2 | cut -d/ -f1)
        echo "🌐 System vSilo API:"
        echo "http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities"
        echo ""
        echo "📋 エンティティ確認:"
        echo "curl http://$NODE_IP:$SYSTEM_PORT/ngsi-ld/v1/entities | jq ."
    fi
else
    echo "⚠️ System vSilo Podが見つかりません。Podの状態を確認してください:"
    echo "kubectl get pods | grep admin"
fi

echo ""
echo "🔧 次のステップ:"
echo "1. System vSilo Podのログ確認"
echo "2. HelloWorldエンティティがSystem vSiloに作成されているか確認"
echo "3. Fabric統合機能がポインタを送信しているか確認"
echo "4. Hyperledger FabricでポインタがStoredされているか確認"

