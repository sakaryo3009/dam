"""まだ公開していない記録をまとめ、指紋を Ethereum に載せる（県の代表の役）"""
import common as c

state = c.load_state()
done = {k for a in c.anchors_of(state, c.PREF) for k in a["keys"]}
records = sorted((r for r in c.query_records() if c.record_key(r) not in done), key=c.record_key)
if not records:
    raise SystemExit("新しい記録はありません")
root = c.merkle_root(c.leaf(r) for r in records)
rep = state.get("representatives", {}).get(c.PREF) or (state.get("representative") if c.PREF == "13" else None)
if not rep:
    raise SystemExit(f"先に PREF={c.PREF} python3 deploy.py を実行してください")
w3 = c.web3()
damanchor = c.contract(w3, state["address"])
anchor_id = damanchor.functions.anchorCount().call()
tx = damanchor.functions.addAnchor(root, len(records)).transact({"from": rep})
receipt = w3.eth.wait_for_transaction_receipt(tx)
if receipt.status != 1:
    raise SystemExit("Ethereum への記録に失敗しました")
state["anchors"].append({"id": anchor_id, "prefecture": c.PREF, "keys": [c.record_key(r) for r in records]})
c.save_state(state)
print(f"{len(records)} 件をまとめて公開: anchor #{anchor_id} root=0x{root.hex()} gas={receipt.gasUsed}")
