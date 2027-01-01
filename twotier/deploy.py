"""DamAnchor をデプロイし、県の代表アドレスを登録する（Hardhat のテスト用アカウントを使う）"""
import json

import common as c

w3 = c.web3()
admin, rep = w3.eth.accounts[0], w3.eth.accounts[1]
art = json.loads(c.ARTIFACT.read_text())
tx = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"]).constructor().transact({"from": admin})
address = w3.eth.wait_for_transaction_receipt(tx).contractAddress
damanchor = c.contract(w3, address)
w3.eth.wait_for_transaction_receipt(damanchor.functions.setRepresentative(rep, c.PREF).transact({"from": admin}))
c.save_state({"address": address, "representative": rep, "anchors": []})
print(f"DamAnchor: {address}\n県 {c.PREF} の代表: {rep}")
