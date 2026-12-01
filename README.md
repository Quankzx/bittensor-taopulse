# TaoPulse — Zero-Dependency Bittensor dTAO Live RPC Explorer & Yuma Consensus Lab

[![License: MIT](https://img.shields.io/badge/License-MIT-00e5a0.svg)](LICENSE)
[![Track: Developer Tools & Infrastructure](https://img.shields.io/badge/2026%20Bittensor%20Hackathon-Track%202%20Dev%20Tools-38bdf8.svg)](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon)
[![Python 3.10+ Zero Deps](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20Deps)-10b981.svg)](pyproject.toml)

**TaoPulse** is a lightweight, zero-dependency developer toolkit and interactive workbench built for **Bittensor Subtensor 4.0 & dTAO** (Track 2: *Developer Tools & Infrastructure*, **2026 Bittensor Global Hackathon**).

- **Live Interactive Workbench (GitHub Pages):** https://quankzx.github.io/bittensor-taopulse/
- **Public Demo Video (1m09s HD):** https://youtu.be/IXsYuMZkPv4
- **HackQuest Project Page:** https://www.hackquest.io/projects/TaoPulse
- **Hackathon:** [2026 Bittensor Global Hackathon (HackQuest)](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) — Track 2 (*Developer Tools & Infrastructure*)

---

## Problem Solved for Bittensor Developers

1. **Heavy SDK Overhead:** Installing the full `bittensor` SDK pulls hundreds of megabytes of PyTorch/SciPy/Rust wheels and routinely breaks on Windows laptops and minimal CI runners just to inspect subnet health or dTAO pool reserves.
2. **Opaque Weight-Copying Risks:** Subnet architects launching new incentive mechanisms lack a fast local sandbox to verify how **Commit-Reveal delay**, **Liquid Alpha bond EMA**, and **`kappa` consensus clipping** penalize weight-copying validators before spending TAO to register.
3. **dTAO AMM Slippage & Axon Latency Blindspots:** Evaluating live constant-product dTAO liquidity depth and stress-testing miner axon latency/Sybil filtering requires stitching together multiple scripts.

---

## Core Features

| Module | CLI Command | Description |
|---|---|---|
| **Pure-Python SCALE Decoder** | `taopulse/scale.py` | Decodes live Subtensor 4.0 `subnetInfo_getDynamicInfo` byte arrays (`Compact<u64>`, `Vec<Compact<u16>>`, `tao_in`, `alpha_in`, `tempo`, spot Alpha price, identity URLs) with **zero third-party dependencies**. |
| **Live Finney & Testnet Probe** | `python -m taopulse.cli probe --network finney` | Connects directly to live Bittensor Finney (`entrypoint-finney.opentensor.ai`) and Testnet (`test.finney.opentensor.ai`) JSON-RPC for block height, finalization lag, peer count, and exact `subnetInfo_getLockCost`. |
| **dTAO Subnet Explorer & AMM Slippage** | `python -m taopulse.cli subnets --network finney` | Decodes live dTAO pools (SN1 Apex, SN4 Targon, SN8 Vanta, SN64 Chutes, etc.), computes epoch countdowns, and models constant-product AMM buy slippage. |
| **Yuma Consensus & Weight-Copying Lab** | `python -m taopulse.cli simulate-yuma --commit-reveal 3` | Simulates multi-epoch Yuma Consensus (`kappa` clip, validator bonds, Liquid Alpha EMA) to quantify copier dividend penalty % and protection grade (`A–F`). |
| **Miner Axon Chaos Benchmarker** | `python -m taopulse.cli bench --timeout-ms 450` | Benchmarks subnet miner cohorts under latency jitter, packet drops, and low-quality Sybil behavior to project validator weight allocation. |
| **Live Host Workbench** | `python -m taopulse.cli serve --port 8095` | Serves the interactive browser dashboard with a live local Subtensor JSON-RPC proxy (plus static GitHub Pages mirror). |

---

## Quickstart

```bash
git clone https://github.com/Quankzx/bittensor-taopulse.git
cd bittensor-taopulse

# Run automated test suite (8/8 tests)
python -m unittest discover -s tests -v

# Probe live Bittensor Finney & Testnet RPC
python -m taopulse.cli probe --network finney
python -m taopulse.cli probe --network testnet

# Decode live Finney dTAO subnet pools via pure-Python SCALE
python -m taopulse.cli subnets --network finney --netuids 1,4,8,18,64

# Stress-test Commit-Reveal + Liquid Alpha against a 25% stake weight-copier
python -m taopulse.cli simulate-yuma --copier-stake 25 --commit-reveal 3

# Launch the interactive Host Workbench
python -m taopulse.cli serve --port 8095
```

## License

MIT License — see [LICENSE](LICENSE).
