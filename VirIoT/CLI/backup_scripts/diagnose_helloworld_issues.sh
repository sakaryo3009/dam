#!/bin/bash

echo "🔍 HelloWorld問題診断"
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

# Pod状態確認
echo "2️⃣ Pod状態確認..."
echo "📋 全Pod状態:"
kubectl get pods

echo ""
echo "📋 Admin関連Pod:"
kubectl get pods | grep admin

echo ""
echo "📋 Scorpio関連Pod:"
kubectl get pods | grep scorpio

echo ""
echo "📋 HelloWorld ThingVisor Pod:"
kubectl get pods | grep hello

echo ""

# HelloWorld ThingVisorログ確認
echo "3️⃣ HelloWorld ThingVisorログ確認..."
HELLO_POD=$(kubectl get pods | grep hello | head -1 | awk '{print $1}')

if [ ! -z "$HELLO_POD" ]; then
    echo "📋 HelloWorld Pod: $HELLO_POD"
    echo "📄 最新ログ（最後の20行）:"
    kubectl logs $HELLO_POD | tail -20
    
    echo ""
    echo "📄 エラーログ検索:"
    kubectl logs $HELLO_POD | grep -i -E "(error|exception|fail|traceback)"
else
    echo "❌ HelloWorld Podが見つかりません"
fi

echo ""

# ThingVisor状態確認
echo "4️⃣ ThingVisor状態確認..."
python3 f4i.py list-thingvisors -c $CONTROLLER_URL

echo ""

# vSilo状態確認
echo "5️⃣ vSilo状態確認..."
python3 f4i.py list-vsilos -c $CONTROLLER_URL

echo ""

# イベント確認
echo "6️⃣ Kubernetesイベント確認..."
echo "📋 最新イベント:"
kubectl get events --sort-by=.metadata.creationTimestamp | tail -10

echo ""

# Service確認
echo "7️⃣ Service状態確認..."
echo "📋 Admin関連Service:"
kubectl get svc | grep admin

echo ""
echo "📋 Scorpio関連Service:"
kubectl get svc | grep scorpio

echo ""

# 修復提案
echo "8️⃣ 修復提案..."

# HelloWorld ThingVisorが動作していない場合の対処
if [ -z "$HELLO_POD" ]; then
    echo "🔧 HelloWorld ThingVisor修復:"
    echo "python3 f4i.py del-thingvisor -c $CONTROLLER_URL -n helloWorld"
    echo "python3 f4i.py add-thingvisor -c $CONTROLLER_URL -n helloWorld -d \"hello thingVisor\" -y \"../yaml/thingVisor-helloWorld.yaml\""
    echo ""
fi

# System vSiloが起動していない場合の対処
SCORPIO_POD=$(kubectl get pods | grep scorpio | grep admin | head -1)
if [ -z "$SCORPIO_POD" ]; then
    echo "🔧 System vSilo修復:"
    echo "1. 失敗したvSiloを削除:"
    echo "python3 f4i.py destroy-vsilo -c $CONTROLLER_URL -t admin -s SystemSiloWithFabric"
    echo ""
    echo "2. 新しいSystem vSilo作成:"
    echo "python3 f4i.py create-vsilo -c $CONTROLLER_URL -t admin -f ngsild-scorpio-f -s SystemSilo"
    echo ""
fi

echo "9️⃣ 手動確認コマンド:"
echo "# HelloWorld ThingVisorの詳細ログ"
echo "kubectl logs $HELLO_POD -f"
echo ""
echo "# HelloWorld ThingVisorのPod詳細"
echo "kubectl describe pod $HELLO_POD"
echo ""
echo "# Master Controllerログ"
echo "kubectl logs f4i-master-controller-ss-0 | tail -50"
