# 2026 Bittensor Global Hackathon (HackQuest) — Submission Package

- **Hackathon URL:** https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon
- **Track:** `Track 2: Developer Tools & Infrastructure` (`$3,000 USDC` pool out of `$17,000 USDC`)
- **Project Name:** `TaoPulse`
- **One-Liner:** `Zero-dependency pure-Python SCALE dTAO live Subtensor RPC explorer, Yuma Consensus weight-copying simulator, and subnet miner axon benchmarker.`
- **GitHub Repository:** `https://github.com/Quankzx/bittensor-taopulse`
- **Live Interactive Demo (GitHub Pages):** `https://quankzx.github.io/bittensor-taopulse/`
- **Demo Video (Public YouTube):** `[PASTE_YOUTUBE_URL_AFTER_UPLOAD]`

## Technical Highlights & Go-To-Market Summary
- **Zero-Dependency Subtensor 4.0 SCALE Decoder:** Decodes live `subnetInfo_getDynamicInfo` and `subnetInfo_getLockCost` directly from Finney Mainnet (`entrypoint-finney.opentensor.ai`) and Testnet (`test.finney.opentensor.ai`) with zero PyTorch or Rust compilation friction — works out-of-the-box on Windows, macOS, Linux, and CI pipelines.
- **Yuma Consensus Weight-Copying Stress Lab:** Enables subnet founders to simulate multi-epoch Yuma Consensus (`kappa` consensus clipping, Liquid Alpha bond EMA, and Commit-Reveal delay) locally before deploying to testnet/mainnet, quantifying exact copier dividend penalties.
- **dTAO AMM Slippage & Axon Benchmarker:** Computes real-time constant-product price impact on live Finney/Testnet reserves and stress-tests miner cohorts for latency jitter, timeout drops, and low-quality Sybil detection.
- **Go-to-Market:** Open-source MIT Python CLI (`taopulse`) + zero-install web workbench targeting Bittensor subnet founders, validator operators, and hackathon builders onboarding to dTAO & Subtensor 4.0.
