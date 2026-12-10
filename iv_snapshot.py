#!/usr/bin/env python3
"""
iv_snapshot.py — Daily ATM implied volatility collector

Appends today's ATM IV (~30-day options, call+put average) and HV30
(30-day realized vol) for each SPREAD_UNIVERSE name to iv_data.json.

Over time this builds a proper historical IV database so IV rank and
IV percentile can be computed from actual implied vol history — not
the HV proxy we had to use before we had this data.

IV Rank    = (Current IV - 52w Low IV)  / (52w High IV - 52w Low IV) * 100
IV Pct     = % of past-year days where IV was below today's IV
IV/HV      = options pricing vs what the stock is actually doing
             >1.0 = options expensive (variance risk premium = sell signal)
             <1.0 = realized moves outpacing options (options cheap)

Signal logic (once ≥30 days of IV history):
  IV Rank ≥ 70  AND  IV/HV ≥ 0.90  →  SELL PREMIUM  ◀◀  (both confirm)
  IV Rank ≥ 70  AND  IV/HV <  0.90  →  CAUTION       ◀   (rank high but moves outpacing IV)
  IV Rank ≥ 50                       →  ELEVATED
  IV Rank <  25                      →  LOW — buy options
  else                               →  NORMAL

Run: python iv_snapshot.py
Auto: daily_screener.yml runs this after market close (Tue–Sat 9:30pm UTC)
"""

import json
import os
import numpy as np
import warnings
from datetime import datetime, timedelta, date as _date
from pathlib import Path

import yfinance as yf
warnings.filterwarnings('ignore')


def _use_schwab():
    return os.getenv('SCHWAB_DATA', '').strip() == '1'

DATA_FILE = Path(__file__).parent / 'iv_data.json'

SPREAD_UNIVERSE = [
    'SPY', 'QQQ', 'IWM',  # IWM added 2026-12-06 -- same tier-1 index-ETF liquidity as
                          # SPY/QQQ, not an individual stock. ATM OI 1178/vol 1810,
                          # surrounding strikes 186-2036, volume reaching 19,256 at
                          # the 278 strike, tight spreads throughout (~1.7-2.6%).
    'NVDA', 'AAPL', 'MSFT', 'META', 'AMZN', 'GOOGL', 'TSLA',
    'MU', 'AMD', 'JPM', 'GS', 'NFLX',
    'PLTR',                     # added 2026-10-07 -- proven liquid in practice (two real
                                 # positions filled/closed this week with tight spreads and
                                 # real volume), not just theoretically qualifying
    # REAL BUG FOUND 2026-11-13: these 9 were added to TIERS on 2026-11-09 for the
    # high-beta basket, but TIERS only controls display/grouping in
    # internal_iv_rank_live.py -- THIS loop (main(), below) is what actually fetches
    # and persists to iv_data.json, and it iterates SPREAD_UNIVERSE, not TIERS. Result:
    # zero stored history for all 9, for 4+ days, confirmed by checking iv_data.json
    # directly (no key present at all for any of them) -- not the "1 day building"
    # the live tool's intraday-augmented view implied. Adding them here is what
    # actually starts the clock; the TIERS entries alone never did anything.
    'ARM', 'COIN', 'BE', 'AAOI', 'CRDO', 'ALAB', 'MRVL', 'SEZL', 'DAVE',
    # SAME BUG, AGAIN -- found 2026-12-06: MS/C (added to TIERS 2026-11-28) and
    # ADBE/INTU/NOW (added to TIERS 2026-12-06) were only ever added to TIERS,
    # never here, so main() below never fetched or persisted a single day of
    # history for any of them -- confirmed by the live tool still showing "1 day
    # stored" after more than a week for MS/C. TIERS membership alone does
    # nothing for history accumulation, only SPREAD_UNIVERSE membership does --
    # same lesson as the high-beta basket above, not re-learned fast enough.
    'MS', 'C', 'ADBE', 'INTU', 'NOW',
    'INTC',  # Added 2026-12-06 -- checked against QCOM same day, QCOM NOT added
             # (two adjacent strikes at 0 OI near the money, a real weakness).
             # INTC is dramatically liquid -- ATM OI 1048, surrounding strikes
             # 333-3950, volume reaching 18k-24k contracts at nearby strikes --
             # one of the most liquid names checked this whole session. Added
             # here AND in TIERS together this time, not TIERS alone.
    'DIS',  # Added 2026-12-06 -- checked against FIG same day, FIG NOT added
            # (strikes just below the money essentially empty -- immature
            # liquidity typical of a very recent IPO). DIS ATM OI 1047/vol 155,
            # surrounding strikes 85-916, no zero-OI strikes nearby -- genuinely
            # solid, comparable to GS/C/INTU.
    'SNDK',  # Added 2026-12-06 -- exceptional liquidity, comparable to INTC.
             # ATM-area OI 203-1243, strike 100 alone has OI 5397/vol 12,485,
             # spread at that strike essentially zero ($8.40/$8.40). Also
             # already the standout FCF-yield name (+12.5%) in the earlier
             # MU/STX/SNDK/MRVL/AMD comparison this session.
]

TIERS = {
    'SPY': 1, 'QQQ': 1, 'IWM': 1,
    'NVDA': 2, 'AAPL': 2, 'MSFT': 2, 'META': 2,
    'AMZN': 2, 'GOOGL': 2, 'TSLA': 2,
    'MU': 3, 'AMD': 3, 'JPM': 3, 'GS': 3, 'NFLX': 3,
    'PLTR': 2,
    # Added 2026-11-09 -- high-beta basket checked ad-hoc (BE/AAOI/ARM/COIN/CRDO/ALAB all
    # beta 2.3-6.6, the opposite extreme from the "behavioral small cap" low-beta names),
    # no rank/percentile will be meaningful until the nightly cron accumulates real history.
    'ARM': 2, 'COIN': 2,
    'BE': 3, 'AAOI': 3, 'CRDO': 3, 'ALAB': 3, 'MRVL': 3,
    'SEZL': 3, 'DAVE': 3,  # the two highest-beta names in the full UNIVERSE/WATCHLIST sweep (6.60, 4.08) -- higher than everything else in this tier
    # Added 2026-11-28 -- checked MS/C/BLK as financial-sector liquidity candidates
    # against the already-tracked GS. MS and C both confirmed genuinely liquid at the
    # money (MS ATM OI 2,805/vol 332 -- actually MORE liquid than GS's own best reading
    # of 74 OI; C ATM OI 580/vol 468, consistent 147-789 OI across the whole near-ATM
    # range, no zero-OI strikes). BLK checked and explicitly NOT added -- ATM OI only 1,
    # maxes at 12 across the whole chain, several strikes at zero, spreads as wide as
    # 32% -- thinner than even LITE, which was excluded from this same list the same day.
    'MS': 3, 'C': 3,
    # Added 2026-12-06 -- ADBE/INTU/NOW checked against the same bar as MS/C/GS
    # above (GS's weakest reading, 74 OI, is the accepted floor; LITE/BLK topped
    # out at 24/12 OI and were excluded the same day MS/C were added). All three
    # clear it comfortably: ADBE ATM-area OI 19-390 across nearby strikes, INTU
    # real deep pockets (415 OI/724 vol at 270, 326 OI at 280) even though its
    # exact ATM strike is thinner, NOW consistent moderate OI (38-278) with real
    # volume everywhere, no thin/zero-OI strikes nearby. None as deep as MS's
    # exceptional 2805 OI, but all comfortably above the floor.
    'ADBE': 3, 'INTU': 3, 'NOW': 3,
    'INTC': 3,
    'DIS': 3,
    'SNDK': 3,
}


def get_atm_iv_schwab(ticker, retries=3):
    """
    ATM IV via Schwab option chain — volatility field is already %, no conversion needed.

    Retries on the < 1.0 sanity-check rejection, not just exceptions: that check exists
    because Schwab's per-strike live Greeks engine has a confirmed, real failure mode —
    it returns a literal -999.0 sentinel for 'volatility' (and every other live-computed
    Greek) when its live feed hasn't caught up, found directly on AMD/SPY chains
    2026-10-20. -999.0 < 1.0, so it was silently treated the same as "no data" and a
    single bad read permanently killed that day's snapshot for the ticker — confirmed
    as the likely cause of NFLX's null 2026-10-21 entry, found live 2026-10-22. A
    transient glitch deserves a retry before giving up, the same way get_fundamentals()
    already retries 3x elsewhere in this framework.
    """
    import time
    last_bad = None
    for attempt in range(retries):
        try:
            from schwab_client import get_option_chain
            data = get_option_chain(ticker, strikes=3)
            if 'error' in data or data.get('status') == 'FAILED':
                last_bad = f"chain error/status FAILED: {data.get('error') or data.get('status')}"
                continue
            underlying = data.get('underlyingPrice')
            if not underlying:
                last_bad = 'no underlyingPrice in chain response'
                continue
            target  = _date.today() + timedelta(days=30)
            all_exp = sorted(set(
                list(data.get('callExpDateMap', {}).keys()) +
                list(data.get('putExpDateMap',  {}).keys())
            ))
            if not all_exp:
                last_bad = 'no expirations in chain response'
                continue
            exp = min(all_exp, key=lambda x: abs((_date.fromisoformat(x.split(':')[0]) - target).days))
            calls = data.get('callExpDateMap', {}).get(exp, {})
            puts  = data.get('putExpDateMap',  {}).get(exp, {})
            all_strikes = sorted(set(list(calls.keys()) + list(puts.keys())), key=float)
            if not all_strikes:
                last_bad = f'no strikes for expiry {exp}'
                continue
            atm   = min(all_strikes, key=lambda s: abs(float(s) - underlying))
            c_iv  = (calls.get(atm) or [{}])[0].get('volatility', 0)
            p_iv  = (puts.get(atm)  or [{}])[0].get('volatility', 0)
            if c_iv < 1.0 or p_iv < 1.0:   # Schwab volatility is already %; < 1% = bad data (includes the -999 sentinel)
                last_bad = f'bad volatility at strike {atm}: call={c_iv}, put={p_iv}'
                continue
            return round((c_iv + p_iv) / 2, 2), round(float(underlying), 2)
        except Exception as e:
            last_bad = f'exception: {e}'
        if attempt < retries - 1:
            time.sleep(1.5 * (attempt + 1))

    print(f'  [iv_snapshot] {ticker}: ATM IV unavailable after {retries} attempts — {last_bad}')
    return None, None


def get_atm_iv(ticker, retries=3):
    """ATM IV from nearest ~30-day expiry. Routes through Schwab when SCHWAB_DATA=1.

    yfinance path retries like get_atm_iv_schwab() above -- added 2026-12-10 after
    finding MS/C/ADBE/INTU/NOW/INTC/DIS/SNDK (the LAST 8 tickers in SPREAD_UNIVERSE's
    list order) silently stored null iv/hv/price on 2026-12-09 and 2026-12-10's
    scheduled runs, while every earlier ticker in the same run succeeded -- no
    workflow sets SCHWAB_DATA, so the scheduled CI run always takes this yfinance
    path for all ~33+ tickers sequentially, zero delay, zero retry. A transient
    rate-limit/throttle landing partway through a 33+-ticker sequential loop with
    no backoff would hit exactly the tail of the list first, matching the symptom."""
    if _use_schwab():
        return get_atm_iv_schwab(ticker)
    # yfinance path
    import time
    for attempt in range(retries):
        try:
            stock = yf.Ticker(ticker)
            exps = stock.options
            if not exps:
                continue
            target = datetime.now() + timedelta(days=30)
            exp = min(exps, key=lambda x: abs((datetime.strptime(x, '%Y-%m-%d') - target).days))
            chain = stock.option_chain(exp)
            price = stock.info.get('currentPrice') or stock.info.get('regularMarketPrice')
            if not price:
                continue
            calls = chain.calls.copy()
            puts  = chain.puts.copy()
            calls['dist'] = abs(calls['strike'] - price)
            puts['dist']  = abs(puts['strike']  - price)
            c_iv = calls.loc[calls['dist'].idxmin(), 'impliedVolatility']
            p_iv = puts.loc[puts['dist'].idxmin(),  'impliedVolatility']
            # < 0.01 (1% annualized) catches stale after-hours yfinance returns that
            # are near-zero but not exactly 0 — those slip past the <= 0 check
            if c_iv < 0.01 or p_iv < 0.01:
                continue
            atm_iv = round((c_iv + p_iv) / 2 * 100, 2)
            return atm_iv, round(float(price), 2)
        except Exception:
            pass
        if attempt < retries - 1:
            time.sleep(1.5 * (attempt + 1))
    return None, None


def get_hv30(ticker):
    """30-day realized vol annualized (%). Returns float or None.

    Log returns over the trailing 30 observations -- standard quant-finance
    convention (additive across time, symmetric for up/down moves), not the
    simple-percentage/21-obs version this used to compute. Caught live
    2026-10-08: every ad-hoc manual HV30 check this session (PLTR, MU, MA,
    INTU, HL, AMAT, AVGO) used log returns/30-obs, silently diverging from
    this shipped function's simple-returns/21-obs -- verified a real 2.6pt
    gap on MU (47.75% old vs 45.12% new) at the exact moment that matters
    for judging an IV/HV ratio as cheap vs fair. Standardizing here rather
    than changing every future manual check to match the old convention.
    """
    import time
    for attempt in range(3):
        try:
            hist = yf.Ticker(ticker).history(period='3mo')['Close']
            ret  = np.log(hist / hist.shift(1)).dropna()
            hv   = ret.tail(30).std() * np.sqrt(252) * 100
            return round(float(hv), 2)
        except Exception:
            pass
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    return None


def compute_rank(ticker, data, current_iv):
    """IV rank + percentile from stored IV history (up to 252 days)."""
    history = data.get(ticker, {})
    values  = [v['iv'] for v in history.values() if v.get('iv') is not None]
    if len(values) < 5:
        return None, None, len(values)
    window = values[-252:]
    lo, hi = min(window), max(window)
    rank = (current_iv - lo) / (hi - lo) * 100 if hi != lo else 50.0
    pct  = sum(1 for v in window if v < current_iv) / len(window) * 100
    return round(rank, 1), round(pct, 1), len(values)


def signal(rank, iv_hv_ratio, days):
    if days < 5:
        return f'building... ({days} days stored)'
    if rank is None:
        return '—'
    if rank >= 70 and iv_hv_ratio and iv_hv_ratio >= 0.90:
        return 'SELL PREMIUM  ◀◀'
    elif rank >= 70:
        return 'CAUTION       ◀  (IV < HV — moves outpacing options)'
    elif rank >= 50:
        return 'ELEVATED      ◀'
    elif rank < 25:
        return 'LOW — buy options'
    else:
        return 'NORMAL'


def load():
    if DATA_FILE.exists():
        with open(DATA_FILE) as f:
            return json.load(f)
    return {}


def save(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def main():
    today = datetime.now().strftime('%Y-%m-%d')
    data  = load()

    print(f'IV SNAPSHOT — {today}')
    print(f'{"─"*95}')
    print(f'{"Ticker":<7} {"Tier":>4}  {"ATM IV":>7} {"HV30":>7} {"IV/HV":>7}  '
          f'{"IV Rank":>8} {"IV Pct":>7}  Signal')
    print(f'{"─"*95}')

    for ticker in SPREAD_UNIVERSE:
        iv, price = get_atm_iv(ticker)
        hv        = get_hv30(ticker)

        tier = TIERS.get(ticker, '?')

        if iv is None:
            # Skip the write entirely rather than persisting a null placeholder --
            # fixed 2026-12-10. Writing {'iv': None, ...} under today's date key
            # still occupies that date in the history dict, which compute_rank()'s
            # len(values)-of-non-None-iv count correctly filters out, but it also
            # means a transient fetch failure (now retried 3x in get_atm_iv/get_hv30
            # above, but still possible) permanently "fills" that calendar day with
            # nothing -- there's no later retry, cron only runs once a day. Skipping
            # the write instead means a ticker simply has one fewer stored day
            # rather than a dead day it can never get real data for again.
            print(f'{ticker:<7} {tier:>4}    — no options data today')
            continue

        # Store today's snapshot -- only on success, see skip above
        if ticker not in data:
            data[ticker] = {}
        data[ticker][today] = {'iv': iv, 'hv': hv, 'price': price}

        rank, pct, days = compute_rank(ticker, data, iv)

        ratio     = iv / hv if hv else None
        ratio_str = f'{ratio:.2f}x' if ratio else '  —  '
        hv_str    = f'{hv:>6.1f}%' if hv else '   —  '
        rank_str  = f'{rank:>7.1f}%' if rank is not None else '     —  '
        pct_str   = f'{pct:>6.1f}th' if pct is not None else '    —  '

        sig = signal(rank, ratio, days)
        print(f'{ticker:<7} {tier:>4}   {iv:>6.1f}%  {hv_str}  {ratio_str:>7}  '
              f'{rank_str}  {pct_str}  {sig}')

    save(data)

    depth = max((len(v) for v in data.values()), default=0)
    print(f'\n{"─"*95}')
    print(f'Saved → {DATA_FILE.name}  |  History depth: {depth} day(s)')
    if depth < 30:
        print(f'IV Rank builds signal at 30+ days, becomes sharp at 252 days ({252-depth} to go).')
    elif depth < 252:
        print(f'IV Rank active ({depth}/252 days). Percentile sharpens as history fills.')
    else:
        print(f'Full 252-day IV history. IV Rank and Percentile are reliable.')


if __name__ == '__main__':
    main()
