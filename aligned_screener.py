"""
aligned_screener.py — 4/4 MA Aligned Names + Weekly Squeeze Scanner
Cross-references screener universe + watchlist against full MA structure.
Fetches quality grades for aligned names — shows [U/W] TICKER GRADE $PRICE.
Weekly squeeze: monitors 10w/20w/35w/50w MA compression across all names.
Run: python aligned_screener.py
"""

import _yf_cache  # noqa: F401 — install HTTP cache before yfinance fetches
import yfinance as yf, warnings, os, json, functools
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
warnings.filterwarnings('ignore')

from screener import UNIVERSE, WATCHLIST, get_fundamentals, passes_quality_filter, quality_grade, failing_filters

# Local tracking — not in public screener, internal watch only
EXTRA = [
    'OTLY',  # Oatly — oat milk brand, strong product; OM -5.3%, D/EV 0.72, FCF negative blocking; LT thesis: monthly squeeze forming, structural base building, 15.6% rev growth; 0/4 MA, years from qualifying
]

# Special mention — teasing/puzzling setups not yet in alignment
# Price has ripped down or structure is rebuilding; quality or thesis intact, not yet actionable
SPECIAL_MENTION = {
    'PLAB': 'Photomask specialist (semiconductor enabler); quality passed filters but cyclical collapse from highs; above 20m MA only — structure rebuilding, patience required',
    'UPWK': 'Freelance marketplace; price ~$8 far below monthly MAs (~$13-14) but monthly 10m/20m compressing (+/-2%) — MA squeeze forming on monthly chart while price bases; downtrend in averages flattening; D/EV 0.44 (converts) only fundamental blocker; watch for monthly structure recovery',
    'MRAM': 'Magnetoresistive RAM (Everspin) — niche non-volatile memory; fundamentals actively strengthening but 6-9 month thesis; RS 2.26x outperforming SPY despite -38% offHi = recovery not leadership yet; CMF distribution into the bounce; 3/4 MA — wait for 20m confirmation + CMF flip before treating as actionable',
    'PLTR': 'Palantir — AI/data analytics platform (AIP + Foundry + Gotham); A+ quality, government + commercial flywheel; 0/4 MA — price pulled back below all MAs, structure rebuilding; valuation stretched (high P/E growth premium); wait for MA reclaim before treating as actionable entry',
    'HUBS': 'HubSpot — CRM/marketing platform; grade A not A+ yet (OM 3.3%, NM 3.0%, ROE 5.0% below threshold); 0/4 MA, -69% from highs; engine intact — RevG 23.4%, FCF 7.4%, D/EV 0.033 (clean debt); margin thesis is the watch item — OM crossing 10% + NM crossing 5% = auto-qualifies A+; not actionable until margin data confirms the inflection',
    'NEM': 'Newmont — world\'s largest gold miner (A+); 1/4 MA after gold cycle pullback — price below 10w/20w/10m but 20m support holding; FullCoil 14.6% still wide; OM 61.4%, NM 33.9%, FCF 8.7%, D/EV 0.049; Newcrest acquisition added copper assets (dual GLD + partial COPX theme); gold structural bid intact (central bank buying, de-dollarization); not actionable until MAs reclaim — watch 10m ($101) as first line to cross',
    'MCO': 'Moody\'s — credit rating duopoly (with SPGI); every debt issuance globally needs a Moody\'s or S&P rating — structural toll collector on global capital markets; OM 45.7%, NM 31.7%, ROE 71.4%, D/EV 0.089, FCF 2.9%, RevG 8.1%; 2/4 MA, price below 10m ($470) and 20m ($473) — both monthly MAs clustered tight; watch $470 as the line to reclaim; great businesses deserve tracking even before alignment',
    'SPGI': 'S&P Global — credit rating + financial data duopoly (with MCO); S&P 500 index licensing, Platts commodity data, Market Intelligence platform; pricing power permanent, toll collector on every index fund globally; 0/4 MA — watch for structure recovery alongside MCO',
    'NOW': 'ServiceNow — enterprise workflow automation platform; grade A (OM borderline); but world-class business moat — deep IT workflow integration means switching cost is near-permanent; 0/4 MA, -58% from highs; every large enterprise runs on ServiceNow; watch for margin inflection to A+ and MA structure recovery',
    'BRK-B': 'Berkshire Hathaway — Buffett\'s compounding machine; insurance float + diversified operating businesses + massive equity portfolio; A+ quality, no debt, permanent capital structure; 3/4 MA with MTF squeeze active (daily + weekly + monthly MAs all compressed simultaneously) — rarest structural signal; value + coil = deliberate move when it unwinds; no 2026 earnings growth catalyst visible — watch for 4/4 reclaim as trigger, not before',
    'SCHW': 'Charles Schwab — brokerage + banking; 4/4 aligned, -2.7% from 52w high, weekly FullCoil ●2.1% (very tight), AD↑ OBV↑; weekly-only coil — daily spread 9.2% wide, not MTF; caution: CMF ~0 at highs, no volume conviction yet; watch for CMF to turn +0.05+ as confirmation weekly coil is loading for upside rather than fading',
    'GOOGL': 'Alphabet — Search + YouTube + Cloud moat intact; earnings beat triggered positioning unwind, gapped below 10wSMA/20wSMA/10mSMA in a single week; 1/4 MA, -22% from highs; 10mSMA ($321) is the first recovery gate — price sitting $2 below it; 20mSMA ($252) is long-term floor; business did not change, price did; watch for 10mSMA reclaim to rebuild toward 2/4',
    'ACLS': 'Axcelis Technologies — pure-play ion implantation equipment; SiC (silicon carbide) strategic bet: SiC power devices need ~100x more implant steps than silicon — EV inverters, industrial power; switching costs real (fab qualification 6-18 months, yield risk); cycle-bottom OM 4% masks peak OM of 20%+; FY0 -21% on EV softness + China export restrictions; watch OM > 10% + ROE > 10% as the quality trigger, not MA reclaim',
}

# Cyclical names — commodity / inventory / capex cycle drivers, plus a couple
# of non-commodity cycle types (solar rate-sensitivity, crypto volume) added
# 2026-09-12 since they're genuinely cyclical but don't fit any of the
# original categories.
# At ≤2/4 MA alignment these go to Cycle Watch, not Special Mention
# Entry logic: cycle-thesis based, not MA reclaim
#
# This set is static/hand-maintained — it does NOT auto-update when new
# cyclical names are added to UNIVERSE/WATCHLIST/dividend elsewhere. Audited
# 2026-09-12 (self-described "cyclical"/"cycle" language in a ticker's own
# comment, cross-checked against membership here) and found 13 names that
# had drifted out of sync; added below. Re-run that audit periodically
# rather than assuming this stays current on its own.
#
# Re-audited 2026-12-07 — already drifted again in under 3 months: LNG/APA/
# EXE/NTR/EXP/GPOR were all explicitly called "cyclical" in their own
# screener.py comments but missing here. Added below (LNG/APA added UNIVERSE
# 2026-12-07; EXE added UNIVERSE 2026-12-07; NTR/EXP added WATCHLIST
# 2026-11-24; GPOR added WATCHLIST 2026-09-21, missed in the prior audit).
CYCLICALS = {
    # Memory semis — inventory cycle
    'MU', 'WDC', 'STX',
    # Semi equipment — fab capex cycle
    'AMAT', 'LRCX', 'KLAC', 'PLAB', 'ACLS', 'KEYS', 'AEIS', 'MKSI',
    # Cyclical semis — end-market cycle
    'INTC', 'ON', 'NXPI', 'TXN', 'QCOM', 'ADI', 'MCHP', 'MXL', 'SITM', 'LSCC',
    # Energy — commodity cycle
    'XOM', 'CVX', 'COP', 'OXY', 'SLB', 'HAL', 'MPC', 'PSX', 'VLO', 'CHRD', 'REPX', 'DINO',
    'LNG', 'APA',  # added 2026-12-07 re-audit — LNG/APA both in screener.py UNIVERSE, missing here since this set drifted out of sync again
    # Natural gas E&P — pure commodity price exposure
    'EQT', 'AR', 'RRC',
    'EXE', 'GPOR',  # added 2026-12-07 re-audit — same drift as above
    # Materials / metals
    'FCX', 'NUE', 'CLF', 'NEM', 'AEM', 'WPM', 'MOS', 'CF', 'CENX',  # X removed — acquired by Nippon Steel, delisted; CENX added 2026-09-12 — aluminum had no representative
    'NTR',  # added 2026-12-07 re-audit — potash, same bucket as MOS/CF
    # Met coal — steel production input cycle
    'AMR',
    # Industrials — capex / construction cycle
    'CAT', 'DE', 'CMI', 'EMR', 'NVT',
    'EXP',  # added 2026-12-07 re-audit — cement/gypsum, construction-cycle demand same as this bucket's theme
    # Solar — policy/rate-sensitive demand cycle, not commodity/capex; two
    # different demand drivers under one label: ENPH is residential
    # (mortgage/HELOC rate sensitivity), NXT is utility-scale (project
    # finance + IRA/ITC policy cycle) — added together 2026-09-12
    'ENPH', 'NXT',
    # Crypto-ecosystem — not commodity/capex; two different cycle drivers
    # under one label: COIN is trading/transaction volume (crypto market
    # activity), CRCL is Fed rate cycle (interest income on USDC's Treasury
    # reserves — its own comment explicitly says "NOT a trading platform,
    # contrast with COIN") — added together 2026-09-12
    'COIN', 'CRCL',
}

TICKERS = list(dict.fromkeys(UNIVERSE + WATCHLIST + EXTRA + list(SPECIAL_MENTION.keys()) + list(CYCLICALS)))

def ma_score(ticker, spy_13w_ratio=1.0):
    import time
    for _attempt in range(3):
        try:
            hist  = yf.Ticker(ticker).history(period='2y', interval='1wk')
            break
        except Exception:
            if _attempt < 2:
                time.sleep(2 + _attempt * 2)
            else:
                return None
    try:
        close = hist['Close'].dropna()
        if len(close) < 40:
            return None
        price = float(close.iloc[-1])
        ma10w = float(close.tail(10).mean())
        ma20w = float(close.tail(20).mean())
        ma35w = float(close.tail(35).mean()) if len(close) >= 35 else ma20w
        ma50w = float(close.tail(50).mean()) if len(close) >= 50 else ma20w
        ma10m = float(close.tail(43).mean())
        ma20m = float(close.tail(87).mean()) if len(close) >= 87 else float(close.mean())
        score = sum([price > ma10w, price > ma20w, price > ma10m, price > ma20m])
        wmas  = [ma10w, ma20w, ma35w, ma50w]
        w_spread  = round((1 if ma10w >= ma50w else -1) * (max(wmas) - min(wmas)) / price * 100, 2)
        st_spread = round((1 if ma10w >= ma20w else -1) * abs(ma10w - ma20w) / price * 100, 2)
        vol = hist['Volume'].dropna()
        if len(vol) >= 11:
            vol_ratio = round(float(vol.iloc[-2]) / float(vol.iloc[-11:-1].mean()), 2)
        else:
            vol_ratio = None
        slope_up = (float(close.tail(10).mean()) > float(close.iloc[-14:-4].mean())) if len(close) >= 14 else True

        # CMF (Chaikin Money Flow) — 20-week
        # Measures whether volume is weighted toward closes near the high (accumulation)
        # or near the low (distribution). Range -1 to +1.
        # >+0.10 = accumulation  <-0.10 = distribution  in-between = neutral
        cmf = 0.0
        ad_arrow, obv_arrow, ad_div = '→', '→', None
        try:
            high = hist['High'].dropna()
            low  = hist['Low'].dropna()
            idx  = close.index.intersection(vol.index).intersection(high.index).intersection(low.index)
            ca = close.loc[idx]; ha = high.loc[idx]; la = low.loc[idx]; va = vol.loc[idx]
            c20 = ca.tail(20); h20 = ha.tail(20); l20 = la.tail(20); v20 = va.tail(20)
            hl      = (h20 - l20).replace(0, float('nan'))
            mfm     = ((c20 - l20) - (h20 - c20)) / hl
            mfv     = mfm.fillna(0) * v20
            vol_sum = float(v20.sum())
            cmf     = round(float(mfv.sum()) / vol_sum, 3) if vol_sum > 0 else 0.0
            # A/D Line + OBV — 13-week slope for divergence detection
            # A/D Line: cumulative money flow volume — rising = accumulation regardless of price
            # OBV: directional volume — confirms or contradicts price trend
            if len(ca) >= 14:
                hl_a     = (ha - la).replace(0, float('nan'))
                ad_line  = ((((ca - la) - (ha - ca)) / hl_a).fillna(0) * va).cumsum()
                ad_up    = float(ad_line.iloc[-1]) > float(ad_line.iloc[-14])
                obv_dir  = ca.diff().apply(lambda x: 1.0 if x > 0 else (-1.0 if x < 0 else 0.0))
                obv_line = (va * obv_dir).cumsum()
                obv_up   = float(obv_line.iloc[-1]) > float(obv_line.iloc[-14])
                ad_arrow  = '↑' if ad_up  else '↓'
                obv_arrow = '↑' if obv_up else '↓'
                price_up  = price > float(ca.iloc[-14])
                if ad_up and not price_up:
                    ad_div = 'bull'   # smart money accumulating while price weak
                elif not ad_up and price_up:
                    ad_div = 'bear'   # distribution into price strength
        except:
            cmf = 0.0

        # % from 52-week high — proximity to highs = momentum context
        high_52w      = float(close.tail(52).max()) if len(close) >= 52 else float(close.max())
        pct_from_high = round((price - high_52w) / high_52w * 100, 1)

        # RS vs SPY — 13-week relative performance ratio
        # >1.0 = outperforming SPY  <1.0 = underperforming  <0.80 = lagging flag
        rs = None
        if spy_13w_ratio and spy_13w_ratio != 1.0 and len(close) >= 14:
            stock_13w_ratio = float(close.iloc[-1]) / float(close.iloc[-14])
            rs = round(stock_13w_ratio / spy_13w_ratio, 2)

        return {
            't': ticker, 'p': round(price, 2), 's': score,
            'w_spread': w_spread, 'st_spread': st_spread,
            'vol_ratio': vol_ratio, 'slope_up': slope_up,
            'cmf': cmf, 'rs': rs, 'pct_from_high': pct_from_high,
            'ma10w': round(ma10w, 2), 'ma20w': round(ma20w, 2),
            'ma35w': round(ma35w, 2), 'ma50w': round(ma50w, 2),
            'ad_arrow': ad_arrow, 'obv_arrow': obv_arrow, 'ad_div': ad_div,
        }
    except:
        return None


def daily_squeeze_data(ticker):
    try:
        hist  = yf.Ticker(ticker).history(period='6mo', interval='1d')
        close = hist['Close'].dropna()
        if len(close) < 50:
            return None
        price = float(close.iloc[-1])
        ma10d = float(close.tail(10).mean())
        ma20d = float(close.tail(20).mean())
        ma35d = float(close.tail(35).mean()) if len(close) >= 35 else ma20d
        ma50d = float(close.tail(50).mean())
        dmas      = [ma10d, ma20d, ma35d, ma50d]
        d_spread  = round((1 if ma10d >= ma50d else -1) * (max(dmas) - min(dmas)) / price * 100, 2)
        slope_up  = ma10d > float(close.iloc[-11:-1].mean()) if len(close) >= 11 else True
        cmf = 0.0
        try:
            high = hist['High'].dropna(); low = hist['Low'].dropna(); vol = hist['Volume'].dropna()
            idx  = close.index.intersection(vol.index).intersection(high.index).intersection(low.index)
            c20  = close.loc[idx].tail(20); h20 = high.loc[idx].tail(20)
            l20  = low.loc[idx].tail(20);   v20 = vol.loc[idx].tail(20)
            hl   = (h20 - l20).replace(0, float('nan'))
            mfv  = (((c20 - l20) - (h20 - c20)) / hl).fillna(0) * v20
            vs   = float(v20.sum())
            cmf  = round(float(mfv.sum()) / vs, 3) if vs > 0 else 0.0
        except:
            pass
        return {
            't': ticker, 'p': round(price, 2),
            'd_spread': d_spread, 'slope_up': slope_up, 'cmf': cmf,
            'ma10d': round(ma10d, 2), 'ma20d': round(ma20d, 2),
            'ma35d': round(ma35d, 2), 'ma50d': round(ma50d, 2),
        }
    except:
        return None


def monthly_squeeze_data(ticker):
    try:
        hist  = yf.Ticker(ticker).history(period='5y', interval='1mo')
        close = hist['Close'].dropna()
        if len(close) < 20:
            return None
        price = float(close.iloc[-1])
        ma3m  = float(close.tail(3).mean())
        ma6m  = float(close.tail(6).mean())
        ma10m = float(close.tail(10).mean())
        ma20m = float(close.tail(20).mean())
        mmas      = [ma3m, ma6m, ma10m, ma20m]
        m_spread  = round((1 if ma3m >= ma20m else -1) * (max(mmas) - min(mmas)) / price * 100, 2)
        slope_up  = ma3m > float(close.iloc[-4:-1].mean()) if len(close) >= 4 else True
        cmf = 0.0
        try:
            high = hist['High'].dropna(); low = hist['Low'].dropna(); vol = hist['Volume'].dropna()
            idx  = close.index.intersection(vol.index).intersection(high.index).intersection(low.index)
            c6   = close.loc[idx].tail(6); h6 = high.loc[idx].tail(6)
            l6   = low.loc[idx].tail(6);   v6 = vol.loc[idx].tail(6)
            hl   = (h6 - l6).replace(0, float('nan'))
            mfv  = (((c6 - l6) - (h6 - c6)) / hl).fillna(0) * v6
            vs   = float(v6.sum())
            cmf  = round(float(mfv.sum()) / vs, 3) if vs > 0 else 0.0
        except:
            pass
        return {
            't': ticker, 'p': round(price, 2),
            'm_spread': m_spread, 'slope_up': slope_up, 'cmf': cmf,
            'ma3m': round(ma3m, 2), 'ma6m': round(ma6m, 2),
            'ma10m': round(ma10m, 2), 'ma20m': round(ma20m, 2),
        }
    except:
        return None


# ── HTML helpers ─────────────────────────────────────────────────────────────

def _c_rs(v):
    if v is None:  return '#8b949e'
    if v >= 1.20:  return '#3fb950'
    if v <  0.80:  return '#f85149'
    return '#e6edf3'

def _c_cmf(v):
    if v >  0.10: return '#3fb950'
    if v < -0.10: return '#d29922'
    return '#8b949e'

def _c_hi(v):
    if v >= -3:  return '#3fb950'
    if v >= -10: return '#e6edf3'
    return '#8b949e'

def _c_grade(g):
    if g == 'A+': return '#3fb950'
    if g == 'A':  return '#58a6ff'
    return '#8b949e'

def _c_ma(s):
    if s == 4: return '#3fb950'
    if s == 3: return '#d29922'
    return '#8b949e'

def _c_spread(v):
    """Color a squeeze spread by its sign (bullish MA order vs bearish) --
    added 2026-12-14. The sign already encodes MA order (set in ma_score()/
    daily_squeeze_data()/monthly_squeeze_data()), but was printed in plain
    uncolored text, making a bearish/cracked reading (e.g. HIG: w_spread
    -0.23%, tight only because price broke -6% below the whole MA cluster,
    not because it was coiling) visually indistinguishable from a genuine
    bullish coil at a glance -- directly how that got mistaken for a real
    squeeze. Color, not a logic change -- the ●/○ tightness flag and the
    MTF gate's own direction requirement are unaffected by this."""
    return '#3fb950' if v >= 0 else '#f85149'


def _c_trend(arrow):
    if arrow == '↑': return '#3fb950'
    if arrow == '↓': return '#f85149'
    return '#8b949e'

def _c_ad(arrow):
    if arrow == '↑': return '#3fb950'
    if arrow == '↓': return '#f85149'
    return '#8b949e'


def _nh_nl_banner(snap_path='breadth_snapshot.json'):
    """Returns an HTML banner with Elder NH/NL breadth reading, or empty string on error."""
    import json, os
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), snap_path)
        with open(path) as f:
            snap = json.load(f)
        nh       = snap.get('nh_count', 0)
        nl       = snap.get('nl_count', 0)
        prev_nh  = snap.get('prev_nh', nh)
        ratio    = nh / max(nl, 1)
        nh_trend = '↑' if nh > prev_nh else ('↓' if nh < prev_nh else '→')

        if ratio >= 2.0 and nh_trend in ('↑', '→'):
            border = '#3fb950'; icon = '✓'
            msg    = 'Breadth expanding — NH&gt;2× NL, setups have market tailwind'
        elif ratio <= 0.5 or (nh_trend == '↓' and ratio < 1.0):
            border = '#f85149'; icon = '⚠'
            msg    = 'Breadth deteriorating — even 4/4 setups face headwind; size defensively'
        else:
            border = '#e3b341'; icon = '~'
            msg    = 'Mixed breadth — proceed with selectivity; confirm individual RS and CMF'

        ratio_s = f'{ratio:.1f}×'
        return (
            f'<div style="background:#161b22;border:1px solid {border}40;border-left:3px solid {border};'
            f'border-radius:6px;padding:10px 16px;margin-bottom:18px;font-size:11px;color:#e6edf3">'
            f'<span style="color:{border};font-weight:700">{icon} Elder NH/NL Breadth:</span>'
            f'&nbsp; NH <strong>{nh}</strong> · NL <strong>{nl}</strong>'
            f' · ratio <strong style="color:{border}">{ratio_s}</strong>'
            f' · NH trend <strong style="color:{border}">{nh_trend}</strong>'
            f' &nbsp;—&nbsp; <span style="color:{border}">{msg}</span>'
            f'<span style="color:#484f58;font-size:10px;margin-left:12px">NH = within 3% of 52w high · NL = within 3% of 52w low · Quality Growth Universe</span>'
            f'</div>'
        )
    except Exception:
        return ''


def _build_swing_rows(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST):
    """Weekly swing areas: 10wSMA > 20wSMA (uptrend) + pulled back -4% to -25% + near 10w/20w SMA."""
    rows = []
    for r in valid:
        hi = r.get('pct_from_high', 0) or 0
        ma10 = r.get('ma10w'); ma20 = r.get('ma20w')
        if not (ma10 and ma20): continue
        if ma10 <= ma20: continue
        if not (-25 <= hi <= -4): continue
        p10 = (r['p'] - ma10) / ma10 * 100
        p20 = (r['p'] - ma20) / ma20 * 100
        if abs(p10) > 5 and abs(p20) > 5: continue
        tag = '~10wSMA' if abs(p10) <= abs(p20) else '~20wSMA'
        rows.append((r, hi, p10, p20, tag))
    rows.sort(key=lambda x: abs(x[2]))    # tightest to 10wSMA first
    return rows


def _build_cycle_watch_rows(valid, rs_map, cmf_map, CYCLICALS, special_mention=None):
    """Cyclicals at ≤2/4 MA — cycle-thesis entries, not structure entries."""
    rows = []
    for r in valid:
        if r['t'] not in CYCLICALS: continue
        if r['s'] > 2: continue
        note = (special_mention or {}).get(r['t'], '')
        if not note:
            hi  = r.get('pct_from_high', 0) or 0
            note = (f"{r['s']}/4 MA · {hi:+.1f}% from highs · "
                    f"cycle-thesis entry — watch for inventory/demand turn, not MA reclaim")
        rows.append((r, note))
    rows.sort(key=lambda x: x[0].get('pct_from_high', 0))  # deepest cycle first
    return rows


def _cycle_watch_html(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST, CYCLICALS, special_mention=None):
    rows = _build_cycle_watch_rows(valid, rs_map, cmf_map, CYCLICALS, special_mention)
    if not rows:
        return ''

    def src_tag(t):
        return 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')

    body = ''
    for r, note in rows:
        t    = r['t']
        rs   = rs_map.get(t)
        hi   = r.get('pct_from_high', 0) or 0
        cmf  = cmf_map.get(t, 0.0)
        rs_s = f'{rs:.2f}x' if rs is not None else '—'
        lag  = ' ↓' if (rs is not None and rs < 0.80) else ''
        rs_c = _c_rs(rs)
        hi_c = '#3fb950' if hi >= -3 else ('#d29922' if hi >= -10 else ('#e6edf3' if hi >= -25 else '#f85149'))
        cmf_c = _c_cmf(cmf)
        ma_c  = _c_ma(r['s'])
        auto_badge = '<span style="color:#484f58;font-size:10px">[auto] </span>' if note.startswith('[auto]') else ''
        note_text  = note[7:] if note.startswith('[auto]') else note
        body += (
            f'<tr>'
            f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
            f'<td class="ticker">{t}</td>'
            f'<td style="color:{ma_c}">{r["s"]}/4</td>'
            f'<td>${r["p"]:,.2f}</td>'
            f'<td style="color:{rs_c}">{rs_s}{lag}</td>'
            f'<td style="color:{hi_c}">{hi:+.1f}%</td>'
            f'<td style="color:{cmf_c}">{cmf:+.2f}</td>'
            f'<td style="color:#8b949e;font-size:11px">{auto_badge}{note_text}</td>'
            f'</tr>'
        )

    return (
        f'<div class="sh" style="color:#e3b341">⟳ Cycle Watch — {len(rows)} names</div>'
        f'<div class="sub">Cyclical names (semis · energy · materials · industrials) at ≤2/4 MA alignment. '
        f'MA structure is a <em>lagging</em> signal here — entry logic is cycle-thesis based '
        f'(inventory trough · commodity repricing · capex restart), not MA reclaim. '
        f'Sorted deepest from 52w high first.</div>'
        f'<table><thead><tr>'
        f'<th></th><th>Ticker</th><th>MA</th><th>Price</th>'
        f'<th>RS vs SPY</th><th>offHi</th><th>CMF</th><th>Note</th>'
        f'</tr></thead><tbody>{body}</tbody></table>'
    )


def _weekly_swing_html(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST):
    swing = _build_swing_rows(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST)
    if not swing:
        return ''

    def src_tag(t):
        return 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')

    body = ''
    for r, hi, p10, p20, tag in swing:
        t   = r['t']
        rs  = rs_map.get(t)
        cmf = cmf_map.get(t, 0.0)
        rs_s  = f'{rs:.2f}×' if rs is not None else '—'
        hi_s  = f'{hi:+.1f}%'
        p10_s = f'{p10:+.1f}%'
        p20_s = f'{p20:+.1f}%'
        rs_c  = '#3fb950' if rs and rs >= 1.20 else ('#f85149' if rs and rs < 0.80 else '#e6edf3')
        hi_c  = '#3fb950' if hi >= -3 else ('#d29922' if hi >= -10 else '#e6edf3')
        cmf_c = '#3fb950' if cmf >= 0.10 else ('#f85149' if cmf <= -0.10 else '#8b949e')
        tag_c = '#3fb950' if '10w' in tag else '#58a6ff'
        s = r['s']; p = r['p']; ma_c = _c_ma(s)
        body += (
            f'<tr>'
            f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
            f'<td class="ticker">{t}</td>'
            f'<td style="color:{ma_c}">{s}/4</td>'
            f'<td>${p:,.2f}</td>'
            f'<td style="color:{rs_c}">{rs_s}</td>'
            f'<td style="color:{hi_c}">{hi_s}</td>'
            f'<td style="color:{cmf_c}">{cmf:+.2f}</td>'
            f'<td style="color:{tag_c};font-size:11px">{tag}</td>'
            f'<td style="color:#8b949e;font-size:11px">{p10_s} / {p20_s}</td>'
            f'</tr>'
        )

    return (
        f'<div class="sh">↗ Weekly Swing Areas — {len(swing)} names</div>'
        f'<div class="sub">Weekly uptrend (10wSMA &gt; 20wSMA) · pulled back −4% to −25% from 52w high · '
        f'near 10w or 20w SMA support. Sorted by closeness to 10wSMA — tightest to support first.</div>'
        f'<table><thead><tr>'
        f'<th></th><th>Ticker</th><th>MA</th><th>Price</th>'
        f'<th>RS vs SPY</th><th>offHi</th><th>CMF</th><th>Support</th><th>vs 10w / 20w</th>'
        f'</tr></thead><tbody>{body}</tbody></table>'
    )


def build_aligned_html(valid, aligned, grades, partial, promos,
                       squeezed, st_squeezed, rs_map, hi_map, cmf_map,
                       special_mention, now, UNIVERSE, WATCHLIST, m_cmf_map=None,
                       daily_squeezed=None, monthly_squeezed=None, mtf_set=None,
                       pullback_watch=None, cycle_watch=None, CYCLICALS=None,
                       short_map=None, squeeze_watch=None, sector_map=None):

    def src_tag(t):
        return 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')

    score_map = {r['t']: r['s'] for r in valid}
    _mtf = mtf_set or set()

    _short_map = short_map or {}

    def aligned_row(r, g):
        t    = r['t']
        rs   = rs_map.get(t)
        hi   = hi_map.get(t)
        cmf  = cmf_map.get(t, 0.0)
        ad   = r.get('ad_arrow', '→')
        obv  = r.get('obv_arrow', '→')
        div  = r.get('ad_div')
        rs_s = f'{rs:.2f}x' if rs is not None else '—'
        hi_s = f'{hi:+.1f}%' if hi is not None else '—'
        lag  = ' ↓' if (rs is not None and rs < 0.80) else ''
        div_s = (' <span style="color:#d29922;font-size:10px" title="A/D bullish divergence">◆</span>' if div == 'bull'
                 else (' <span style="color:#8b949e;font-size:10px" title="A/D bearish divergence">◇</span>' if div == 'bear' else ''))
        sd = _short_map.get(t, (None, None))
        short_pct, dtc = sd if sd else (None, None)
        spct_s = f'{short_pct:.1f}%' if short_pct is not None else '—'
        dtc_color = '#d29922' if (dtc or 0) >= 5 else ('#e3b341' if (dtc or 0) >= 3 else '#8b949e')
        dtc_s  = f'<span style="color:{dtc_color}">{dtc:.1f}d</span>' if dtc is not None else '<span style="color:#484f58">—</span>'
        # Perfect setup: A+ quality + strong accumulation + outperforming + both vol indicators up
        perfect = (g == 'A+' and cmf > 0.10 and (rs or 0) > 1.0 and ad == '↑' and obv == '↑')
        row_cls = ' class="perfect"' if perfect else ''
        dot = '<span style="color:#3fb950;font-size:10px" title="Clean setup: A+ · CMF>+0.10 · RS>1.0x · AD↑ OBV↑">●</span> ' if perfect else ''
        return (f'<tr{row_cls}>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td class="ticker">{dot}{t}</td>'
                f'<td style="color:{_c_grade(g)};font-weight:600">{g}</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                f'<td style="color:{_c_hi(hi or 0)}">{hi_s}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td><span style="color:{_c_ad(ad)}">{ad}</span> <span style="color:{_c_ad(obv)}">{obv}</span>{div_s}</td>'
                f'<td style="color:#8b949e;font-size:11px">{spct_s}</td>'
                f'<td style="font-size:11px">{dtc_s}</td>'
                f'</tr>')

    def partial_row(r):
        t    = r['t']
        rs   = rs_map.get(t)
        hi   = hi_map.get(t)
        cmf  = cmf_map.get(t, 0.0)
        ad   = r.get('ad_arrow', '→')
        obv  = r.get('obv_arrow', '→')
        div  = r.get('ad_div')
        rs_s = f'{rs:.2f}x' if rs is not None else '—'
        hi_s = f'{hi:+.1f}%' if hi is not None else '—'
        lag  = ' ↓' if (rs is not None and rs < 0.80) else ''
        div_s = (' <span style="color:#d29922;font-size:10px" title="A/D bullish divergence">◆</span>' if div == 'bull'
                 else (' <span style="color:#8b949e;font-size:10px" title="A/D bearish divergence">◇</span>' if div == 'bear' else ''))
        return (f'<tr>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td class="ticker">{t}</td>'
                f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                f'<td style="color:{_c_hi(hi or 0)}">{hi_s}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td><span style="color:{_c_ad(ad)}">{ad}</span> <span style="color:{_c_ad(obv)}">{obv}</span>{div_s}</td>'
                f'<td style="color:{_c_ma(r["s"])}">{r["s"]}/4</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'</tr>')

    def squeeze_row(r):
        t     = r['t']
        cmf   = r.get('cmf', 0.0)
        rs    = r.get('rs')
        hi    = r.get('pct_from_high', 0.0)
        slp   = '<span style="color:#3fb950">▲</span>' if r.get('slope_up') else '<span style="color:#f85149">▼</span>'
        flag  = '●' if abs(r['w_spread']) < 3.0 else ('○' if abs(r['w_spread']) < 5.0 else '')
        rs_s  = f'{rs:.2f}x' if rs is not None else '—'
        lag   = ' ↓' if (rs is not None and rs < 0.80) else ''
        return (f'<tr>'
                f'<td class="ticker">{t}</td>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td style="color:{_c_ma(r["s"])}">{r["s"]}/4</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_spread(r["w_spread"])}">{flag} {r["w_spread"]:.1f}%</td>'
                f'<td>{slp}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma10w"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma20w"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma35w"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma50w"]:,.2f}</td>'
                f'</tr>')

    def st_row(r):
        t     = r['t']
        cmf   = r.get('cmf', 0.0)
        rs    = r.get('rs')
        hi    = r.get('pct_from_high', 0.0)
        slp   = '<span style="color:#3fb950">▲</span>' if r.get('slope_up') else '<span style="color:#f85149">▼</span>'
        flag  = '●' if abs(r['st_spread']) < 2.0 else ('○' if abs(r['st_spread']) < 4.0 else '')
        rs_s  = f'{rs:.2f}x' if rs is not None else '—'
        lag   = ' ↓' if (rs is not None and rs < 0.80) else ''
        return (f'<tr>'
                f'<td class="ticker">{t}</td>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td style="color:{_c_ma(r["s"])}">{r["s"]}/4</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_spread(r["st_spread"])}">{flag} {r["st_spread"]:.1f}%</td>'
                f'<td>{slp}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma10w"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma20w"]:,.2f}</td>'
                f'<td style="color:{_c_ma(r["s"])}">{r["w_spread"]:.1f}%</td>'
                f'</tr>')

    def daily_row(r):
        t    = r['t']
        ws   = score_map.get(t)
        hi   = hi_map.get(t, 0.0)
        cmf  = r.get('cmf', 0.0)
        slp  = '<span style="color:#3fb950">▲</span>' if r.get('slope_up') else '<span style="color:#f85149">▼</span>'
        flag = '●' if abs(r['d_spread']) < 3.0 else ('○' if abs(r['d_spread']) < 5.0 else '')
        star = '<span style="color:#d29922" title="MTF">★</span> ' if t in _mtf else ''
        ws_s = f'{ws}/4' if ws is not None else '—'
        return (f'<tr>'
                f'<td class="ticker">{star}{t}</td>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td style="color:{_c_ma(ws or 0)}">{ws_s}</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_spread(r["d_spread"])}">{flag} {r["d_spread"]:.1f}%</td>'
                f'<td>{slp}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma10d"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma20d"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma35d"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma50d"]:,.2f}</td>'
                f'</tr>')

    def monthly_row(r):
        t    = r['t']
        ws   = score_map.get(t)
        hi   = hi_map.get(t, 0.0)
        cmf  = r.get('cmf', 0.0)
        slp  = '<span style="color:#3fb950">▲</span>' if r.get('slope_up') else '<span style="color:#f85149">▼</span>'
        flag = '●' if abs(r['m_spread']) < 3.0 else ('○' if abs(r['m_spread']) < 5.0 else '')
        star = '<span style="color:#d29922" title="MTF">★</span> ' if t in _mtf else ''
        ws_s = f'{ws}/4' if ws is not None else '—'
        return (f'<tr>'
                f'<td class="ticker">{star}{t}</td>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td style="color:{_c_ma(ws or 0)}">{ws_s}</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_spread(r["m_spread"])}">{flag} {r["m_spread"]:.1f}%</td>'
                f'<td>{slp}</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma3m"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma6m"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma10m"]:,.2f}</td>'
                f'<td style="color:#484f58;font-size:11px">${r["ma20m"]:,.2f}</td>'
                f'</tr>')

    # Assemble section rows
    aligned_rows = ''
    for label, subset in [('A+ — structure + quality', [(r,g) for r,g in zip(aligned,grades) if g=='A+']),
                           ('A — structure + quality',  [(r,g) for r,g in zip(aligned,grades) if g=='A']),
                           ('Watchlist / not yet qualifying', [(r,g) for r,g in zip(aligned,grades) if g=='—'])]:
        if subset:
            aligned_rows += f'<tr class="grp"><td colspan="10">{label}</td></tr>'
            for r, g in sorted(subset, key=lambda x: x[0]['t']):
                aligned_rows += aligned_row(r, g)

    def _top_n_plus_mtf(sorted_list, n, mtf_set):
        """Top-N rows by tightness, plus any MTF-set member whose own rank
        fell outside that cutoff -- fixed 2026-12-14 after finding a real
        inconsistency: the '* MULTI-TIMEFRAME SQUEEZE' headline count draws
        from the raw, unbounded mtf_set (pure threshold pass/fail across all
        three timeframes), independent of which rows survive each table's
        top-20/25 truncation by rank. A name genuinely in mtf_set (e.g. HIG,
        confirmed live: weekly rank 0/572, monthly rank 0/565, but daily rank
        36/574 -- just outside that table's top 20) could be counted toward
        the MTF headline while having nowhere to visually appear in one of
        the three tables a reader would check to confirm it. MTF is explicitly
        the rarest, highest-conviction signal this screen finds -- it should
        never be the one case silently excluded from view by a sort cutoff."""
        top = sorted_list[:n]
        top_tickers = {r['t'] for r in top}
        extra = [r for r in sorted_list[n:] if r['t'] in mtf_set and r['t'] not in top_tickers]
        return top + extra

    partial_rows = ''.join(partial_row(r) for r in partial)
    squeeze_rows = ''.join(squeeze_row(r) for r in _top_n_plus_mtf(squeezed, 25, _mtf))
    st_rows      = ''.join(st_row(r) for r in st_squeezed[:20])

    _ds = sorted([r for r in (daily_squeezed or []) if r],   key=lambda r: abs(r['d_spread']))
    _ms = sorted([r for r in (monthly_squeezed or []) if r], key=lambda r: abs(r['m_spread']))
    daily_rows   = ''.join(daily_row(r) for r in _top_n_plus_mtf(_ds, 20, _mtf))
    monthly_rows = ''.join(monthly_row(r) for r in _top_n_plus_mtf(_ms, 20, _mtf))

    mtf_color = '#d29922' if _mtf else '#484f58'
    mtf_section = ''
    if _mtf:
        mtf_names = ' &nbsp;·&nbsp; '.join(
            f'<span style="font-weight:600;color:#d29922">{t}</span>' for t in sorted(_mtf))
        mtf_section = (
            f'<div class="sh" style="color:#d29922">★ Multi-Timeframe Squeeze — {len(_mtf)} names</div>'
            f'<div class="sub">Daily + Weekly + Monthly all compressed simultaneously — rarest structural setup.</div>'
            f'<div style="background:#161b22;border:1px solid #d29922;border-radius:6px;'
            f'padding:12px 16px;margin-bottom:20px;font-size:13px">{mtf_names}</div>'
        )

    _swing_data   = _build_swing_rows(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST)
    swing_section = _weekly_swing_html(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST)

    _cw_data      = cycle_watch or []
    _CYCLICALS    = CYCLICALS or set()
    cycle_section = _cycle_watch_html(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST, _CYCLICALS, special_mention)

    _sqz_watch = squeeze_watch or []
    def _c_dtc(dtc):
        if dtc is None: return '#484f58'
        return '#f85149' if dtc >= 5 else ('#d29922' if dtc >= 3 else '#8b949e')

    squeeze_watch_section = ''
    if _sqz_watch:
        sqz_rows = ''
        for t, p, g, spct, dtc, cmf_v, rs_v, hi_v in _sqz_watch:
            flag   = '<span style="color:#f85149;font-weight:600" title="DTC ≥ 5 — high squeeze risk">⚡</span>' if (dtc or 0) >= 5 else ''
            spct_s = f'{spct:.1f}%' if spct is not None else '—'
            dtc_s  = f'{dtc:.1f}d' if dtc is not None else '—'
            rs_s   = f'{rs_v:.2f}x' if rs_v is not None else '—'
            hi_s   = f'{hi_v:+.1f}%' if hi_v is not None else '—'
            src    = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            # Perfect squeeze: A+ + strong CMF + outperforming + high DTC
            sqz_perfect = (g == 'A+' and cmf_v > 0.10 and (rs_v or 0) > 1.0 and (dtc or 0) >= 3)
            row_cls = ' class="perfect"' if sqz_perfect else ''
            dot = '<span style="color:#3fb950;font-size:10px" title="Clean setup: A+ · CMF>+0.10 · RS>1.0x · DTC≥3">●</span> ' if sqz_perfect else ''
            sqz_rows += (f'<tr{row_cls}>'
                         f'<td style="color:#8b949e;font-size:11px">[{src}]</td>'
                         f'<td class="ticker">{dot}{flag}{t}</td>'
                         f'<td style="color:{_c_grade(g)};font-weight:600">{g}</td>'
                         f'<td>${p:,.2f}</td>'
                         f'<td style="color:#8b949e">{spct_s}</td>'
                         f'<td style="color:{_c_dtc(dtc)};font-weight:600">{dtc_s}</td>'
                         f'<td style="color:{_c_cmf(cmf_v)}">{cmf_v:+.2f}</td>'
                         f'<td style="color:{_c_rs(rs_v)}">{rs_s}</td>'
                         f'<td style="color:{_c_hi(hi_v or 0)}">{hi_s}</td>'
                         f'</tr>')
        squeeze_watch_section = (
            f'<div class="sh" style="color:#f85149">⚡ Short Squeeze Watch — {len(_sqz_watch)} names</div>'
            f'<div class="sub">4/4 aligned · DTC ≥ 3 days · CMF &gt; 0 — high short interest + accumulation = squeeze setup. '
            f'<span style="color:#f85149">⚡ DTC ≥ 5 = elevated risk</span> &nbsp;·&nbsp; '
            f'Short% = % of float shorted &nbsp;·&nbsp; DTC = days to cover (short shares ÷ avg daily vol).</div>'
            f'<table><thead><tr>'
            f'<th></th><th>Ticker</th><th>Grade</th><th>Price</th>'
            f'<th>Short%</th><th>DTC</th><th>CMF</th><th>RS vs SPY</th><th>offHi</th>'
            f'</tr></thead><tbody>{sqz_rows}</tbody></table>'
        )

    sm_rows = ''
    for t, note in special_mention.items():
        r = next((x for x in valid if x['t'] == t), None)
        if r:
            rs  = rs_map.get(t)
            hi  = hi_map.get(t, 0.0)
            cmf = cmf_map.get(t, 0.0)
            rs_s = f'{rs:.2f}x' if rs is not None else '—'
            lag  = ' ↓' if (rs is not None and rs < 0.80) else ''
            mc   = (m_cmf_map or {}).get(t, (None, None, '→'))
            if mc[0] is not None:
                mcmf_cell = (f'<span style="color:{_c_cmf(mc[0])}">{mc[0]:+.2f}</span>'
                             f'<span style="color:{_c_trend(mc[2])};font-weight:600"> {mc[2]}</span>')
            else:
                mcmf_cell = '<span style="color:#484f58">—</span>'
            auto_badge = '<span style="color:#484f58;font-size:10px">[auto] </span>' if note.startswith('[auto]') else ''
            note_text  = note[7:] if note.startswith('[auto]') else note
            sig = sm_signal(rs, mc[2])
            sig_color = '#3fb950' if sig == '◎' else ('#f85149' if sig == '⚠' else '#8b949e')
            sig_label = 'base building' if sig == '◎' else ('distributing' if sig == '⚠' else 'mixed')
            sig_cell  = f'<span style="color:{sig_color};font-weight:600">{sig}</span><span style="color:{sig_color};font-size:10px"> {sig_label}</span>'
            ad  = r.get('ad_arrow', '→')
            obv = r.get('obv_arrow', '→')
            div = r.get('ad_div')
            if div == 'bull':
                div_badge = f' <span style="color:#d29922;font-size:10px" title="A/D rising while price weak — smart money accumulating">◆bull</span>'
            elif div == 'bear':
                div_badge = f' <span style="color:#8b949e;font-size:10px" title="A/D falling while price rises — distribution">◇bear</span>'
            else:
                div_badge = ''
            flow_cell = (f'<span style="color:{_c_ad(ad)}">AD:{ad}</span>'
                         f' <span style="color:{_c_ad(obv)}">OBV:{obv}</span>{div_badge}')
            sm_rows += (f'<tr>'
                        f'<td class="ticker">{t}</td>'
                        f'<td style="color:{_c_ma(r["s"])}">{r["s"]}/4</td>'
                        f'<td>${r["p"]:,.2f}</td>'
                        f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                        f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                        f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                        f'<td>{mcmf_cell}</td>'
                        f'<td>{flow_cell}</td>'
                        f'<td>{sig_cell}</td>'
                        f'<td style="color:#8b949e;font-size:11px">{auto_badge}{note_text}</td>'
                        f'</tr>')

    promo_rows = ''.join(
        f'<tr><td style="color:#8b949e;font-size:11px">[W]</td>'
        f'<td class="ticker">{t}</td>'
        f'<td style="color:{_c_grade(g)}">{g}</td>'
        f'<td>${p:.2f}</td><td style="color:{_c_ma(ma)}">{ma}/4 MA</td></tr>'
        for t, p, g, ma in promos
    )

    _pw = pullback_watch or []
    def pw_row(r, g):
        t    = r['t']
        rs   = rs_map.get(t)
        hi   = hi_map.get(t, 0.0)
        cmf  = cmf_map.get(t, 0.0)
        ad   = r.get('ad_arrow', '→')
        obv  = r.get('obv_arrow', '→')
        div  = r.get('ad_div')
        rs_s = f'{rs:.2f}x' if rs is not None else '—'
        lag  = ' ↓' if (rs is not None and rs < 0.80) else ''
        div_s = (' <span style="color:#d29922;font-size:10px" title="A/D bullish divergence">◆</span>' if div == 'bull'
                 else (' <span style="color:#8b949e;font-size:10px" title="A/D bearish divergence">◇</span>' if div == 'bear' else ''))
        return (f'<tr>'
                f'<td style="color:#8b949e;font-size:11px">[{src_tag(t)}]</td>'
                f'<td class="ticker">{t}</td>'
                f'<td style="color:{_c_grade(g)};font-weight:600">{g}</td>'
                f'<td>${r["p"]:,.2f}</td>'
                f'<td style="color:{_c_rs(rs)}">{rs_s}{lag}</td>'
                f'<td style="color:{_c_hi(hi)}">{hi:+.1f}%</td>'
                f'<td style="color:{_c_cmf(cmf)}">{cmf:+.2f}</td>'
                f'<td><span style="color:{_c_ad(ad)}">{ad}</span> <span style="color:{_c_ad(obv)}">{obv}</span>{div_s}</td>'
                f'<td style="color:#484f58;font-size:11px">20w ${r["ma20w"]:,.2f}</td>'
                f'</tr>')
    pw_rows = ''.join(pw_row(r, g) for r, g in _pw)

    n_aplus = sum(1 for _, g in zip(aligned, grades) if g == 'A+')
    n_a     = sum(1 for _, g in zip(aligned, grades) if g == 'A')

    # Sector heatmap
    _sm = sector_map or {}
    _ABBREV = {
        'Technology': 'Technology', 'Industrials': 'Industrials',
        'Healthcare': 'Healthcare', 'Financial Services': 'Financials',
        'Consumer Cyclical': 'Cons. Cyc.', 'Consumer Defensive': 'Cons. Def.',
        'Basic Materials': 'Materials', 'Communication Services': 'Comms',
        'Energy': 'Energy', 'Real Estate': 'Real Estate', 'Utilities': 'Utilities',
    }
    from collections import defaultdict
    _sec_counts = defaultdict(lambda: {'n': 0, 'aplus': 0, 'a': 0})
    for r, g in zip(aligned, grades):
        sec = _sm.get(r['t'], '')
        if sec:
            _sec_counts[sec]['n'] += 1
            if g == 'A+': _sec_counts[sec]['aplus'] += 1
            elif g == 'A': _sec_counts[sec]['a'] += 1

    def _heatmap_tile(sec, d):
        label = _ABBREV.get(sec, sec)
        n, ap, a = d['n'], d['aplus'], d['a']
        bar_w = max(4, int(n / max(v['n'] for v in _sec_counts.values()) * 80))
        a_span = ('<span style="color:#58a6ff">A:' + str(a) + '</span>') if a else ''
        return (
            '<div style="background:#161b22;border:1px solid #21262d;border-radius:8px;'
            'padding:10px 14px;min-width:120px;flex:0 0 auto">'
            '<div style="color:#8b949e;font-size:10px;text-transform:uppercase;letter-spacing:.05em;margin-bottom:4px">' + label + '</div>'
            '<div style="color:#3fb950;font-size:20px;font-weight:600">' + str(n) + '</div>'
            '<div style="height:3px;background:#21262d;border-radius:2px;margin:4px 0">'
            '<div style="width:' + str(bar_w) + '%;height:100%;background:#3fb950;border-radius:2px"></div></div>'
            '<div style="font-size:10px;color:#8b949e">'
            '<span style="color:#3fb950">A+:' + str(ap) + '</span>'
            + ('&nbsp;&nbsp;' + a_span if a_span else '') +
            '</div></div>'
        )

    _sorted_secs = sorted(_sec_counts.items(), key=lambda x: -x[1]['n'])
    _heatmap_tiles = ''.join(_heatmap_tile(s, d) for s, d in _sorted_secs)
    sector_heatmap_html = (
        f'<div class="sh">Sector Heatmap — 4/4 Aligned Quality Universe</div>'
        f'<div style="color:#8b949e;font-size:11px;margin-bottom:8px">Where structural strength is concentrating inside our quality universe right now — not a market-wide sector view</div>'
        f'<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:28px">{_heatmap_tiles}</div>'
    ) if _sec_counts else ''

    css = """
      *{box-sizing:border-box;margin:0;padding:0}
      body{background:#0d1117;color:#e6edf3;font-family:'SF Mono','Fira Code',monospace;font-size:13px;padding:28px 32px}
      h1{font-size:18px;font-weight:600;margin-bottom:4px}
      .meta{color:#8b949e;font-size:12px;margin-bottom:24px}
      .summary{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:28px}
      .stat{background:#161b22;border:1px solid #21262d;border-radius:8px;padding:12px 20px}
      .stat-val{font-size:22px;font-weight:600}
      .stat-lbl{font-size:11px;color:#8b949e;margin-top:2px}
      .sh{font-size:12px;font-weight:600;color:#58a6ff;margin:28px 0 6px;text-transform:uppercase;letter-spacing:.04em}
      .sub{color:#8b949e;font-size:11px;margin-bottom:8px}
      table{border-collapse:collapse;width:100%;margin-bottom:4px}
      th{color:#8b949e;font-weight:400;font-size:11px;text-align:left;padding:4px 12px 6px 8px;border-bottom:1px solid #21262d;white-space:nowrap}
      td{padding:5px 12px 5px 8px;border-bottom:1px solid #161b22;white-space:nowrap}
      tr:hover td{background:#161b22}
      .ticker{font-weight:600;color:#e6edf3}
      tr.grp td{background:#161b22;color:#8b949e;font-size:11px;padding:6px 8px 4px;letter-spacing:.05em;text-transform:uppercase;border-bottom:none}
      .legend{color:#8b949e;font-size:11px;margin-top:8px}
      tr.perfect td{background:rgba(63,185,80,0.06);border-bottom:1px solid rgba(63,185,80,0.12)}
      tr.perfect:hover td{background:rgba(63,185,80,0.12)}
    """

    guide_css = """
      details.guide{background:#161b22;border:1px solid #21262d;border-radius:6px;margin-bottom:18px;font-size:11px}
      details.guide summary{padding:8px 14px;cursor:pointer;color:#8b949e;user-select:none;list-style:none}
      details.guide summary::before{content:'▶ ';font-size:9px}
      details[open].guide summary::before{content:'▼ ';font-size:9px}
      details.guide .guide-body{padding:12px 16px 14px;border-top:1px solid #21262d;display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px 24px}
      .gi{display:flex;gap:8px;align-items:baseline}
      .gi-key{color:#e6edf3;font-weight:700;min-width:80px;flex-shrink:0}
      .gi-val{color:#8b949e;line-height:1.5}
      .guide-home{float:right;color:#58a6ff;font-size:10px;text-decoration:none}
    """

    breadth_banner = _nh_nl_banner()

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Aligned — {now}</title><style>{css}{guide_css}</style></head><body>
<h1>Aligned Screener <a class="guide-home" href="index.html">← Home</a></h1>
<div class="meta">{now} · universe + watchlist · {len(valid)} fetched</div>

{breadth_banner}
<details class="guide">
  <summary>How to read this screen</summary>
  <div class="guide-body">
    <div class="gi"><span class="gi-key">4/4 Aligned</span><span class="gi-val">Price above all four MAs — 10w, 20w, 10-month, 20-month. Full structural confirmation across all timeframes.</span></div>
    <div class="gi"><span class="gi-key">RS vs SPY</span><span class="gi-val">13-week return vs S&amp;P 500. &gt;1.0x = outperforming. 1.15x = 15% stronger than index.</span></div>
    <div class="gi"><span class="gi-key">CMF</span><span class="gi-val">Chaikin Money Flow. &gt;+0.10 = clear accumulation. &lt;-0.10 = distribution. ~0 = no conviction.</span></div>
    <div class="gi"><span class="gi-key">AD OBV</span><span class="gi-val">↑↑ = A/D Line + OBV both rising — institutions accumulating. ↓↓ = distribution. Mixed = unclear.</span></div>
    <div class="gi"><span class="gi-key">◆ bull div</span><span class="gi-val">A/D Line rising while price is weak — smart money accumulating before price confirms. Strongest early signal.</span></div>
    <div class="gi"><span class="gi-key">◇ bear div</span><span class="gi-val">A/D Line falling while price rises — distribution into strength.</span></div>
    <div class="gi"><span class="gi-key">FullCoil</span><span class="gi-val">Four MAs compressed together — energy building. Coil + CMF+ + RS &gt;1.0x = highest-conviction setup.</span></div>
    <div class="gi"><span class="gi-key">Short% / DTC</span><span class="gi-val">Short% = % of float currently sold short. DTC (Days to Cover) = short shares ÷ avg daily volume — how many days shorts need to buy back. DTC ≥ 3 = meaningful fuel. DTC ≥ 5 = elevated squeeze risk. High DTC + CMF &gt;0 = shorts caught wrong-footed while smart money accumulates.</span></div>
    <div class="gi"><span class="gi-key">● green row</span><span class="gi-val">All signals aligned: A+ quality · CMF &gt;+0.10 · RS &gt;1.0x · AD↑ OBV↑. Cleanest setup on the screen — no conflicting signals.</span></div>
    <div class="gi"><span class="gi-key">Best setup</span><span class="gi-val">4/4 Aligned · CMF &gt;+0.10 · RS &gt;1.10x · ↑↑ AD OBV — then cross-check quality grade in <a href="quality_screener.html">Quality Screener</a>.</span></div>
  </div>
</details>


<div class="summary">
  <div class="stat"><div class="stat-val" style="color:#3fb950">{len(aligned)}</div><div class="stat-lbl">4/4 Aligned</div></div>
  <div class="stat"><div class="stat-val" style="color:#3fb950">{n_aplus}</div><div class="stat-lbl">A+ Grade</div></div>
  <div class="stat"><div class="stat-val" style="color:#58a6ff">{n_a}</div><div class="stat-lbl">A Grade</div></div>
  <div class="stat"><div class="stat-val" style="color:#d29922">{len(partial)}</div><div class="stat-lbl">3/4 Near-Aligned</div></div>
  <div class="stat"><div class="stat-val">{len(promos)}</div><div class="stat-lbl">Promo Candidates</div></div>
  <div class="stat"><div class="stat-val" style="color:{'#d29922' if _pw else '#484f58'}">{len(_pw)}</div><div class="stat-lbl">Pullback Watch</div></div>
  <div class="stat"><div class="stat-val" style="color:{mtf_color}">{"★ " if _mtf else ""}{len(_mtf)}</div><div class="stat-lbl">MTF Squeeze</div></div>
  <div class="stat"><div class="stat-val" style="color:{'#58a6ff' if _swing_data else '#484f58'}">{len(_swing_data)}</div><div class="stat-lbl">Swing Areas</div></div>
  <div class="stat"><div class="stat-val" style="color:{'#e3b341' if _cw_data else '#484f58'}">{len(_cw_data)}</div><div class="stat-lbl">Cycle Watch</div></div>
  <div class="stat"><div class="stat-val" style="color:{'#f85149' if _sqz_watch else '#484f58'}">{"⚡ " if _sqz_watch else ""}{len(_sqz_watch)}</div><div class="stat-lbl">Short Squeeze</div></div>
</div>

{sector_heatmap_html}
{mtf_section}
{swing_section}
<div class="sh">4/4 Aligned — {len(aligned)} names</div>
<table><thead><tr>
  <th></th><th>Ticker</th><th>Grade</th><th>Price</th><th>RS vs SPY</th><th>% from 52wH</th><th>CMF</th><th>AD OBV</th><th>Short%</th><th>DTC</th>
</tr></thead><tbody>{aligned_rows}</tbody></table>
<div class="legend"><span style="color:#3fb950">●</span> = clean setup (A+ · CMF&gt;+0.10 · RS&gt;1.0x · AD↑ OBV↑) &nbsp;·&nbsp; RS = 13w price vs SPY &nbsp;·&nbsp; offHi = % below 52w high &nbsp;·&nbsp; CMF &gt;+0.10 accumulation / &lt;–0.10 distribution &nbsp;·&nbsp;
AD/OBV = A/D Line + On Balance Volume 13w slope &nbsp;·&nbsp; <span style="color:#d29922">◆</span> bullish divergence (A/D↑ price↓) &nbsp;·&nbsp;
<span style="color:#f85149">↓ = RS &lt; 0.80 lagging</span> &nbsp;·&nbsp; Short% = % float shorted &nbsp;·&nbsp; <span style="color:#d29922">DTC ≥ 5d = high squeeze risk</span></div>

<div class="sh">3/4 Near-Aligned — {len(partial)} names</div>
<table><thead><tr>
  <th></th><th>Ticker</th><th>RS vs SPY</th><th>% from 52wH</th><th>CMF</th><th>AD OBV</th><th>MA</th><th>Price</th>
</tr></thead><tbody>{partial_rows}</tbody></table>

{'<div class="sh">Promotion Candidates</div><table><thead><tr><th></th><th>Ticker</th><th>Grade</th><th>Price</th><th>MA</th></tr></thead><tbody>' + promo_rows + '</tbody></table>' if promos else ''}

<div class="sh">Special Mention — Teasing / Puzzling Setups</div>
<div class="sub">Structure building or price dislocated — not yet actionable but worth watching closely. &nbsp;Mth CMF = 6-month monthly CMF + trend vs prior 6 months (↑ rising / ↓ falling / → flat). &nbsp;Vol Flow = A/D Line + OBV 13w slope — <span style="color:#d29922">◆bull</span> = A/D rising while price weak (smart money accumulating). &nbsp;<span style="color:#3fb950">◎ base building</span> = MthCMF ↑ &nbsp;·&nbsp; <span style="color:#f85149">⚠ distributing</span> = MthCMF ↓ + RS &lt; 1.0 &nbsp;·&nbsp; <span style="color:#8b949e">→ mixed</span> = conflicting signals.</div>
<table><thead><tr>
  <th>Ticker</th><th>MA</th><th>Price</th><th>RS vs SPY</th><th>offHi</th><th>CMF (wkly)</th><th>Mth CMF</th><th>Vol Flow</th><th>Signal</th><th>Note</th>
</tr></thead><tbody>{sm_rows}</tbody></table>

{'<div class="sh" style="color:#d29922">↘ Pullback Watch — ' + str(len(_pw)) + ' names</div><div class="sub">A+/A quality at 2/4 MA — long-term structure intact (10m/20m holding), short-term MAs broken. Different from Special Mention: weeks away from reclaiming, not months. Watch 20w MA as first gate back to 3/4.</div><table><thead><tr><th></th><th>Ticker</th><th>Grade</th><th>Price</th><th>RS vs SPY</th><th>offHi</th><th>CMF</th><th>AD OBV</th><th>Reclaim</th></tr></thead><tbody>' + pw_rows + '</tbody></table>' if _pw else ''}

{squeeze_watch_section}

{cycle_section}

<div class="sh">Weekly Squeeze — FullCoil (top 25)</div>
<div class="sub">● &lt;3% very tight &nbsp; ○ 3–5% building &nbsp; Slp = 10w MA slope &nbsp; CMF &gt;+0.10 accumulation / &lt;–0.10 distribution &nbsp; RS vs SPY 13w &nbsp; offHi = % from 52w high</div>
<table><thead><tr>
  <th>Ticker</th><th></th><th>MA</th><th>Price</th><th>Spread</th>
  <th>Slp</th><th>CMF</th><th>RS</th><th>offHi</th>
  <th>10w MA</th><th>20w MA</th><th>35w MA</th><th>50w MA</th>
</tr></thead><tbody>{squeeze_rows}</tbody></table>

<div class="sh">ST Squeeze — 10w/20w Convergence (top 20)</div>
<div class="sub">● &lt;2% very tight &nbsp; ○ 2–4% building &nbsp; Slp = 10w MA slope &nbsp; FullCoil = 10w–50w spread for context</div>
<table><thead><tr>
  <th>Ticker</th><th></th><th>MA</th><th>Price</th><th>Gap</th>
  <th>Slp</th><th>CMF</th><th>RS</th><th>offHi</th>
  <th>10w MA</th><th>20w MA</th><th>FullCoil</th>
</tr></thead><tbody>{st_rows}</tbody></table>

<div class="sh">Daily Squeeze — FullCoil 10d/20d/35d/50d (top 20)</div>
<div class="sub">● &lt;3% very tight &nbsp; ○ 3–5% building &nbsp; Slp = 10d MA slope &nbsp; CMF = 20-day &nbsp; Wkly MA = weekly 4/4 score &nbsp; ★ = also MTF (all 3 TFs tight)</div>
<table><thead><tr>
  <th>Ticker</th><th></th><th>Wkly MA</th><th>Price</th><th>Daily Spread</th>
  <th>Slp</th><th>CMF</th><th>offHi</th><th>10d MA</th><th>20d MA</th><th>35d MA</th><th>50d MA</th>
</tr></thead><tbody>{daily_rows}</tbody></table>

<div class="sh">Monthly Squeeze — FullCoil 3m/6m/10m/20m (top 20)</div>
<div class="sub">● &lt;3% very tight &nbsp; ○ 3–5% building &nbsp; Slp = 3m MA slope &nbsp; CMF = 6-month &nbsp; Wkly MA = weekly 4/4 score &nbsp; ★ = also MTF (all 3 TFs tight)</div>
<table><thead><tr>
  <th>Ticker</th><th></th><th>Wkly MA</th><th>Price</th><th>Mthly Spread</th>
  <th>Slp</th><th>CMF</th><th>offHi</th><th>3m MA</th><th>6m MA</th><th>10m MA</th><th>20m MA</th>
</tr></thead><tbody>{monthly_rows}</tbody></table>

<div class="legend" style="margin-top:28px">
  <span style="color:#3fb950">■</span> RS ≥ 1.20 outperforming &nbsp;
  <span style="color:#f85149">■</span> RS &lt; 0.80 lagging &nbsp;
  <span style="color:#3fb950">■</span> CMF &gt;+0.10 accumulation &nbsp;
  <span style="color:#d29922">■</span> CMF &lt;–0.10 distribution &nbsp;
  <span style="color:#3fb950">■</span> offHi ≥ –3% near 52w high
</div>
<div class="legend" style="margin-top:6px">
  ● filled = very tight squeeze (FullCoil &lt;3%, ST Gap &lt;2%) — coil compressed, energy highest &nbsp;·&nbsp;
  ○ unfilled = building squeeze (FullCoil 3–5%, ST Gap 2–4%) — compressing but not fully wound &nbsp;·&nbsp;
  blank = spread still wide, no squeeze
</div>
<div class="legend" style="margin-top:6px">For informational purposes only. Market dynamics change constantly — these outputs are auto-generated from Yahoo Finance data and may not reflect current conditions. Not tailored financial advice. Not a recommendation to buy, sell, or hold any security. Always do your own research.</div>
</body></html>"""


def monthly_cmf_trend(ticker, n=6):
    """Monthly CMF for n months vs prior n months — trend for base-building names."""
    try:
        hist  = yf.Ticker(ticker).history(period='3y', interval='1mo')
        close = hist['Close'].dropna()
        high  = hist['High'].dropna()
        low   = hist['Low'].dropna()
        vol   = hist['Volume'].dropna()
        idx   = close.index.intersection(vol.index).intersection(high.index).intersection(low.index)
        if len(idx) < n * 2:
            return None, None, '→'

        def _cmf(c, h, l, v):
            hl  = (h - l).replace(0, float('nan'))
            mfm = ((c - l) - (h - c)) / hl
            vs  = float(v.sum())
            return round(float((mfm.fillna(0) * v).sum()) / vs, 3) if vs > 0 else 0.0

        c = close.loc[idx]; h = high.loc[idx]; l = low.loc[idx]; v = vol.loc[idx]
        cur   = _cmf(c.iloc[-n:],      h.iloc[-n:],      l.iloc[-n:],      v.iloc[-n:])
        prior = _cmf(c.iloc[-n*2:-n],  h.iloc[-n*2:-n],  l.iloc[-n*2:-n],  v.iloc[-n*2:-n])

        trend = '↑' if cur > prior + 0.05 else ('↓' if cur < prior - 0.05 else '→')
        return cur, prior, trend
    except:
        return None, None, '→'


def grade_ticker(ticker):
    d = get_fundamentals(ticker)
    if d is None:
        return '—'
    if not passes_quality_filter(d):
        return '—'
    return quality_grade(d)

def short_data_ticker(ticker):
    """Return (short_pct_float, days_to_cover) or (None, None) on failure."""
    try:
        d = get_fundamentals(ticker)
        if d is None:
            return (None, None)
        return (d.get('short_pct_float'), d.get('days_to_cover'))
    except Exception:
        return (None, None)

_SECTOR_STATIC = {
    # EXTRA / SPECIAL_MENTION / CYCLICALS not in quality screener cache
    # Sectors are permanent — no need to fetch from yfinance
    'ACLS': 'Technology',      'AEM': 'Basic Materials',  'AMR': 'Basic Materials',
    'AR':   'Energy',          'CAT': 'Industrials',       'CLF': 'Basic Materials',
    'CMI':  'Industrials',     'COP': 'Energy',            'CVX': 'Energy',
    'DE':   'Industrials',     'EMR': 'Industrials',       'HAL': 'Energy',
    'LYFT': 'Technology',      'MOS': 'Basic Materials',   'MPC': 'Energy',
    'MRAM': 'Technology',      'NUE': 'Basic Materials',   'NXPI': 'Technology',
    'ON':   'Technology',      'OTLY': 'Consumer Defensive','OXY': 'Energy',
    'PSX':  'Energy',          'SLB': 'Energy',            'STX': 'Technology',
    'VLO':  'Energy',          'WDC': 'Technology',        'XOM': 'Energy',
}

def sector_ticker(ticker):
    try:
        _cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'screener_data_cache.json')
        with open(_cache_path) as _f:
            _cache = json.load(_f)
        d = _cache.get(ticker)
        if d and d.get('sector'):
            return d['sector']
        return _SECTOR_STATIC.get(ticker, 'Unknown')
    except Exception:
        return _SECTOR_STATIC.get(ticker, 'Unknown')

def auto_promote_tickers(promos, repo_path):
    """
    Auto-promote qualifying watchlist names to UNIVERSE in screener.py.
    Edits the file in-place, updates in-memory UNIVERSE/WATCHLIST, and commits.
    promos: list of (ticker, price, grade, ma_score)
    """
    if not promos:
        return
    import re, subprocess
    from pathlib import Path
    from datetime import date

    screener_path = Path(repo_path) / 'screener.py'
    src = screener_path.read_text()
    today = date.today().strftime('%Y-%m-%d')
    promoted = []

    skipped_locked = []
    for ticker, price, grade, ma in promos:
        if price < 20:
            continue  # $20 floor — don't promote below-floor names
        # Capture WATCHLIST comment if ticker has its own line
        m = re.search(rf"^\s+'{re.escape(ticker)}',[ \t]+#[ \t]+(.+)$", src, re.MULTILINE)
        watchlist_note = m.group(1).strip() if m else None

        # Manual override gate — same [LOCKED] convention already used in
        # auto_promote_from_radar() for FUTURE_RADAR, extended here 2026-09-12
        # after the mechanical pass/fail check promoted NTNX to UNIVERSE hours
        # after it was deliberately kept in WATCHLIST over a documented ROE
        # data artifact (see project_universe_watchlist_data_model memory).
        # The blunt filter has no way to see a documented override — this does.
        if watchlist_note and '[LOCKED]' in watchlist_note:
            skipped_locked.append(ticker)
            continue

        # Remove own-line entry (with or without comment)
        src = re.sub(rf"^\s+'{re.escape(ticker)}',[ \t]*(#[^\n]*)?\n", '', src, flags=re.MULTILINE)
        # Remove from multi-ticker line
        src = re.sub(rf"'{re.escape(ticker)}',[ \t]*", '', src)

        # Build and insert UNIVERSE entry before its closing ]
        note = f"{watchlist_note}; " if watchlist_note else ''
        pad  = ' ' * max(1, 24 - len(ticker))
        entry = f"    '{ticker}',{pad}# {note}auto-promoted {today} [grade {grade}, {ma}/4 MA]\n"
        src = re.sub(r'(\])\n(\n# Future contenders)', rf'{entry}]\n\2', src, count=1)

        # Update in-memory lists so rest of this run stays consistent
        if ticker not in UNIVERSE:
            UNIVERSE.append(ticker)
        if ticker in WATCHLIST:
            WATCHLIST.remove(ticker)

        promoted.append(ticker)

    if skipped_locked:
        print(f"\n  SKIPPED (locked, manual override in place): {', '.join(skipped_locked)}")

    if not promoted:
        return  # nothing left to write/commit — everything was locked or below the price floor

    screener_path.write_text(src)

    tickers_str = ', '.join(promoted)
    commit_msg = (f"screener: auto-promote {tickers_str} to UNIVERSE\n\n"
                  f"Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>")
    subprocess.run(['git', 'add', 'screener.py'], cwd=repo_path, capture_output=True)
    result = subprocess.run(['git', 'commit', '-m', commit_msg], cwd=repo_path, capture_output=True, text=True)
    status = 'committed' if result.returncode == 0 else f'commit failed: {result.stderr.strip()}'
    print(f"\n  AUTO-PROMOTED → UNIVERSE: {tickers_str}  ({status})")


def auto_promote_from_radar(repo_path):
    """
    Check FUTURE_RADAR names each run. Promote to WATCHLIST if ≤ 2 filters blocking
    (graduating from 'too early' to 'future contender'). Promote directly to UNIVERSE
    if passes_quality_filter() fully. Edits screener.py in-place and commits.
    """
    from screener import get_fundamentals, passes_quality_filter, quality_grade, failing_filters, FUTURE_RADAR
    import re, subprocess
    from pathlib import Path
    from datetime import date

    if not FUTURE_RADAR:
        return

    radar_tickers = list(FUTURE_RADAR.keys())
    print(f"  Checking {len(radar_tickers)} FUTURE_RADAR names for promotion/deterioration ...", flush=True)

    to_universe, to_watchlist, deteriorating = [], [], []
    for t in radar_tickers:
        if '[LOCKED]' in FUTURE_RADAR.get(t, ''):
            continue  # manual gate — only promote when specific conditions explicitly met
        d = get_fundamentals(t)
        if d is None:
            continue
        price = d.get('price') or 0
        if price < 20:
            continue  # $20 floor — don't promote below-floor names regardless of quality
        if passes_quality_filter(d):
            to_universe.append((t, quality_grade(d)))
        else:
            fails = failing_filters(d)
            if len(fails) <= 2:
                to_watchlist.append((t, quality_grade(d), fails))
            # Deterioration check — survival risk signals
            reasons = []
            dev  = d.get('debt_to_ev')
            fcf  = d.get('fcf_yield')
            revg = d.get('rev_growth')
            om   = d.get('operating_margin')
            if dev  is not None and dev  > 1.5:  reasons.append(f'D/EV {dev:.2f} (>1.5 — debt dominates EV)')
            if fcf  is not None and fcf  < -10:  reasons.append(f'FCF {fcf:.1f}% (<-10% — burning cash fast)')
            if revg is not None and revg < -20:  reasons.append(f'RevG {revg:.1f}% (<-20% — revenue collapsing)')
            if om   is not None and om   < -50:  reasons.append(f'OM {om:.1f}% (<-50% — deeply loss-making)')
            if reasons:
                deteriorating.append((t, reasons))

    if not to_universe and not to_watchlist:
        print(f"  FUTURE_RADAR — no promotions this run")

    if deteriorating:
        print(f"\n  ⚠  FUTURE_RADAR DETERIORATION FLAG — {len(deteriorating)} name(s) showing survival risk:")
        print(f"  {'─'*64}")
        for t, reasons in deteriorating:
            print(f"  ⚠  {t}: {' · '.join(reasons)}")
            print(f"       → consider removing from FUTURE_RADAR if trend continues")
        print()

    if not to_universe and not to_watchlist:
        return

    screener_path = Path(repo_path) / 'screener.py'
    src = screener_path.read_text()
    today = date.today().strftime('%Y-%m-%d')
    promoted = []

    for t, g in to_universe:
        note = FUTURE_RADAR.get(t, '')
        short_note = note.split(';')[0].strip() if note else t
        # Remove from FUTURE_RADAR dict
        src = re.sub(rf"^\s+'{re.escape(t)}':[^\n]+\n", '', src, flags=re.MULTILINE)
        # Add to UNIVERSE before closing ]
        pad  = ' ' * max(1, 24 - len(t))
        entry = f"    '{t}',{pad}# {short_note}; auto-promoted from FUTURE_RADAR {today} [grade {g}]\n"
        src = re.sub(r'(\])\n(\n# Future contenders)', rf'{entry}]\n\2', src, count=1)
        if t not in UNIVERSE:
            UNIVERSE.append(t)
        promoted.append(f'{t}→UNIVERSE')
        print(f"  AUTO-PROMOTED → UNIVERSE: {t} (grade {g}) — passes all quality filters")

    for t, g, fails in to_watchlist:
        note = FUTURE_RADAR.get(t, '')
        short_note = note.split(';')[0].strip() if note else t
        blocker_str = ', '.join(f"{n} {v}" for n, v, _ in fails)
        # Remove from FUTURE_RADAR dict
        src = re.sub(rf"^\s+'{re.escape(t)}':[^\n]+\n", '', src, flags=re.MULTILINE)
        # Add to WATCHLIST before its closing ]
        pad  = ' ' * max(1, 8 - len(t))
        entry = f"    '{t}',{pad}# {short_note}; auto-promoted from FUTURE_RADAR {today} [grade {g}, blocking: {blocker_str}]\n"
        src = re.sub(r'(\])\n(\n# Future radar)', rf'{entry}]\n\2', src, count=1)
        if t not in WATCHLIST:
            WATCHLIST.append(t)
        promoted.append(f'{t}→WATCHLIST')
        print(f"  AUTO-PROMOTED → WATCHLIST: {t} (grade {g}) — {len(fails)} blocker(s): {blocker_str}")

    screener_path.write_text(src)
    tickers_str = ', '.join(promoted)
    commit_msg = (f"screener: auto-promote from FUTURE_RADAR: {tickers_str}\n\n"
                  f"Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>")
    subprocess.run(['git', 'add', 'screener.py'], cwd=repo_path, capture_output=True)
    result = subprocess.run(['git', 'commit', '-m', commit_msg], cwd=repo_path, capture_output=True, text=True)
    status = 'committed' if result.returncode == 0 else f'commit failed: {result.stderr.strip()}'
    print(f"  FUTURE_RADAR promotions: {tickers_str}  ({status})")


def find_demotion_candidates(repo_path=None):
    """
    Pure scan, no side effects — check every UNIVERSE name for real
    deterioration. Returns a list of (ticker, fails, live_grade,
    recorded_grade, comment) candidates. Safe to call repeatedly to inspect
    results before auto_demote_tickers() actually writes/commits anything.

    Deliberately asymmetric with auto_promote_tickers(): that function can
    safely promote on passes_quality_filter() alone, because cleanly passing
    is unambiguous good news. This function CANNOT flag on
    passes_quality_filter() == False alone — dozens of UNIVERSE names are
    documented, deliberate structural exceptions (banks failing Debt/EV+FCF,
    REITs failing ROE, franchise models failing Debt/EV, etc.) that fail the
    blunt 6-gate check by design and correctly belong in UNIVERSE anyway.
    Confirmed live 2026-09-11: of 53 UNIVERSE names failing at least one
    gate, 52 were exactly this — documented exceptions, no action needed.

    The actual signal is DRIFT: the grade recorded in a ticker's own
    UNIVERSE comment is now worse than its live grade, or the ticker has a
    confirmed bare auto-promotion stub comment (literally starts with
    "auto-promoted", never given a real write-up) and is currently failing.
    A ticker with NO comment match at all is NOT treated as a stub — many
    UNIVERSE mega-caps (AAPL, MSFT, UNH, JPM, ...) are deliberately bundled
    on a bare multi-ticker line with zero per-ticker comments by design; no
    regex match there means "no information," not "confirmed empty write-up."
    Learned this the hard way 2026-09-11: an earlier version treated every
    non-match as a stub and wrongly flagged 26 well-known blue chips that
    were never actually reviewed for this at all.
    """
    from screener import UNIVERSE, get_fundamentals, passes_quality_filter, failing_filters, quality_grade
    import re
    from pathlib import Path
    from concurrent.futures import ThreadPoolExecutor

    repo_path = repo_path or '.'
    screener_path = Path(repo_path) / 'screener.py'
    src = screener_path.read_text()
    grade_order = {'A+': 4, 'A': 3, 'B': 2, 'C': 1}

    def check(t):
        try:
            d = get_fundamentals(t)
            if d is None or passes_quality_filter(d):
                return None
            return (t, failing_filters(d), quality_grade(d))
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(check, UNIVERSE))

    to_demote = []
    for r in results:
        if r is None:
            continue
        t, fails, live_grade = r
        m = re.search(rf"^\s+'{re.escape(t)}',[ \t]+#[ \t]+(.+)$", src, re.MULTILINE)
        if m is None:
            continue   # no per-ticker comment at all (e.g. bundled bare-list line) — no info, skip
        comment = m.group(1).strip()
        gm = re.search(r'grade ([AB]\+?)', comment)
        recorded_grade = gm.group(1) if gm else None
        drifted = bool(recorded_grade) and grade_order.get(recorded_grade, 0) > grade_order.get(live_grade, 0)
        confirmed_stub = comment.startswith('auto-promoted')
        if drifted or confirmed_stub:
            to_demote.append((t, fails, live_grade, recorded_grade, comment))

    return to_demote


def auto_demote_tickers(repo_path):
    """
    Demote UNIVERSE names showing real deterioration (see
    find_demotion_candidates() for the exact criteria) to WATCHLIST. Edits
    screener.py in-place, updates in-memory UNIVERSE/WATCHLIST, and commits.
    """
    from screener import UNIVERSE, WATCHLIST
    import re, subprocess
    from pathlib import Path
    from datetime import date

    to_demote = find_demotion_candidates(repo_path)
    if not to_demote:
        print(f"  UNIVERSE — no deterioration this run")
        return

    screener_path = Path(repo_path) / 'screener.py'
    src = screener_path.read_text()
    today = date.today().strftime('%Y-%m-%d')

    demoted = []
    for t, fails, live_grade, recorded_grade, old_comment in to_demote:
        blocker_str = ', '.join(f"{n} {v}" for n, v, _ in fails)
        drift_note = (f"was grade {recorded_grade}, now {live_grade}" if recorded_grade
                       else "no prior write-up on record")
        carry = f"{old_comment}; " if not old_comment.startswith('auto-promoted') else ''

        # Remove from UNIVERSE (own-line entry — confirmed to exist by find_demotion_candidates)
        src = re.sub(rf"^\s+'{re.escape(t)}',[ \t]*(#[^\n]*)?\n", '', src, flags=re.MULTILINE)

        # Add to WATCHLIST before its closing ] (same anchor auto_promote_from_radar
        # uses for its WATCHLIST insertion — the FUTURE_RADAR section header right
        # after WATCHLIST's closing bracket)
        pad = ' ' * max(1, 8 - len(t))
        entry = (f"    '{t}',{pad}# {carry}blocking: {blocker_str}; auto-demoted from UNIVERSE "
                 f"{today} [grade {live_grade}] — {drift_note}\n")
        src = re.sub(r'(\])\n(\n# Future radar)', rf'{entry}]\n\2', src, count=1)

        if t in UNIVERSE:
            UNIVERSE.remove(t)
        if t not in WATCHLIST:
            WATCHLIST.append(t)

        demoted.append(t)
        print(f"  AUTO-DEMOTED → WATCHLIST: {t} (grade {live_grade}) — {drift_note}, blocking: {blocker_str}")

    screener_path.write_text(src)

    tickers_str = ', '.join(demoted)
    commit_msg = (f"screener: auto-demote {tickers_str} to WATCHLIST\n\n"
                  f"Real deterioration or unreviewed auto-promotion, not a documented "
                  f"structural exception — see per-ticker drift note in the entry.\n\n"
                  f"Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>")
    subprocess.run(['git', 'add', 'screener.py'], cwd=repo_path, capture_output=True)
    result = subprocess.run(['git', 'commit', '-m', commit_msg], cwd=repo_path, capture_output=True, text=True)
    status = 'committed' if result.returncode == 0 else f'commit failed: {result.stderr.strip()}'
    print(f"  UNIVERSE demotions: {tickers_str}  ({status})")


def sm_signal(rs, mcmf_trend):
    """Signal tag for Special Mention names.
    ◎ base building = MthCMF turning up
    ⚠ distributing  = MthCMF falling + RS lagging
    → mixed          = conflicting signals
    """
    if mcmf_trend == '↑':
        return '◎'
    if mcmf_trend == '↓' and (rs is None or rs < 0.90):
        return '⚠'
    return '→'

if __name__ == '__main__':
    import sys, time as _time
    # Console verbosity: default is summary-only (counts + headers); the full
    # per-name breakdown of every section is still always written to
    # aligned_screener.html regardless of this flag — --verbose only affects
    # what prints to the terminal.
    verbose = '--verbose' in sys.argv
    # Fetch SPY reference once for RS calculation — retry on rate limit.
    # Degrade gracefully instead of exiting on failure -- fixed 2026-12-14 after
    # finding this exact `exit(1)` was the root cause of weekly_us.yml failing
    # roughly every other week for months (confirmed via run logs on 2026-11-16
    # and 2026-12-07, same error both times). This script sits early in that
    # workflow's long sequential pipeline -- a single SPY-fetch rate-limit here
    # was killing everything downstream, including the India screeners, alert
    # check, and the newsletter step at the very end, even though SPY's ratio is
    # only used for one secondary RS calculation, not anything this script's
    # core output depends on. A neutral ratio (1.0) just means RS reads slightly
    # less precisely that run -- a real but minor degradation, nowhere near
    # worth losing the entire week's pipeline over.
    spy_hist = None
    for _att in range(5):
        try:
            spy_hist = yf.Ticker('SPY').history(period='1y', interval='1wk')
            break
        except Exception:
            wait = 10 + _att * 10
            print(f"  SPY fetch rate-limited, retrying in {wait}s ...", flush=True)
            _time.sleep(wait)
    if spy_hist is None or spy_hist.empty:
        print("  WARNING: could not fetch SPY after retries — continuing with neutral RS ratio (1.0) instead of exiting")
        spy_13w_ratio = 1.0
    else:
        spy_close     = spy_hist['Close'].dropna()
        spy_13w_ratio = float(spy_close.iloc[-1]) / float(spy_close.iloc[-14]) if len(spy_close) >= 14 else 1.0
    ma_score_fn   = functools.partial(ma_score, spy_13w_ratio=spy_13w_ratio)

    print(f"\n  Fetching MA alignment for {len(TICKERS)} tickers ...", flush=True)

    with ThreadPoolExecutor(max_workers=20) as ex:
        results = list(ex.map(ma_score_fn, TICKERS))

    valid = [r for r in results if r]

    print(f"  Fetching daily squeeze for {len(TICKERS)} tickers ...", flush=True)
    with ThreadPoolExecutor(max_workers=20) as ex:
        daily_results = list(ex.map(daily_squeeze_data, TICKERS))

    print(f"  Fetching monthly squeeze for {len(TICKERS)} tickers ...", flush=True)
    with ThreadPoolExecutor(max_workers=20) as ex:
        monthly_results = list(ex.map(monthly_squeeze_data, TICKERS))

    daily_valid   = [r for r in daily_results   if r]
    monthly_valid = [r for r in monthly_results if r]

    aligned = sorted([r for r in valid if r['s'] == 4], key=lambda r: r['t'])
    partial = sorted([r for r in valid if r['s'] == 3], key=lambda r: r['t'])

    print(f"  Fetching grades for {len(aligned)} aligned names ...\n", flush=True)
    aligned_tickers = [r['t'] for r in aligned]
    with ThreadPoolExecutor(max_workers=10) as ex:
        grades = list(ex.map(grade_ticker, aligned_tickers))

    # Grades cache — fall back to last known grade on rate-limit miss
    import json as _json
    _cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'grades_cache.json')
    try:
        with open(_cache_path) as f:
            _gcache = _json.load(f)
    except Exception:
        _gcache = {}
    _fresh = sum(1 for g in grades if g != '—')
    if _fresh < len(grades) * 0.3:
        print(f"  Grades rate-limited ({_fresh}/{len(grades)} fresh) — falling back to cache", flush=True)
        grades = [g if g != '—' else _gcache.get(t, '—') for t, g in zip(aligned_tickers, grades)]
    # Update cache with any fresh grades
    for t, g in zip(aligned_tickers, grades):
        if g != '—':
            _gcache[t] = g
    with open(_cache_path, 'w') as f:
        _json.dump(_gcache, f)

    grade_map = dict(zip(aligned_tickers, grades))

    # Short interest data for all 4/4 aligned names (cache hit — no extra API calls)
    print(f"  Fetching short interest for {len(aligned_tickers)} aligned names ...", flush=True)
    with ThreadPoolExecutor(max_workers=10) as ex:
        short_data = list(ex.map(short_data_ticker, aligned_tickers))
    short_map = {t: sd for t, sd in zip(aligned_tickers, short_data)}

    # Sector heatmap — cache hits, get_fundamentals already called above
    with ThreadPoolExecutor(max_workers=10) as ex:
        sector_data = list(ex.map(sector_ticker, aligned_tickers))
    sector_map = dict(zip(aligned_tickers, sector_data))

    now     = datetime.utcnow().strftime('%b %d %Y  %H:%M UTC')
    aplus   = [(r['t'], r['p'], g) for r, g in zip(aligned, grades) if g == 'A+']
    a       = [(r['t'], r['p'], g) for r, g in zip(aligned, grades) if g == 'A']
    watch   = [(r['t'], r['p'], g) for r, g in zip(aligned, grades) if g == '—']
    rs_map  = {r['t']: r.get('rs')            for r in valid}
    hi_map  = {r['t']: r.get('pct_from_high') for r in valid}

    cmf_map = {r['t']: r.get('cmf', 0.0) for r in valid}

    def fmt_rs_hi(t):
        rs_val  = rs_map.get(t)
        hi_val  = hi_map.get(t)
        cmf_val = cmf_map.get(t, 0.0)
        rs_s    = f'{rs_val:.2f}x' if rs_val is not None else '  —  '
        hi_s    = f'{hi_val:+.1f}%' if hi_val is not None else '   —'
        lag     = ' ↓' if (rs_val is not None and rs_val < 0.80) else '  '
        cmf_s   = f'CMF {cmf_val:+.2f}'
        return f'RS {rs_s}{lag}  {hi_s} hi  {cmf_s}'

    print(f"  4/4 ALIGNED — {len(aligned)} names  ({now})")
    print(f"  {'─'*60}")

    if aplus:
        print(f"\n  A+ — structure + quality: {len(aplus)} names" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            for t, p, g in sorted(aplus):
                src = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
                print(f"  [{src}]  {t:8}  A+  ${p:>8.2f}   {fmt_rs_hi(t)}")

    if a:
        print(f"\n  A  — structure + quality: {len(a)} names" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            for t, p, g in sorted(a):
                src = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
                print(f"  [{src}]  {t:8}  A   ${p:>8.2f}   {fmt_rs_hi(t)}")

    if watch:
        print(f"\n  Watchlist / not yet qualifying: {len(watch)} names" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            for t, p, g in sorted(watch):
                src = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
                print(f"  [{src}]  {t:8}  —   ${p:>8.2f}   {fmt_rs_hi(t)}")

    # ── Short Squeeze Watch CLI ──────────────────────────────────────────────
    squeeze_watch = []
    for r, g in zip(aligned, grades):
        t = r['t']
        sd = short_map.get(t, (None, None))
        short_pct, dtc = sd if sd else (None, None)
        cmf_v = cmf_map.get(t, 0.0)
        if dtc is not None and dtc >= 3 and cmf_v > 0:
            squeeze_watch.append((t, r['p'], g, short_pct, dtc, cmf_v, rs_map.get(t), hi_map.get(t)))
    squeeze_watch.sort(key=lambda x: -(x[4] or 0))

    if squeeze_watch:
        print(f"\n  SHORT SQUEEZE WATCH — {len(squeeze_watch)} names (DTC ≥ 3 · CMF > 0 · 4/4 aligned)" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            print(f"  {'─'*72}")
            print(f"  {'Ticker':<8} {'Grd':<4} {'Price':>8}  {'Short%':>7}  {'DTC':>5}  {'CMF':>6}  {'RS':>6}  {'offHi':>6}")
            print(f"  {'─'*8} {'─'*4} {'─'*8}  {'─'*7}  {'─'*5}  {'─'*6}  {'─'*6}  {'─'*6}")
            for t, p, g, spct, dtc, cmf_v, rs_v, hi_v in squeeze_watch:
                src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
                flag  = '⚡' if (dtc or 0) >= 5 else ' '
                spct_s = f'{spct:.1f}%' if spct is not None else '  —  '
                dtc_s  = f'{dtc:.1f}d'  if dtc  is not None else '  —'
                rs_s   = f'{rs_v:.2f}x' if rs_v is not None else '  —  '
                hi_s   = f'{hi_v:+.1f}%' if hi_v is not None else '  —'
                print(f"  {flag}[{src}]  {t:8}  {g:<3}  ${p:>8.2f}  {spct_s:>7}  {dtc_s:>5}  {cmf_v:>+6.2f}  {rs_s:>6}  {hi_s:>6}")
            print(f"  ⚡ DTC ≥ 5 = high squeeze risk &nbsp; Short% ≥ 10% meaningful &nbsp; CMF > 0 = accumulation confirmed")
    else:
        print(f"\n  SHORT SQUEEZE WATCH — 0 names (DTC ≥ 3 + CMF > 0 + 4/4 aligned — none this run)")

    print(f"\n  3/4 NEAR-ALIGNED — {len(partial)} names" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*60}")
        for r in partial:
            src = 'U' if r['t'] in UNIVERSE else ('W' if r['t'] in WATCHLIST else 'X')
            print(f"  [{src}]  {r['t']:8}       ${r['p']:>8.2f}   {fmt_rs_hi(r['t'])}")

    # Promotion candidates — watchlist names now passing quality filters
    price_map = {r['t']: r['p'] for r in valid}
    score_map = {r['t']: r['s'] for r in valid}
    promos    = []
    near_miss = []
    for t in WATCHLIST:
        d = get_fundamentals(t)
        p  = price_map.get(t, 0)
        ma = score_map.get(t, 0)
        if d and passes_quality_filter(d):
            g = quality_grade(d)
            promos.append((t, round(p, 2), g, ma))
        elif ma >= 2:
            g = quality_grade(d) if d else '—'
            fails = failing_filters(d) if d else [('No data', '—', '—')]
            blockers = ', '.join(f"{n} {v} (need {thr})" for n, v, thr in fails)
            near_miss.append((t, round(p, 2), g, ma, blockers))
    promos.sort(key=lambda x: (0 if x[2]=='A+' else 1, x[0]))
    near_miss.sort(key=lambda x: -x[3])

    repo_path = os.path.dirname(os.path.abspath(__file__))
    auto_promote_tickers(promos, repo_path)
    auto_promote_from_radar(repo_path)
    auto_demote_tickers(repo_path)

    print(f"\n  WATCHLIST PROMOTION CANDIDATES — {len(promos)} qualifying")
    if promos and verbose:
        print(f"  {'─'*48}")
        for t, p, g, ma in promos:
            price_str = f'${p:.2f}' if p else '—'
            print(f"  [U]  {t:8}  {g:<3}  {price_str}  [{ma}/4 MA]  ✓ promoted to UNIVERSE")
    elif not promos:
        print(f"  none — all watchlist names below quality threshold")

    if near_miss:
        print(f"\n  NEAR-MISS (≥ 2/4 MA, quality blockers remaining): {len(near_miss)} names" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            print(f"  {'─'*48}")
            for t, p, g, ma, blockers in near_miss:
                price_str = f'${p:.2f}' if p else '—'
                print(f"  [W]  {t:8}  {g:<3}  {price_str}  [{ma}/4 MA]  blocking: {blockers}")

    # ── Auto-detect Special Mention ──────────────────────────────────────────
    # Quality name (A+/A) + structure broken (≤1/4) + far from highs (<-30%)
    # Manual SPECIAL_MENTION entries take precedence — richer notes, curated thesis
    auto_candidates = [r for r in valid
                       if ((r['s'] <= 1 and (r.get('pct_from_high') or 0) < -25)
                           or (r['s'] == 2 and (r.get('pct_from_high') or 0) < -45))
                       and r['t'] not in SPECIAL_MENTION
                       and r['t'] not in CYCLICALS
                       and (r['t'] in UNIVERSE or r['t'] in WATCHLIST)]
    auto_sm = {}
    if auto_candidates:
        print(f"  Auto-detecting Special Mention: {len(auto_candidates)} candidates ...", flush=True)
        with ThreadPoolExecutor(max_workers=10) as ex:
            auto_grades = list(ex.map(grade_ticker, [r['t'] for r in auto_candidates]))
        for r, g in zip(auto_candidates, auto_grades):
            if g == 'A+':
                hi = r.get('pct_from_high', 0)
                auto_sm[r['t']] = (f'[auto] A+ quality — {r["s"]}/4 MA, {hi:+.1f}% from highs; '
                                   f'structure dislocated, fundamentals intact; watch for MA recovery')

    # Manual entries override auto — merge with manual taking precedence
    combined_sm = {**auto_sm, **SPECIAL_MENTION}
    # Cyclicals get Cycle Watch instead of Special Mention — pre-filter here
    _cw_tickers_pre  = {r['t'] for r in valid if r['t'] in CYCLICALS and r['s'] <= 2}
    combined_sm_display = {t: note for t, note in combined_sm.items() if t not in _cw_tickers_pre}

    # ── Pullback Watch — A+/A quality at exactly 2/4, moderate pullback ──────
    # Long-term structure (10m/20m) intact — short-term (10w/20w) broken
    # -10% to -28% from highs: not a trivial dip, not a deep dislocation
    # Explicitly separate from Special Mention — weeks away, not months
    pw_candidates = [r for r in valid
                     if r['s'] == 2
                     and -28 <= (r.get('pct_from_high') or 0) <= -10
                     and r['t'] not in combined_sm
                     and r['t'] not in CYCLICALS
                     and (r['t'] in UNIVERSE or r['t'] in WATCHLIST)]
    pullback_watch = []
    if pw_candidates:
        print(f"  Auto-detecting Pullback Watch: {len(pw_candidates)} candidates ...", flush=True)
        with ThreadPoolExecutor(max_workers=10) as ex:
            pw_grades = list(ex.map(grade_ticker, [r['t'] for r in pw_candidates]))
        for r, g in zip(pw_candidates, pw_grades):
            if g in ('A+', 'A'):
                pullback_watch.append((r, g))
    pullback_watch.sort(key=lambda x: (0 if x[1] == 'A+' else 1, x[0]['t']))

    # Monthly CMF trend for all Special Mention names (auto + manual)
    print(f"  Fetching monthly CMF trend for {len(combined_sm_display)} Special Mention names ...", flush=True)
    m_cmf_map = {}
    for t in combined_sm_display:
        cur, prior, trend = monthly_cmf_trend(t)
        m_cmf_map[t] = (cur, prior, trend)

    # ── Special Mention ──────────────────────────────────────────────────────
    sm_data = [(t, note) for t, note in combined_sm_display.items()]
    print(f"\n  SPECIAL MENTION — Teasing / Puzzling Setups: {len(sm_data)} names" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*60}")
        print(f"  Structure building or price dislocated — not yet actionable, worth watching closely.\n")
        for t, note in sm_data:
            r = next((x for x in valid if x['t'] == t), None)
            if r:
                rs_val  = rs_map.get(t)
                hi_val  = hi_map.get(t)
                cmf_val = cmf_map.get(t, 0.0)
                mcmf    = m_cmf_map.get(t, (None, None, '→'))
                rs_s    = f'RS {rs_val:.2f}x' if rs_val is not None else 'RS  —  '
                hi_s    = f'{hi_val:+.1f}% hi' if hi_val is not None else '—'
                mcmf_s  = f'MthCMF {mcmf[0]:+.2f}{mcmf[2]}' if mcmf[0] is not None else 'MthCMF —'
                sig     = sm_signal(rs_val, mcmf[2])
                ad_s    = r.get('ad_arrow', '→')
                obv_s   = r.get('obv_arrow', '→')
                div_s   = ' ◆bull' if r.get('ad_div') == 'bull' else (' ◇bear' if r.get('ad_div') == 'bear' else '')
                print(f"  {sig}  {t:8}  {r['s']}/4  ${r['p']:>8.2f}   {rs_s}   {hi_s}   CMF {cmf_val:+.2f}   {mcmf_s}   AD:{ad_s} OBV:{obv_s}{div_s}")
                print(f"           → {note}\n")
        print(f"  ◎ base building (MthCMF ↑)   ⚠ distributing (MthCMF ↓ + RS < 1.0)   → mixed signals")

    # ── Pullback Watch CLI ───────────────────────────────────────────────────
    print(f"\n  PULLBACK WATCH — {len(pullback_watch)} A+/A names at 2/4" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*60}")
        print(f"  Long-term structure intact (10m/20m holding) · short-term broken · watch 20w reclaim → 3/4\n")
        for r, g in pullback_watch:
            t       = r['t']
            src     = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            rs_val  = rs_map.get(t)
            hi_val  = hi_map.get(t, 0.0)
            cmf_val = cmf_map.get(t, 0.0)
            ad_s    = r.get('ad_arrow', '→')
            obv_s   = r.get('obv_arrow', '→')
            div_s   = ' ◆bull' if r.get('ad_div') == 'bull' else (' ◇bear' if r.get('ad_div') == 'bear' else '')
            rs_s    = f'RS {rs_val:.2f}x' if rs_val is not None else 'RS  —  '
            hi_s    = f'{hi_val:+.1f}% hi' if hi_val is not None else '—'
            print(f"  [{src}]  {t:8}  {g:<3}  ${r['p']:>8.2f}   {rs_s}   {hi_s}   CMF {cmf_val:+.2f}   AD:{ad_s} OBV:{obv_s}{div_s}   → 20w ${r['ma20w']:,.2f}")
        if not pullback_watch:
            print(f"  none — no A+/A names at 2/4 within pullback range (-10% to -28%)")

    # ── Cycle Watch ──────────────────────────────────────────────────────────
    cycle_watch_data = _build_cycle_watch_rows(valid, rs_map, cmf_map, CYCLICALS, combined_sm)
    # Remove cyclicals from combined_sm so they don't double-appear in Special Mention
    cycle_watch_tickers = {r['t'] for r, _ in cycle_watch_data}
    combined_sm_display = {t: note for t, note in combined_sm.items() if t not in cycle_watch_tickers}

    print(f"\n  CYCLE WATCH — {len(cycle_watch_data)} cyclical names at ≤2/4 MA" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*72}")
        print(f"  Semis · Energy · Materials · Industrials — MA structure is lagging here; watch cycle thesis\n")
        print(f"  {'Ticker':<8} {'MA':<4} {'Price':>8}  {'RS':>6}  {'offHi':>6}  {'CMF':>6}")
        print(f"  {'─'*8} {'─'*4} {'─'*8}  {'─'*6}  {'─'*6}  {'─'*6}")
    for r, note in (cycle_watch_data if verbose else []):
        t     = r['t']
        src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
        rs_v  = rs_map.get(t)
        hi_v  = r.get('pct_from_high', 0) or 0
        cmf_v = cmf_map.get(t, 0.0)
        rs_s  = f'{rs_v:.2f}x' if rs_v is not None else '  —  '
        print(f"  {t:<8} {r['s']}/4  ${r['p']:>7.2f}  {rs_s:>6}  {hi_v:>+5.1f}%  {cmf_v:>+6.2f}  [{src}]")
        short_note = note[:80] + '…' if len(note) > 80 else note
        print(f"           → {short_note}\n")
    if not cycle_watch_data:
        print(f"  none — all cyclicals in CYCLICALS list are ≥3/4 (structurally recovering)")

    # ── Weekly Swing Areas ───────────────────────────────────────────────────
    swing_rows = _build_swing_rows(valid, rs_map, cmf_map, UNIVERSE, WATCHLIST)
    print(f"\n  WEEKLY SWING AREAS — {len(swing_rows)} names" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*72}")
        print(f"  Weekly uptrend (10wSMA > 20wSMA) · at 10w/20w SMA support · pulled back -4% to -25%\n")
        print(f"  {'Ticker':<8} {'MA':<4} {'Price':>8}  {'RS':>6}  {'offHi':>6}  {'CMF':>6}  {'Support':<8}  {'vs10w':>6} {'vs20w':>6}")
        print(f"  {'─'*8} {'─'*4} {'─'*8}  {'─'*6}  {'─'*6}  {'─'*6}  {'─'*8}  {'─'*6} {'─'*6}")
        for r, hi, p10, p20, tag in swing_rows:
            t     = r['t']
            src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            rs_v  = rs_map.get(t)
            cmf_v = cmf_map.get(t, 0.0)
            rs_s  = f'{rs_v:.2f}x' if rs_v is not None else '  —  '
            print(f"  {t:<8} {r['s']}/4  ${r['p']:>7.2f}  {rs_s:>6}  {hi:>+5.1f}%  {cmf_v:>+6.2f}  {tag:<8}  {p10:>+5.1f}% {p20:>+5.1f}%  [{src}]")
    if not swing_rows:
        print(f"  none")

    # ── Squeeze Scanners ─────────────────────────────────────────────────────
    squeezed         = sorted(valid,         key=lambda r: abs(r['w_spread']))
    daily_squeezed   = sorted(daily_valid,   key=lambda r: abs(r['d_spread']))
    monthly_squeezed = sorted(monthly_valid, key=lambda r: abs(r['m_spread']))

    # Fixed 2026-12-14 -- real bug found live on HIG: w_spread/d_spread/m_spread
    # already encode MA order via their sign ((1 if ma_short>=ma_long else -1) *
    # magnitude, set in ma_score()/daily_squeeze_data()/monthly_squeeze_data()
    # above), but these three sets took abs() of that value, discarding the
    # sign entirely. That let a name with bearish MA order (10w<50w, price well
    # below a tight-but-still-elevated MA cluster -- a chart that just cracked,
    # not one coiling) pass the exact same "tight" test as a genuine bullish
    # coil, and get counted toward the MTF/"rarest, highest-conviction" set.
    # HIG confirmed live: w_spread -0.23 (bearish order, MAs clustered near
    # their pre-crash level while price sat -6% below all of them, weekly
    # closes down ~9.8% over the prior 3 weeks) -- a cracked setup, not a coil,
    # yet it passed abs(-0.23)<3.0 identically to a real bullish squeeze.
    # Using the signed value directly (0 <= spread < threshold) requires
    # bullish order as well as tightness -- the individual squeeze TABLES
    # still show both directions via their own +/- marker, by design; only
    # this MTF gate (and the tables' own tightness math elsewhere, left as-is
    # since they're not making an MTF-style "rarest signal" claim) needed this.
    weekly_tight  = {r['t'] for r in squeezed         if 0 <= r['w_spread'] < 3.0}
    daily_tight   = {r['t'] for r in daily_squeezed   if 0 <= r['d_spread'] < 2.0}
    monthly_tight = {r['t'] for r in monthly_squeezed if 0 <= r['m_spread'] < 3.0}
    mtf_set = weekly_tight & daily_tight & monthly_tight

    ws_map = {r['t']: r['s'] for r in valid}

    print(f"\n  WEEKLY SQUEEZE — 10w/20w/35w/50w MA compression  ({now})" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*84}")
        print(f"  {'Ticker':<8} {'MA':<4} {'Price':>8}  {'Spread':>7}  {'Slp'}  {'CMF':>6}  {'RS':>6}  {'offHi':>6}  {'10w':>8} {'20w':>8} {'35w':>8} {'50w':>8}")
        print(f"  {'─'*8} {'─'*4} {'─'*8}  {'─'*7}  {'─'*3}  {'─'*6}  {'─'*6}  {'─'*6}  {'─'*8} {'─'*8} {'─'*8} {'─'*8}")

        for r in squeezed[:25]:
            t     = r['t']
            src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            flag  = '●' if abs(r['w_spread']) < 3.0 else ('○' if abs(r['w_spread']) < 5.0 else ' ')
            slp_s = '▲' if r.get('slope_up') else '▼'
            cmf_s = f'{r.get("cmf", 0.0):+.2f}'
            rs_v  = r.get('rs')
            rs_s  = f'{rs_v:.2f}x' if rs_v is not None else '  —  '
            hi_s  = f'{r.get("pct_from_high", 0.0):+.1f}%'
            print(f"  {t:<8} {r['s']}/4  ${r['p']:>7.2f}  {flag}{r['w_spread']:>+6.1f}%  {slp_s}  {cmf_s:>6}  {rs_s:>6}  {hi_s:>6}"
                  f"  ${r['ma10w']:>7.2f} ${r['ma20w']:>7.2f} ${r['ma35w']:>7.2f} ${r['ma50w']:>7.2f}  [{src}]")

        print(f"\n  ● |<3%| very tight   ○ |3-5%| building   + = bullish MA order (10w>50w)   - = bearish order   Slp = 10w slope   CMF >+0.10 accum  <-0.10 distrib   RS vs SPY 13w   (top 25 shown)")

    # ── ST Squeeze Scanner ───────────────────────────────────────────────────
    # 10w/20w convergence only — faster, short-term momentum signal.
    # Can fire even inside a longer downtrend (35w/50w still wide) — confirm
    # against w_spread/score before treating it as a structural turn.
    st_squeezed = sorted(valid, key=lambda r: abs(r['st_spread']))

    print(f"\n  ST SQUEEZE — 10w/20w SMA convergence  ({now})" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*72}")
        print(f"  {'Ticker':<8} {'MA':<4} {'Price':>8}  {'Gap':>6}  {'Slp'}  {'CMF':>6}  {'RS':>6}  {'offHi':>6}  {'10w':>8} {'20w':>8}  {'FullCoil':>8}")
        print(f"  {'─'*8} {'─'*4} {'─'*8}  {'─'*6}  {'─'*3}  {'─'*6}  {'─'*6}  {'─'*6}  {'─'*8} {'─'*8}  {'─'*8}")

        for r in st_squeezed[:20]:
            t     = r['t']
            src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            flag  = '●' if abs(r['st_spread']) < 2.0 else ('○' if abs(r['st_spread']) < 4.0 else ' ')
            slp_s = '▲' if r.get('slope_up') else '▼'
            cmf_s = f'{r.get("cmf", 0.0):+.2f}'
            rs_v  = r.get('rs')
            rs_s  = f'{rs_v:.2f}x' if rs_v is not None else '  —  '
            hi_s  = f'{r.get("pct_from_high", 0.0):+.1f}%'
            print(f"  {t:<8} {r['s']}/4  ${r['p']:>7.2f}  {flag}{r['st_spread']:>+5.1f}%"
                  f"  {slp_s}  {cmf_s:>6}  {rs_s:>6}  {hi_s:>6}  ${r['ma10w']:>7.2f} ${r['ma20w']:>7.2f}  {r['w_spread']:>+7.1f}%  [{src}]")

        print(f"\n  ● |<2%| very tight   ○ |2-4%| building   + = bullish MA order   - = bearish   FullCoil = signed 10w-50w spread   CMF >+0.10 accum  <-0.10 distrib   RS vs SPY 13w")

    # ── Daily Squeeze CLI ────────────────────────────────────────────────────
    print(f"\n  DAILY SQUEEZE — 10d/20d/35d/50d MA compression  ({now})" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*78}")
        print(f"  {'Ticker':<9} {'WkMA':<5} {'Price':>8}  {'Spread':>7}  {'Slp'}  {'CMF':>6}  {'offHi':>6}  {'10d':>8} {'20d':>8} {'35d':>8} {'50d':>8}")
        print(f"  {'─'*9} {'─'*5} {'─'*8}  {'─'*7}  {'─'*3}  {'─'*6}  {'─'*6}  {'─'*8} {'─'*8} {'─'*8} {'─'*8}")
        for r in daily_squeezed[:20]:
            t     = r['t']
            src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            flag  = '●' if r['d_spread'] < 3.0 else ('○' if r['d_spread'] < 5.0 else ' ')
            slp_s = '▲' if r.get('slope_up') else '▼'
            ws    = ws_map.get(t, 0)
            star  = '★' if t in mtf_set else ' '
            hi    = hi_map.get(t, 0.0)
            cmf   = r.get('cmf', 0.0)
            print(f"  {star}{t:<8} {ws}/4  ${r['p']:>8.2f}  {flag}{r['d_spread']:>+6.1f}%  {slp_s}  {cmf:>+6.2f}  {hi:>+5.1f}%"
                  f"  ${r['ma10d']:>7.2f} ${r['ma20d']:>7.2f} ${r['ma35d']:>7.2f} ${r['ma50d']:>7.2f}  [{src}]")
        print(f"\n  ● |<3%| very tight   ○ |3-5%| building   + bullish MA order   - bearish   CMF 20-day   ★ = MTF (all 3 TFs tight)   (top 20 shown)")

    # ── Monthly Squeeze CLI ──────────────────────────────────────────────────
    print(f"\n  MONTHLY SQUEEZE — 3m/6m/10m/20m MA compression  ({now})" + ('' if verbose else '  (see aligned_screener.html)'))
    if verbose:
        print(f"  {'─'*78}")
        print(f"  {'Ticker':<9} {'WkMA':<5} {'Price':>8}  {'Spread':>7}  {'Slp'}  {'CMF':>6}  {'offHi':>6}  {'3m':>8} {'6m':>8} {'10m':>8} {'20m':>8}")
        print(f"  {'─'*9} {'─'*5} {'─'*8}  {'─'*7}  {'─'*3}  {'─'*6}  {'─'*6}  {'─'*8} {'─'*8} {'─'*8} {'─'*8}")
        for r in monthly_squeezed[:20]:
            t     = r['t']
            src   = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
            flag  = '●' if r['m_spread'] < 3.0 else ('○' if r['m_spread'] < 5.0 else ' ')
            slp_s = '▲' if r.get('slope_up') else '▼'
            ws    = ws_map.get(t, 0)
            star  = '★' if t in mtf_set else ' '
            hi    = hi_map.get(t, 0.0)
            cmf   = r.get('cmf', 0.0)
            print(f"  {star}{t:<8} {ws}/4  ${r['p']:>8.2f}  {flag}{r['m_spread']:>+6.1f}%  {slp_s}  {cmf:>+6.2f}  {hi:>+5.1f}%"
                  f"  ${r['ma3m']:>7.2f} ${r['ma6m']:>7.2f} ${r['ma10m']:>7.2f} ${r['ma20m']:>7.2f}  [{src}]")
        print(f"\n  ● |<3%| very tight   ○ |3-5%| building   + bullish MA order   - bearish   CMF 6-month   ★ = MTF (all 3 TFs tight)   (top 20 shown)")

    # ── MTF Summary CLI ──────────────────────────────────────────────────────
    if mtf_set:
        print(f"\n  ★ MULTI-TIMEFRAME SQUEEZE — {len(mtf_set)} names (Daily + Weekly + Monthly all tight)" + ('' if verbose else '  (see aligned_screener.html)'))
        if verbose:
            print(f"  {'─'*60}")
            for t in sorted(mtf_set):
                ws  = ws_map.get(t, 0)
                src = 'U' if t in UNIVERSE else ('W' if t in WATCHLIST else 'X')
                print(f"  ★  [{src}]  {t:8}  {ws}/4 weekly MA")
    else:
        print(f"\n  ★ MULTI-TIMEFRAME SQUEEZE — 0 names  (rarest signal — none this week)")

    print(f"\n  [U] = Universe   [W] = Watchlist   [X] = Extra\n")

    # ── Sanity check before writing/committing ────────────────────────────────
    # Added 2026-12-14 after a real incident: Yahoo rate-limited the per-ticker
    # fetch loop broadly (same root cause as the SPY-fetch fix earlier that day,
    # just hitting individual tickers instead) -- each ticker's own failure is
    # caught silently inside ma_score() and returns None, so the script
    # "succeeded" with near-zero real data (0 aligned, 0 near-aligned, 0
    # everything) and happily committed/deployed that garbage over a good page.
    # A crash would at least have stopped the bad data from ever publishing --
    # this check restores that protection without reintroducing the old
    # exit(1)-kills-the-whole-weekly-pipeline problem: it skips the HTML
    # write/commit (leaving the existing good file in place, stale but not
    # corrupted) and returns normally so downstream CI steps (India screeners,
    # newsletter) still run. 400/5 are generous floors, not exact historical
    # minimums -- every real run checked this session has had len(valid) at
    # 540+ and len(aligned)+len(partial) in the dozens-to-150+ range; zero on
    # either is a loud, unambiguous signal something broke, not a quiet week.
    if len(valid) < 400 or (len(aligned) + len(partial)) < 5:
        print(f"\n  SANITY CHECK FAILED -- len(valid)={len(valid)} len(aligned)={len(aligned)} "
              f"len(partial)={len(partial)}. This looks like a broad fetch failure (rate-limited "
              f"or blocked), not a real quiet week. Skipping HTML write/commit -- leaving the "
              f"existing aligned_screener.html in place rather than overwriting good data with "
              f"this run's near-empty results.")
        import sys as _sys
        _sys.exit(0)

    # ── HTML output ──────────────────────────────────────────────────────────
    import subprocess
    html     = build_aligned_html(valid, aligned, grades, partial, promos,
                                  squeezed, st_squeezed, rs_map, hi_map, cmf_map,
                                  combined_sm_display, now, UNIVERSE, WATCHLIST, m_cmf_map,
                                  daily_squeezed, monthly_squeezed, mtf_set,
                                  pullback_watch=pullback_watch,
                                  cycle_watch=cycle_watch_data,
                                  CYCLICALS=CYCLICALS,
                                  short_map=short_map,
                                  squeeze_watch=squeeze_watch,
                                  sector_map=sector_map)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'aligned_screener.html')
    with open(out_path, 'w') as f:
        f.write(html)
    print(f"  Saved → {out_path}")
    import platform
    if platform.system() == 'Darwin':
        subprocess.Popen(['open', out_path])

    # Auto-push aligned_screener.html to GitHub after every run
    try:
        repo = os.path.dirname(out_path)
        commit_msg = f"aligned_screener: {now}"
        subprocess.run(['git', 'stash', '--include-untracked'], cwd=repo, capture_output=True)
        subprocess.run(['git', 'pull', '--rebase', 'origin', 'main'], cwd=repo, check=True, capture_output=True)
        subprocess.run(['git', 'stash', 'pop'], cwd=repo, capture_output=True)
        with open(out_path, 'w') as f:
            f.write(html)
        subprocess.run(['git', 'add', 'aligned_screener.html', 'grades_cache.json'], cwd=repo, capture_output=True)
        subprocess.run(['git', 'commit', '-m', commit_msg],     cwd=repo, check=True, capture_output=True)
        subprocess.run(['git', 'push'],                          cwd=repo, check=True, capture_output=True)
        print(f"  Pushed → GitHub  ({commit_msg})")
    except subprocess.CalledProcessError as e:
        msg = e.stderr.decode().strip() if e.stderr else str(e)
        print(f"  Git push skipped: {msg or 'nothing new to commit'}")
