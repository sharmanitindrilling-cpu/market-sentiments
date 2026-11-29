import unittest
from agents import Event, Analysis, Signal, guard
class TestGuard(unittest.TestCase):
    def test_downgrade(self):
        e=Event(headline='Example',date='2026-01-01',status='proposed',mechanism='Example',sources=['S1'])
        a=Analysis(direction='positive',reasoning='Example',risks='Example',sources=['S1'])
        s=Signal(action='BUY',confidence=90,rationale='Example',counterargument='Example',horizon='weeks',invalidation='Example',sources=['S1','FAKE'])
        r=guard(s,e,a,a,[{'id':'S1','url':'https://example.com'}]); self.assertEqual(r.action,'WATCH'); self.assertEqual(r.sources,['S1'])
    def test_pass(self):
        e=Event(headline='Example',date='2026-01-01',status='confirmed',mechanism='Example',sources=['S1'])
        a=Analysis(direction='positive',reasoning='Example',risks='Example',sources=['S1'])
        s=Signal(action='BUY',confidence=90,rationale='Example',counterargument='Example',horizon='weeks',invalidation='Example',sources=['S1','S2'])
        self.assertEqual(guard(s,e,a,a,[{'id':'S1','url':'https://example.com'},{'id':'S2','url':'https://example.org'}]).action,'BUY')
if __name__=='__main__': unittest.main()
