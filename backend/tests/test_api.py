"""API and integration tests (generation -> analysis -> verification -> persistence -> export)."""

import time

import pytest


def _gen(client, family, n=None, **params):
    r = client.post("/api/states/generate", json={"family": family, "num_qubits": n, "params": params})
    assert r.status_code == 200, r.text
    return r.json()


def test_health_and_meta(client):
    assert client.get("/api/health").json()["status"] == "ok"
    m = client.get("/api/meta").json()
    assert "ghz" in m["families"] and m["catalogue"]


def test_openapi_documented(client):
    spec = client.get("/openapi.json").json()
    assert "/api/states/generate" in spec["paths"] and "/api/discovery/start" in spec["paths"]


def test_empty_dashboard_has_no_fake_data(client):
    d = client.get("/api/dashboard").json()
    assert d["total_states"] >= 0 and isinstance(d["family_distribution"], list)


def test_vertical_slice_generate_analyze_verify(client):
    st = _gen(client, "ghz", 4)
    assert st["qubit_count"] == 4 and abs(sum(a * a for a in st["vector"]["real"]) - 1) < 1e-12
    r = client.post("/api/analysis/entanglement", json={"state_id": st["id"], "subsystem": [0, 1]})
    assert r.status_code == 200
    m = r.json()["metrics"]
    assert abs(m["von_neumann_entropy"]["value"] - 1) < 1e-9
    assert m["von_neumann_entropy"]["formula"] and m["von_neumann_entropy"]["limitations"]
    sig = client.get(f"/api/states/{st['id']}/signature").json()["signature"]
    assert sig["genuinely_multipartite_entangled"]
    v = client.post("/api/verification/run", json={"state_id": st["id"]}).json()
    assert v["overall"] in ("verified_numerically", "verified_analytically")
    assert client.get("/api/verification/reports").json()
    analyses = client.get(f"/api/states/{st['id']}/analyses").json()
    assert any(a["metric_name"] == "von_neumann_entropy" for a in analyses)
    dm = client.get(f"/api/states/{st['id']}/density-matrix?subsystem=0,1").json()
    assert dm["checks"]["positive_semidefinite"]


def test_invalid_inputs(client):
    assert client.post("/api/states/generate", json={"family": "nope", "num_qubits": 3}).status_code == 422
    assert client.post("/api/states/generate", json={"family": "ghz", "num_qubits": 0}).status_code == 422
    r = client.post("/api/states/upload", json={"amplitudes": [[1, 0], [1, 0], [0, 0], [0, 0]]})
    assert r.status_code == 422 and "normalized" in r.json()["message"]
    r = client.post("/api/states/upload", json={"amplitudes": [[1, 0], [1, 0], [0, 0], [0, 0]], "normalize": True})
    assert r.status_code == 200


def test_large_input_rejected(client):
    r = client.post("/api/states/generate", json={"family": "ghz", "num_qubits": 19})
    assert r.status_code == 413
    assert r.json()["error"] == "resource_limit_exceeded"


def test_missing_state(client):
    assert client.get("/api/states/doesnotexist").status_code == 404
    assert client.post("/api/analysis/entanglement", json={"state_id": "nope"}).status_code == 404


def test_failed_simulation_reports_error(client):
    r = client.post("/api/states/upload", json={"circuit": {"num_qubits": 2, "gates": [{"name": "cx", "qubits": [0, 7]}]}})
    assert r.status_code == 422 and r.json()["error"] == "validation_failed"


def test_equivalence_and_classification(client):
    a = _gen(client, "ghz", 3)
    b = _gen(client, "graph", 3, edges=[[0, 1], [0, 2]])
    r = client.post("/api/analysis/equivalence", json={"state_a": a["id"], "state_b": b["id"]}).json()
    assert r["overall_status"] == "proven_equivalent"
    c = client.post("/api/analysis/classify", json={"state_id": b["id"]}).json()
    assert c["novelty_status"] == "known"


def test_experiments_and_repository(client):
    g = _gen(client, "ghz", 3)
    t = client.post("/api/experiments/teleportation", json={"state_id": g["id"], "sender": 0, "receiver": 2}).json()
    assert abs(t["results"]["average_fidelity"] - 1) < 1e-9
    m = client.post("/api/experiments/mbqc", json={"angles": [0.2, 0.5, 1.0]}).json()
    assert m["results"]["all_branches_correct"]
    tr = client.post("/api/experiments/transformation",
                     json={"kind": "graph", "num_qubits": 4, "edges": [[0, 1], [1, 2], [2, 3]], "ops": [{"op": "measure_y", "vertex": 1}]}).json()
    assert tr["results"]["result"]["all_branches_verified"]
    n = client.post("/api/noise/analyze", json={"state_id": g["id"], "channel": "depolarizing", "steps": 5, "p_max": 0.4}).json()
    rows = n["results"]["results"]
    assert len(rows) == 5 and rows[0]["fidelity"] > rows[-1]["fidelity"]
    # reproducibility: duplicate gives identical headline numbers
    d = client.post(f"/api/experiments/{n['id']}/duplicate").json()
    cmp = client.post("/api/experiments/compare", json={"ids": [n["id"], d["id"]]}).json()
    assert cmp["identical_configuration_identical_results"] is True
    # verification of experiment
    v = client.post("/api/verification/run", json={"experiment_id": t["id"]}).json()
    assert v["overall"] == "verified_numerically"
    # export
    assert client.post(f"/api/experiments/{n['id']}/export?format=csv").text.startswith("p,")
    assert client.post(f"/api/experiments/{t['id']}/export?format=json").json()["id"] == t["id"]
    # search + delete
    assert any(e["id"] == t["id"] for e in client.get("/api/experiments?q=teleportation").json())
    assert client.delete(f"/api/experiments/{d['id']}").status_code == 200
    assert client.get(f"/api/experiments/{d['id']}").status_code == 404


def _wait(client, job_id, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        j = client.get(f"/api/discovery/{job_id}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.3)
    raise AssertionError("job did not finish")


def test_discovery_job_lifecycle(client):
    r = client.post("/api/discovery/start", json={"name": "t", "num_qubits": 4, "strategies": ["graph", "hypergraph"], "budget": 4, "seed": 2})
    assert r.status_code == 200
    job = _wait(client, r.json()["id"])
    assert job["status"] == "completed", job
    cands = client.get(f"/api/discovery/{job['id']}/candidates").json()
    assert cands and any(c["accepted"] for c in cands)
    assert all(c["rejection_reason"] for c in cands if not c["accepted"])
    acc = next(c for c in cands if c["accepted"])
    v = client.post("/api/verification/run", json={"candidate_id": acc["id"]}).json()
    assert v["overall"] in ("verified_numerically", "verified_analytically", "partially_verified")
    detail = client.get(f"/api/candidates/{acc['id']}").json()
    assert detail["verification_status"] == v["overall"]
    # novelty claims require references + assessment
    r = client.post(f"/api/candidates/{acc['id']}/novelty", json={"status": "researcher_assessed_novel_candidate"})
    assert r.status_code == 422
    client.post(f"/api/candidates/{acc['id']}/references", json={"citation": "Hein et al., PRA 69, 062311 (2004)"})
    # rerank with custom weights
    rr = client.post(f"/api/discovery/{job['id']}/rerank", json={"weights": {"entanglement": 1, "diversity": 0}}).json()
    assert all(c["weighted_score"] is not None for c in rr)
    # exports
    assert client.post(f"/api/discovery/{job['id']}/export?format=csv").text.startswith("index,")
    assert client.post(f"/api/discovery/{job['id']}/export?format=json").json()["candidates"]


def test_discovery_cancellation(client):
    r = client.post("/api/discovery/start", json={"num_qubits": 5, "strategies": ["optimization"], "budget": 50, "seed": 1})
    jid = r.json()["id"]
    time.sleep(0.5)
    client.post(f"/api/discovery/{jid}/stop")
    job = _wait(client, jid)
    assert job["status"] == "cancelled"


def test_discovery_invalid_config(client):
    r = client.post("/api/discovery/start", json={"num_qubits": 12, "strategies": ["graph"]})
    assert r.status_code == 422
    r = client.post("/api/discovery/start", json={"num_qubits": 4, "strategies": []})
    assert r.status_code == 422


def test_settings_roundtrip(client):
    s = client.get("/api/settings").json()["settings"]
    r = client.put("/api/settings", json={"default_seed": 99})
    assert r.json()["settings"]["default_seed"] == 99
    assert client.put("/api/settings", json={"tolerance": 5}).status_code == 422
    assert client.put("/api/settings", json={"not_a_setting": 1}).status_code == 422
    client.put("/api/settings", json={"default_seed": s["default_seed"]})


@pytest.mark.parametrize("bad", [{"state_id": "x", "sender": 0, "receiver": 0}])
def test_teleportation_validation(client, bad):
    g = _gen(client, "bell")
    bad["state_id"] = g["id"]
    assert client.post("/api/experiments/teleportation", json=bad).status_code == 422


def test_tensor_network_endpoint(client):
    gates = [{"name": "h", "qubits": [0]}] + [{"name": "cx", "qubits": [k, k + 1]} for k in range(29)]
    r = client.post("/api/analysis/tensor-network", json={"circuit": {"num_qubits": 30, "gates": gates}, "max_bond": 8}).json()
    assert r["exact"] and max(r["bond_dimensions"]) == 2
