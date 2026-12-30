"""
VirIoT → Ethereum（書き込み）

  1. viriot_fetch        : Orion からエンティティ一覧を取得
  2. pointer_creation    : ポインタを生成
  3. endorsement         : トランザクションを並列送信
  4. ordering_validation : ブロック確定を待つ

同じアカウントからの送信は nonce の順番が必要なため、
「nonce の採番 → 署名 → 送信」を Lock で直列化する。
"""

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from eth_account import Account
from web3 import Web3

from bridge.core import BridgeConfig, BridgeLogger, PhaseTimer, generate_pointer_id


class VirIoTEthWriter:

    def __init__(self, config: BridgeConfig, tenant_id: str):
        self.config = config
        self.tenant_id = tenant_id
        self.logger = BridgeLogger(f"writer.{tenant_id}")
        self.w3 = Web3(Web3.HTTPProvider(config.eth_rpc_url))
        self.account = Account.from_key(self._find_account(tenant_id)["private_key"])
        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(config.contract_address),
            abi=config.contract_abi,
        )
        self._nonce_lock = threading.Lock()
        self._next_nonce: int | None = None
        self.logger.info("Writer 初期化完了", tenant_id=tenant_id, address=self.account.address)

    def run(self, silo_id: str) -> dict:
        timer = PhaseTimer()
        self.logger.info("run() 開始", silo_id=silo_id)

        timer.start("viriot_fetch")
        entities = self._fetch_entities(silo_id)
        timer.stop("viriot_fetch")

        timer.start("pointer_creation")
        pointers = [self._create_pointer(e, silo_id) for e in entities]
        timer.stop("pointer_creation")

        timer.start("endorsement")
        tx_hashes, success_count, error_count = self._send_all_parallel(pointers)
        timer.stop("endorsement")

        timer.start("ordering_validation")
        self._wait_for_receipts(tx_hashes)
        timer.stop("ordering_validation")

        result = {
            "tenant_id": self.tenant_id,
            "silo_id": silo_id,
            "entity_count": len(entities),
            "timings": timer.get_result(),
            "total_time": timer.total(),
            "success_count": success_count,
            "error_count": error_count,
        }
        self.logger.info("run() 完了", **result)
        return result

    def _fetch_entities(self, silo_id: str) -> list[dict]:
        entities, limit, offset = [], 1000, 0
        while True:
            url = f"{self.config.orion_url}/v2/entities"
            batch = self._get_with_retry(url, params={"limit": limit, "offset": offset}).json()
            entities.extend(batch)
            if len(batch) < limit:
                return entities
            offset += limit

    def _get_with_retry(self, url: str, params: dict = None) -> requests.Response:
        last_error = None
        for attempt in range(self.config.orion_retries):
            try:
                response = requests.get(url, params=params, timeout=10)
                response.raise_for_status()
                return response
            except requests.RequestException as e:
                last_error = e
                self.logger.error("Orion アクセス失敗", attempt=attempt + 1, error=str(e))
                time.sleep(1)
        raise RuntimeError(f"Orion への接続が {self.config.orion_retries} 回失敗しました: {last_error}")

    def _create_pointer(self, entity: dict, silo_id: str) -> dict:
        entity_id = entity["id"]
        canonical = json.dumps(entity, sort_keys=True, separators=(",", ":"))
        return {
            "pointerId": generate_pointer_id(entity_id, silo_id),
            "siloId": silo_id,
            "entityId": entity_id,
            "dataLocation": f"{self.config.orion_url}/v2/entities/{entity_id}",
            "dataHash": hashlib.sha256(canonical.encode()).hexdigest(),
        }

    def _send_all_parallel(self, pointers: list[dict]) -> tuple[list[str], int, int]:
        tx_hashes, success_count, error_count = [], 0, 0
        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            futures = [executor.submit(self._send_transaction, p) for p in pointers]
            for future in as_completed(futures):
                try:
                    tx_hashes.append(future.result())
                    success_count += 1
                except Exception as e:
                    error_count += 1
                    self.logger.error("トランザクション送信失敗", error=str(e))
        return tx_hashes, success_count, error_count

    def _send_transaction(self, pointer: dict) -> str:
        with self._nonce_lock:
            if self._next_nonce is None:
                self._next_nonce = self.w3.eth.get_transaction_count(self.account.address, "pending")
            try:
                tx = self.contract.functions.createPointer(
                    pointer["pointerId"],
                    pointer["siloId"],
                    pointer["entityId"],
                    pointer["dataLocation"],
                    pointer["dataHash"],
                ).build_transaction({
                    "from": self.account.address,
                    "nonce": self._next_nonce,
                    "chainId": self.config.chain_id,
                })
                signed = self.account.sign_transaction(tx)
                tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            except Exception:
                self._next_nonce = None  # 次回はチェーンから取り直す
                raise
            self._next_nonce += 1
        return tx_hash.hex()

    def _wait_for_receipts(self, tx_hashes: list[str]) -> None:
        for tx_hash in tx_hashes:
            receipt = self.w3.eth.wait_for_transaction_receipt(
                tx_hash, timeout=self.config.receipt_timeout
            )
            if receipt["status"] != 1:
                raise RuntimeError(f"トランザクションが失敗しました: {tx_hash}")

    def _find_account(self, tenant_id: str) -> dict:
        for acc in self.config.tenant_accounts:
            if acc["tenant_id"] == tenant_id:
                return acc
        raise ValueError(f"tenant_id '{tenant_id}' が TENANT_ACCOUNTS に見つかりません。")
