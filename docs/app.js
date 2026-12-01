// TaoPulse Workbench — Dual-Mode (Local Live RPC Proxy + Live-Captured Static Snapshot)

let useLocalApi = false;
let snapshot = null;
let currentNet = "finney";
let activeSubnets = [];

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function calcSlippage(taoIn, alphaIn, tradeTao) {
  if (taoIn <= 0 || alphaIn <= 0 || tradeTao <= 0) return { alpha_received: 0, spot_price_tao: 0, effective_price_tao: 0, slippage_pct: 0 };
  const spot = taoIn / alphaIn;
  const k = taoIn * alphaIn;
  const alphaOut = alphaIn - k / (taoIn + tradeTao);
  const eff = tradeTao / alphaOut;
  return {
    alpha_received: +alphaOut.toFixed(2),
    spot_price_tao: +spot.toFixed(6),
    effective_price_tao: +eff.toFixed(6),
    slippage_pct: +(((eff - spot) / spot) * 100).toFixed(4)
  };
}

// Client-side Yuma Consensus mirror for GitHub Pages static mode
function clientSimulateYuma(copierPct, crDelay, liquidAlpha, kappa) {
  const numMiners = 8, epochs = 12;
  const copierS = Math.max(5, Math.min(60, copierPct));
  const honestEach = (100 - copierS) / 3;
  const stakes = [honestEach, honestEach, honestEach, copierS];
  const norm = v => { const s = v.reduce((a, b) => a + Math.max(0, b), 0) || 1; return v.map(x => Math.max(0, x) / s); };
  const wQuantile = (vals, ws, q) => {
    const pairs = vals.map((v, i) => [v, ws[i]]).sort((a, b) => a[0] - b[0]);
    let cum = 0; const tot = ws.reduce((a, b) => a + b, 0);
    for (const [v, w] of pairs) { cum += w; if (cum >= q * tot) return v; }
    return pairs[pairs.length - 1][0];
  };
  let seed = 42;
  const rand = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };

  let qualities = Array.from({ length: numMiners }, (_, i) => 0.15 + 0.85 * ((i + 1) / numMiners));
  const hist = [];
  let prevBonds = null;
  const epochTrace = [];
  const sNorm = norm(stakes);

  for (let ep = 0; ep < epochs; ep++) {
    qualities = qualities.map(q => Math.max(0.05, q + (rand() * 0.36 - 0.18)));
    if (ep % 3 === 0) qualities[(ep / 3) % numMiners] = Math.min(1.5, qualities[(ep / 3) % numMiners] + 0.55);
    const honestRows = [0, 1, 2].map(() => norm(qualities.map(q => Math.max(0.01, q * (0.94 + rand() * 0.12)))));
    const avgHonest = norm(qualities.map((_, j) => (honestRows[0][j] + honestRows[1][j] + honestRows[2][j]) / 3));
    hist.push(avgHonest);
    const copierW = (crDelay <= 0 || ep === 0) ? avgHonest : hist[Math.max(0, ep - crDelay)];
    const wMat = [...honestRows, copierW];

    const cons = qualities.map((_, j) => wQuantile(wMat.map(r => r[j]), sNorm, 1 - kappa));
    const wClip = wMat.map(r => r.map((w, j) => Math.min(w, cons[j])));
    const ranks = qualities.map((_, j) => sNorm.reduce((acc, s, i) => acc + s * wClip[i][j], 0));
    const inc = norm(ranks);

    const dB = Array.from({ length: 4 }, () => Array(numMiners).fill(0));
    for (let j = 0; j < numMiners; j++) {
      const colSum = sNorm.reduce((acc, s, i) => acc + s * wClip[i][j], 0);
      if (colSum > 0) for (let i = 0; i < 4; i++) dB[i][j] = (sNorm[i] * wClip[i][j]) / colSum;
    }
    let bonds = dB;
    if (prevBonds) {
      bonds = dB.map((row, i) => row.map((v, j) => {
        const a = liquidAlpha ? (0.05 + 0.25 * (1 - Math.min(1, Math.abs(wMat[i][j] - cons[j]) * 4))) : 0.1;
        return a * v + (1 - a) * prevBonds[i][j];
      }));
    }
    prevBonds = bonds;
    const divs = norm(bonds.map(row => row.reduce((acc, b, j) => acc + b * inc[j], 0)));
    const hSum = divs[0] + divs[1] + divs[2];
    const cDiv = divs[3];
    const pen = +((1 - (cDiv / copierS) / (hSum / (100 - copierS))) * 100).toFixed(2);
    epochTrace.push({ epoch: ep + 1, honest_dividends_pct: +(hSum * 100).toFixed(2), copier_dividend_pct: +(cDiv * 100).toFixed(2), copier_penalty_pct: pen });
  }
  const start = Math.max(1, crDelay);
  const tail = epochTrace.slice(start);
  const avgPen = +(tail.reduce((a, e) => a + e.copier_penalty_pct, 0) / Math.max(1, tail.length)).toFixed(2);
  const grade = avgPen >= 15 ? "A" : (avgPen >= 8 ? "B" : (avgPen >= 3 ? "C" : "F"));
  return {
    summary: {
      copier_expected_fair_pct: copierS,
      copier_actual_final_pct: epochTrace[epochTrace.length - 1].copier_dividend_pct,
      avg_copier_penalty_pct: avgPen,
      protection_grade: grade,
      verdict: grade === "A" || grade === "B"
        ? "STRONG DEFENSE: Commit-Reveal + Liquid Alpha significantly penalizes stale weight-copying."
        : "VULNERABLE: Increase Commit-Reveal delay (>= 2) and enable Liquid Alpha to deter weight-copying."
    },
    epochs: epochTrace
  };
}

function renderNetKpis(fin, tst) {
  document.getElementById("net-kpis").innerHTML = `
    <div class="kpi"><div class="kpi-label">Finney Best Block</div><div class="kpi-val tao">#${(fin.best_block || 0).toLocaleString()}</div><div class="kpi-sub">${fin.peers} peers · lag ${fin.finalization_lag_blocks}b · ${fin.rpc_latency_ms}ms</div></div>
    <div class="kpi"><div class="kpi-label">Finney Lock Cost</div><div class="kpi-val cyan">${fin.subnet_lock_cost_tao} τ</div><div class="kpi-sub">Live subnetInfo_getLockCost</div></div>
    <div class="kpi"><div class="kpi-label">Testnet Best Block</div><div class="kpi-val tao">#${(tst.best_block || 0).toLocaleString()}</div><div class="kpi-sub">${tst.peers} peers · ${tst.node_version}</div></div>
    <div class="kpi"><div class="kpi-label">Testnet Lock Cost</div><div class="kpi-val cyan">${tst.subnet_lock_cost_tao} τ</div><div class="kpi-sub">Zero-capital testnet ready</div></div>
    <div class="kpi"><div class="kpi-label">SCALE Decoder</div><div class="kpi-val tao">0 Deps</div><div class="kpi-sub">Pure Python 3.10+ · No PyTorch</div></div>
  `;
  document.getElementById("lock-cost-note").textContent =
    `Finney = ${fin.subnet_lock_cost_tao} TAO | Testnet = ${tst.subnet_lock_cost_tao} test-TAO`;
}

function renderSubnets(list) {
  activeSubnets = list || [];
  document.getElementById("subnets-tbody").innerHTML = activeSubnets.map(s => {
    const slip = s.slippage_100_tao ? s.slippage_100_tao.slippage_pct : calcSlippage(s.tao_in_tao, s.alpha_in, 100).slippage_pct;
    return `<tr>
      <td><strong>SN${s.netuid}</strong></td>
      <td>${esc(s.name)} <span style="color:var(--tao);">${esc(s.symbol)}</span></td>
      <td>${Number(s.tao_in_tao).toLocaleString(undefined, { maximumFractionDigits: 1 })} τ</td>
      <td style="color:var(--cyan);">${Number(s.alpha_price_tao).toFixed(6)} τ</td>
      <td>${s.tempo}b (${s.blocks_to_next_epoch}b left)</td>
      <td style="color:${slip > 1.5 ? "#fca5a5" : "#00e5a0"}">${slip.toFixed(3)}%</td>
    </tr>`;
  }).join("");

  const sel = document.getElementById("amm-subnet");
  sel.innerHTML = activeSubnets.map((s, i) => `<option value="${i}">SN${s.netuid} — ${esc(s.name)} (${Number(s.tao_in_tao).toLocaleString()} τ)</option>`).join("");
  updateAmm();
}

function updateAmm() {
  const s = activeSubnets[+document.getElementById("amm-subnet").value || 0];
  if (!s) return;
  const trade = parseFloat(document.getElementById("amm-trade").value) || 100;
  const r = calcSlippage(s.tao_in_tao, s.alpha_in, trade);
  document.getElementById("amm-kpis").innerHTML = `
    <div class="kpi"><div class="kpi-label">Spot Price</div><div class="kpi-val cyan">${r.spot_price_tao} τ</div></div>
    <div class="kpi"><div class="kpi-label">Effective Price</div><div class="kpi-val">${r.effective_price_tao} τ</div></div>
    <div class="kpi"><div class="kpi-label">Alpha Received</div><div class="kpi-val tao">${Number(r.alpha_received).toLocaleString()}</div></div>
    <div class="kpi"><div class="kpi-label">Price Impact</div><div class="kpi-val ${r.slippage_pct > 2 ? "bad" : (r.slippage_pct > 0.8 ? "warn" : "tao")}">${r.slippage_pct}%</div></div>
  `;
}

function renderYuma(res) {
  const s = res.summary;
  const gc = (s.protection_grade === "A" || s.protection_grade === "B") ? "tao" : (s.protection_grade === "C" ? "warn" : "bad");
  document.getElementById("yuma-kpis").innerHTML = `
    <div class="kpi"><div class="kpi-label">Defense Grade</div><div class="kpi-val ${gc}">${s.protection_grade}</div></div>
    <div class="kpi"><div class="kpi-label">Avg Copier Penalty</div><div class="kpi-val ${gc}">${s.avg_copier_penalty_pct}%</div></div>
    <div class="kpi"><div class="kpi-label">Copier Stake Share</div><div class="kpi-val cyan">${s.copier_expected_fair_pct}%</div></div>
    <div class="kpi"><div class="kpi-label">Copier Actual Dividend</div><div class="kpi-val ${s.copier_actual_final_pct < s.copier_expected_fair_pct ? "tao" : "bad"}">${s.copier_actual_final_pct}%</div></div>
  `;
  const vEl = document.getElementById("yuma-verdict");
  vEl.style.color = (s.protection_grade === "A" || s.protection_grade === "B") ? "#00e5a0" : "#fca5a5";
  vEl.textContent = s.verdict;

  const eps = res.epochs || [];
  const svg = document.getElementById("yuma-svg");
  const W = 1080, H = 230, padL = 62, padB = 34, padT = 28;
  const barW = Math.floor((W - padL - 28) / Math.max(1, eps.length));
  const yOf = pct => padT + (1 - Math.min(100, Math.max(0, pct)) / 100) * (H - padT - padB);
  const fairY = yOf(s.copier_expected_fair_pct);

  let parts = [
    `<rect width="${W}" height="${H}" fill="#060a12"/>`,
    `<text x="14" y="18" fill="#8ea4c7" font-size="11" font-family="monospace">YUMA CONSENSUS EPOCH TRACE — Weight-Copier Dividend % vs Fair Stake Baseline (${s.copier_expected_fair_pct}%)</text>`,
    `<line x1="${padL}" y1="${fairY.toFixed(1)}" x2="${W - 20}" y2="${fairY.toFixed(1)}" stroke="#f59e0b" stroke-dasharray="5 4"/>`,
    `<text x="12" y="${(fairY + 4).toFixed(1)}" fill="#fcd34d" font-size="10.5" font-family="monospace">${s.copier_expected_fair_pct}%</text>`
  ];
  eps.forEach((e, i) => {
    const x = padL + i * barW + 8;
    const hY = yOf(e.copier_dividend_pct);
    const barH = Math.max(4, (H - padB) - hY);
    const penalized = e.copier_dividend_pct < s.copier_expected_fair_pct - 1.5;
    parts.push(`<rect x="${x}" y="${hY.toFixed(1)}" width="${Math.max(18, barW - 18)}" height="${barH.toFixed(1)}" rx="4" fill="${penalized ? "#00e5a0" : "#ef4444"}" opacity="0.88"/>`);
    parts.push(`<text x="${x + 4}" y="${(hY - 5).toFixed(1)}" fill="#e6f0ff" font-size="10" font-family="monospace">${e.copier_dividend_pct}%</text>`);
    parts.push(`<text x="${x + 6}" y="${H - 12}" fill="#8ea4c7" font-size="10.5" font-family="monospace">Ep ${e.epoch}</text>`);
  });
  svg.innerHTML = parts.join("");
}

function renderBench(res) {
  document.getElementById("bench-tbody").innerHTML = (res.miners || []).map(m => {
    const cls = m.status === "HEALTHY" ? "ok" : (m.status === "LOW_QUALITY_SYBIL" ? "bad" : "warn");
    return `<tr>
      <td><strong>UID ${m.uid}</strong></td>
      <td>${esc(m.hotkey)}</td>
      <td>${m.success_rate_pct}% (${m.timeouts} drop)</td>
      <td>${m.p50_ms}</td>
      <td>${m.p95_ms}</td>
      <td>${m.quality_score}</td>
      <td style="color:var(--tao);"><strong>${m.projected_weight_pct}%</strong></td>
      <td><span class="badge ${cls}">${esc(m.status)}</span></td>
    </tr>`;
  }).join("");
}

async function runYuma() {
  const copier_stake_pct = parseFloat(document.getElementById("ym-copier").value) || 25;
  const commit_reveal_delay = parseInt(document.getElementById("ym-cr").value, 10) || 0;
  const liquid_alpha = document.getElementById("ym-la").value === "true";
  const kappa = parseFloat(document.getElementById("ym-kappa").value) || 0.5;
  if (useLocalApi) {
    const r = await fetch("/api/simulate-yuma", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ copier_stake_pct, commit_reveal_delay, liquid_alpha, kappa }) });
    renderYuma(await r.json());
  } else {
    renderYuma(clientSimulateYuma(copier_stake_pct, commit_reveal_delay, liquid_alpha, kappa));
  }
}

async function runBench() {
  const timeout_ms = parseFloat(document.getElementById("bn-timeout").value) || 450;
  if (useLocalApi) {
    const r = await fetch("/api/bench", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ timeout_ms }) });
    renderBench(await r.json());
  } else if (snapshot && snapshot.default_bench) {
    renderBench(snapshot.default_bench);
  }
}

async function loadNetwork(net) {
  currentNet = net;
  document.getElementById("btn-net-finney").classList.toggle("primary", net === "finney");
  document.getElementById("btn-net-testnet").classList.toggle("primary", net === "testnet");
  if (useLocalApi) {
    const r = await fetch(`/api/subnets?network=${net}`);
    if (r.ok) {
      const d = await r.json();
      renderSubnets(d.subnets || []);
      return;
    }
  }
  if (snapshot) {
    renderSubnets(net === "testnet" ? snapshot.testnet_subnets : snapshot.finney_subnets);
  }
}

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === `tab-${btn.dataset.tab}`));
  });
});

document.getElementById("btn-net-finney").addEventListener("click", () => loadNetwork("finney"));
document.getElementById("btn-net-testnet").addEventListener("click", () => loadNetwork("testnet"));
document.getElementById("amm-subnet").addEventListener("change", updateAmm);
document.getElementById("amm-trade").addEventListener("input", updateAmm);
document.getElementById("btn-run-yuma").addEventListener("click", runYuma);
document.getElementById("btn-run-bench").addEventListener("click", runBench);
document.getElementById("btn-refresh-live").addEventListener("click", () => loadNetwork(currentNet));

(async function boot() {
  const params = new URLSearchParams(window.location.search);
  const initTab = params.get("tab");
  if (initTab) {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === initTab));
    document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === `tab-${initTab}`));
  }

  try {
    const r = await fetch("live-snapshot.json", { cache: "no-store" });
    if (r.ok) snapshot = await r.json();
  } catch (_) {}

  const badge = document.getElementById("mode-badge");
  try {
    const h = await fetch("/api/health", { cache: "no-store" });
    if (h.ok) {
      const d = await h.json();
      if (d.status === "ok") {
        useLocalApi = true;
        badge.className = "pill live";
        badge.textContent = `● Live Subtensor RPC Proxy v${d.version}`;
      }
    }
  } catch (_) {}

  if (!useLocalApi) {
    badge.className = "pill cyan";
    badge.textContent = "● Live Finney/Testnet Snapshot (Static Mode)";
  }

  if (snapshot) {
    renderNetKpis(snapshot.finney_probe, snapshot.testnet_probe);
    renderSubnets(snapshot.finney_subnets);
    renderBench(snapshot.default_bench);
  }
  if (useLocalApi) {
    try {
      const [fp, tp] = await Promise.all([
        fetch("/api/probe?network=finney").then(r => r.json()),
        fetch("/api/probe?network=testnet").then(r => r.json())
      ]);
      if (fp.best_block && tp.best_block) renderNetKpis(fp, tp);
    } catch (_) {}
  }
  await runYuma();
})();
