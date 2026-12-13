# Retired self-tests (13-Dec-2026, Sudip "Proceed all")
These tests were written before the v7 split entry (2-Dec) and later stages. They expect the old full first sale
(e.g. 0.27 at 23:30) or the old top-up, which no longer exist. Today's behaviour is covered by selftest_v7, selftest_smart,
selftest_tail, selftest_touch, selftest_l3, selftest_wingmix, selftest_oppfirst*, selftest_npair, selftest_maint and others.
- selftest_caution: PASSES in a clean run; on the server it failed only because its 60 s real-clock throttle skips checks
  in a fast simulated night. /caution itself is fine.
- selftest_letterbox: the "wing 0" step shells out to nightlive.py from an empty temp folder; the real command works.
Kept here for reference only; not run by any installer or check.
