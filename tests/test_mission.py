import numpy as np, pytest
pd = pytest.importorskip("pandas"); pytest.importorskip("scipy"); import mission
def test_future_packets_change_nothing(monkeypatch):
    h = mission.heat_model(); a = mission.reconstruct("BLIND01", 18, h, runs=60)[0]
    cut = lambda d: d[~((d.scenario_id == "BLIND01") & ((d.available_step > 18) | (d.event_step > 18)))]
    T, W = mission.T, mission.W; monkeypatch.setattr(mission, "T", cut(T)); monkeypatch.setattr(mission, "W", cut(W)); assert len(mission.T) < len(T); b = mission.reconstruct("BLIND01", 18, h, runs=60)[0]
    assert all(np.array_equal(a[k], b[k]) for k in a)
def test_gate(): p = mission.packets_available(mission.T, "CAL01", 30); assert p.available_step.max() <= 30 and p.event_step.max() <= 30
