"""Executes the unchanged 10E test class; writes structured results even on ordinary failure."""
import sys,unittest
from result_collector import run_suite,write_report
def main():
    if len(sys.argv)!=2:return 2
    suite=unittest.defaultTestLoader.loadTestsFromName('test_10e.Qualification')
    report=run_suite(suite)
    write_report(sys.argv[1],report)
    return 0 if report['successful'] else 1
if __name__=='__main__':raise SystemExit(main())
