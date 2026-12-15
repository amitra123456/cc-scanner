/* CC Scanner page logic. No build step, no libraries.
   `evaluate` and `rankRows` mirror site_job/daily_scan.py; `selfCheck` compares the two on every load. */
"use strict";
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ok = (n) => n != null && isFinite(n);
  const fmt = (n, d = 2) => (ok(n) ? Math.abs(Number(n)).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
  const num = (n, d = 2) => (ok(n) ? (n < 0 ? "−" : "") + fmt(n, d) : "–");
  const money = (n, d = 0) => (ok(n) ? (n < 0 ? "−$" : "$") + fmt(n, d) : "–");
  const sgn = (n, d) => { const z = Number(Math.abs(n).toFixed(d)) === 0; return z ? "" : n < 0 ? "−" : "+"; };
  const moneyS = (n, d = 0) => (ok(n) ? sgn(n, d) + "$" + fmt(n, d) : "–");
  const pct = (n, d = 1) => (ok(n) ? (n < 0 && sgn(n, d) ? "−" : "") + fmt(n, d) + "%" : "–");
  const pctS = (n, d = 1) => (ok(n) ? sgn(n, d) + fmt(n, d) + "%" : "–");
  const cls = (n) => (!ok(n) || n === 0 ? "" : n > 0 ? "pos" : "neg");
  const r2 = (x) => Number(x.toFixed(2));
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const fmtDate = (iso, year = false) => {
    if (!iso) return "–";
    const [y, m, d] = iso.split("-").map(Number);
    return MON[m - 1] + " " + d + (year ? ", " + y : "");
  };
  const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);

  const SECTOR_ETF_FALLBACK = {
    "Information Technology": "XLK", Financials: "XLF", Energy: "XLE", "Health Care": "XLV",
    Industrials: "XLI", "Consumer Discretionary": "XLY", "Communication Services": "XLC",
    "Consumer Staples": "XLP", Materials: "XLB", Utilities: "XLU", "Real Estate": "XLRE",
  };
  const sectorTicker = (sec) => {
    const sm = (DATA && DATA.sector_sentiment || {})[sec];
    return (sm && sm.etf) || SECTOR_ETF_FALLBACK[sec] || sec;
  };

  let DATA = null, PF = null, P = null, pfId = null, openRow = null, check = null, lastRows = [];
  const LS_KEY = "ccscanner.params.v5";
  const ORDER = { PASS_STRICT: 0, PASS_BROAD: 1, PASS: 2, NEAR_MISS: 3, SKIP: 4, NO_QUOTE: 5 };
  const isPass = (st) => ORDER[st] <= 2;
  const QUALITY = ["profitability", "cash flow", "debt", "growth", "analyst price target", "analyst rating"];

  function defaultFilters() {
    return { green_high_vol: false, top_sectors_only: false, top_sectors_n: 4 };
  }

  function defaultTargetDelta() {
    const o = DATA.strike_styles.find((x) => x.style === DATA.default_strike_style) || DATA.strike_styles[0];
    return o.delta;
  }

  /* ---------- optimal rules (exact mirror of daily_scan.evaluate) ---------- */
  function evaluate(s, target, filters) {
    if (!s.chain || !s.chain.length || !s.expiry) return null;
    const rules = DATA.rules, vix = DATA.vix, spot = s.spot, hv20 = s.hv20, dte = s.dte;
    let b = null;
    for (const [k, bid, ask, last, iv, oi, delta] of s.chain) {
      let mid = bid && ask ? (bid + ask) / 2 : 0;
      if (mid <= 0) mid = last || 0;
      if (mid > 0.1 && (iv == null || iv < 3.0) && delta != null) {
        const diff = Math.abs(delta - target);
        if (!b || diff < b.diff || (diff === b.diff && k < b.k)) b = { diff, k, bid, ask, mid, iv, oi, delta };
      }
    }
    if (!b) return null;
    const { k, bid, ask, mid, iv, oi, delta } = b;
    const ivPct = iv != null ? iv * 100 : hv20;
    const spread = mid > 0 && ask >= bid && bid > 0 ? ((ask - bid) / mid) * 100 : 99.0;
    const comm = rules.commission_per_contract;
    const hasDiv = !!(s.ex_div && s.as_of < s.ex_div && s.ex_div < s.expiry && (s.div || 0) > 0);
    const div = hasDiv ? s.div : 0;
    const netInv = (spot - mid) * 100 + comm;
    const profit = mid * 100 - comm + div * 100 + (k - spot) * 100;
    const ret = (profit / netInv) * 100;
    const aroi = (ret * 365) / dte;
    const ev = delta * aroi;
    const yldVol = hv20 > 0 ? ev / hv20 : 0;

    const earnKnown = !!s.next_earnings;
    const pegApplies = (rules.peg_sectors || []).includes(s.sector);
    const pegOk = pegApplies ? (ok(s.peg) && s.peg > 0 && s.peg <= rules.max_peg) : true;
    const ss = DATA.sector_sentiment || {};
    const hasSecData = Object.keys(ss).length > 0;
    const sm = ss[s.sector];
    const topOn = filters ? !!filters.top_sectors_only : !!rules.lead_sectors_only;
    const topN = filters ? (Number(filters.top_sectors_n) || 4) : (rules.max_sector_rs_rank || 4);
    const leadOk = (topOn && hasSecData) ? (!!sm && sm.rs_rank <= topN) : true;
    const noLwOk = (rules.skip_lone_wolf_dips && hasSecData) ? (!sm || sm.trend !== "Bullish") : true;
    const g = {
      earnings: earnKnown && s.next_earnings > s.expiry,
      liquidity: oi >= rules.min_open_interest && spread <= rules.max_spread_pct,
      iv: ivPct >= rules.min_iv_pct && ivPct > vix,
      quality: s.fund6 >= rules.min_quality,
      peg: pegOk,
      vol: ok(hv20) && hv20 < rules.max_hv20,
      sector: leadOk && noLwOk,
    };
    const strict = ok(s.rsi14) && s.rsi14 < rules.strict_rsi;
    const broad = !!s.below_ema50 && ok(s.rsi14) && s.rsi14 < rules.broad_rsi;
    const base = g.earnings && g.liquidity && g.iv && g.vol && g.quality && g.peg && g.sector;
    const failed = Object.keys(g).filter((x) => !g[x]);
    let status;
    if (base && strict) status = "PASS_STRICT";
    else if (base && broad) status = "PASS_BROAD";
    else if (g.vol && (strict || broad)) status = "NEAR_MISS";
    else status = "SKIP";
    if (!(strict || broad)) failed.push("pullback");
    return {
      s, t: s.t, sector: s.sector, status, strike: k, bid, ask, mid: r2(mid), iv: ivPct, oi, delta, spread, ret, aroi, ev,
      yld_vol: r2(yldVol), cushion: (mid / spot) * 100, mny: (k / spot - 1) * 100, hasDiv, div, netInv, profit,
      breakeven: spot - mid - div, gates: g, strict, broad, failed, leadOk, noLwOk,
    };
  }

  function rankRows(rows) {
    rows = rows.slice().sort((a, b) => ORDER[a.status] - ORDER[b.status] || b.yld_vol - a.yld_vol);
    const seen = {};
    rows.forEach((r, i) => { seen[r.sector] = (seen[r.sector] || 0) + 1; r.rank = i + 1; r.sec_rank = seen[r.sector]; });
    return rows;
  }

  function selfCheck() {
    const tgt = defaultTargetDelta();
    const mine = rankRows(DATA.stocks.map((s) => evaluate(s, tgt, null)).filter(Boolean)).filter((r) => isPass(r.status));
    const ref = DATA.default_picks || [];
    const diffs = [];
    if (mine.length !== ref.length) diffs.push(`count ${mine.length} vs ${ref.length}`);
    ref.forEach((x, i) => {
      const m = mine[i];
      if (!m) return;
      if (m.t !== x.t || m.status !== x.status || m.rank !== x.rank || m.sec_rank !== x.sec_rank || m.strike !== x.strike ||
          Math.abs(m.mid - x.mid) > 0.011 || Math.abs(m.yld_vol - x.yld_vol) > 0.011) {
        diffs.push(`${x.t}: page ${m.t} ${m.status} ${m.strike} ${m.mid} ${m.yld_vol}`);
      }
    });
    if (diffs.length) console.warn("CC Scanner self-check: page and scan disagree", diffs);
    return { ok: diffs.length === 0, n: ref.length, diffs };
  }

  /* ---------- compact regime card + ranked sector boxes ---------- */
  function renderHeader() {
    const stale = daysBetween(DATA.as_of, new Date().toISOString().slice(0, 10)) > 4;
    $("asof").innerHTML = `Prices as of the close on <strong>${esc(fmtDate(DATA.as_of, true))}</strong><br>` +
      `updated ${esc(DATA.generated_utc)} UTC${stale ? ' · <span class="neg">this data is more than 4 days old</span>' : ""}`;
    const g = DATA.gauge, t = g.telemetry || {}, tgt = defaultTargetDelta();
    $("regimeName").textContent = g.regime;
    $("gaugeScore").textContent = `${fmt(g.score, 2)} / 6`;
    let lo = 0;
    $("gaugeTrack").innerHTML = DATA.regime_bands.map((b) => {
      const hi = Math.min(b.below, 6), on = b.name === g.regime;
      const h = `<span title="${esc(b.name)}: ${fmt(lo, 2)} to ${fmt(hi, 2)}" style="flex:${hi - lo} 0 0;background:${on ? "var(--accent)" : "var(--line-strong)"}"></span>`;
      lo = hi;
      return h;
    }).join("");
    $("gaugeMarker").style.left = Math.max(0, Math.min(100, (g.score / 6) * 100)) + "%";
    const vs = (px, avg) => (ok(px) && ok(avg) ? pctS((px / avg - 1) * 100, 1) : "–");
    const facts = [
      ["Target Δ", fmt(tgt, 2)],
      ["VIX", num(DATA.vix, 2)],
      ["3M T-bill", pct(DATA.tbill_rate_pct, 2)],
      ["SPY vs 100/200d", `${vs(t.SPY, t.SPY_EMA100)} / ${vs(t.SPY, t.SPY_EMA200)}`],
      ["QQQ vs 100/200d", `${vs(t.QQQ, t.QQQ_EMA100)} / ${vs(t.QQQ, t.QQQ_EMA200)}`],
    ];
    $("regimeFacts").innerHTML = facts.map(([k, v]) => `<div class="fact"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join("");
    renderSectorStrip();
  }

  function renderSectorStrip() {
    const ss = DATA.sector_sentiment || {};
    const list = Object.entries(ss)
      .map(([sec, m]) => Object.assign({ sec }, m))
      .sort((a, b) => (a.rs_rank || 99) - (b.rs_rank || 99));
    if (!list.length) {
      $("sectorStrip").innerHTML = '<div class="muted small">Sector rankings unavailable.</div>';
      return;
    }
    const topOn = P && P.top_sectors_only;
    const topN = P ? Number(P.top_sectors_n) || 4 : 4;
    $("sectorStrip").innerHTML = list.map((m) => {
      const trCls = m.trend === "Bullish" ? "t-bull" : m.trend === "Pullback" ? "t-pull" : "t-neut";
      const boxCls = topOn ? (m.rs_rank <= topN ? " hl" : " dim") : "";
      const tip = `${m.sec} (${m.etf}): #${m.rs_rank} of 11 · 3M RS ${pctS(m.rs_3m, 1)} vs SPY · Trend: ${m.trend}`;
      return `<div class="sec-box${boxCls}" title="${esc(tip)}">` +
        `<div class="sec-box-top"><span class="sec-rank">#${m.rs_rank}</span><span class="sec-etf">${esc(m.etf)}</span></div>` +
        `<div class="sec-rs ${cls(m.rs_3m)}">${esc(pctS(m.rs_3m, 1))}</div>` +
        `<span class="sec-tr ${trCls}">${esc(m.trend)}</span>` +
      `</div>`;
    }).join("");
  }

  /* ---------- screener ---------- */
  function renderControls() {
    $("pGreenVol").checked = !!P.green_high_vol;
    $("pTopSec").checked = !!P.top_sectors_only;
    $("pTopSecN").value = String(P.top_sectors_n || 4);
    renderSectorStrip();
  }

  function compute() {
    const tgt = defaultTargetDelta();
    const pool = DATA.stocks.filter((s) => {
      if (P.green_high_vol) {
        const ghv = typeof s.green_high_vol === "boolean"
          ? s.green_high_vol
          : (ok(s.chg_1d) && s.chg_1d > 0 && ok(s.vol_ratio_3d) && s.vol_ratio_3d > 1.0);
        if (!ghv) return false;
      }
      return true;
    });
    const rows = [];
    pool.forEach((s) => {
      const r = evaluate(s, tgt, P);
      if (r && isPass(r.status)) rows.push(r);
    });
    return { tgt, pool, ranked: rankRows(rows) };
  }

  const COLS = [
    ["#", "Overall rank"],
    ["Stock", "Click ticker for chart; click row for gates", "l"],
    ["Sector", "Sector ETF ticker and rank", "l"],
    ["Price", "Last close and 1-day change"],
    ["RSI / Vol", "14-day RSI and 20-day realised volatility"],
    ["Strike", "Call strike and distance from spot"],
    ["Expiry", "Expiration date and days to expiry", "l"],
    ["Premium", "Midpoint of bid/ask and option delta"],
    ["If called", "Stock closes above strike: assigned at strike (% return & annualised)"],
    ["If closes\nat strike", "Stock closes at strike: option expires worthless, keep shares + full premium"],
    ["Worst case", "Max loss per contract (100 shares less premium), downside cushion & breakeven"],
  ];
  const sub = (t) => `<span class="sub2">${esc(t)}</span>`;
  const vsPrice = (m) => (Math.abs(m) < 0.05 ? "at price" : `${fmt(m, 1)}% ${m < 0 ? "below" : "above"}`);

  function rowHtml(r) {
    const s = r.s;
    const etf = sectorTicker(s.sector);
    const sm = (DATA.sector_sentiment || {})[s.sector];
    const secTip = sm ? `${s.sector} (${etf}) · #${sm.rs_rank}/11 · ${sm.trend}` : s.sector;
    return `<tr class="row" tabindex="0" data-t="${esc(s.t)}">` +
      `<td>${r.rank || "–"}</td>` +
      `<td class="l"><button type="button" class="tk-btn" data-chart="${esc(s.t)}" title="Open price & MA chart for ${esc(s.t)}">${esc(s.t)}</button>` +
        `<span class="nm2" title="${esc(s.name)}">${esc(s.name)}</span></td>` +
      `<td class="l" title="${esc(secTip)}"><strong>${esc(etf)}</strong>${sm ? sub("#" + sm.rs_rank + " · " + sm.trend) : ""}</td>` +
      `<td>${money(s.spot, 2)}${ok(s.chg_1d) ? `<span class="sub2 ${cls(s.chg_1d)}">${esc(pctS(s.chg_1d, 2))}</span>` : ""}</td>` +
      `<td>RSI ${num(s.rsi14, 0)}${sub("HV " + pct(s.hv20, 0))}</td>` +
      `<td>${money(r.strike, 2)}${sub(vsPrice(r.mny))}</td>` +
      `<td class="l">${esc(fmtDate(s.expiry))}${sub(s.dte + "d")}</td>` +
      `<td>${money(r.mid, 2)}${sub("Δ " + fmt(r.delta, 2))}</td>` +
      `<td class="pos"><strong>${pctS(r.ret, 2)}</strong>${sub(pct(r.aroi, 0) + " ann")}</td>` +
      `<td class="pos"><strong>${moneyS(r.profit, 0)}</strong>${sub("keep shares · " + pctS(r.ret, 2))}</td>` +
      `<td class="neg"><strong>${money(-r.netInv, 0)}</strong>${sub(pct(r.cushion, 1) + " cushion · BE " + money(r.breakeven, 2))}</td>` +
    `</tr>`;
  }

  function detailHtml(r) {
    const s = r.s, R = DATA.rules, g = r.gates;
    const missing = (s.fund_flags || "").split("").map((c, i) => (c === "-" ? QUALITY[i] : null)).filter(Boolean);
    const sm = (DATA.sector_sentiment || {})[s.sector];
    const etf = sectorTicker(s.sector);
    const pegApplies = (R.peg_sectors || []).includes(s.sector);
    const pullPass = r.strict || r.broad;
    const pullKind = r.strict ? "Strict" : r.broad ? "Broad" : "None";
    const secRule = [
      R.skip_lone_wolf_dips ? "Sector trend != Bullish (skip lone-wolf)" : null,
      P.top_sectors_only ? `Top ${P.top_sectors_n} of 11 by 3M RS` : null,
    ].filter(Boolean).join(" & ") || "Any sector";

    const gateRows = [
      ["Pullback", pullPass, false,
        `${pullKind} · RSI(14) ${num(s.rsi14, 1)}, Spot ${s.below_ema50 ? "<" : ">="} EMA50 (${money(s.ema50, 2)})`,
        `RSI < ${R.strict_rsi} (strict) OR Spot < EMA50 & RSI < ${R.broad_rsi} (broad)`],
      ["Stock Volatility", g.vol, false,
        `HV20 ${pct(s.hv20, 1)}`,
        `HV20 < ${R.max_hv20}%`],
      ["Sector Sentiment", g.sector, false,
        sm ? `${etf} #${sm.rs_rank}/11 (${pctS(sm.rs_3m, 1)} 3M RS vs SPY, ${sm.trend})` : "–",
        secRule],
      ["Earnings", g.earnings, false,
        s.next_earnings ? `Next: ${fmtDate(s.next_earnings, true)} (Expiry: ${fmtDate(s.expiry, true)})` : "Next earnings date unknown",
        "No earnings on or before expiry"],
      ["Option Liquidity", g.liquidity, false,
        `OI ${fmt(r.oi, 0)} · Spread ${pct(r.spread, 1)} (${money(r.bid, 2)} / ${money(r.ask, 2)})`,
        `OI >= ${R.min_open_interest} & Spread <= ${R.max_spread_pct}%`],
      ["Option IV", g.iv, false,
        `IV ${pct(r.iv, 1)} (VIX ${num(DATA.vix, 1)})`,
        `IV >= ${R.min_iv_pct}% & IV > VIX`],
      ["Fundamental Quality", g.quality, false,
        `${s.fund6} / 6${missing.length ? " (misses: " + missing.join(", ") + ")" : " (all 6 passed)"}`,
        `>= ${R.min_quality} of 6 checks`],
      ["PEG Ratio", g.peg, !pegApplies,
        pegApplies ? `PEG ${num(s.peg, 2)}` : `Not applied (${s.sector})`,
        pegApplies ? `0 < PEG <= ${num(R.max_peg, 1)} (Tech & Growth only)` : "N/A for non-growth sectors"],
    ];

    const trs = gateRows.map(([name, pass, na, val, req]) => {
      const bCls = na ? "b-plain" : pass ? "b-good" : "b-bad";
      const bTxt = na ? "N/A" : pass ? "PASS" : "FAIL";
      return `<tr><td class="g-name">${esc(name)}</td><td class="g-res"><span class="badge ${bCls}">${bTxt}</span></td>` +
        `<td class="g-val">${esc(val)}</td><td class="g-req">${esc(req)}</td></tr>`;
    }).join("");

    const facts = [
      ["Bid / Ask", `${money(r.bid, 2)} / ${money(r.ask, 2)}`],
      ["Breakeven", money(r.breakeven, 2)],
      ["1d / 1m", `${pctS(s.chg_1d, 2)} / ${pctS(s.chg_1m, 1)}`],
      ["Vol vs 3d avg", ok(s.vol_ratio_3d) ? `${fmt(s.vol_ratio_3d, 2)}x` : "–"],
      ["Dividend", r.hasDiv ? `${money(r.div, 2)} (ex ${fmtDate(s.ex_div)})` : "none"],
      ["Analyst upside", pctS(s.upside, 1)],
      ["Fwd P/E", num(s.fwd_pe, 1)],
    ];

    return `<tr class="detail"><td colspan="${COLS.length}"><div class="detail-inner">` +
      `<table class="gates-table"><thead><tr><th>Gate</th><th>Result</th><th>Current Value</th><th>Optimal Rule</th></tr></thead>` +
      `<tbody>${trs}</tbody></table>` +
      `<div class="detail-facts">${facts.map(([k, v]) => `<span>${esc(k)}: <b>${esc(v)}</b></span>`).join("")}</div>` +
    `</div></td></tr>`;
  }

  function renderScreener() {
    const { tgt, ranked } = compute();
    lastRows = ranked;
    const nPass = ranked.length;
    $("resultTitle").textContent = "Today's Recommendations";
    const filterTags = [
      P.green_high_vol ? "Green + high vol" : null,
      P.top_sectors_only ? `Top ${P.top_sectors_n} sectors` : null,
    ].filter(Boolean);
    $("resultNote").textContent = `${nPass} ${nPass === 1 ? "stock passes" : "stocks pass"} · Target Δ ${fmt(tgt, 2)} · 200-stock universe` +
      (filterTags.length ? ` · ${filterTags.join(" · ")}` : "");
    const head = `<thead><tr>${COLS.map(([h, tip, c]) => `<th${c ? ' class="' + c + '"' : ""}${tip ? ' title="' + esc(tip) + '"' : ""}>${esc(h).split("\n").join("<br>")}</th>`).join("")}</tr></thead>`;
    let body = "";
    if (!ranked.length) {
      const why = filterTags.length
        ? "No stocks pass today's optimal rules with the active filters. Try unchecking a filter above."
        : "No stocks pass all optimal rules today.";
      body = `<tr><td colspan="${COLS.length}" class="empty">${esc(why)}</td></tr>`;
    } else {
      body = ranked.map((r) => rowHtml(r) + (openRow === r.t ? detailHtml(r) : "")).join("");
    }
    $("picks").innerHTML = head + `<tbody>${body}</tbody>`;
  }

  /* ---------- stock price + strike + MAs chart modal ---------- */
  function openChartModal(r) {
    const s = r.s, ch = s.chart;
    const etf = sectorTicker(s.sector);
    $("chartModalTitle").textContent = `${s.t} — ${s.name} (${etf})`;
    $("chartModalSub").textContent = `Spot ${money(s.spot, 2)} (${pctS(s.chg_1d, 2)}) · Strike ${money(r.strike, 2)} (${fmtDate(s.expiry)}, Δ ${fmt(r.delta, 2)}) · Breakeven ${money(r.breakeven, 2)}`;
    const el = $("stockChart");
    if (!ch || !ch.c || ch.c.length < 2) {
      el.innerHTML = '<div class="empty">Chart history is not available for this stock yet.</div>';
      $("chartModal").hidden = false;
      return;
    }
    const dates = ch.d || [], opens = ch.o || [], highs = ch.h || [], lows = ch.l || [], closes = ch.c || [];
    const e20 = ch.e20 || [], e50 = ch.e50 || [], e200 = ch.e200 || [];
    const hasOhlc = opens.length === closes.length && highs.length === closes.length && lows.length === closes.length;
    const n = closes.length;
    const vals = closes.concat(hasOhlc ? highs.concat(lows) : [], e20, e50, e200, [s.spot, r.strike, r.breakeven]).filter(ok);
    let lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    const pad = Math.max((hi - lo) * 0.08, 0.5);
    lo -= pad; hi += pad;
    const span = hi - lo;
    const step = [0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500].find((x) => span / x <= 6) || 1000;
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;

    const W = 860, H = 360, L = 58, R = 104, T = 14, B = 30;
    const plotW = W - L - R;
    const x = (i) => L + (plotW * (i + 0.5)) / n;
    const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
    const path = (arr) => arr.map((v, i) => (ok(v) ? `${i && ok(arr[i - 1]) ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}` : "")).join("");

    let grid = "";
    for (let v = lo; v <= hi + 1e-9; v += step) {
      grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" stroke-width="1"/>` +
        `<text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11.5" fill="var(--text-3)">$${fmt(v, step < 1 ? 1 : 0)}</text>`;
    }
    const xTicks = [0, Math.floor((n - 1) / 3), Math.floor((2 * (n - 1)) / 3), n - 1].filter((v, i, a) => a.indexOf(v) === i);
    const xl = xTicks.map((i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}" font-size="11.5" fill="var(--text-3)">${esc(fmtDate(dates[i]))}</text>`).join("");

    // Right-axis price markers (Current, Strike, Breakeven) with vertical anti-overlap
    const markers = [
      { v: r.strike, lbl: `Strike ${money(r.strike, 2)}`, color: "var(--strike)", dash: "6,4", w: 1.8 },
      { v: s.spot, lbl: `Now ${money(s.spot, 2)}`, color: "var(--series-1)", dash: "2,3", w: 1.5 },
      { v: r.breakeven, lbl: `BE ${money(r.breakeven, 2)}`, color: "var(--bad)", dash: "3,4", w: 1.2 },
    ].filter((m) => ok(m.v)).sort((a, b) => y(a.v) - y(b.v));
    markers.forEach((m) => { m.ly = y(m.v); });
    for (let i = 1; i < markers.length; i++) {
      if (markers[i].ly - markers[i - 1].ly < 18) markers[i].ly = markers[i - 1].ly + 18;
    }

    const hLines = markers.map((m) =>
      `<line x1="${L}" x2="${W - R}" y1="${y(m.v)}" y2="${y(m.v)}" stroke="${m.color}" stroke-width="${m.w}" stroke-dasharray="${m.dash}"/>` +
      `<text x="${W - R + 7}" y="${m.ly + 4}" font-size="11.5" font-weight="650" fill="${m.color}">${esc(m.lbl)}</text>`
    ).join("");

    // Candlesticks (or fallback line if OHLC missing)
    let priceLayer = "";
    if (hasOhlc) {
      const cw = Math.max(2, Math.min(8, (plotW / n) * 0.68));
      const parts = [];
      for (let i = 0; i < n; i++) {
        const o = opens[i], h = highs[i], l = lows[i], c = closes[i];
        if (!ok(o) || !ok(h) || !ok(l) || !ok(c)) continue;
        const cx = x(i);
        const up = c >= o;
        const col = up ? "var(--good)" : "var(--bad)";
        const top = y(Math.max(o, c)), bot = y(Math.min(o, c));
        const bh = Math.max(1.2, bot - top);
        parts.push(
          `<line x1="${cx.toFixed(1)}" x2="${cx.toFixed(1)}" y1="${y(h).toFixed(1)}" y2="${y(l).toFixed(1)}" stroke="${col}" stroke-width="1.2"/>` +
          `<rect x="${(cx - cw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${cw.toFixed(1)}" height="${bh.toFixed(1)}" fill="${col}" rx="0.6"/>`
        );
      }
      priceLayer = parts.join("");
    } else {
      priceLayer = `<path d="${path(closes)}" fill="none" stroke="var(--series-1)" stroke-width="2.2" stroke-linejoin="round"/>`;
    }

    const lastE20 = e20[n - 1], lastE50 = e50[n - 1], lastE200 = e200[n - 1];
    el.innerHTML =
      `<div class="legend">` +
        `<span><i style="background:var(--good)"></i>Up / <i style="background:var(--bad);margin-left:4px"></i>Down (${money(s.spot, 2)})</span>` +
        `<span><i style="background:var(--ema20)"></i>EMA 20 (${money(lastE20, 2)})</span>` +
        `<span><i style="background:var(--ema50)"></i>EMA 50 (${money(lastE50, 2)})</span>` +
        `<span><i style="background:var(--ema200)"></i>EMA 200 (${money(lastE200, 2)})</span>` +
        `<span><i class="dash" style="border-color:var(--strike)"></i>Strike (${money(r.strike, 2)})</span>` +
        `<span><i class="dash" style="border-color:var(--bad)"></i>Breakeven (${money(r.breakeven, 2)})</span>` +
      `</div>` +
      `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(s.t)} 90-day candlestick chart with moving averages and strike">` +
        `${grid}${xl}${hLines}${priceLayer}` +
        `<path d="${path(e200)}" fill="none" stroke="var(--ema200)" stroke-width="1.6" stroke-linejoin="round"/>` +
        `<path d="${path(e50)}" fill="none" stroke="var(--ema50)" stroke-width="1.6" stroke-linejoin="round"/>` +
        `<path d="${path(e20)}" fill="none" stroke="var(--ema20)" stroke-width="1.5" stroke-linejoin="round"/>` +
        `<g id="sHov" visibility="hidden"><line id="sHovL" y1="${T}" y2="${H - B}" stroke="var(--line-strong)" stroke-dasharray="3,3"/>` +
        `<circle id="sHovC" r="3.5" fill="var(--series-1)" stroke="var(--surface)" stroke-width="1.5"/></g>` +
        `<rect id="sHit" x="${L}" y="${T}" width="${plotW}" height="${H - T - B}" fill="transparent"/>` +
      `</svg>`;

    const svg = el.querySelector("svg"), hov = svg.querySelector("#sHov"), tip = $("tip");
    const move = (ev) => {
      const box = svg.getBoundingClientRect(), px = ((ev.clientX - box.left) / box.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.floor(((px - L) / plotW) * n)));
      hov.setAttribute("visibility", "visible");
      svg.querySelector("#sHovL").setAttribute("x1", x(i)); svg.querySelector("#sHovL").setAttribute("x2", x(i));
      svg.querySelector("#sHovC").setAttribute("cx", x(i)); svg.querySelector("#sHovC").setAttribute("cy", y(closes[i]));
      const ohlcRow = hasOhlc
        ? `<div>O: <b>${money(opens[i], 2)}</b> · H: <b>${money(highs[i], 2)}</b> · L: <b>${money(lows[i], 2)}</b> · C: <b>${money(closes[i], 2)}</b></div>`
        : `<div>Close: <b>${money(closes[i], 2)}</b></div>`;
      tip.innerHTML = `<div class="t">${esc(fmtDate(dates[i], true))}</div>` +
        ohlcRow +
        `<div>EMA 20: <b>${money(e20[i], 2)}</b> · EMA 50: <b>${money(e50[i], 2)}</b> · EMA 200: <b>${money(e200[i], 2)}</b></div>`;
      tip.hidden = false;
      const tw = tip.offsetWidth, left = ev.clientX + 14 + tw > window.innerWidth ? ev.clientX - tw - 14 : ev.clientX + 14;
      tip.style.left = left + "px"; tip.style.top = ev.clientY + 14 + "px";
    };
    svg.querySelector("#sHit").addEventListener("mousemove", move);
    svg.querySelector("#sHit").addEventListener("mouseleave", () => { hov.setAttribute("visibility", "hidden"); tip.hidden = true; });
    $("chartModal").hidden = false;
  }

  function closeChartModal() {
    $("chartModal").hidden = true;
    $("tip").hidden = true;
  }

  /* ---------- rules text (used on About tab) ---------- */
  function defaultRulesText() {
    const r = DATA.rules, tgt = defaultTargetDelta();
    return [
      ["Stocks", `${DATA.universe_size} large U.S. stocks with active options, across ${DATA.sectors.length} S&P sectors.`],
      ["Expiry", `The listed expiry closest to ${r.target_dte} days away, between ${r.min_dte} and ${r.max_dte} days.`],
      ["Strike", `The call whose delta is closest to ${fmt(tgt, 2)} (today's target for a ${DATA.gauge.regime} market).`],
      ["Earnings", "No earnings report on or before expiry. A stock whose next earnings date is unknown does not pass."],
      ["Liquidity", `At the chosen strike, open interest of at least ${r.min_open_interest} contracts and a bid/ask spread of at most ${r.max_spread_pct}% of the premium.`],
      ["Option volatility", `Implied volatility of at least ${r.min_iv_pct}%, and above the VIX (${num(DATA.vix, 2)} today).`],
      ["Quality", `At least ${r.min_quality} of 6 checks: profitability, cash flow, debt, growth, an analyst price target at least 10% above the price, and an analyst rating of buy or better.`],
      ["PEG (Tech & Growth only)", `Positive PEG of at most ${num(r.max_peg, 1)} for ${(r.peg_sectors || []).join(", ")}. Not used for other sectors.`],
      ["Stock volatility", `20-day volatility below ${r.max_hv20}%.`],
      ["Sector sentiment", "Skip lone-wolf dips where the sector ETF is extended above both its 50- and 200-day EMAs. Optionally restrict to the top 1–6 sectors by 3-month RS vs SPY."],
      ["Pullback", `Strict: 14-day RSI below ${r.strict_rsi}. Broad: price below its 50-day EMA and RSI below ${r.broad_rsi}. Either one passes.`],
      ["Costs", `A commission of $${r.commission_per_contract} per contract is taken off the returns shown.`],
    ];
  }

  /* ---------- paper portfolios ---------- */
  const curPf = () => PF.portfolios.find((p) => p.id === pfId) || PF.portfolios[0];
  const tiles = (el, list) => { el.innerHTML = list.map(([k, v, s, c]) => `<div class="tile"><div class="k">${esc(k)}</div><div class="v ${c || ""}">${esc(v)}</div><div class="s">${esc(s || "")}</div></div>`).join(""); };
  const table = (el, cols, rowsHtml, emptyMsg) => {
    el.innerHTML = `<thead><tr>${cols.map(([h, c, tip]) => `<th${c ? ' class="l"' : ""}${tip ? ' title="' + esc(tip) + '"' : ""}>${esc(h)}</th>`).join("")}</tr></thead><tbody>` +
      (rowsHtml.length ? rowsHtml.join("") : `<tr><td colspan="${cols.length}" class="empty">${esc(emptyMsg)}</td></tr>`) + "</tbody>";
  };
  const stockCell = (p, under) => `<td class="l"><span class="tk">${esc(p.t)}</span><span class="nm2" title="${esc(p.name)}">${esc(p.name)}</span></td>` +
    `<td class="l">${esc(sectorTicker(p.sector))}${under ? sub(under) : ""}</td>`;
  const pull = (p) => (p.entry_status === "PASS_STRICT" ? "strict pullback" : "broad pullback");

  function renderPortfolio() {
    if (!PF || !PF.portfolios || !PF.portfolios.length) return;
    const pf = curPf(), s = pf.summary;
    ["pfSelect", "pfSelect2"].forEach((id) => {
      $(id).innerHTML = PF.portfolios.map((p) => `<option value="${esc(p.id)}"${p.id === pf.id ? " selected" : ""}>${esc(p.name)}</option>`).join("");
    });
    $("pfDesc").textContent = `${pf.description} Paper money: started ${fmtDate(pf.start_date, true)} with ${money(pf.start_cash)}.`;
    tiles($("openTiles"), [
      ["Portfolio value", money(s.equity), `as of ${fmtDate(pf.last_date, true)}`],
      ["Return since start", pctS(s.return_pct, 2), `S&P 500 over the same days: ${pctS(s.spy_return_pct, 2)}`, cls(s.return_pct)],
      ["Invested", pct(s.invested_pct, 0), `${money(s.cash)} in cash`],
      ["Open trades", String(s.n_open), `of ${pf.config.max_positions} slots`],
      ["Open profit / loss", moneyS(s.open_pnl), "marked at the last close", cls(s.open_pnl)],
    ]);
    table($("openTable"), [["Stock", 1], ["Sector", 1, "Sector ETF and rank on entry day"], ["Opened", 1],
      ["Bought at", 0, "Share price paid, and the price now"], ["Call", 1, "The call that was sold: strike and expiry"],
      ["Call sold at", 0, "Price received per share, and what the call costs now"], ["Breakeven"], ["Value", 0, "Shares less the call, at the last close"],
      ["Profit / loss"], ["Most it can make", 0, "Profit if the shares are called away at expiry"]],
      pf.open.map((p) => `<tr>${stockCell(p, "#" + p.entry_rank + " at entry, " + pull(p))}` +
        `<td class="l">${esc(fmtDate(p.entry_date))}${sub(fmt(p.shares, 0) + " shares")}</td>` +
        `<td>${money(p.entry_spot, 2)}${sub("now " + money(p.spot_now, 2))}</td>` +
        `<td class="l">${money(p.strike, 2)} call${sub(fmtDate(p.expiry) + ", " + p.days_left + (p.days_left === 1 ? " day left" : " days left"))}</td>` +
        `<td>${money(p.premium, 2)}${sub("now " + money(p.call_now, 2))}</td><td>${money(p.breakeven, 2)}</td><td>${money(p.value)}</td>` +
        `<td class="${cls(p.pnl)}">${moneyS(p.pnl)}${sub(pctS(p.pnl_pct, 2))}</td><td>${money(p.max_profit)}</td></tr>`),
      "No open paper trades. New ones open when a stock passes the default rules.");
    const log = (pf.log || []).slice(-10).reverse();
    $("activity").innerHTML = log.length ? log.map((d) => `<div class="day"><div class="d">${esc(fmtDate(d.date, true))}</div><ul>${d.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>`).join("")
      : '<div class="empty">No activity yet.</div>';

    tiles($("histTiles"), [
      ["Return since start", pctS(s.return_pct, 2), `S&P 500: ${pctS(s.spy_return_pct, 2)}`, cls(s.return_pct)],
      ["Closed trades", String(s.n_closed), s.n_closed ? `${pct(s.win_rate_pct, 0)} made money` : "none yet"],
      ["Average return per trade", s.n_closed ? pctS(s.avg_trade_ret_pct, 2) : "–", "closed trades only"],
      ["Realised profit / loss", moneyS(s.realized_pnl), "closed trades only", cls(s.realized_pnl)],
      ["Largest fall from a peak", pct(s.max_drawdown_pct, 2), "on daily closes"],
      ["Days tracked", String(s.days), `since ${fmtDate(pf.start_date, true)}`],
    ]);
    const nextExp = pf.open.map((p) => p.expiry).sort()[0];
    table($("closedTable"), [["Stock", 1], ["Sector", 1], ["Held", 1], ["Shares"], ["Bought at", 0, "Share price paid, and the closing price on the expiry day"],
      ["Call", 1, "The call that was sold: strike, and the price received per share"], ["Result", 1], ["Profit / loss"],
      ["Stock alone", 0, "What the shares alone returned over the same days"]],
      pf.closed.slice().reverse().map((p) => `<tr>${stockCell(p, pull(p))}` +
        `<td class="l">${esc(fmtDate(p.entry_date, true))}${sub("to " + fmtDate(p.exit_date, true))}</td><td>${fmt(p.shares, 0)}</td>` +
        `<td>${money(p.entry_spot, 2)}${sub("ended at " + money(p.exit_spot, 2))}</td>` +
        `<td class="l">${money(p.strike, 2)} call${sub("sold at " + money(p.premium, 2))}</td>` +
        `<td class="l">${esc(p.result)}</td><td class="${cls(p.pnl)}">${moneyS(p.pnl)}${sub(pctS(p.ret_pct, 2))}</td>` +
        `<td class="${cls(p.stock_ret_pct)}">${pctS(p.stock_ret_pct, 2)}</td></tr>`),
      nextExp ? `No closed trades yet. The first open trades expire on ${fmtDate(nextExp, true)}.` : "No closed trades yet.");
    renderChart(pf);
  }

  /* ---------- equity chart: portfolio vs S&P 500 ---------- */
  function renderChart(pf) {
    const el = $("equityChart"), eq = pf.equity || [];
    if (eq.length < 2) { el.innerHTML = '<div class="empty">The chart appears once there are two days of history.</div>'; return; }
    const a = eq.map((e) => (e.equity / pf.start_cash - 1) * 100), b = eq.map((e) => (ok(e.spy) ? (e.spy - 1) * 100 : null));
    const all = a.concat(b.filter(ok), [0]);
    let lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    const span = Math.max(hi - lo, 0.5), step = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50].find((x) => span / x <= 6) || 100;
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    const W = 900, H = 300, L = 48, R = 96, T = 12, B = 28, n = eq.length;
    const x = (i) => L + ((W - L - R) * i) / (n - 1), y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
    const path = (arr) => arr.map((v, i) => (ok(v) ? `${i && ok(arr[i - 1]) ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}` : "")).join("");
    let grid = "";
    for (let v = lo; v <= hi + 1e-9; v += step) {
      grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" stroke-width="${Math.abs(v) < 1e-9 ? 1.5 : 1}"/>` +
        `<text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="12" fill="var(--text-3)">${pctS(v, step < 1 ? 1 : 0)}</text>`;
    }
    const ticks = [0, Math.floor((n - 1) / 2), n - 1].filter((v, i, arr) => arr.indexOf(v) === i);
    const xl = ticks.map((i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}" font-size="12" fill="var(--text-3)">${esc(fmtDate(eq[i].date, true))}</text>`).join("");
    const la = a[n - 1], lbI = b.map(ok).lastIndexOf(true), lb = lbI >= 0 ? b[lbI] : null;
    let ya = y(la), yb = ok(lb) ? y(lb) : null;
    if (yb != null && Math.abs(ya - yb) < 16) { const m = (ya + yb) / 2, up = ya <= yb; ya = m + (up ? -8 : 8); yb = m + (up ? 8 : -8); }
    el.innerHTML = `<div class="legend"><span><i style="background:var(--series-1)"></i>${esc(pf.name)} (paper)</span><span><i style="background:var(--series-2)"></i>S&amp;P 500 with dividends</span></div>` +
      `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Percent change since the start: ${esc(pf.name)} ${pctS(la, 2)}, S&P 500 ${pctS(lb, 2)}">${grid}${xl}` +
      `<path d="${path(b)}" fill="none" stroke="var(--series-2)" stroke-width="2" stroke-linejoin="round"/>` +
      `<path d="${path(a)}" fill="none" stroke="var(--series-1)" stroke-width="2.5" stroke-linejoin="round"/>` +
      `<text x="${W - R + 8}" y="${ya + 4}" font-size="12.5" font-weight="650" fill="var(--text)">${pctS(la, 2)}</text>` +
      (yb != null ? `<text x="${W - R + 8}" y="${yb + 4}" font-size="12.5" fill="var(--text-2)">${pctS(lb, 2)} S&amp;P</text>` : "") +
      `<g id="hov" visibility="hidden"><line id="hovL" y1="${T}" y2="${H - B}" stroke="var(--line-strong)"/><circle id="hovB" r="4" fill="var(--series-2)" stroke="var(--surface)" stroke-width="2"/>` +
      `<circle id="hovA" r="4.5" fill="var(--series-1)" stroke="var(--surface)" stroke-width="2"/></g>` +
      `<rect id="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/></svg>`;
    const svg = el.querySelector("svg"), hov = svg.querySelector("#hov"), tip = $("tip");
    const move = (ev) => {
      const box = svg.getBoundingClientRect(), px = ((ev.clientX - box.left) / box.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(((px - L) / (W - L - R)) * (n - 1))));
      hov.setAttribute("visibility", "visible");
      svg.querySelector("#hovL").setAttribute("x1", x(i)); svg.querySelector("#hovL").setAttribute("x2", x(i));
      svg.querySelector("#hovA").setAttribute("cx", x(i)); svg.querySelector("#hovA").setAttribute("cy", y(a[i]));
      const hb = svg.querySelector("#hovB");
      if (ok(b[i])) { hb.setAttribute("visibility", "inherit"); hb.setAttribute("cx", x(i)); hb.setAttribute("cy", y(b[i])); } else hb.setAttribute("visibility", "hidden");
      tip.innerHTML = `<div class="t">${esc(fmtDate(eq[i].date, true))}</div><div>${esc(pf.name)}: <b>${pctS(a[i], 2)}</b> (${money(eq[i].equity)})</div><div>S&amp;P 500: <b>${pctS(b[i], 2)}</b></div>`;
      tip.hidden = false;
      const tw = tip.offsetWidth, left = ev.clientX + 14 + tw > window.innerWidth ? ev.clientX - tw - 14 : ev.clientX + 14;
      tip.style.left = left + "px"; tip.style.top = ev.clientY + 14 + "px";
    };
    svg.querySelector("#hit").addEventListener("mousemove", move);
    svg.querySelector("#hit").addEventListener("mouseleave", () => { hov.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  /* ---------- about ---------- */
  function renderEntrySteps() {
    const pc = PF && PF.portfolios && PF.portfolios[0];
    if (!pc) { $("entrySteps").innerHTML = "<li>The paper portfolios could not be loaded.</li>"; return; }
    const r = DATA.rules, cfg = pc.config, n = cfg.max_positions;
    const styleO = DATA.strike_styles.find((o) => o.style === cfg.strike_style) || DATA.strike_styles[0];
    const rules = defaultRulesText();
    const checks = ["Earnings", "Liquidity", "Option volatility", "Quality", "PEG (Tech & Growth only)", "Stock volatility", "Sector sentiment", "Pullback"]
      .map((k) => rules.find((x) => x[0] === k)).filter(Boolean);
    const steps = [
      ["Read the market.", `The 0-to-6 gauge gives the regime and target delta. Today the regime is ${DATA.gauge.regime} and the target is ${fmt(styleO.delta, 2)}.`],
      ["Pick the expiry for each stock.", `The listed expiry closest to ${r.target_dte} days away, between ${r.min_dte} and ${r.max_dte} days.`],
      ["Pick the strike.", "The call whose delta is closest to the target. Calls priced at $0.10 or less are ignored."],
      ["Run the checks.", "All of them must pass:", checks],
      ["Rank the stocks that pass.", "Strict pullbacks first, then broad, each ordered by the ranking score."],
      ["Settle the book first.", "Cash earns interest, dividends are credited, and expired trades are closed."],
      ["Fill empty slots.", `Buying stops at ${n} positions. “One per sector” holds at most one stock per S&P sector.`],
      ["Size the position.", `Each slot is ${n === 10 ? "one tenth" : "1/" + n} of the portfolio's value, bought in whole lots of 100 shares.`],
      ["Hold to expiry.", "At expiry the shares are called away at the strike if the stock closed above it; otherwise they are sold at that day's close."],
    ];
    $("entrySteps").innerHTML = steps.map(([h, t, list]) => `<li><strong>${esc(h)}</strong> ${esc(t)}` +
      (list ? "<ul>" + list.map(([k, x]) => `<li>${esc(k)}: ${esc(x)}</li>`).join("") + "</ul>" : "") + "</li>").join("");
    const ex = pc.open[0] || pc.closed[pc.closed.length - 1];
    $("entryExample").textContent = !ex ? "" : `Example: on ${fmtDate(ex.entry_date, true)}, ${ex.t} closed at ${money(ex.entry_spot, 2)}. The “${pc.name}” portfolio bought ${fmt(ex.shares, 0)} shares ` +
      `(${ex.contracts} ${ex.contracts === 1 ? "lot" : "lots"}) and sold ${ex.contracts} ${money(ex.strike, 2)} ${ex.contracts === 1 ? "call" : "calls"} expiring ${fmtDate(ex.expiry, true)} at ${money(ex.premium, 2)} a share.`;
  }

  function renderAbout() {
    $("rulesList").innerHTML = defaultRulesText().map(([name, text]) => `<li><strong>${esc(name)}:</strong> ${esc(text)}</li>`).join("");
    renderEntrySteps();
    const st = DATA.strike_table || [];
    const defStyle = DATA.default_strike_style;
    $("styleTable").innerHTML = st.length ? `<thead><tr><th class="l">Regime</th><th>Gauge score</th><th>Target delta</th></tr></thead><tbody>` +
      st.map((b) => `<tr${b.name === DATA.gauge.regime ? ' style="font-weight:650"' : ""}><td class="l">${esc(b.name)}${b.name === DATA.gauge.regime ? " (now)" : ""}</td><td>${fmt(b.from, 2)} to ${fmt(b.below, 2)}</td><td>${fmt(b[defStyle], 2)}</td></tr>`).join("") + "</tbody>" : "";
    $("styleTable").closest(".tablewrap").hidden = !st.length;
    const fails = (DATA.failed || []).length ? ` · no data today for ${DATA.failed.join(", ")}` : "";
    $("footNote").textContent = (check.ok ? `Page calculation matches the daily scan on all ${check.n} default picks` : "Warning: page calculation differs from daily scan") +
      ` · ${DATA.quoted} of ${DATA.stocks.length} stocks had live option quotes${fails}`;
  }

  /* ---------- wiring ---------- */
  function save() { try { localStorage.setItem(LS_KEY, JSON.stringify(P)); } catch (e) { /* private mode */ } }
  function load() {
    const d = defaultFilters();
    try {
      const s = JSON.parse(localStorage.getItem(LS_KEY) || "null");
      if (s && typeof s === "object") {
        if (typeof s.green_high_vol === "boolean") d.green_high_vol = s.green_high_vol;
        if (typeof s.top_sectors_only === "boolean") d.top_sectors_only = s.top_sectors_only;
        if (ok(s.top_sectors_n) && s.top_sectors_n >= 1 && s.top_sectors_n <= 6) d.top_sectors_n = Math.round(s.top_sectors_n);
      }
    } catch (e) { /* ignore */ }
    return d;
  }
  function update() { save(); renderControls(); renderScreener(); }

  function showTab(name, push) {
    if (!$("tab-" + name)) name = "screener";
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name ? "true" : "false"));
    document.querySelectorAll(".tabpanel").forEach((p) => { p.hidden = p.id !== "tab-" + name; });
    if (push) history.replaceState(null, "", "#" + name);
  }

  function wire() {
    document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab, true)));
    document.querySelectorAll("[data-tab-link]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); showTab(a.dataset.tabLink, true); window.scrollTo(0, 0); }));
    window.addEventListener("hashchange", () => showTab(location.hash.slice(1), false));

    $("pGreenVol").addEventListener("change", (e) => { P.green_high_vol = e.target.checked; update(); });
    $("pTopSec").addEventListener("change", (e) => { P.top_sectors_only = e.target.checked; update(); });
    $("pTopSecN").addEventListener("change", (e) => { P.top_sectors_n = Number(e.target.value) || 4; P.top_sectors_only = true; update(); });

    const toggle = (tr) => {
      openRow = openRow === tr.dataset.t ? null : tr.dataset.t;
      renderScreener();
      const again = $("picks").querySelector(`tr.row[data-t="${CSS.escape(tr.dataset.t)}"]`);
      if (again) again.focus({ preventScroll: true });
    };
    $("picks").addEventListener("click", (e) => {
      const btn = e.target.closest(".tk-btn");
      if (btn) {
        e.stopPropagation();
        const r = lastRows.find((x) => x.t === btn.dataset.chart);
        if (r) openChartModal(r);
        return;
      }
      const tr = e.target.closest("tr.row");
      if (tr) toggle(tr);
    });
    $("picks").addEventListener("keydown", (e) => {
      if (e.target.closest(".tk-btn")) return;
      const tr = e.target.closest("tr.row");
      if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(tr); }
    });

    $("chartClose").addEventListener("click", closeChartModal);
    $("chartBackdrop").addEventListener("click", closeChartModal);
    window.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("chartModal").hidden) closeChartModal(); });
    ["pfSelect", "pfSelect2"].forEach((id) => $(id).addEventListener("change", (e) => { pfId = e.target.value; renderPortfolio(); }));
  }

  const get = (url) => fetch(url, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(url + " " + r.status); return r.json(); });
  Promise.all([get("data/latest.json"), get("data/portfolio.json").catch(() => null)]).then(([d, pf]) => {
    DATA = d; PF = pf; P = load(); check = selfCheck();
    pfId = PF && PF.portfolios && PF.portfolios.length ? PF.portfolios[0].id : null;
    wire(); renderHeader(); renderControls(); renderScreener(); renderPortfolio(); renderAbout();
    showTab(location.hash.slice(1) || "screener", false);
    window.__cc = { DATA, PF, check, compute, params: () => P };
  }).catch((err) => {
    console.error(err);
    $("asof").textContent = "Could not load today's data. Please try again later.";
  });
})();
