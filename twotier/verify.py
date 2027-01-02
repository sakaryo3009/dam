"""各記録を 実データ・担当組織・Ethereum の指紋 で確かめる"""
from collections import Counter

import common as c

state = c.load_state()
records = {c.record_key(r): r for r in c.query_records()}
damanchor = c.contract(c.web3(), state["address"])

anchored = {}  # key -> 指紋が一致したか
for a in c.anchors_of(state, c.PREF):
    on_chain = damanchor.functions.getAnchor(a["id"]).call()
    ok = (on_chain[0] == c.PREF and all(k in records for k in a["keys"]) and on_chain[2] == len(a["keys"])
          and c.merkle_root(c.leaf(records[k]) for k in a["keys"]) == on_chain[1])
    anchored.update({k: ok for k in a["keys"]})

print(f"== 県 {c.PREF}（チャネル {c.CHANNEL}）")
summary = Counter()
for key, r in sorted(records.items()):
    problems = []
    if r["dataLocation"] == "demo":
        summary["テスト記録（実データなし）"] += 1
        continue
    path = c.HERE / r["dataLocation"]
    if not path.exists() or c.sha256_hex(path.read_bytes()) != r["dataHash"]:
        problems.append("実データが一致しない")
    if r["writtenBy"] != f"Org{c.OWNERS.get(r['damId'])}MSP":
        problems.append("担当外の組織が記録")
    if anchored.get(key) is False:
        problems.append("Ethereum の指紋と一致しない")
    status = "要注意" if problems else ("検証済み" if key in anchored else "公開待ち")
    summary[status] += 1
    print(f"{status}  {r['damId']} {r['observedAt']} {r['writtenBy']} {' / '.join(problems)}")
print(dict(summary))
