# Product tracker

Which products are winning and growing right now, and the one read that opens each one's videos or ads.

1. `python3 tracker.py plan <dials.json>`: what a run reads and the most it costs. Sends nothing.
2. `python3 tracker.py run <dials.json> --max-kalodata 5 --max-trendtrack 320`: needs the owner's yes and `"state": "approved"`.
3. `python3 tracker.py page <dials.json>`: the page.
4. `python3 tracker.py next <dials.json> <row key>`: the read that opens a pick, with its cost. Sends nothing.

Tests: `python3 test_tracker.py` (offline).

`deep.py` goes deep on one brand. The whole process is the `product-research` skill.
