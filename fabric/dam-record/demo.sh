#!/bin/bash
# 使い方: bash demo.sh <チャネル名> <県コード>   例: bash demo.sh pref13 13
# ダムの登録、担当組織の書き込み、担当外の拒否を確認する（test-network 起動と deployCC の後）
CH=${1:?channel}; PREF=${2:?prefecture}
TN="$(cd "$(dirname "$0")/../fabric-samples/test-network" && pwd)"
export PATH="$TN/../bin:$PATH" FABRIC_CFG_PATH="$TN/../config/" CORE_PEER_TLS_ENABLED=true
ORG="$TN/organizations/peerOrganizations"
ORDERER_CA="$TN/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem"
TLS1="$ORG/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
TLS2="$ORG/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"

use_org() {
  local port=7051; [ "$1" = 2 ] && port=9051
  export CORE_PEER_LOCALMSPID="Org$1MSP" CORE_PEER_ADDRESS="localhost:$port"
  export CORE_PEER_TLS_ROOTCERT_FILE="$ORG/org$1.example.com/peers/peer0.org$1.example.com/tls/ca.crt"
  export CORE_PEER_MSPCONFIGPATH="$ORG/org$1.example.com/users/Admin@org$1.example.com/msp"
}
invoke() {
  peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
    --tls --cafile "$ORDERER_CA" -C "$CH" -n damrecord \
    --peerAddresses localhost:7051 --tlsRootCertFiles "$TLS1" \
    --peerAddresses localhost:9051 --tlsRootCertFiles "$TLS2" \
    --waitForEvent -c "$1" 2>&1 | tail -1
}
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
HASH=$(echo -n "demo-$NOW" | sha256sum | cut -d' ' -f1)
put() { invoke "{\"function\":\"PutRecord\",\"Args\":[\"$1\",\"$NOW\",\"$HASH\",\"demo\"]}"; }

echo "== 1. ダムの登録（代表 Org1）。2回目以降は already registered になる"
use_org 1
invoke "{\"function\":\"RegisterDam\",\"Args\":[\"$PREF-001\",\"Org1MSP\"]}"
invoke "{\"function\":\"RegisterDam\",\"Args\":[\"$PREF-002\",\"Org2MSP\"]}"
echo "== 2. Org1 が自分のダム $PREF-001 に書く（成功するはず）"
put "$PREF-001"
echo "== 3. Org1 が担当外の $PREF-002 に書く（拒否されるはず）"
put "$PREF-002"
echo "== 4. Org2 が自分のダム $PREF-002 に書く（成功するはず）"
use_org 2
put "$PREF-002"
echo "== 5. 台帳の中身"
sleep 2
peer chaincode query -C "$CH" -n damrecord -c '{"function":"GetAllRecords","Args":[]}'
