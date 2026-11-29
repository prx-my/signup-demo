"""Turning Flagsmith's results into plain numbers (payload shape from the spike, docs/flagsmith.md)."""

from experiment_tools import summarize


def payload(n_now, c_now, n_new, c_new, chance, srm=None):
    return {"results": {"as_of": "2026-11-29T10:00:00Z", "is_final": False, "payload": {
        "srm_p_value": srm,
        "metrics": [{
            "variants": {"control": {"n": n_now, "sum": c_now}, "short": {"n": n_new, "sum": c_new}},
            "inference": {"short": {"lift": 0.5, "ci_low": 0.1, "ci_high": 0.9, "chance_to_win": chance}},
            "conversions_timeseries": {"points": [{"bucket": "2026-11-29T09:00:00Z", "converted_identities": {"control": c_now, "short": c_new}}]},
        }],
        "exposures_timeseries": {"points": [{"bucket": "2026-11-29T09:00:00Z", "new_identities": {"control": n_now, "short": n_new}}]},
    }}}


def test_clear_winner():
    s = summarize(payload(300, 30, 300, 60, 0.99), "short")
    assert s["badge"] == "winner"
    assert s["now"] == {"visitors": 300, "conversions": 30, "rate": 0.1}
    assert s["new"]["rate"] == 0.2
    assert s["lift"] == 0.5 and s["chance_to_win"] == 0.99
    assert s["conversions_over_time"] == [{"at": "2026-11-29T09:00:00Z", "now": 30, "new": 60}]


def test_too_few_visitors_is_still_collecting():
    assert summarize(payload(20, 2, 25, 5, 0.97), "short")["badge"] == "collecting"


def test_leaning_and_tied():
    assert summarize(payload(300, 30, 300, 38, 0.85), "short")["badge"] == "leaning"
    assert summarize(payload(300, 30, 300, 31, 0.55), "short")["badge"] == "tied"


def test_lopsided_split_is_not_trusted():
    s = summarize(payload(300, 30, 300, 60, 0.99, srm=0.001), "short")
    assert s["badge"] == "untrusted" and s["split_ok"] is False


def test_empty_results():
    s = summarize({"results": None}, "short")
    assert s["badge"] == "collecting" and s["now"]["rate"] is None
