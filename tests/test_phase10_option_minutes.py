import math
import unittest
from datetime import date
from nifty_derivatives.phase10_option_minutes import (bar,symbol_key,black_delta,episodes,schedule, rules,
    hac_lower,FULL_TIME,ORIGINS)

class OptionMinuteTests(unittest.TestCase):
    def test_extra_oi_column_not_volume(self):
        p=["NIFTY10450PE","2020/11/02","14:16","31","31","30","30.5","150"]
        self.assertEqual(bar(p,True),bar(p+["999999"],True))
        self.assertIsNone(bar(p[:-1]+["0","999999"],True))
        self.assertIsNone(bar(p[:4]+["29"]+p[5:],True))
    def test_identity(self):
        self.assertEqual(symbol_key("CE 10550"),(10550,"CE",None))
        self.assertEqual(symbol_key("NIFTY25Jun209600PE"),(9600,"PE",date(2020,6,25)))
        with self.assertRaises(ValueError):symbol_key("NIFTY nonsense")
    def test_black_delta_call_put_parity(self):
        F=100.;K=100.;T=.1;v=.2
        c=F*math.erf(v*math.sqrt(T)/(2*math.sqrt(2)))
        self.assertAlmostEqual(black_delta(c,F,K,T,"CE")-black_delta(c,F,K,T,"PE"),1.)
        self.assertTrue(math.isnan(black_delta(.001,110.,100.,T,"CE")))
    def test_schedule_entry_after_origin_and_same_month(self):
        d=date(2019,1,4);nd=date(2019,1,7)
        g={(day,sym):{t:(10000.,10001.,9999.,10000.,100.) for t in FULL_TIME} for day in (d,nd) for sym in ("NIFTY","NIFTY_F1")}
        r=schedule(g)
        self.assertEqual(len(r),10)
        overnight=next(x for x in r if x["mode"]=="overnight")
        self.assertEqual((overnight["origin_time"],overnight["entry_time"],overnight["exit_date"]),( "15:15","15:17",nd))
        self.assertEqual(overnight["k"],10000)
        self.assertFalse(any(x["exit_date"].month!=x["date"].month for x in r))
    def test_quotes_missing_and_charges(self):
        d=date(2019,1,4);month=(2019,1);x=dict(date=d,month=month,k=10000,entry_date=d,exit_date=d,
          origin_time="09:30",entry_time="09:32",exit_time="15:25",spot=10000.,forward=10010.,
          mode="intraday_09:30",entry_f=10010.,exit_f=10020.,ret=.001,rv=.001,basis=.001)
        marks={(month,d.strftime("%Y/%m/%d"),t,10000,"CE"):(p,p) for t,p in (("09:30",100.),("09:32",101.),("15:25",111.))}
        r=list(episodes([x],marks,{month:{date(2019,1,31)}}))
        c=next(a for a in r if a["family"]=="atm_call" and not a["hedged"])
        self.assertAlmostEqual(c["gross"],10.)
        self.assertAlmostEqual(c["cost_base"],2.+.0025*212)
        s=next(a for a in r if a["family"]=="straddle" and not a["hedged"])
        self.assertTrue(math.isnan(s["gross"]))
        self.assertFalse(s["origin_available"])
    def test_hac_missing_not_cash(self):
        v=[1.,2.,3.,4.]*10
        self.assertAlmostEqual(hac_lower(v,5,0),hac_lower(v+[float("nan")]*20,5,0))
        self.assertIsNone(hac_lower([1.]*8,5,1))
    def test_development_quantiles_ignore_outcome_and_future(self):
        g=[dict(date=date(2018,1,1),origin_available=True,ret=i,rv=i,premium=i,basis=i,gross=-99) for i in range(30)]
        g.append(dict(date=date(2019,1,1),origin_available=True,ret=99,rv=99,premium=99,basis=99,gross=99))
        r=dict(rules(g));g[-1]["gross"]=-5000
        self.assertEqual(r,dict(rules(g)))
        self.assertEqual(r["rv_high_short"][-1],-1)
if __name__=="__main__":unittest.main()
