"""環境ごとに変わる値を集約した設定ファイル（.env があれば読み込む）"""

import os

from eth_account import Account

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ORION_URL: str         = os.getenv("ORION_URL", "http://127.0.0.1:1026")
ETH_RPC_URL: str       = os.getenv("ETH_RPC_URL", "http://127.0.0.1:8545")
CONTRACT_ADDRESS: str  = os.getenv("CONTRACT_ADDRESS", "0x5FbDB2315678afecb367f032d93F642f64180aa3")
CHAIN_ID: int          = int(os.getenv("CHAIN_ID", "31337"))
ABI_PATH: str          = os.getenv("ABI_PATH", "config/abi.json")

MAX_WORKERS: int       = int(os.getenv("MAX_WORKERS", "5"))
POLL_INTERVAL: float   = float(os.getenv("POLL_INTERVAL", "1.0"))
RECEIPT_TIMEOUT: float = float(os.getenv("RECEIPT_TIMEOUT", "30.0"))
ORION_RETRIES: int     = int(os.getenv("ORION_RETRIES", "3"))

# テナントごとに独立したアカウント（案B）。
# Hardhat が公開している既定のテスト用ニーモニックから毎回導出する。
# ローカル専用。本物のネットワークでは絶対に使わないこと。
_MNEMONIC = "test test test test test test test test test test test junk"
Account.enable_unaudited_hdwallet_features()

TENANT_ACCOUNTS: list[dict] = [
    {
        "tenant_id": f"tenant{i + 1}",
        "private_key": "0x" + bytes(
            Account.from_mnemonic(_MNEMONIC, account_path=f"m/44'/60'/0'/0/{i}").key
        ).hex(),
    }
    for i in range(20)
]
