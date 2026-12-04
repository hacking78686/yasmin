import time
import requests

_cache = {}
TTL = 300


class StockError(Exception):
    pass


def to_symbol(ticker, market):
    t = ticker.strip().upper().replace(' ', '')
    m = (market or '').upper()
    if '.' in t or '-' in t or t.startswith('^'):
        return t
    if m == 'NSE':
        return t + '.NS'
    if m == 'BSE':
        return t + '.BO'
    if m == 'CRYPTO':
        return t + '-USD'
    return t


def sma(v, n):
    return sum(v[-n:]) / n if len(v) >= n else None


def ema(v, n):
    k, e, out = 2 / (n + 1), v[0], [v[0]]
    for x in v[1:]:
        e = x * k + e * (1 - k)
        out.append(e)
    return out


def rsi(v, n=14):
    if len(v) < n + 1:
        return None
    g = [max(v[i] - v[i - 1], 0) for i in range(1, len(v))]
    l = [max(v[i - 1] - v[i], 0) for i in range(1, len(v))]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for i in range(n, len(g)):
        ag = (ag * (n - 1) + g[i]) / n
        al = (al * (n - 1) + l[i]) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def macd(v):
    line = [a - b for a, b in zip(ema(v, 12), ema(v, 26))]
    sig = ema(line, 9)
    return line[-1], sig[-1]


def analyze(symbol):
    hit = _cache.get(symbol)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        r = requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}',
                         params={'range': '1y', 'interval': '1d'},
                         headers={'User-Agent': 'Mozilla/5.0'}, timeout=20)
    except requests.RequestException:
        raise StockError('internet ya Yahoo se connect nahi ho paya')
    if r.status_code == 429:
        raise StockError('Yahoo ne thodi der rok diya, 1-2 min baad try karo')
    try:
        res = r.json()['chart']['result'][0]
    except Exception:
        raise StockError(f'"{symbol}" ka data nahi mila - ticker/market check karo')
    meta = res.get('meta', {})
    closes = [c for c in res['indicators']['quote'][0].get('close', []) if c is not None]
    if len(closes) < 35:
        raise StockError('analysis ke liye data kam hai')
    price = meta.get('regularMarketPrice') or closes[-1]
    prev = closes[-2]
    s20, s50 = sma(closes, 20), sma(closes, 50)
    rs = rsi(closes)
    m, ms = macd(closes)
    score, why = 0, []
    if rs is not None:
        if rs < 30:
            score += 2; why.append('RSI oversold')
        elif rs > 70:
            score -= 2; why.append('RSI overbought')
    score += 1 if price > s20 else -1
    why.append('price SMA20 ke upar' if price > s20 else 'price SMA20 ke neeche')
    if s50:
        score += 1 if s20 > s50 else -1
        why.append('SMA20 > SMA50' if s20 > s50 else 'SMA20 < SMA50')
    score += 1 if m > ms else -1
    why.append('MACD bullish' if m > ms else 'MACD bearish')
    d = dict(symbol=symbol, name=meta.get('longName') or meta.get('shortName') or symbol,
             currency=meta.get('currency', ''), price=price, chg_pct=(price - prev) / prev * 100,
             high52=meta.get('fiftyTwoWeekHigh') or max(closes), low52=meta.get('fiftyTwoWeekLow') or min(closes),
             rsi=rs, sma20=s20, sma50=s50, macd=m, macd_signal=ms, score=score, why=why,
             signal='BUY' if score >= 2 else 'SELL' if score <= -2 else 'HOLD')
    _cache[symbol] = (time.time(), d)
    return d


def format(d):
    f = lambda x: '-' if x is None else f'{x:,.2f}'
    return (f"{d['name']} ({d['symbol']})\n"
            f"Price: {f(d['price'])} {d['currency']} ({d['chg_pct']:+.2f}%)\n"
            f"52W High/Low: {f(d['high52'])} / {f(d['low52'])}\n"
            f"RSI(14): {f(d['rsi'])} | SMA20: {f(d['sma20'])} | SMA50: {f(d['sma50'])}\n"
            f"MACD: {d['macd']:.2f} (signal {d['macd_signal']:.2f})\n"
            f"Signal: {d['signal']} ({', '.join(d['why'])})\n"
            "Ye sirf technical indicators hain, financial advice nahi.")
