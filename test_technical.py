import unittest
from types import SimpleNamespace
import pandas as pd
from technical import indicators, technical_guard

class TechnicalTests(unittest.TestCase):
    def setUp(self):
        idx=pd.bdate_range('2025-01-01',periods=240)
        self.f=pd.DataFrame({'Close':[100.0]*240,'High':[101.0]*240,'Low':[99.0]*240,'Volume':[1000]*240},index=idx)
        self.session=idx[-1].date()
    def test_flat(self):
        r=indicators(self.f,self.session,self.f.Close)
        self.assertEqual(r['rsi14'],50); self.assertEqual(r['macd'],0); self.assertEqual(r['relative_volume'],1); self.assertEqual(r['relative_spy_20d'],0); self.assertEqual(r['atr14'],2)
    def test_future_excluded(self):
        r=indicators(self.f,self.f.index[-2].date()); self.assertEqual(r['price'],100)
    def test_stale(self):
        with self.assertRaises(ValueError): indicators(self.f.iloc[:-1],self.session)
    def test_missing(self):
        with self.assertRaises(ValueError): indicators(self.f.tail(10),self.session)
    def test_direction(self):
        for action,direction,out in [('BUY','bearish','WATCH'),('SELL','bullish','WATCH'),('BUY','bullish','BUY'),('SELL','bearish','SELL')]:
            s=SimpleNamespace(action=action,rationale='test'); self.assertEqual(technical_guard(s,{'status':'ok','direction':direction}).action,out)
    def test_no_market(self):
        s=SimpleNamespace(action='BUY',rationale='test'); self.assertEqual(technical_guard(s,{'status':'unavailable'}).action,'WATCH')
if __name__=='__main__': unittest.main()
