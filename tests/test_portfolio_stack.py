import unittest
from datetime import date,timedelta
from nifty_derivatives.portfolio_ledger import ContractMark,PortfolioSession,PortfolioDecision
from nifty_derivatives.portfolio_stack import merge_episodes,stack_comparison
from nifty_derivatives.futures_ledger import LedgerCosts,Funding

class StackTests(unittest.TestCase):
    def fixture(self,sign,alter=False):
        start=date(2030,1,1); expiry=start+timedelta(days=30)
        s=[PortfolioSession(start+timedelta(days=i),i,
            {"O":ContractMark("option",float(v)+(1 if alter else 0),5,expiry,10.)}) for i,v in enumerate([5,6,7,8])]
        d=[PortfolioDecision(z.day,{"O":sign}) for z in s[:-2]]
        return s,d
    def test_same_target_netting_cost_not_alpha(self):
        a,b=self.fixture(1),self.fixture(-1)
        separate,joint=stack_comparison([a,b],costs=LedgerCosts(option_fee_per_lot=1),
              funding=Funding(),capital_per_sleeve=100,mark_proxy="artificial")
        self.assertEqual(joint.gross_pnl,0)
        self.assertEqual(joint.net_pnl,0)
        self.assertEqual(sum(z.net_pnl for z in separate),-4)
        self.assertFalse(joint.trades)
    def test_inconsistent_market_marks(self):
        with self.assertRaises(ValueError):merge_episodes([self.fixture(1),self.fixture(-1,True)])
    def test_no_exposure_rescaling(self):
        a,b=self.fixture(1),self.fixture(2)
        s,d=merge_episodes([a,b])
        self.assertEqual(d[0].targets["O"],3)
        self.assertEqual(s[0].marks["O"].lot_size,5)
if __name__=="__main__":unittest.main()
