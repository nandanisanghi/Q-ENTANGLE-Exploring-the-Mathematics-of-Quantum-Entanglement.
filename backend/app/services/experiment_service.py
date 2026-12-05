"""Computational experiments (teleportation, MBQC, transformations, noise, benchmarks) and the
experiment repository (save / duplicate / compare / export / delete / search)."""

from __future__ import annotations

import csv
import io
import json
import time
from typing import Any

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import __version__
from app.core import resources
from app.core.errors import NotFound, ValidationFailure
from app.core.serialize import to_jsonable
from app.models.entities import Experiment, NoiseExperiment
from app.quantum.benchmarks import suite as B
from app.quantum.experiments import mbqc as MB
from app.quantum.experiments import teleportation as T
from app.quantum.experiments import transformation as TR
from app.quantum.noise.channels import CHANNEL_INFO, noise_sweep
from app.quantum.state_generation.circuits import Circuit
from app.services import state_service


def _save(db: Session, name: str, kind: str, config: dict[str, Any], results: dict[str, Any], runtime: float,
          state_id: str | None = None, n: int | None = None, seed: int | None = None) -> Experiment:
    exp = Experiment(name=name or kind, experiment_type=kind, configuration=to_jsonable(config), input_state_id=state_id,
                     num_qubits=n, results=to_jsonable(results), software_version=__version__, random_seed=seed, runtime=runtime)
    db.add(exp)
    db.commit()
    return exp


def run(db: Session, kind: str, config: dict[str, Any], name: str | None = None) -> Experiment:
    t0 = time.time()
    if kind == "teleportation":
        st, psi = state_service.load(db, config["state_id"])
        resources.check_density(st.qubit_count + 1)
        inputs = None
        if config.get("inputs"):
            inputs = {f"custom_{i}": (float(t), float(p)) for i, (t, p) in enumerate(config["inputs"])}
        res = T.simulate_teleportation(psi, st.qubit_count, int(config["sender"]), int(config["receiver"]), inputs=inputs,
                                       noise=config.get("noise"), shots=int(config.get("shots", 0)), seed=config.get("seed"),
                                       bases=config.get("assistant_bases"))
        bell = None
        if config.get("compare_bell", True):
            bell = T.simulate_teleportation(np.array([1, 0, 0, 1], dtype=complex) / np.sqrt(2), 2, 0, 1, inputs=inputs,
                                            noise=({**config["noise"], "qubits": None} if config.get("noise") else None))
            res["bell_reference_same_noise"] = {"average_fidelity": bell["average_fidelity"]}
        return _save(db, name or f"teleportation {st.name}", kind, config, res, time.time() - t0, st.id, st.qubit_count, config.get("seed"))
    if kind == "mbqc":
        angles = [float(a) for a in config.get("angles", [])]
        if config.get("target_unitary"):
            u = np.array([[complex(*e) for e in row] for row in config["target_unitary"]])
            if u.shape != (2, 2) or not np.allclose(u.conj().T @ u, np.eye(2), atol=1e-8):
                raise ValidationFailure("target_unitary must be a 2x2 unitary given as [[re, im], ...] entries")
            angles = MB.euler_angles_for(u)
        inp = None
        if config.get("input_state"):
            inp = np.array([complex(*a) for a in config["input_state"]])
        res = MB.run_1d_pattern(angles, inp, config.get("noise"))
        return _save(db, name or f"MBQC {len(angles)}-step", kind, config, res, time.time() - t0, None, len(angles) + 1)
    if kind == "transformation":
        tk = config["kind"]
        required = {"majorization": ("source_state_id", "target_state_id"), "slocc": ("source_state_id", "target_state_id"),
                    "graph": ("num_qubits", "edges", "ops"), "preparation": ("target_state_id",)}.get(tk, ())
        missing = [k for k in required if config.get(k) is None]
        if missing:
            raise ValidationFailure(f"transformation '{tk}' requires: {', '.join(missing)}")
        sid = None
        n = None
        if tk in ("majorization", "slocc"):
            sa, a = state_service.load(db, config["source_state_id"])
            sb, b = state_service.load(db, config["target_state_id"])
            if sa.qubit_count != sb.qubit_count:
                raise ValidationFailure("source and target must have the same number of qubits")
            sid, n = sa.id, sa.qubit_count
            res = TR.majorization(a, b, config.get("cut") or list(range(n // 2))) if tk == "majorization" else TR.slocc_feasibility(a, b)
        elif tk == "graph":
            n = int(config["num_qubits"])
            resources.check_statevector(n)
            res = TR.graph_operation(n, config["edges"], config["ops"])
        elif tk == "preparation":
            st, target = state_service.load(db, config["target_state_id"])
            sid, n = st.id, st.qubit_count
            ref = Circuit.from_dict(st.circuit) if st.circuit else None
            res = TR.preparation_report(target, config.get("circuit"), ref)
        else:
            raise ValidationFailure("transformation kind must be majorization, slocc, graph or preparation")
        return _save(db, name or f"transformation ({tk})", kind, config, {"kind": tk, "result": res}, time.time() - t0, sid, n)
    if kind == "noise":
        st, psi = state_service.load(db, config["state_id"])
        resources.check_density(st.qubit_count)
        ch = config.get("channel", "depolarizing")
        if ch not in CHANNEL_INFO:
            raise ValidationFailure(f"unknown channel '{ch}'", supported=list(CHANNEL_INFO))
        strengths = config.get("strengths") or list(np.linspace(float(config.get("p_min", 0)), float(config.get("p_max", 0.5)),
                                                                 int(config.get("steps", 11))))
        if len(strengths) > 101:
            raise ValidationFailure("at most 101 noise strengths per sweep")
        pair = tuple(config["teleport_pair"]) if config.get("teleport_pair") else None
        res = noise_sweep(psi, ch, strengths, config.get("qubits"), config.get("cut"), resources.tolerance(), teleport_pair=pair)  # type: ignore[arg-type]
        exp = _save(db, name or f"noise {ch} on {st.name}", kind, config, res, time.time() - t0, st.id, st.qubit_count, config.get("seed"))
        db.add(NoiseExperiment(experiment_id=exp.id, state_id=st.id, noise_model=ch,
                               noise_parameters=to_jsonable({"strengths": strengths, "qubits": config.get("qubits")}),
                               results=to_jsonable(res)))
        db.commit()
        return exp
    if kind == "benchmark":
        rep = B.run_all(fast=bool(config.get("fast", True)))
        rep["markdown"] = B.to_markdown(rep)
        return _save(db, name or "benchmark suite", kind, config, rep, time.time() - t0)
    raise ValidationFailure(f"unknown experiment type '{kind}'")


def get(db: Session, eid: str) -> Experiment:
    e = db.get(Experiment, eid)
    if e is None:
        raise NotFound(f"experiment '{eid}' not found")
    return e


def serialize(e: Experiment, full: bool = True) -> dict[str, Any]:
    d = {"id": e.id, "name": e.name, "experiment_type": e.experiment_type, "configuration": e.configuration,
         "input_state_id": e.input_state_id, "num_qubits": e.num_qubits, "software_version": e.software_version,
         "random_seed": e.random_seed, "runtime": e.runtime, "verification_status": e.verification_status, "notes": e.notes,
         "created_at": e.created_at.isoformat() if e.created_at else None, "headline": headline(e)}
    if full:
        d["results"] = e.results
    return d


def headline(e: Experiment) -> dict[str, Any]:
    r = e.results or {}
    t = e.experiment_type
    if t == "teleportation":
        return {"average_fidelity": r.get("average_fidelity"), "classical_limit": r.get("classical_limit")}
    if t == "mbqc":
        return {"average_output_fidelity": r.get("average_output_fidelity"), "measurements": len(r.get("angles", []))}
    if t == "noise":
        rows = r.get("results", [])
        return {"channel": r.get("channel"), "points": len(rows), "final_fidelity": rows[-1]["fidelity"] if rows else None}
    if t == "transformation":
        res = r.get("result", {})
        return {"kind": r.get("kind"), "success_probability": res.get("optimal_success_probability", res.get("success_probability")),
                "verdict": res.get("verdict")}
    if t == "benchmark":
        return r.get("summary", {})
    return {}


def list_experiments(db: Session, q: str | None = None, kind: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    stmt = select(Experiment)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Experiment.name.ilike(like), Experiment.experiment_type.ilike(like), Experiment.id.ilike(like)))
    if kind:
        stmt = stmt.where(Experiment.experiment_type == kind)
    rows = db.scalars(stmt.order_by(Experiment.created_at.desc()).limit(min(limit, 1000))).all()
    return [serialize(e, full=False) for e in rows]


def delete(db: Session, eid: str) -> None:
    db.delete(get(db, eid))
    db.commit()


def duplicate(db: Session, eid: str) -> Experiment:
    e = get(db, eid)
    return run(db, e.experiment_type, dict(e.configuration), name=f"{e.name} (re-run)")


def compare(db: Session, ids: list[str]) -> dict[str, Any]:
    if len(ids) < 2:
        raise ValidationFailure("select at least two experiments to compare")
    exps = [get(db, i) for i in ids]
    rows = [serialize(e, full=False) for e in exps]
    keys = sorted({k for r in rows for k in r["headline"]})
    table = [{"metric": k, **{r["id"]: r["headline"].get(k) for r in rows}} for k in keys]
    cfg_keys = sorted({k for e in exps for k in (e.configuration or {})})
    cfg_diff = [{"parameter": k, **{e.id: (e.configuration or {}).get(k) for e in exps}} for k in cfg_keys
                if len({json.dumps((e.configuration or {}).get(k), sort_keys=True, default=str) for e in exps}) > 1]
    same_config_reproducible = None
    if len({e.experiment_type for e in exps}) == 1 and not cfg_diff:
        same_config_reproducible = len({json.dumps(r["headline"], sort_keys=True, default=str) for r in rows}) == 1
    return {"experiments": rows, "metrics": table, "configuration_differences": cfg_diff,
            "identical_configuration_identical_results": same_config_reproducible}


def export(db: Session, eid: str, fmt: str) -> tuple[str, str]:
    e = get(db, eid)
    if fmt == "json":
        return json.dumps(to_jsonable(serialize(e)), indent=2), "application/json"
    if fmt == "markdown" and e.experiment_type == "benchmark":
        return e.results.get("markdown", ""), "text/markdown"
    buf = io.StringIO()
    w = csv.writer(buf)
    r = e.results or {}
    if e.experiment_type == "noise":
        rows = r.get("results", [])
        keys = list(rows[0].keys()) if rows else []
        w.writerow(keys)
        for row in rows:
            w.writerow([row.get(k) for k in keys])
    elif e.experiment_type == "teleportation":
        w.writerow(["input", "fidelity"])
        for row in r.get("per_input", []):
            w.writerow([row["input"], row["fidelity"]])
    elif e.experiment_type == "mbqc":
        w.writerow(["outcomes", "probability", "fidelity"])
        for row in r.get("branches", []):
            w.writerow([row["outcomes"], row["probability"], row["fidelity"]])
    elif e.experiment_type == "benchmark":
        keys = ["group", "benchmark", "quantity", "known_baseline", "result", "absolute_difference", "relative_difference",
                "uncertainty", "status", "baseline_source", "limitations"]
        w.writerow(keys)
        for row in r.get("rows", []):
            w.writerow([row.get(k) for k in keys])
    else:
        w.writerow(["key", "value"])
        for k, v in _flatten(r).items():
            w.writerow([k, v])
    return buf.getvalue(), "text/csv"


def _flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(_flatten(v, f"{prefix}{k}."))
    elif isinstance(d, list) and len(d) <= 64:
        for i, v in enumerate(d):
            out.update(_flatten(v, f"{prefix}{i}."))
    else:
        out[prefix.rstrip(".")] = d if not isinstance(d, list) else f"<list of {len(d)}>"
    return out


def stats(db: Session) -> dict[str, Any]:
    rows = db.execute(select(Experiment.experiment_type, func.count()).group_by(Experiment.experiment_type)).all()
    return {r[0]: int(r[1]) for r in rows}
