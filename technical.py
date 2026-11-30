"""Deterministic technical agent: completed US equity sessions only."""
import logging
import math
import pandas as pd


def expected_session(now):
    import pandas_market_calendars as mcal
    now = pd.Timestamp(now)
    schedule = mcal.get_calendar('NYSE').schedule(start_date=(now-pd.Timedelta(days=15)).date(), end_date=now.date())
    # Allow 30 minutes for the daily bar to settle.
    completed = schedule[schedule.market_close + pd.Timedelta(minutes=30) <= now]
    return completed.index[-1].date()


def indicators(frame, session, benchmark=None):
    f = frame.copy().sort_index()
    f = f[~f.index.duplicated(keep='last')]
    f = f[[x.date() <= session for x in f.index]].dropna(subset=['Close','High','Low','Volume'])
    if len(f) < 200 or f.index[-1].date() != session:
        raise ValueError('Missing or stale completed daily bars; need at least 200')
    c = f.Close.astype(float); h = f.High.astype(float); l = f.Low.astype(float); v = f.Volume.astype(float)
    if not all(math.isfinite(float(x)) for x in f[['Close','High','Low','Volume']].to_numpy().ravel()) or (c<=0).any() or (v<0).any() or (h<l).any():
        raise ValueError('Invalid market data')
    # Wilder smoothing initialized by the first 14 changes.
    delta=c.diff().dropna(); gains=delta.clip(lower=0); losses=-delta.clip(upper=0)
    def wilder(s):
        avg=float(s.iloc[:14].mean())
        for x in s.iloc[14:]: avg=(13*avg+float(x))/14
        return avg
    g, loss=wilder(gains),wilder(losses)
    rsi=50.0 if g==loss==0 else (100.0 if loss==0 else 100-100/(1+g/loss))
    macd=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean(); sig=macd.ewm(span=9,adjust=False).mean()
    sma20,sma50,sma200=[float(c.tail(n).mean()) for n in (20,50,200)]
    price=float(c.iloc[-1]); basevol=float(v.iloc[-21:-1].mean())
    if basevol<=0: raise ValueError('No meaningful volume history')
    ret=lambda n: float((c.iloc[-1]/c.iloc[-1-n]-1)*100)
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=wilder(tr)
    rel=None
    if benchmark is not None:
        b=benchmark.copy(); b.index=pd.Index([x.date() for x in b.index]); b=b[~b.index.duplicated(keep='last')].sort_index()
        start=c.index[-21].date()
        if start in b.index and session in b.index and b.loc[start]>0 and b.loc[session]>0:
            rel=ret(20)-float((b.loc[session]/b.loc[start]-1)*100)
    bull=price>sma20>sma50 and price>sma200 and macd.iloc[-1]>sig.iloc[-1] and 45<=rsi<=70
    bear=price<sma20<sma50 and price<sma200 and macd.iloc[-1]<sig.iloc[-1] and 30<=rsi<=55
    direction='bullish' if bull else 'bearish' if bear else 'mixed'
    data=dict(status='ok',session=str(session),price=price,sma20=sma20,sma50=sma50,sma200=sma200,rsi14=rsi,macd=float(macd.iloc[-1]),macd_signal=float(sig.iloc[-1]),macd_histogram=float(macd.iloc[-1]-sig.iloc[-1]),volume=int(v.iloc[-1]),relative_volume=float(v.iloc[-1]/basevol),return_1d=ret(1),return_5d=ret(5),return_20d=ret(20),relative_spy_20d=rel,support20=float(l.iloc[-21:-1].min()),resistance20=float(h.iloc[-21:-1].max()),atr14=atr,atr_pct=100*atr/price,annualized_volatility_pct=float(c.pct_change().tail(20).std()*math.sqrt(252)*100),direction=direction)
    return {k:round(x,4) if isinstance(x,float) else x for k,x in data.items()}


class TechnicalAgent:
    def __init__(self, now):
        self.session=expected_session(now); self.benchmark=None
        try: self.benchmark=self.history('SPY').Close.dropna()
        except Exception as exc: logging.warning('SPY data unavailable (%s)',type(exc).__name__)
    @staticmethod
    def history(ticker):
        import yfinance as yf
        return yf.Ticker(ticker.replace('.','-')).history(period='2y',interval='1d',auto_adjust=True,timeout=15,raise_errors=True)
    def analyze(self,ticker):
        logging.info('Technical agent: %s | completed session %s',ticker,self.session)
        try:
            result=indicators(self.history(ticker),self.session,self.benchmark)
            result['source']='Yahoo Finance via yfinance; adjusted daily OHLC, reported volume'
            result['url']=f'https://finance.yahoo.com/quote/{ticker.replace(".","-")}/history/'
            return result
        except Exception as exc:
            logging.warning('Technical data unavailable for %s (%s)',ticker,type(exc).__name__)
            return dict(status='unavailable',direction='unknown',session=str(self.session),reason='Market data missing, stale or invalid')


def technical_guard(signal, tech):
    if signal.action in ('BUY','SELL'):
        expected='bullish' if signal.action=='BUY' else 'bearish'
        if tech.get('status')!='ok' or tech.get('direction')!=expected:
            signal.action='WATCH'
            signal.rationale+=' | Technical confirmation absent; downgraded to WATCH.'
    return signal


def describe(t):
    if t.get('status')!='ok': return 'Technical data unavailable; directional signals blocked.'
    rel=t.get('relative_spy_20d'); rel='unavailable' if rel is None else f'{rel:+.2f} percentage points'
    return (f"Technical: {t['direction'].upper()} | adjusted close ${t['price']:.2f} | session {t['session']}\n"
            f"RSI(14): {t['rsi14']:.1f} | MACD: {t['macd']:.3f} | signal: {t['macd_signal']:.3f}\n"
            f"SMA20/50/200: ${t['sma20']:.2f} / ${t['sma50']:.2f} / ${t['sma200']:.2f}\n"
            f"Volume: {t['volume']:,} | relative volume: {t['relative_volume']:.2f}x\n"
            f"Returns 1/5/20 sessions: {t['return_1d']:+.2f}% / {t['return_5d']:+.2f}% / {t['return_20d']:+.2f}% | vs SPY (20): {rel}\n"
            f"Prior 20-session range (support/resistance proxy): ${t['support20']:.2f} / ${t['resistance20']:.2f}\n"
            f"ATR(14): ${t['atr14']:.2f} ({t['atr_pct']:.2f}%) | 20-session annualized volatility: {t['annualized_volatility_pct']:.2f}%\n"
            f"Market data: {t['url']}")
