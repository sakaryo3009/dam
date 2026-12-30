"""
VirIoT-Ethereum ブリッジの CLI

  python main.py write --tenant tenant1 --silo silo2
  python main.py watch [--sync-existing]
  python main.py benchmark --tenants 2 5 10 20 --silo silo2
"""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from bridge.core import PHASES, BridgeConfig, BridgeLogger
from bridge.watcher import VirIoTEthWatcher
from bridge.writer import VirIoTEthWriter

logger = BridgeLogger("main")


def cmd_write(args, config):
    result = VirIoTEthWriter(config, tenant_id=args.tenant).run(args.silo)
    print(f"\n=== 実行結果 (tenant={args.tenant}, silo={args.silo}) ===")
    print(f"エンティティ数 : {result['entity_count']}")
    print(f"成功/失敗      : {result['success_count']}/{result['error_count']}")
    print(f"合計時間       : {result['total_time']:.3f}s")
    for phase in PHASES:
        print(f"  {phase:<22}: {result['timings'].get(phase, 0.0):.3f}s")


def cmd_watch(args, config):
    VirIoTEthWatcher(config, sync_existing=args.sync_existing).run_forever()


def cmd_benchmark(args, config):
    output = Path(args.output or f"results_{datetime.now():%Y%m%d_%H%M%S}.csv")
    fieldnames = [
        "tenant_count", "silo_id", "total_entities",
        *[f"avg_{p}" for p in PHASES],
        "avg_total_time", "throughput_tx_per_sec", "success_count", "error_count",
    ]
    with open(output, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for tenant_count in args.tenants:
            writer.writerow(_run_round(config, args.silo, tenant_count))
            f.flush()
    print(f"\nベンチマーク結果を {output} に出力しました。")


def _run_round(config, silo_id, tenant_count):
    if tenant_count > len(config.tenant_accounts):
        raise ValueError(f"tenant_count={tenant_count} がアカウント数を超えています。")
    tenant_ids = [a["tenant_id"] for a in config.tenant_accounts[:tenant_count]]
    results = []
    with ThreadPoolExecutor(max_workers=tenant_count) as executor:
        futures = {executor.submit(VirIoTEthWriter(config, t).run, silo_id): t for t in tenant_ids}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as e:
                logger.error("テナント実行失敗", tenant_id=futures[future], error=str(e))
    return _aggregate(tenant_count, silo_id, results)


def _aggregate(tenant_count, silo_id, results):
    n = len(results) or 1
    success = sum(r["success_count"] for r in results)
    avg_total = sum(r["total_time"] for r in results) / n
    row = {
        "tenant_count": tenant_count,
        "silo_id": silo_id,
        "total_entities": sum(r["entity_count"] for r in results),
        "avg_total_time": round(avg_total, 4),
        # 注意: 平均時間で割る暫定の定義（実時間ベースへの修正は未対応）
        "throughput_tx_per_sec": round(success / avg_total, 4) if avg_total > 0 else 0.0,
        "success_count": success,
        "error_count": sum(r["error_count"] for r in results),
    }
    for p in PHASES:
        row[f"avg_{p}"] = round(sum(r["timings"].get(p, 0.0) for r in results) / n, 4)
    return row


def main():
    parser = argparse.ArgumentParser(description="VirIoT-Ethereum ブリッジ CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("write", help="単一テナントの書き込み")
    p.add_argument("--tenant", required=True)
    p.add_argument("--silo", required=True)

    p = sub.add_parser("watch", help="ポインタ監視")
    p.add_argument("--sync-existing", action="store_true")

    p = sub.add_parser("benchmark", help="マルチテナント性能評価")
    p.add_argument("--tenants", type=int, nargs="+", required=True)
    p.add_argument("--silo", required=True)
    p.add_argument("--output", default=None)

    args = parser.parse_args()
    config = BridgeConfig.from_settings()
    {"write": cmd_write, "watch": cmd_watch, "benchmark": cmd_benchmark}[args.command](args, config)


if __name__ == "__main__":
    main()
