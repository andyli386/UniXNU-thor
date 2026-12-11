from pathlib import Path
import runpy
import unittest

calculate=runpy.run_path(str(Path(__file__).with_name("settings-navigation.py")))["analyze"]


class NavigationTest(unittest.TestCase):
    def test_enclosing_counters_and_touch(self):
        trace = [
            "PONG SETTINGS[6]: Pong Settings: nav touch=1 recv_us=875 ui_touch_us=850 push_us=998",
            "PONG SETTINGS[6]: Pong Settings: Trace nav185 id=1 op=push start_us=1000 native_end_us=1005 transition_end_us=2000 result=finished",
            "PONG SETTINGS[7]: Pong Settings: nav touch=1 recv_us=700 ui_touch_us=600 push_us=999",
            "PONG TOUCH FRAME: swap=12 enqueue_us=1200 ready_us=1210 start_us=1211 done_us=1300",
            "THOR SCANOUT V187: state=sampled at_us=900 written=10",
            "THOR SCANOUT V187: state=no-new-write at_us=1100 written=10",
            "THOR SCANOUT V187: state=sampled at_us=1900 written=13",
            "THOR SCANOUT V187: state=sampled at_us=2300 written=17",
        ]
        result=calculate(list(enumerate(reversed(trace))))
        event,=result["navigation"]
        self.assertEqual([event["written_lower_bound"],event["written_upper_bound"]],[3,7])
        self.assertEqual(event["receive_to_push_us"],123)
        self.assertEqual(event["touch_timestamp_to_receive_us"],25)
        self.assertEqual(event["sampled_copy_us"]["median"],89)
        trace+=["PONG SETTINGS[6]: Pong Settings: nav touch=2 recv_us=750 ui_touch_us=730 push_us=997"]
        self.assertNotIn("receive_to_push_us",calculate(list(enumerate(trace)))["navigation"][0])
    def test_partial_and_cancel(self):
        src=["PONG SETTINGS[7]: Pong Settings: Trace nav185 id=0 op=pop start_us=60 native_end_us=62 transition_end_us=80 result=cancelled"]
        d=calculate(list(enumerate(src)))
        self.assertIsNone(d["pop_full_us"])
        self.assertNotIn("written_upper_bound", d["navigation"][0])
        self.assertEqual(d["navigation"][0]["written_lower_bound"],0)
    def test_reset(self):
        with self.assertRaises(ValueError):
            calculate(list(enumerate(["THOR SCANOUT V187: state=sampled at_us=100 written=20",
                                      "THOR SCANOUT V187: state=sampled at_us=120 written=0"])))

if __name__=="__main__":
    unittest.main()
