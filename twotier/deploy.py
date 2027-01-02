"""DamAnchor をデプロイし（済みなら再利用）、PREF の県の代表アドレスを登録する"""
import json

import common as c

w3 = c.web3()
admin = w3.eth.accounts[0]
rep = w3.eth.accounts[int(c.PREF) - 12]  # 13 -> 1番, 14 -> 2番（Hardhat のテスト用）

state = None
path = c.STATE / "anchor.json"
if path.exists():
    saved = json.loads(path.read_text())
    if w3.eth.get_code(saved["address"]):
        state = saved
if state is None:
    art = json.loads(c.ARTIFACT.read_text())
    tx = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"]).constructor().transact({"from": admin})
    state = {"address": w3.eth.wait_for_transaction_receipt(tx).contractAddress,
             "representatives": {}, "anchors": []}
    print("DamAnchor を新しくデプロイしました")

damanchor = c.contract(w3, state["address"])
w3.eth.wait_for_transaction_receipt(damanchor.functions.setRepresentative(rep, c.PREF).transact({"from": admin}))
state.setdefault("representatives", {})
if "representative" in state:  # 最初の実験の形式
    state["representatives"]["13"] = state.pop("representative")
state["representatives"][c.PREF] = rep
c.save_state(state)
print(f"DamAnchor: {state['address']}\n県 {c.PREF} の代表: {rep}")
