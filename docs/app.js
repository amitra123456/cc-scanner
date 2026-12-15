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
  const r2 = (x) => Number(x.toFixed(2)); // rounds on the exact value, like Python's round()
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const fmtDate = (iso, year = false) => {
    if (!iso) return "–";
    const [y, m, d] = iso.split("-").map(Number);
    return MON[m - 1] + " " + d + (year ? ", " + y : "");
  };
  const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);

  let DATA = null, PF = null, P = null, pfId = null, openRow = null, check = null;
  const LS_KEY = "ccscanner.params.v1";
  const STATUS = {
    PASS_STRICT: ["Pass · strict", "b-good", "Passes every rule, with a strict pullback"], PASS_BROAD: ["Pass · broad", "b-good", "Passes every rule, with a broad pullback"],
    PASS: ["Pass", "b-good", "Passes every rule"],
    NEAR_MISS: ["Near miss", "b-warn", "Has a pullback but fails another rule"], SKIP: ["Does not pass", "b-plain", ""], NO_QUOTE: ["No option quotes", "b-plain", ""],
  };
  const ORDER = { PASS_STRICT: 0, PASS_BROAD: 1, PASS: 2, NEAR_MISS: 3, SKIP: 4, NO_QUOTE: 5 };
  const isPass = (st) => ORDER[st] <= 2;
  const QUALITY = ["profitability", "cash flow", "debt", "growth", "analyst price target", "analyst rating"];

  function defaults() {
    const r = DATA.rules;
    return {
      style: DATA.default_strike_style, customDelta: 0.55, off: [], show: "pass", view: "all", pullback: "either",
      strict_rsi: r.strict_rsi, max_hv20: r.max_hv20, min_quality: r.min_quality, max_peg: r.max_peg, max_spread_pct: r.max_spread_pct,
      min_open_interest: r.min_open_interest, min_iv_pct: r.min_iv_pct, iv_above_vix: true, earnings: true,
      check_liq: true, check_vol: true, check_qual: true, check_peg: true,
      fib_ote: false, lead_sectors: false, no_lone_wolf: false,
      green_only: false, green_vol3: false, hide_wide: false, hide_monthly: false,
    };
  }
  const RULE_KEYS = [
    "pullback", "strict_rsi", "max_hv20", "min_quality", "max_peg", "max_spread_pct", "min_open_interest", "min_iv_pct",
    "iv_above_vix", "earnings", "check_liq", "check_vol", "check_qual", "check_peg", "fib_ote", "lead_sectors", "no_lone_wolf", "green_only", "green_vol3",
  ];

  function targetDelta(p) {
    if (p.style === "custom") return p.customDelta;
    const o = DATA.strike_styles.find((x) => x.style === p.style) || DATA.strike_styles[0];
    return o.delta;
  }

  /* ---------- the rules (mirror of daily_scan.evaluate) ---------- */
  function evaluate(s, target, p) {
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
    const pegOk = !p.check_peg ? true : (pegApplies ? (ok(s.peg) && s.peg > 0 && s.peg <= p.max_peg) : true);
    const fibOk = !p.fib_ote ? true : (ok(s.fib120) && s.fib120 >= 57.0);
    const g = {
      earnings: p.earnings ? earnKnown && s.next_earnings > s.expiry : true,
      liquidity: p.check_liq ? (oi >= p.min_open_interest && spread <= p.max_spread_pct) : true,
      iv: ivPct >= p.min_iv_pct && (!p.iv_above_vix || ivPct > vix),
      quality: p.check_qual ? (s.fund6 >= p.min_quality) : true,
      peg: pegOk,
      vol: p.check_vol ? (ok(hv20) && hv20 < p.max_hv20) : true,
      fib: fibOk,
    };
    const strict = ok(s.rsi14) && s.rsi14 < p.strict_rsi;
    const broad = !!s.below_ema50 && ok(s.rsi14) && s.rsi14 < rules.broad_rsi;
    const base = g.earnings && g.liquidity && g.iv && g.vol && g.quality && g.peg && g.fib;
    const failed = Object.keys(g).filter((x) => !g[x]);
    let status;
    if (p.pullback === "none") status = base ? (strict ? "PASS_STRICT" : broad ? "PASS_BROAD" : "PASS") : failed.length === 1 ? "NEAR_MISS" : "SKIP";
    else if (base && strict) status = "PASS_STRICT";
    else if (base && broad && p.pullback === "either") status = "PASS_BROAD";
    else if (g.vol && (strict || broad)) status = "NEAR_MISS";
    else status = "SKIP";
    if (p.pullback !== "none" && !(strict || (broad && p.pullback === "either"))) failed.push("pullback");
    return {
      s, t: s.t, sector: s.sector, status, strike: k, bid, ask, mid: r2(mid), iv: ivPct, oi, delta, spread, ret, aroi, ev,
      yld_vol: r2(yldVol), cushion: (mid / spot) * 100, mny: (k / spot - 1) * 100, hasDiv, div, netInv, profit,
      breakeven: spot - mid - div, gates: g, strict, broad, failed,
    };
  }

  function rankRows(rows) {
    rows = rows.slice().sort((a, b) => ORDER[a.status] - ORDER[b.status] || b.yld_vol - a.yld_vol);
    const seen = {};
    rows.forEach((r, i) => { seen[r.sector] = (seen[r.sector] || 0) + 1; r.rank = i + 1; r.sec_rank = seen[r.sector]; });
    return rows;
  }

  function selfCheck() {
    const d = defaults(), tgt = targetDelta(d);
    const mine = rankRows(DATA.stocks.map((s) => evaluate(s, tgt, d)).filter(Boolean)).filter((r) => isPass(r.status));
    const ref = DATA.default_picks || [];
    const diffs = [];
    if (mine.length !== ref.length) diffs.push(`count ${mine.length} vs ${ref.length}`);
    ref.forEach((x, i) => {
      const m = mine[i];
      if (!m) return;
      if (m.t !== x.t || m.status !== x.status || m.rank !== x.rank || m.sec_rank !== x.sec_rank || m.strike !== x.strike ||
          Math.abs(m.mid - x.mid) > 0.011 || Math.abs(m.yld_vol - x.yld_vol) > 0.011) diffs.push(`${x.t}: page ${m.t} ${m.status} ${m.strike} ${m.mid} ${m.yld_vol}`);
    });
    if (diffs.length) console.warn("CC Scanner self-check: page and scan disagree", diffs);
    return { ok: diffs.length === 0, n: ref.length, diffs };
  }

  /* ---------- header, regime, strike style ---------- */
  function renderHeader() {
    const stale = daysBetween(DATA.as_of, new Date().toISOString().slice(0, 10)) > 4;
    $("asof").innerHTML = `Prices as of the close on <strong>${esc(fmtDate(DATA.as_of, true))}</strong><br>` +
      `updated ${esc(DATA.generated_utc)} UTC${stale ? ' · <span class="neg">this data is more than 4 days old</span>' : ""}`;
    const g = DATA.gauge, t = g.telemetry || {};
    $("regimeName").textContent = g.regime;
    $("gaugeScore").textContent = `${fmt(g.score, 2)} of 6`;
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
      ["VIX", num(DATA.vix, 2)],
      ["3-month T-bill rate", pct(DATA.tbill_rate_pct, 2)],
      ["SPY vs 100 / 200-day average", `${vs(t.SPY, t.SPY_EMA100)} / ${vs(t.SPY, t.SPY_EMA200)}`],
      ["QQQ vs 100 / 200-day average", `${vs(t.QQQ, t.QQQ_EMA100)} / ${vs(t.QQQ, t.QQQ_EMA200)}`],
    ];
    $("regimeFacts").innerHTML = facts.map(([k, v]) => `<div class="fact"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join("");
  }

  function renderStyles() {
    const DESC = { steady: "One strike for neutral and bullish markets, deeper in the money when bearish", regime: "A different strike for each of the seven regimes" };
    const opts = DATA.strike_styles.map((o) => ({ id: o.style, nm: o.name.split(":")[0], ds: DESC[o.style] || o.guidance, dl: fmt(o.delta, 2) }));
    opts.push({ id: "custom", nm: "Custom", ds: "Set your own target delta", dl: P.style === "custom" ? fmt(P.customDelta, 2) : "" });
    $("styleOptions").innerHTML = opts.map((o) =>
      `<label class="style-opt"><input type="radio" name="style" value="${esc(o.id)}"${P.style === o.id ? " checked" : ""}>` +
      `<span><span class="nm">${esc(o.nm)}</span><br><span class="ds">${esc(o.ds)}</span></span>` +
      `<span class="dl">${esc(o.dl)}${o.dl ? `<small>${o.id === "custom" ? "your target" : "delta today"}</small>` : ""}</span></label>`).join("");
    $("customDeltaRow").hidden = P.style !== "custom";
    $("customDelta").value = P.customDelta;
    $("customDeltaOut").textContent = fmt(P.customDelta, 2);
  }

  /* ---------- screener ---------- */
  function renderControls() {
    const counts = {};
    DATA.stocks.forEach((s) => { counts[s.sector] = (counts[s.sector] || 0) + 1; });
    const ss = DATA.sector_sentiment || {};
    $("sectorChips").innerHTML = DATA.sectors.map((sec) => {
      const m = ss[sec];
      const tag = m ? ` · #${m.rs_rank} ${m.trend}` : "";
      const tip = m ? `${m.etf}: 3M RS ${pctS(m.rs_3m, 1)} vs SPY (#${m.rs_rank} of 11, ${m.tier}) · Trend: ${m.trend}` : "";
      return `<button type="button" class="chip" data-sec="${esc(sec)}" title="${esc(tip)}" aria-pressed="${P.off.includes(sec) ? "false" : "true"}">${esc(sec)}<span class="n">${counts[sec] || 0}${esc(tag)}</span></button>`;
    }).join("");
    for (const [id, key] of Object.entries(NUM)) $(id).value = P[key];
    for (const [id, key] of Object.entries(SEL)) $(id).value = P[key];
    for (const [id, key] of Object.entries(CHK)) $(id).checked = !!P[key];
    $("pShow").options[2].textContent = `All ${DATA.stocks.length} stocks`;
    const d = defaults();
    const changed = RULE_KEYS.some((k) => P[k] !== d[k]) || P.style !== d.style;
    $("paramsNote").textContent = changed ? "· changed from the default rules" : "";
  }
  const NUM = { pRsi: "strict_rsi", pHv: "max_hv20", pQual: "min_quality", pPeg: "max_peg", pSpread: "max_spread_pct", pOi: "min_open_interest", pIv: "min_iv_pct" };
  const SEL = { pShow: "show", pView: "view", pPullback: "pullback" };
  const CHK = {
    pIvVix: "iv_above_vix", pEarn: "earnings", pLiq: "check_liq", pVolChk: "check_vol", pQualChk: "check_qual", pPegChk: "check_peg",
    pFibOte: "fib_ote", pLeadSec: "lead_sectors", pNoLoneWolf: "no_lone_wolf", pGreenOnly: "green_only", pGreenVol3: "green_vol3", pHideWide: "hide_wide", pHideMonthly: "hide_monthly",
  };

  function compute() {
    const tgt = targetDelta(P);
    const ss = DATA.sector_sentiment || {};
    const pool = DATA.stocks.filter((s) => {
      if (P.off.includes(s.sector)) return false;
      if (P.green_only && !(ok(s.chg_1d) && s.chg_1d > 0)) return false;
      if (P.green_vol3 && !(ok(s.chg_1d) && s.chg_1d > 0 && ok(s.vol_vs_3d) && s.vol_vs_3d > 1.0)) return false;
      const sm = ss[s.sector];
      if (P.lead_sectors && (!sm || sm.rs_rank > 4)) return false;
      if (P.no_lone_wolf && sm && sm.trend === "Bullish") return false;
      if (P.hide_wide && (s.note || []).includes("wide spread")) return false;
      if (P.hide_monthly && (s.note || []).includes("monthly options only")) return false;
      return true;
    });
    const rows = [], none = [];
    pool.forEach((s) => { const r = evaluate(s, tgt, P); if (r) rows.push(r); else none.push({ s, t: s.t, sector: s.sector, status: "NO_QUOTE", failed: [] }); });
    return { tgt, pool, ranked: rankRows(rows), none };
  }

  const FAIL_WORD = { earnings: "earnings", liquidity: "liquidity", iv: "option volatility", quality: "quality", peg: "PEG", vol: "stock volatility", fib: "120d Fib", pullback: "no pullback" };
  const COLS = [
    ["#", "Rank in the whole list"], ["Stock", "", "l"], ["Sector", "With the stock's rank inside its sector", "l"], ["Status", "", "l"],
    ["Price", "Last close"], ["RSI", "14-day RSI"], ["Vol 20d", "20-day realised volatility, annualised"],
    ["Strike", "The call's strike, and how far it is from the stock price"], ["Expiry", "", "l"],
    ["Premium", "Midpoint of the closing bid and ask, per share"], ["Delta", "Rough chance the call ends in the money"],
    ["If called", "Return for the period if the shares are called away, and the same return as a yearly rate"],
    ["Cushion", "How far the stock can fall before the trade loses money"],
    ["At risk\nper contract", "Cost of 100 shares less the premium: the most one contract can lose"],
  ];
  const sub = (t) => `<span class="sub2">${esc(t)}</span>`;
  const vsPrice = (m) => (Math.abs(m) < 0.05 ? "at the price" : `${fmt(m, 1)}% ${m < 0 ? "below" : "above"}`);

  function rowHtml(r) {
    const s = r.s, [label, badge, tip] = STATUS[r.status];
    const fails = !isPass(r.status) && r.failed.length ? `<span class="sub2 wrap">${esc(r.failed.map((f) => FAIL_WORD[f]).join(", "))}</span>` : "";
    const head = `<tr class="row" tabindex="0" data-t="${esc(s.t)}"><td>${r.rank || "–"}</td>` +
      `<td class="l"><span class="tk">${esc(s.t)}</span><span class="nm2" title="${esc(s.name)}">${esc(s.name)}</span></td>` +
      `<td class="l">${esc(s.sector)}${r.sec_rank ? sub("#" + r.sec_rank + " in sector") : ""}</td>` +
      `<td class="l"><span class="badge ${badge}"${tip ? ` title="${esc(tip)}"` : ""}>${label}</span>${fails}</td>` +
      `<td>${money(s.spot, 2)}${ok(s.chg_1d) ? `<span class="sub2 ${cls(s.chg_1d)}">${esc(pctS(s.chg_1d, 2))}</span>` : ""}</td><td>${num(s.rsi14, 0)}</td><td>${pct(s.hv20, 0)}</td>`;
    if (r.status === "NO_QUOTE") {
      return head + `<td colspan="${COLS.length - 7}" class="l muted">No usable call quotes ${DATA.rules.min_dte} to ${DATA.rules.max_dte} days out</td></tr>`;
    }
    return head + `<td>${money(r.strike, 2)}${sub(vsPrice(r.mny))}</td><td class="l">${esc(fmtDate(s.expiry))}${sub(s.dte + " days")}</td>` +
      `<td>${money(r.mid, 2)}</td><td>${fmt(r.delta, 2)}</td><td>${pct(r.ret, 2)}${sub(pct(r.aroi, 0) + " a year")}</td><td>${pct(r.cushion, 1)}</td>` +
      `<td>${money(r.netInv, 0)}</td></tr>`;
  }

  function detailHtml(r) {
    const s = r.s, R = DATA.rules;
    const chk = (pass, text, na) => `<div class="chk"><span class="mk ${na ? "" : pass ? "pos" : "neg"}">${na ? "n/a" : pass ? "Pass" : "Fail"}</span><span>${text}</span></div>`;
    const missing = (s.fund_flags || "").split("").map((c, i) => (c === "-" ? QUALITY[i] : null)).filter(Boolean);
    const earnTxt = !s.next_earnings ? "Next earnings date unknown" : `Next earnings ${esc(fmtDate(s.next_earnings, true))}` +
      (s.expiry ? (s.next_earnings > s.expiry ? ", after expiry" : ", on or before expiry") : "");
    const pullTxt = `RSI ${num(s.rsi14, 1)}; price ${s.below_ema50 ? "below" : "above"} its 50-day average (${money(s.ema50, 2)})`;
    const fibZone = !ok(s.fib120) ? "–" : s.fib120 < 30 ? "shallow" : s.fib120 < 45 ? "38.2% zone" : s.fib120 < 57 ? "50% zone" : s.fib120 < 72 ? "61.8% OTE" : "deep 78.6%+";
    const sm = (DATA.sector_sentiment || {})[s.sector];
    const secTxt = sm ? `${sm.etf} #${sm.rs_rank}/11 (${pctS(sm.rs_3m, 1)} vs SPY, ${sm.trend})` : "–";
    const facts = [
      ["1 day", pctS(s.chg_1d, 2)], ["Volume vs 3d avg", ok(s.vol_vs_3d) ? `${fmt(s.vol_vs_3d, 2)}x` : "–"], ["1 month", pctS(s.chg_1m, 1)],
      ["120d Fib retrace", ok(s.fib120) ? `${pct(s.fib120, 1)} (${fibZone})` : "–"],
      ["Sector sentiment", secTxt],
      ["Analyst target vs price", pctS(s.upside, 1)], ["Forward P/E", num(s.fwd_pe, 1)], ["PEG", num(s.peg, 2)],
    ];
    const pegApplies = (R.peg_sectors || []).includes(s.sector);
    const pegTxt = pegApplies ? `PEG ${num(s.peg, 2)} (must be > 0 and <= ${num(P.max_peg, 1)} for ${esc(s.sector)})` : `PEG not used for ${esc(s.sector)}`;
    const fibTxt = `120d Fib retracement ${ok(s.fib120) ? pct(s.fib120, 1) + " (" + fibZone + ")" : "unknown"} (requires >= 57% when enabled)`;
    let checks;
    if (r.status === "NO_QUOTE") {
      checks = chk(s.fund6 >= P.min_quality, `Quality ${s.fund6} of 6 (minimum ${P.min_quality})${missing.length ? "; misses " + esc(missing.join(", ")) : ""}`, !P.check_qual) +
        chk(pegApplies ? (ok(s.peg) && s.peg > 0 && s.peg <= P.max_peg) : true, pegTxt, !pegApplies || !P.check_peg) +
        chk(ok(s.hv20) && s.hv20 < P.max_hv20, `20-day volatility ${pct(s.hv20, 1)} (must be below ${P.max_hv20}%)`, !P.check_vol) +
        chk(ok(s.fib120) && s.fib120 >= 57.0, fibTxt, !P.fib_ote) + chk(false, pullTxt, true);
    } else {
      const g = r.gates;
      checks = chk(g.earnings, earnTxt, !P.earnings) +
        chk(g.liquidity, `Open interest ${fmt(r.oi, 0)} (minimum ${P.min_open_interest}); bid/ask spread ${pct(r.spread, 1)} of the premium (maximum ${P.max_spread_pct}%)`, !P.check_liq) +
        chk(g.iv, `Option volatility ${pct(r.iv, 1)} (minimum ${P.min_iv_pct}%${P.iv_above_vix ? ", and above the VIX at " + num(DATA.vix, 1) : ""})`) +
        chk(g.quality, `Quality ${s.fund6} of 6 (minimum ${P.min_quality})${missing.length ? "; misses " + esc(missing.join(", ")) : ""}`, !P.check_qual) +
        chk(g.peg, pegTxt, !pegApplies || !P.check_peg) +
        chk(g.vol, `20-day volatility ${pct(s.hv20, 1)} (must be below ${P.max_hv20}%)`, !P.check_vol) +
        chk(g.fib, fibTxt, !P.fib_ote) +
        chk(r.strict || (r.broad && P.pullback !== "strict"), `${pullTxt}. Strict: RSI below ${P.strict_rsi}. Broad: below the average and RSI below ${R.broad_rsi}`, P.pullback === "none");
      facts.unshift(["Bid / ask", `${money(r.bid, 2)} / ${money(r.ask, 2)}`], ["Breakeven", money(r.breakeven, 2)],
        ["Most it can make / contract", money(r.profit, 0)], ["Most it can lose / contract", money(r.netInv, 0)],
        ["Dividend before expiry", r.hasDiv ? `${money(r.div, 2)} (ex-date ${fmtDate(s.ex_div)})` : "none"],
        ["Ranking score (sets the order only, not a chance of profit)", fmt(r.yld_vol, 2)]);
    }
    if ((s.note || []).length) facts.push(["Note", s.note.join("; ")]);
    return `<tr class="detail"><td colspan="${COLS.length}"><div class="detail-inner"><div class="checks-grid">${checks}</div>` +
      `<div class="detail-facts">${facts.map(([k, v]) => `<span>${esc(k)}: <b>${esc(v)}</b></span>`).join("")}</div></div></td></tr>`;
  }

  let lastRows = [];
  function renderScreener() {
    const { tgt, pool, ranked, none } = compute();
    const nPass = ranked.filter((r) => isPass(r.status)).length;
    let rows = ranked.filter((r) => P.show === "all" || isPass(r.status) || (P.show === "near" && r.status === "NEAR_MISS"));
    if (P.show === "all") rows = rows.concat(none);
    if (P.view === "one") { const seen = new Set(); rows = rows.filter((r) => (seen.has(r.sector) ? false : seen.add(r.sector))); }
    lastRows = rows;
    $("resultTitle").textContent = nPass === 1 ? "1 stock passes today" : `${nPass} stocks pass today`;
    $("resultNote").textContent = `Target delta ${fmt(tgt, 2)} · ${pool.length} of ${DATA.stocks.length} stocks in your sectors · showing ${rows.length}`;
    const head = `<thead><tr>${COLS.map(([h, tip, c]) => `<th${c ? ' class="' + c + '"' : ""}${tip ? ' title="' + esc(tip) + '"' : ""}>${esc(h).split("\n").join("<br>")}</th>`).join("")}</tr></thead>`;
    let body = "";
    if (!rows.length) {
      const why = !pool.length ? "No sectors are selected." : P.show === "pass" ? "Nothing passes these rules today. Try “Passing and near misses”, or loosen a threshold." : "Nothing to show.";
      body = `<tr><td colspan="${COLS.length}" class="empty">${esc(why)}</td></tr>`;
    } else if (P.view === "group") {
      const groups = [];
      rows.forEach((r) => { let g = groups.find((x) => x.sec === r.sector); if (!g) groups.push((g = { sec: r.sector, rows: [] })); g.rows.push(r); });
      body = groups.map((g) => `<tr class="group"><td colspan="${COLS.length}">${esc(g.sec)} <span class="muted">· ${g.rows.length}</span></td></tr>` +
        g.rows.map((r) => rowHtml(r) + (openRow === r.t ? detailHtml(r) : "")).join("")).join("");
    } else body = rows.map((r) => rowHtml(r) + (openRow === r.t ? detailHtml(r) : "")).join("");
    $("picks").innerHTML = head + `<tbody>${body}</tbody>`;
    renderRules();
  }

  /* ---------- the rules, in words, for any set of parameters: [name, text, changed from default] ---------- */
  function rulesFor(p) {
    const r = DATA.rules, d = defaults(), tgt = targetDelta(p);
    const style = p.style === "custom" ? "Custom" : ((DATA.strike_styles.find((o) => o.style === p.style) || {}).name || p.style).split(":")[0];
    const on = DATA.sectors.length - p.off.length;
    const sR = p.strict_rsi, bR = r.broad_rsi, mode = p.pullback;
    const pull = {
      either: `Required: the stock must have dipped. Strict: 14-day RSI below ${sR}. Broad: the price is below its 50-day average and RSI is below ${bR}. Either one passes.`,
      strict: `Required, strict only: 14-day RSI below ${sR}.`,
      none: "Not required. Stocks that have one still rank first.",
    }[mode];
    const pullMore = [
      ["RSI", "A 0-to-100 gauge of recent price moves. A low reading means the stock has fallen more than it has risen over the last few weeks."],
      ["Strict pullback", `RSI below ${sR}. ${sR < bR ? "The tighter test: a clear dip" : "A dip"}, whatever the trend.`],
      ["Broad pullback", `The price is below its 50-day average and RSI is below ${bR}. It catches milder dips, but only in stocks already trading under their recent trend.` +
        (mode === "strict" ? " With “Strict only” it does not count." : "")],
      ["Neither", mode === "strict" ? "A stock without a strict pullback does not pass, even if it has a broad one."
        : "A stock that meets neither test has no pullback" + (mode === "none" ? ". It can still pass, and ranks after the others." : " and does not pass.") +
          (sR < bR ? ` Example: an RSI of ${Math.round((sR + bR) / 2)} with the price above its 50-day average.` : "")],
    ];
    if (mode !== "strict") pullMore.push(["Order", "Strict pullbacks rank ahead of broad ones. That order is a rule choice, not a tested finding: in testing the two did about the same."]);
    return [
      ["Stocks", `${DATA.universe_size} large U.S. stocks with active options, across ${DATA.sectors.length} S&P sectors.` +
        (p.off.length ? ` ${on} of the ${DATA.sectors.length} sectors ${on === 1 ? "is" : "are"} switched on.` : "") +
        (p.lead_sectors ? " Leading sectors only (top 4 by 3-month RS vs SPY)." : "") +
        (p.no_lone_wolf ? " Lone-wolf dips in extended sectors (> EMA50 & EMA200) are skipped." : "") +
        (p.green_only ? " Only stocks up on the day (1-day change above 0%) are shown." : "") +
        (p.green_vol3 ? " Only green days with volume above the prior 3-day average are shown." : "") +
        (p.hide_wide ? " Stocks with wide option spreads are left out." : "") + (p.hide_monthly ? " Stocks with monthly options only are left out." : ""),
        p.off.length > 0 || p.lead_sectors || p.no_lone_wolf || p.green_only || p.green_vol3 || p.hide_wide || p.hide_monthly],
      ["Expiry", `The listed expiry closest to ${r.target_dte} days away, between ${r.min_dte} and ${r.max_dte} days.`, false],
      ["Strike", `The call whose delta is closest to ${fmt(tgt, 2)}` + (p.style === "custom" ? ", a target you set yourself." :
        `. That is today's target for a ${DATA.gauge.regime} market under the “${style}” strike style.`), p.style !== d.style],
      ["Earnings", p.earnings ? "No earnings report on or before expiry. A stock whose next earnings date is unknown does not pass." : "Not checked.", p.earnings !== d.earnings],
      ["Liquidity", p.check_liq ? `At the chosen strike, open interest of at least ${p.min_open_interest} contracts and a bid/ask spread of at most ${p.max_spread_pct}% of the premium.` : "Not checked.",
        !p.check_liq || p.min_open_interest !== d.min_open_interest || p.max_spread_pct !== d.max_spread_pct],
      ["Option volatility", `Implied volatility of at least ${p.min_iv_pct}%` + (p.iv_above_vix ? `, and above the VIX (${num(DATA.vix, 2)} today).` : "."),
        p.min_iv_pct !== d.min_iv_pct || p.iv_above_vix !== d.iv_above_vix],
      ["Quality", p.check_qual ? `At least ${p.min_quality} of 6 checks: profitability, cash flow, debt, growth, an analyst price target at least 10% above the price, and an analyst rating of buy or better.` : "Not checked.",
        !p.check_qual || p.min_quality !== d.min_quality],
      ["PEG (Tech & Growth only)", p.check_peg ? `Positive PEG of at most ${num(p.max_peg, 1)} for ${(r.peg_sectors || []).join(", ")}. Not used for other sectors (banks, energy, healthcare, industrials, etc.).` : "Not checked.",
        !p.check_peg || p.max_peg !== d.max_peg],
      ["Stock volatility", p.check_vol ? `20-day volatility below ${p.max_hv20}%.` : "Not checked.", !p.check_vol || p.max_hv20 !== d.max_hv20],
      ["120d Fib retracement", p.fib_ote ? "Required: 120-day daily swing retracement of at least 57% (61.8% OTE or deeper)." : "Optional (off by default); shown in row details.", p.fib_ote !== d.fib_ote],
      ["Pullback", pull, p.pullback !== d.pullback || (p.pullback !== "none" && p.strict_rsi !== d.strict_rsi), pullMore],
      ["Ranking", `Strict pullbacks first, then broad${p.pullback === "none" ? ", then stocks with no pullback" : ""}. Within each group, by score: delta × annualised return if called ÷ 20-day volatility. ` +
        "The score only puts the list in order. It is not a chance of profit. Click a row to see a stock's score.", false],
      ["Costs", `A commission of $${r.commission_per_contract} per contract is taken off the returns shown.`, false],
    ];
  }

  function renderRules() {
    const now = rulesFor(P), dflt = rulesFor(defaults());
    const n = now.filter((x) => x[2]).length;
    $("rulesNote").textContent = n === 0 ? "These are the default rules. A stock is listed as passing only if it meets every one. Change them under “Filters and parameters”; this section follows."
      : `${n} ${n === 1 ? "rule is" : "rules are"} changed from the default and marked below. The list above uses your settings.`;
    $("liveRules").innerHTML = now.map(([name, text, changed, more], i) =>
      `<dt>${esc(name)}${changed ? '<span class="badge b-warn">changed</span>' : ""}</dt><dd>${esc(text)}${changed ? `<span class="was">Default: ${esc(dflt[i][1])}</span>` : ""}${moreHtml(more)}</dd>`).join("");
  }
  const moreHtml = (more) => (more && more.length ? `<ul class="more">${more.map(([k, x]) => `<li><strong>${esc(k)}:</strong> ${esc(x)}</li>`).join("")}</ul>` : "");

  /* ---------- paper portfolios ---------- */
  const curPf = () => PF.portfolios.find((p) => p.id === pfId) || PF.portfolios[0];
  const tiles = (el, list) => { el.innerHTML = list.map(([k, v, s, c]) => `<div class="tile"><div class="k">${esc(k)}</div><div class="v ${c || ""}">${esc(v)}</div><div class="s">${esc(s || "")}</div></div>`).join(""); };
  const table = (el, cols, rowsHtml, emptyMsg) => {
    el.innerHTML = `<thead><tr>${cols.map(([h, c, tip]) => `<th${c ? ' class="l"' : ""}${tip ? ' title="' + esc(tip) + '"' : ""}>${esc(h)}</th>`).join("")}</tr></thead><tbody>` +
      (rowsHtml.length ? rowsHtml.join("") : `<tr><td colspan="${cols.length}" class="empty">${esc(emptyMsg)}</td></tr>`) + "</tbody>";
  };
  const stockCell = (p, under) => `<td class="l"><span class="tk">${esc(p.t)}</span><span class="nm2" title="${esc(p.name)}">${esc(p.name)}</span></td>` +
    `<td class="l">${esc(p.sector)}${under ? sub(under) : ""}</td>`;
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
    table($("openTable"), [["Stock", 1], ["Sector", 1, "With the stock's rank on the day it was bought"], ["Opened", 1],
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

  /* ---------- equity chart: portfolio vs S&P 500, % since start ---------- */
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

  /* ---------- about: how the paper portfolios enter a trade, with the numbers taken from the data ---------- */
  function renderEntrySteps() {
    const pc = PF && PF.portfolios && PF.portfolios[0];
    if (!pc) { $("entrySteps").innerHTML = "<li>The paper portfolios could not be loaded.</li>"; return; }
    const r = DATA.rules, cfg = pc.config, n = cfg.max_positions;
    const styleO = DATA.strike_styles.find((o) => o.style === cfg.strike_style) || DATA.strike_styles[0];
    const rules = rulesFor(Object.assign(defaults(), { style: styleO.style }));
    const checks = ["Earnings", "Liquidity", "Option volatility", "Quality", "PEG (Tech & Growth only)", "Stock volatility", "Pullback"].map((k) => rules.find((x) => x[0] === k)).filter(Boolean);
    const steps = [
      ["Read the market.", `The 0-to-6 gauge gives the regime, and the regime gives the target delta under the “${styleO.name.split(":")[0]}” strike style, as in the table above. ` +
        `Today the regime is ${DATA.gauge.regime} and the target is ${fmt(styleO.delta, 2)}.`],
      ["Pick the expiry for each stock.", `The listed expiry closest to ${r.target_dte} days away, between ${r.min_dte} and ${r.max_dte} days. A stock with none is skipped.`],
      ["Pick the strike.", "The call whose delta is closest to the target. Calls priced at $0.10 or less are ignored."],
      ["Run the checks.", "All of them must pass:", checks],
      ["Rank the stocks that pass.", "Strict pullbacks first, then broad, each ordered by the ranking score."],
      ["Settle the book first.", "Cash earns interest, dividends are credited, and any trade whose call has expired is closed. That frees slots and cash before anything is bought."],
      ["Fill empty slots from the top of the ranking.", `A stock already held is skipped. “One per sector” also skips a stock whose sector is already held. Buying stops at ${n} positions.`],
      ["Size the position.", `Each slot is ${n === 10 ? "one tenth" : "1/" + n} of the portfolio's value that day, bought in whole lots of 100 shares. ` +
        "If one lot does not fit, or there is not enough cash, the stock is skipped."],
      ["Set the fill prices.", `Shares are bought at the closing price. The call is sold at the closing bid plus ${fmt(cfg.fill_fraction_of_spread * 100, 0)}% of the bid/ask spread. ` +
        `Commission is $${r.commission_per_contract} per contract.`],
      ["Hold to expiry.", "There is no stop, roll or early exit. At expiry the shares are called away at the strike if the stock closed above it; otherwise they are sold at that day's closing price. " +
        "The slot can be filled again the same day."],
    ];
    $("entrySteps").innerHTML = steps.map(([h, t, list]) => `<li><strong>${esc(h)}</strong> ${esc(t)}` +
      (list ? "<ul>" + list.map(([k, x]) => `<li>${esc(k)}: ${esc(x)}</li>`).join("") + "</ul>" : "") + "</li>").join("");
    const ex = pc.open[0] || pc.closed[pc.closed.length - 1];
    $("entryExample").textContent = !ex ? "" : `Example: on ${fmtDate(ex.entry_date, true)}, ${ex.t} closed at ${money(ex.entry_spot, 2)}. The “${pc.name}” portfolio bought ${fmt(ex.shares, 0)} shares ` +
      `(${ex.contracts} ${ex.contracts === 1 ? "lot" : "lots"}) and sold ${ex.contracts} ${money(ex.strike, 2)} ${ex.contracts === 1 ? "call" : "calls"} expiring ${fmtDate(ex.expiry, true)} at ${money(ex.premium, 2)} a share.`;
  }

  /* ---------- about ---------- */
  function renderAbout() {
    $("rulesList").innerHTML = rulesFor(defaults()).map(([name, text, , more]) => `<li><strong>${esc(name)}:</strong> ${esc(text)}${moreHtml(more)}</li>`).join("");
    renderEntrySteps();
    const st = DATA.strike_table || [];
    $("styleTable").innerHTML = st.length ? `<thead><tr><th class="l">Regime</th><th>Gauge score</th>${DATA.strike_styles.map((o) => `<th>${esc(o.name.split(":")[0])}: target delta</th>`).join("")}</tr></thead><tbody>` +
      st.map((b) => `<tr${b.name === DATA.gauge.regime ? ' style="font-weight:650"' : ""}><td class="l">${esc(b.name)}${b.name === DATA.gauge.regime ? " (now)" : ""}</td><td>${fmt(b.from, 2)} to ${fmt(b.below, 2)}</td>` +
        DATA.strike_styles.map((o) => `<td>${fmt(b[o.style], 2)}</td>`).join("") + "</tr>").join("") + "</tbody>" : "";
    $("styleTable").closest(".tablewrap").hidden = !st.length;
    const fails = (DATA.failed || []).length ? ` · no data today for ${DATA.failed.join(", ")}` : "";
    $("footNote").textContent = (check.ok ? `Page calculation matches the daily scan on all ${check.n} default picks` : "Warning: the page's calculation differs from the daily scan; treat the numbers with care") +
      ` · ${DATA.quoted} of ${DATA.stocks.length} stocks had live option quotes${fails}`;
  }

  /* ---------- wiring ---------- */
  function save() { try { localStorage.setItem(LS_KEY, JSON.stringify(P)); } catch (e) { /* private mode */ } }
  function load() {
    const d = defaults();
    try {
      const s = JSON.parse(localStorage.getItem(LS_KEY) || "null");
      if (s && typeof s === "object") for (const k of Object.keys(d)) if (k in s && typeof s[k] === typeof d[k]) d[k] = s[k];
    } catch (e) { /* ignore */ }
    if (!Array.isArray(d.off)) d.off = [];
    if (d.style !== "custom" && !DATA.strike_styles.some((o) => o.style === d.style)) d.style = DATA.default_strike_style;
    return d;
  }
  function update() { save(); renderStyles(); renderControls(); renderScreener(); }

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
    $("styleOptions").addEventListener("change", (e) => { if (e.target.name === "style") { P.style = e.target.value; update(); } });
    $("customDelta").addEventListener("input", (e) => { P.customDelta = Number(e.target.value); $("customDeltaOut").textContent = fmt(P.customDelta, 2); save(); renderScreener(); });
    $("customDelta").addEventListener("change", update);
    $("sectorChips").addEventListener("click", (e) => {
      const b = e.target.closest(".chip");
      if (!b) return;
      const sec = b.dataset.sec;
      P.off = P.off.includes(sec) ? P.off.filter((x) => x !== sec) : P.off.concat(sec);
      update();
    });
    $("secAll").addEventListener("click", () => { P.off = []; update(); });
    $("secNone").addEventListener("click", () => { P.off = DATA.sectors.slice(); update(); });
    for (const [id, key] of Object.entries(NUM)) $(id).addEventListener("change", (e) => {
      const v = Number(e.target.value);
      P[key] = e.target.value === "" || !isFinite(v) ? defaults()[key] : Math.max(Number(e.target.min), Math.min(Number(e.target.max), v));
      update();
    });
    for (const [id, key] of Object.entries(SEL)) $(id).addEventListener("change", (e) => { P[key] = e.target.value; update(); });
    for (const [id, key] of Object.entries(CHK)) $(id).addEventListener("change", (e) => { P[key] = e.target.checked; update(); });
    $("pReset").addEventListener("click", () => { const keep = { off: P.off, show: P.show, view: P.view }; P = Object.assign(defaults(), keep); update(); });
    const toggle = (tr) => { openRow = openRow === tr.dataset.t ? null : tr.dataset.t; renderScreener(); const again = $("picks").querySelector(`tr.row[data-t="${CSS.escape(tr.dataset.t)}"]`); if (again) again.focus({ preventScroll: true }); };
    $("picks").addEventListener("click", (e) => { const tr = e.target.closest("tr.row"); if (tr) toggle(tr); });
    $("picks").addEventListener("keydown", (e) => { const tr = e.target.closest("tr.row"); if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(tr); } });
    ["pfSelect", "pfSelect2"].forEach((id) => $(id).addEventListener("change", (e) => { pfId = e.target.value; renderPortfolio(); }));
  }

  const get = (url) => fetch(url, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(url + " " + r.status); return r.json(); });
  Promise.all([get("data/latest.json"), get("data/portfolio.json").catch(() => null)]).then(([d, pf]) => {
    DATA = d; PF = pf; P = load(); check = selfCheck();
    pfId = PF && PF.portfolios && PF.portfolios.length ? PF.portfolios[0].id : null;
    wire(); renderHeader(); renderStyles(); renderControls(); renderScreener(); renderPortfolio(); renderAbout();
    showTab(location.hash.slice(1) || "screener", false);
    window.__cc = { DATA, PF, check, compute, params: () => P };
  }).catch((err) => {
    console.error(err);
    $("asof").textContent = "Could not load today's data. Please try again later.";
  });
})();
