"""Automated unit test suite for TaoPulse Bittensor Developer Toolkit."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request

from taopulse.bench import benchmark_simulated_miners
from taopulse.cli import main as cli_main
from taopulse.scale import compute_dtao_amm_slippage, decode_dynamic_info_at, read_compact
from taopulse.server import create_server
from taopulse.yuma_sim import run_weight_copying_stress_test, simulate_yuma_epoch


def _encode_compact(n: int) -> bytes:
    if n < (1 << 6):
        return bytes([n << 2])
    if n < (1 << 14):
        return ((n << 2) | 1).to_bytes(2, "little")
    if n < (1 << 30):
        return ((n << 2) | 2).to_bytes(4, "little")
    b = n.to_bytes((n.bit_length() + 7) // 8, "little")
    return bytes([((len(b) - 4) << 2) | 3]) + b


def _encode_vec_compact_str(s: str) -> bytes:
    raw = s.encode("utf-8")
    return _encode_compact(len(raw)) + b"".join(_encode_compact(b) for b in raw)


class TestScaleAndAmm(unittest.TestCase):
    def test_compact_roundtrip(self) -> None:
        for val in (0, 1, 63, 64, 16383, 16384, 10**9, 20_757_847_400_000):
            enc = _encode_compact(val)
            dec, off = read_compact(enc, 0)
            self.assertEqual(dec, val)
            self.assertEqual(off, len(enc))

    def test_dynamic_info_decode(self) -> None:
        buf = bytearray([1])  # Option::Some
        buf += _encode_compact(64)
        buf += bytes([0xAA] * 32)  # hotkey
        buf += bytes([0xBB] * 32)  # coldkey
        buf += _encode_vec_compact_str("Chutes")
        buf += _encode_vec_compact_str("C")
        for v in (
            360,               # tempo
            9_623_563,         # last_step
            120,               # blocks_since
            500_000_000,       # emission
            3_000_000 * 10**9, # alpha_in
            3_500_000 * 10**9, # alpha_out
            180_000 * 10**9,   # tao_in
            10**9, 10**9, 10**9, 0, 0,
            5_000_000 * 10**9, # volume
            4_531_295,         # reg_block
        ):
            buf += _encode_compact(v)
        buf += b"https://github.com/chutesai/chutes"

        info, _ = decode_dynamic_info_at(bytes(buf), 0)
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual(info["netuid"], 64)
        self.assertEqual(info["name"], "Chutes")
        self.assertEqual(info["tempo"], 360)
        self.assertEqual(info["blocks_to_next_epoch"], 240)
        self.assertAlmostEqual(info["alpha_price_tao"], 0.06, places=4)
        self.assertEqual(info["identity"]["github"], "https://github.com/chutesai/chutes")

    def test_amm_slippage_increases_with_trade_size(self) -> None:
        s10 = compute_dtao_amm_slippage(20_000.0, 4_000_000.0, 10.0)
        s1000 = compute_dtao_amm_slippage(20_000.0, 4_000_000.0, 1000.0)
        self.assertGreater(s1000["slippage_pct"], s10["slippage_pct"])
        self.assertAlmostEqual(s10["spot_price_tao"], 0.005, places=6)


class TestYumaConsensus(unittest.TestCase):
    def test_epoch_normalization(self) -> None:
        res = simulate_yuma_epoch(
            stakes=[40.0, 35.0, 25.0],
            weights_matrix=[
                [0.5, 0.3, 0.2],
                [0.45, 0.35, 0.2],
                [0.4, 0.4, 0.2],
            ],
        )
        self.assertAlmostEqual(sum(res["incentives"]), 1.0, places=4)
        self.assertAlmostEqual(sum(res["dividends"]), 1.0, places=4)

    def test_commit_reveal_penalizes_weight_copier(self) -> None:
        no_cr = run_weight_copying_stress_test(commit_reveal_delay=0, liquid_alpha=False)
        with_cr = run_weight_copying_stress_test(commit_reveal_delay=3, liquid_alpha=True)
        self.assertGreater(with_cr["summary"]["avg_copier_penalty_pct"], no_cr["summary"]["avg_copier_penalty_pct"])


class TestBenchCliAndServer(unittest.TestCase):
    def test_benchmark_detects_sybil_and_sums_weights(self) -> None:
        rep = benchmark_simulated_miners(num_requests=30, timeout_ms=450.0)
        self.assertEqual(len(rep["miners"]), 5)
        self.assertAlmostEqual(sum(m["projected_weight_pct"] for m in rep["miners"]), 100.0, places=0)
        statuses = {m["status"] for m in rep["miners"]}
        self.assertIn("LOW_QUALITY_SYBIL", statuses)

    def test_cli_offline_commands(self) -> None:
        self.assertEqual(cli_main(["simulate-yuma", "--json"]), 0)
        self.assertEqual(cli_main(["bench", "--json"]), 0)
        self.assertEqual(cli_main(["slippage", "--tao-in", "20000", "--alpha-in", "4000000", "--trade-tao", "100"]), 0)

    def test_local_server_api(self) -> None:
        srv = create_server("127.0.0.1", 0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
                d = json.loads(r.read().decode("utf-8"))
                self.assertEqual(d["status"], "ok")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/simulate-yuma",
                data=json.dumps({"commit_reveal_delay": 3, "liquid_alpha": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                sim = json.loads(r.read().decode("utf-8"))
                self.assertIn("summary", sim)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
