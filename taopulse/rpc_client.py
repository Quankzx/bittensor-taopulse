"""Direct Zero-Dependency JSON-RPC Client for Bittensor Subtensor (Finney & Testnet)."""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from typing import Any

from .scale import RAO_PER_TAO, compute_dtao_amm_slippage, decode_dynamic_info_at

NETWORK_ENDPOINTS = {
    "finney": "https://entrypoint-finney.opentensor.ai",
    "mainnet": "https://entrypoint-finney.opentensor.ai",
    "testnet": "https://test.finney.opentensor.ai",
}


def resolve_endpoint(network: str) -> str:
    if network.startswith("http://") or network.startswith("https://"):
        return network
    return NETWORK_ENDPOINTS.get(network.lower(), NETWORK_ENDPOINTS["finney"])


def rpc_call(network: str, method: str, params: list[Any] | None = None, timeout: float = 12.0) -> tuple[Any, float]:
    """Execute a Subtensor JSON-RPC call and return (result, latency_ms)."""
    url = resolve_endpoint(network)
    payload = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params or []})
    t0 = time.perf_counter()

    # Try urllib first; fallback to curl.exe on Windows Schannel/cert quirks
    try:
        req = urllib.request.Request(
            url,
            data=payload.encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "TaoPulse/0.1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if "error" in data:
            raise RuntimeError(f"RPC error ({method}): {data['error']}")
        return data.get("result"), ms
    except Exception:
        r = subprocess.run(
            [
                "curl.exe", "-sSL", "--ssl-no-revoke", "--max-time", str(int(timeout)),
                "-H", "Content-Type: application/json",
                "-H", "User-Agent: TaoPulse/0.1.0",
                "-d", payload, url,
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if r.returncode != 0 or not r.stdout.strip():
            raise RuntimeError(f"RPC transport failure ({url} {method}): rc={r.returncode}")
        data = json.loads(r.stdout)
        if "error" in data:
            raise RuntimeError(f"RPC error ({method}): {data['error']}")
        return data.get("result"), ms


def probe_network(network: str = "finney") -> dict[str, Any]:
    """Collect live health, block height, finalization lag, and registration lock cost."""
    endpoint = resolve_endpoint(network)
    chain, lat_chain = rpc_call(endpoint, "system_chain")
    version, _ = rpc_call(endpoint, "system_version")
    health, _ = rpc_call(endpoint, "system_health")
    header, lat_hdr = rpc_call(endpoint, "chain_getHeader")
    fin_hash, _ = rpc_call(endpoint, "chain_getFinalizedHead")
    fin_hdr, _ = rpc_call(endpoint, "chain_getHeader", [fin_hash])
    rt_ver, _ = rpc_call(endpoint, "state_getRuntimeVersion")
    lock_cost_rao, _ = rpc_call(endpoint, "subnetInfo_getLockCost")

    head_num = int(header.get("number", "0x0"), 16)
    fin_num = int(fin_hdr.get("number", "0x0"), 16)

    return {
        "network": network,
        "endpoint": endpoint,
        "chain": chain,
        "node_version": version,
        "spec_version": rt_ver.get("specVersion") if isinstance(rt_ver, dict) else None,
        "peers": health.get("peers") if isinstance(health, dict) else 0,
        "is_syncing": health.get("isSyncing") if isinstance(health, dict) else False,
        "best_block": head_num,
        "finalized_block": fin_num,
        "finalization_lag_blocks": max(0, head_num - fin_num),
        "subnet_lock_cost_rao": int(lock_cost_rao or 0),
        "subnet_lock_cost_tao": round(int(lock_cost_rao or 0) / RAO_PER_TAO, 4),
        "rpc_latency_ms": round((lat_chain + lat_hdr) / 2.0, 2),
    }


def fetch_subnet_dynamic_info(network: str, netuid: int) -> dict[str, Any] | None:
    """Fetch and SCALE-decode live DynamicInfo for a single netuid."""
    raw_list, latency_ms = rpc_call(network, "subnetInfo_getDynamicInfo", [netuid])
    if not raw_list:
        return None
    info, _ = decode_dynamic_info_at(bytes(raw_list), 0)
    if not info:
        return None
    info["rpc_latency_ms"] = latency_ms
    info["slippage_100_tao"] = compute_dtao_amm_slippage(info["tao_in_tao"], info["alpha_in"], 100.0)
    return info


def fetch_subnets_batch(network: str = "finney", netuids: list[int] | None = None) -> list[dict[str, Any]]:
    """Fetch multiple live dTAO subnets from Subtensor RPC."""
    targets = netuids if netuids is not None else [1, 3, 4, 8, 9, 13, 18, 19, 34, 51, 56, 64]
    results: list[dict[str, Any]] = []
    for sn in targets:
        try:
            item = fetch_subnet_dynamic_info(network, sn)
            if item:
                results.append(item)
        except Exception:
            continue
    results.sort(key=lambda x: x["tao_in_tao"], reverse=True)
    return results
