"""TaoPulse Command-Line Interface for Bittensor Subtensor 4.0 & dTAO Developers."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import __version__
from .bench import benchmark_simulated_miners
from .rpc_client import fetch_subnets_batch, probe_network
from .scale import compute_dtao_amm_slippage
from .yuma_sim import run_weight_copying_stress_test


def _print_probe(d: dict[str, Any]) -> None:
    print(f"=== TaoPulse Live Bittensor Probe ({d['network'].upper()}) ===")
    print(f"Endpoint:      {d['endpoint']}")
    print(f"Chain/Version: {d['chain']} | {d['node_version']} (specVersion={d['spec_version']})")
    print(f"Health:        peers={d['peers']} | syncing={d['is_syncing']} | RPC latency={d['rpc_latency_ms']} ms")
    print(f"Blocks:        best=#{d['best_block']:,} | finalized=#{d['finalized_block']:,} (lag={d['finalization_lag_blocks']})")
    print(f"Lock Cost:     {d['subnet_lock_cost_tao']:.4f} TAO ({d['subnet_lock_cost_rao']:,} RAO)")


def _print_subnets(items: list[dict[str, Any]], network: str) -> None:
    print(f"=== TaoPulse Live dTAO Subnets ({network.upper()}, {len(items)} decoded via pure-Python SCALE) ===")
    print(f"{'SN':<4} {'Name':<16} {'Sym':<4} {'TAO Reserve':>13} {'Alpha Price':>12} {'Tempo':>6} {'NextEp':>7} {'100T Slip':>10}")
    print("-" * 78)
    for x in items:
        slip = x.get("slippage_100_tao", {}).get("slippage_pct", 0.0)
        print(
            f"{x['netuid']:<4} {x['name'][:15]:<16} {x['symbol'][:3]:<4} "
            f"{x['tao_in_tao']:>12,.1f}T {x['alpha_price_tao']:>11.6f}T "
            f"{x['tempo']:>6} {x['blocks_to_next_epoch']:>6}b {slip:>9.3f}%"
        )


def _print_yuma(res: dict[str, Any]) -> None:
    s = res["summary"]
    cfg = res["config"]
    print("=== TaoPulse Yuma Consensus Weight-Copying Stress Test ===")
    print(
        f"Config: miners={cfg['num_miners']} | copier_stake={cfg['copier_stake_pct']}% | "
        f"commit_reveal_delay={cfg['commit_reveal_delay']} | liquid_alpha={cfg['liquid_alpha']} | kappa={cfg['kappa']}"
    )
    print(
        f"Result: Grade {s['protection_grade']} | Avg Copier Penalty={s['avg_copier_penalty_pct']}% | "
        f"Copier Fair={s['copier_expected_fair_pct']}% -> Actual={s['copier_actual_final_pct']}%"
    )
    print(f"Verdict: {s['verdict']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="taopulse", description="TaoPulse: Zero-Dependency Bittensor dTAO Developer Suite")
    p.add_argument("--version", action="version", version=f"taopulse {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_pr = sub.add_parser("probe", help="Probe live Bittensor Finney or Testnet Subtensor RPC health & lock cost")
    p_pr.add_argument("--network", default="finney", help="finney, testnet, or custom RPC URL")
    p_pr.add_argument("--json", action="store_true", dest="as_json")

    p_sn = sub.add_parser("subnets", help="Fetch and SCALE-decode live dTAO DynamicInfo subnet pools")
    p_sn.add_argument("--network", default="finney")
    p_sn.add_argument("--netuids", default="1,3,4,8,9,13,18,19,34,51,56,64", help="Comma-separated netuids")
    p_sn.add_argument("--json", action="store_true", dest="as_json")

    p_ym = sub.add_parser("simulate-yuma", help="Simulate Yuma Consensus & weight-copying attack defenses")
    p_ym.add_argument("--miners", type=int, default=8)
    p_ym.add_argument("--copier-stake", type=float, default=25.0)
    p_ym.add_argument("--commit-reveal", type=int, default=2)
    p_ym.add_argument("--no-liquid-alpha", action="store_true")
    p_ym.add_argument("--kappa", type=float, default=0.5)
    p_ym.add_argument("--epochs", type=int, default=12)
    p_ym.add_argument("--json", action="store_true", dest="as_json")

    p_sl = sub.add_parser("slippage", help="Compute dTAO constant-product AMM buy slippage")
    p_sl.add_argument("--tao-in", type=float, required=True)
    p_sl.add_argument("--alpha-in", type=float, required=True)
    p_sl.add_argument("--trade-tao", type=float, required=True)

    p_bn = sub.add_parser("bench", help="Run subnet miner axon latency & chaos benchmark")
    p_bn.add_argument("--requests", type=int, default=40)
    p_bn.add_argument("--timeout-ms", type=float, default=450.0)
    p_bn.add_argument("--json", action="store_true", dest="as_json")

    p_sv = sub.add_parser("serve", help="Launch TaoPulse Host Workbench with live Subtensor RPC proxy")
    p_sv.add_argument("--host", default="127.0.0.1")
    p_sv.add_argument("--port", type=int, default=8095)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "probe":
        data = probe_network(args.network)
        print(json.dumps(data, indent=2) if args.as_json else "")
        if not args.as_json:
            _print_probe(data)
        return 0
    if args.cmd == "subnets":
        ids = [int(x.strip()) for x in args.netuids.split(",") if x.strip().isdigit()]
        items = fetch_subnets_batch(args.network, ids)
        if args.as_json:
            print(json.dumps(items, indent=2))
        else:
            _print_subnets(items, args.network)
        return 0
    if args.cmd == "simulate-yuma":
        res = run_weight_copying_stress_test(
            num_miners=args.miners,
            copier_stake_pct=args.copier_stake,
            commit_reveal_delay=args.commit_reveal,
            liquid_alpha=not args.no_liquid_alpha,
            kappa=args.kappa,
            epochs=args.epochs,
        )
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            _print_yuma(res)
        return 0
    if args.cmd == "slippage":
        res = compute_dtao_amm_slippage(args.tao_in, args.alpha_in, args.trade_tao)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "bench":
        res = benchmark_simulated_miners(num_requests=args.requests, timeout_ms=args.timeout_ms)
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(f"=== TaoPulse Miner Axon Benchmark ({res['num_requests']} reqs, timeout={res['timeout_ms']}ms) ===")
            for m in res["miners"]:
                print(
                    f"  UID {m['uid']} ({m['hotkey']}): weight={m['projected_weight_pct']:>5.2f}% | "
                    f"p50={m['p50_ms']:>6.1f}ms | p95={m['p95_ms']:>6.1f}ms | ok={m['success_rate_pct']:>5.1f}% | {m['status']}"
                )
        return 0
    if args.cmd == "serve":
        from .server import run_server

        run_server(host=args.host, port=args.port)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
