"""設定、Fabric（peer コマンド）、Ethereum、Merkle 木の共通処理。県は環境変数 PREF で切り替える。"""
import hashlib
import json
import os
import subprocess
from pathlib import Path

from web3 import Web3

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TN = Path(os.getenv("TEST_NETWORK", ROOT / "fabric/fabric-samples/test-network"))
ARTIFACT = ROOT / "ethereum/ethereum-private-network/artifacts/contracts/DamAnchor.sol/DamAnchor.json"
STATE = Path(os.getenv("STATE_DIR", HERE / "state"))

PREF = os.getenv("PREF", "13")
CHANNEL = os.getenv("CHANNEL", f"pref{PREF}")
ORION_URL = os.getenv("ORION_URL", "http://127.0.0.1:1026")
ETH_RPC_URL = os.getenv("ETH_RPC_URL", "http://127.0.0.1:8545")
OWNERS = {f"{PREF}-001": 1, f"{PREF}-002": 2}  # ダム -> 担当組織


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---- Merkle 木 ----
def leaf(record) -> bytes:
    keys = ("damId", "observedAt", "dataHash", "writtenBy")
    return hashlib.sha256(b"\x00" + canonical({k: record[k] for k in keys})).digest()


def merkle_root(leaves) -> bytes:
    level = list(leaves)
    if not level:
        raise ValueError("no leaves")
    while len(level) > 1:
        nxt = [hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest()
               for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            nxt.append(level[-1])
        level = nxt
    return level[0]


def record_key(r) -> str:
    return f"{r['damId']}|{r['observedAt']}"


# ---- Fabric ----
def _peer(org, args):
    org_dir = TN / f"organizations/peerOrganizations/org{org}.example.com"
    env = dict(os.environ,
               PATH=f"{TN.parent / 'bin'}{os.pathsep}{os.environ['PATH']}",
               FABRIC_CFG_PATH=f"{TN.parent / 'config'}/",
               CORE_PEER_TLS_ENABLED="true",
               CORE_PEER_LOCALMSPID=f"Org{org}MSP",
               CORE_PEER_ADDRESS=f"localhost:{7051 if org == 1 else 9051}",
               CORE_PEER_TLS_ROOTCERT_FILE=str(org_dir / f"peers/peer0.org{org}.example.com/tls/ca.crt"),
               CORE_PEER_MSPCONFIGPATH=str(org_dir / f"users/Admin@org{org}.example.com/msp"))
    return subprocess.run(["peer", "chaincode", *args], env=env, capture_output=True, text=True, timeout=60)


def invoke(org, function, *params):
    """成功なら (True, "")、拒否されたら (False, エラー文)"""
    peers = []
    for n, port in ((1, 7051), (2, 9051)):
        peers += ["--peerAddresses", f"localhost:{port}", "--tlsRootCertFiles",
                  str(TN / f"organizations/peerOrganizations/org{n}.example.com/peers/peer0.org{n}.example.com/tls/ca.crt")]
    ca = TN / ("organizations/ordererOrganizations/example.com/orderers/orderer.example.com/"
               "msp/tlscacerts/tlsca.example.com-cert.pem")
    r = _peer(org, ["invoke", "-o", "localhost:7050", "--ordererTLSHostnameOverride", "orderer.example.com",
                    "--tls", "--cafile", str(ca), "-C", CHANNEL, "-n", "damrecord", *peers, "--waitForEvent",
                    "-c", json.dumps({"function": function, "Args": list(params)})])
    return (True, "") if r.returncode == 0 else (False, r.stderr.strip().splitlines()[-1])


def query_records():
    r = _peer(1, ["query", "-C", CHANNEL, "-n", "damrecord",
                  "-c", json.dumps({"function": "GetAllRecords", "Args": []})])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return json.loads(r.stdout)


# ---- Ethereum ----
def web3():
    w3 = Web3(Web3.HTTPProvider(ETH_RPC_URL))
    if not w3.is_connected():
        raise SystemExit(f"Ethereum に接続できません: {ETH_RPC_URL}")
    return w3


def load_state():
    path = STATE / "anchor.json"
    if not path.exists():
        raise SystemExit("先に python3 deploy.py を実行してください")
    return json.loads(path.read_text())


def save_state(state):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "anchor.json").write_text(json.dumps(state, indent=1))


def anchors_of(state, pref):
    """その県の公開記録。prefecture が無いものは最初の実験（13）の分"""
    return [a for a in state["anchors"] if a.get("prefecture", "13") == pref]


def contract(w3, address):
    abi = json.loads(ARTIFACT.read_text())["abi"]
    if not w3.eth.get_code(address):
        raise SystemExit("コントラクトがありません。ノードを起動し直した場合は deploy.py をやり直してください")
    return w3.eth.contract(address=address, abi=abi)
