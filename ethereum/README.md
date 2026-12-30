# Ethereum 部分（ローカル実行手順・Windows）

必要なもの: Node.js 22 以上、Python 3.10 以上。ターミナルを3つ使う。

## ターミナル1: Ethereum ノード（起動したままにする）
    cd ethereum\ethereum-private-network
    npm install
    npx hardhat node

## ターミナル2: Orion の代役（起動したままにする）
    cd ethereum\VE
    python tools\mock_orion.py

## ターミナル3: デプロイと実行
    cd ethereum\ethereum-private-network
    npm run deploy

    cd ..\VE
    python -m venv venv
    venv\Scripts\activate.bat
    pip install -r requirements.txt
    python main.py write --tenant tenant1 --silo silo2

成功すると「成功/失敗 : 2/0」と表示される。

- デプロイはノードを起動し直すたびに1回行う（アドレスは起動直後の1回目なら既定値と同じ）。
- PowerShell の場合は venv\Scripts\Activate.ps1
- 鍵は Hardhat の公開テスト用。本物のネットワークでは使わない。
