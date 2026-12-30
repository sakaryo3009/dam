"""
Ethereum → VirIoT（読み取り・反映）

コントラクトはイベントを出さないので、ポインタ件数をポーリングして新規分を検出する。
Orion にないエンティティだけを登録する（何度処理しても重複しない）。
"""

import time
from datetime import datetime, timezone

import requests
from web3 import Web3

from bridge.core import BridgeConfig, BridgeLogger


class VirIoTEthWatcher:

    def __init__(self, config: BridgeConfig, sync_existing: bool = False):
        self.config = config
        self.logger = BridgeLogger("watcher")
        self.w3 = Web3(Web3.HTTPProvider(config.eth_rpc_url))
        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(config.contract_address),
            abi=config.contract_abi,
        )
        self._last_pointer_count = (
            0 if sync_existing else self.contract.functions.getPointerCount().call()
        )
        self.logger.info("Watcher 初期化完了", start_count=self._last_pointer_count)

    def run_once(self) -> int:
        new_pointers = self._fetch_new_pointers()
        registered = sum(1 for p in new_pointers if self._process_pointer(p))
        if new_pointers:
            self.logger.info("poll 完了", detected=len(new_pointers), registered=registered)
        return registered

    def run_forever(self) -> None:
        self.logger.info("watcher 開始", poll_interval=self.config.poll_interval)
        try:
            while True:
                self.run_once()
                time.sleep(self.config.poll_interval)
        except KeyboardInterrupt:
            self.logger.info("watcher 停止（ユーザー操作）")

    def _fetch_new_pointers(self) -> list[tuple]:
        current = self.contract.functions.getPointerCount().call()
        if current <= self._last_pointer_count:
            self._last_pointer_count = current
            return []
        new = self.contract.functions.getAllPointers().call()[self._last_pointer_count:current]
        self._last_pointer_count = current
        return new

    def _process_pointer(self, pointer: tuple) -> bool:
        pointer_id, silo_id, entity_id, data_location, data_hash, timestamp = pointer
        url = f"{self.config.orion_url}/v2/entities"
        resp = self._request_with_retry("GET", f"{url}/{entity_id}")
        if resp.status_code == 200:
            self.logger.debug("skip（Orionに既存）", entity_id=entity_id)
            return False

        text = lambda v: {"type": "Text", "value": v}
        body = {
            "id": entity_id,
            "type": "Unknown",  # ポインタに entityType がないため
            "siloId": text(silo_id),
            "pointerId": text(pointer_id),
            "dataLocation": text(data_location),
            "dataHash": text(data_hash),
            "chainTimestamp": text(datetime.fromtimestamp(int(timestamp), tz=timezone.utc).isoformat()),
            "syncedFromChainAt": text(datetime.now(timezone.utc).isoformat()),
        }
        resp = self._request_with_retry("POST", url, json=body)
        if resp.status_code not in (201, 422):
            resp.raise_for_status()
        self.logger.info("Orion に登録", entity_id=entity_id, silo_id=silo_id)
        return True

    def _request_with_retry(self, method: str, url: str, **kwargs) -> requests.Response:
        last_error = None
        for attempt in range(self.config.orion_retries):
            try:
                resp = requests.request(method, url, timeout=10, **kwargs)
                if resp.status_code not in (404, 422):
                    resp.raise_for_status()
                return resp
            except requests.RequestException as e:
                last_error = e
                self.logger.error("Orion アクセス失敗", attempt=attempt + 1, error=str(e))
                time.sleep(1)
        raise RuntimeError(f"Orion への接続が {self.config.orion_retries} 回失敗しました: {last_error}")
