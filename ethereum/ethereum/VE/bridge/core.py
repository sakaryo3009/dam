"""共通基盤: 設定管理・フェーズ計測・ロギング"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path


class BridgeLogger:
    """JSON 形式の構造化ログを出力するロガー"""

    def __init__(self, name: str = "viriot_eth_bridge"):
        self._logger = logging.getLogger(name)
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            self._logger.addHandler(handler)
            self._logger.setLevel(logging.DEBUG)

    def _emit(self, level: str, msg: str, **kwargs) -> None:
        record = {"level": level, "message": msg, "ts": time.time()}
        record.update(kwargs)
        log_str = json.dumps(record, ensure_ascii=False)
        if level == "ERROR":
            self._logger.error(log_str)
        else:
            self._logger.info(log_str)

    def info(self, msg: str, **kwargs) -> None:
        self._emit("INFO", msg, **kwargs)

    def error(self, msg: str, **kwargs) -> None:
        self._emit("ERROR", msg, **kwargs)

    def debug(self, msg: str, **kwargs) -> None:
        self._emit("DEBUG", msg, **kwargs)


# Fabric ブリッジと統一した 4 フェーズ名
PHASES = ["viriot_fetch", "pointer_creation", "endorsement", "ordering_validation"]


class PhaseTimer:
    """4フェーズの経過時間を計測する"""

    def __init__(self):
        self._start: dict[str, float] = {}
        self._elapsed: dict[str, float] = {p: 0.0 for p in PHASES}

    def start(self, phase: str) -> None:
        if phase not in PHASES:
            raise ValueError(f"Unknown phase: '{phase}'. Must be one of {PHASES}")
        self._start[phase] = time.perf_counter()

    def stop(self, phase: str) -> float:
        if phase not in self._start:
            raise RuntimeError(f"Phase '{phase}' was not started.")
        elapsed = time.perf_counter() - self._start.pop(phase)
        self._elapsed[phase] += elapsed
        return elapsed

    def get_result(self) -> dict[str, float]:
        return {p: round(self._elapsed[p], 4) for p in PHASES}

    def total(self) -> float:
        return round(sum(self._elapsed.values()), 4)

    def reset(self) -> None:
        self._start.clear()
        self._elapsed = {p: 0.0 for p in PHASES}


@dataclass
class BridgeConfig:
    """ブリッジ全体の設定"""

    orion_url: str = "http://localhost:1026"
    eth_rpc_url: str = "http://localhost:8545"
    contract_address: str = ""
    contract_abi: list = field(default_factory=list)
    chain_id: int = 31337
    tenant_accounts: list[dict] = field(default_factory=list)
    max_workers: int = 5
    poll_interval: float = 1.0
    receipt_timeout: float = 30.0
    orion_retries: int = 3

    @classmethod
    def from_settings(cls) -> "BridgeConfig":
        from config import settings  # 遅延 import（循環参照を回避）

        abi: list = []
        abi_path = Path(settings.ABI_PATH)
        if abi_path.exists():
            with open(abi_path, encoding="utf-8") as f:
                abi = json.load(f)

        return cls(
            orion_url=settings.ORION_URL,
            eth_rpc_url=settings.ETH_RPC_URL,
            contract_address=settings.CONTRACT_ADDRESS,
            contract_abi=abi,
            chain_id=settings.CHAIN_ID,
            tenant_accounts=settings.TENANT_ACCOUNTS,
            max_workers=settings.MAX_WORKERS,
            poll_interval=settings.POLL_INTERVAL,
            receipt_timeout=settings.RECEIPT_TIMEOUT,
            orion_retries=settings.ORION_RETRIES,
        )


def generate_pointer_id(entity_id: str, silo_id: str) -> str:
    """Fabric ブリッジの generateDeterministicId() と同じアルゴリズム"""
    hash_hex = hashlib.sha256(f"{entity_id}_{silo_id}".encode()).hexdigest()
    return f"ptr_{entity_id}_{hash_hex[:16]}"
