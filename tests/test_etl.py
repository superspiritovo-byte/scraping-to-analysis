import unittest
from unittest.mock import Mock, patch

from run_etl import run


class EtlTests(unittest.TestCase):
    def test_commit_only_after_checks(self):
        for trial, fail in [(False, False), (True, False), (False, True)]:
            with self.subTest(trial=trial, fail=fail):
                db = Mock()
                rows = {"123": ()}
                with patch("run_etl.load_batch", return_value=1) as load, patch("run_etl.check_views") as check:
                    def verify(*args):
                        db.commit.assert_not_called()
                        if fail:
                            raise ValueError("异常价格")
                    check.side_effect = verify
                    if fail:
                        with self.assertRaises(ValueError):
                            run(db, "sample", rows, trial)
                    else:
                        run(db, "sample", rows, trial)
                    load.assert_called_once_with(db, "sample", rows, commit=False)
                    check.assert_called_once_with(db, "sample", 1)
                    self.assertEqual(db.commit.call_count, int(not trial and not fail))
                    self.assertEqual(db.rollback.call_count, int(trial or fail))
