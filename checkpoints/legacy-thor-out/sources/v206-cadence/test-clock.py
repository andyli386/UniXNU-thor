import runpy
from pathlib import Path
import unittest

stamp=runpy.run_path(str(Path(__file__).with_name("console-clock.py")))["stamp_us"]


class ClockTest(unittest.TestCase):
    def test_every_encoding_and_rollover(self):
        for hz in (19_200_000,24_000_000):
            maximum=hz//1_000_000
            prior=-1
            for field in range((hz-1)//maximum+1):
                a=stamp(395,field,hz)
                self.assertGreaterEqual(a,prior)
                first=field*maximum
                last=min(first+maximum-1,hz-1)
                self.assertEqual(a,395_000_000+first*1_000_000//hz)
                self.assertLessEqual(395_000_000+last*1_000_000//hz-a,1)
                prior=a
            self.assertLessEqual(prior,stamp(396,0,hz))
            with self.assertRaises(ValueError):
                stamp(395,(hz-1)//maximum+1,hz)
    def test_known_production_record(self):
        self.assertEqual(stamp(395,1007543,19_200_000),395_997_047)
        self.assertEqual(stamp(395,999999,24_000_000),395_999_999)


if __name__=="__main__":
    unittest.main()
