#!/bin/bash

echo "🔧 Hyperledger Fabric完全設定"
echo "=" * 50

cd ~/lab/fabric/fabric-samples/test-network

# 1. 現在のFabricネットワーク状態確認
echo "1️⃣ 現在のFabricネットワーク状態確認..."
docker ps | grep hyperledger

echo ""

# 2. チャネル作成
echo "2️⃣ チャネル作成..."
./network.sh createChannel

echo ""

# 3. 基本チェーンコードのデプロイ（asset-transfer-basic）
echo "3️⃣ 基本チェーンコードデプロイ..."
./network.sh deployCC -ccn basic -ccp ../asset-transfer-basic/chaincode-javascript/ -ccl javascript

echo ""

# 4. IoT用カスタムチェーンコード作成
echo "4️⃣ IoT用カスタムチェーンコード作成..."

# チェーンコードディレクトリ作成
mkdir -p ../asset-transfer-iot/chaincode-javascript

# package.json作成
cat > ../asset-transfer-iot/chaincode-javascript/package.json << 'EOF'
{
    "name": "iot-chaincode",
    "version": "1.0.0",
    "description": "VirIoT Data Pointer Chaincode",
    "main": "index.js",
    "engines": {
        "node": ">=12",
        "npm": ">=6"
    },
    "scripts": {
        "lint": "eslint .",
        "pretest": "npm run lint",
        "test": "nyc mocha --recursive",
        "start": "fabric-chaincode-node start"
    },
    "engineStrict": true,
    "author": "VirIoT Team",
    "license": "Apache-2.0",
    "dependencies": {
        "fabric-contract-api": "^2.0.0",
        "fabric-shim": "^2.0.0"
    },
    "devDependencies": {
        "chai": "^4.1.2",
        "eslint": "^4.19.1",
        "mocha": "^5.2.0",
        "nyc": "^12.0.2"
    },
    "nyc": {
        "exclude": [
            "coverage/**",
            "test/**"
        ],
        "reporter": [
            "text-summary",
            "html"
        ],
        "all": true,
        "check-coverage": true,
        "statements": 100,
        "branches": 100,
        "functions": 100,
        "lines": 100
    }
}
