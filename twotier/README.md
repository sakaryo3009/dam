# 二階層の通し実験（1県分）

Orion -> bridge.py -> Fabric(pref13) -> anchor.py -> Ethereum -> verify.py

すべて Ubuntu の ~/dam で実行する。前提: VirIoT と Orion の port-forward、
test-network と damrecord チェーンコードのデプロイ。

    # ターミナルD: Ethereum ノード（起動したまま）
    cd ~/dam/ethereum/ethereum-private-network
    cp ../../twotier/DamAnchor.sol contracts/
    npm install && npx hardhat compile && npx hardhat node

    # ターミナルB
    source ~/viriot-venv/bin/activate
    cd ~/dam/twotier
    pip install -r requirements.txt
    python3 deploy.py
    python3 bridge.py --once
    python3 verify.py     # 公開待ち
    python3 anchor.py
    python3 verify.py     # 検証済み

改ざんの確認: history/ の中の JSON の水位を書き換えて verify.py -> 要注意
