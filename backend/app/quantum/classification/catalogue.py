"""Known-state reference catalogue (established families with literature references)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.quantum.state_generation import families as F


@dataclass
class CatalogueEntry:
    key: str
    name: str
    family: str
    min_qubits: int
    max_qubits: int | None
    build: Callable[[int], F.GeneratedState]
    description: str
    references: list[dict[str, str]] = field(default_factory=list)
    known_properties: dict[str, Any] = field(default_factory=dict)

    def applies(self, n: int) -> bool:
        return n >= self.min_qubits and (self.max_qubits is None or n <= self.max_qubits)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "name": self.name, "family": self.family, "min_qubits": self.min_qubits,
            "max_qubits": self.max_qubits, "description": self.description, "references": self.references,
            "known_properties": self.known_properties,
        }


REF_GRAPH = {"citation": "M. Hein, J. Eisert, H. J. Briegel, Multiparty entanglement in graph states, Phys. Rev. A 69, 062311 (2004)"}

CATALOGUE: list[CatalogueEntry] = [
    CatalogueEntry("product", "Product |0...0>", "basis", 1, None, lambda n: F.basis_state(n),
                   "Fully separable reference state.", [],
                   {"all_entropies": 0}),
    CatalogueEntry("bell", "Bell state |Phi+>", "bell", 2, 2, lambda n: F.bell_state("phi+"),
                   "Maximally entangled two-qubit state.",
                   [{"citation": "M. A. Nielsen, I. L. Chuang, Quantum Computation and Quantum Information, CUP (2000)"}],
                   {"entropy": 1, "concurrence": 1, "negativity": 0.5}),
    CatalogueEntry("ghz", "GHZ state", "ghz", 3, None, F.ghz_state,
                   "(|0...0> + |1...1>)/sqrt2. LC-equivalent to star and complete graph states.",
                   [{"citation": "D. M. Greenberger, M. A. Horne, A. Zeilinger, Going beyond Bell's theorem (1989), arXiv:0712.0921"}],
                   {"all_bipartition_entropies": 1, "three_tangle_n3": 1}),
    CatalogueEntry("w", "W state", "w", 3, None, F.w_state,
                   "Equal superposition of single excitations; inequivalent to GHZ under SLOCC for n = 3.",
                   [{"citation": "W. Dur, G. Vidal, J. I. Cirac, Three qubits can be entangled in two inequivalent ways, Phys. Rev. A 62, 062314 (2000)"}],
                   {"single_qubit_entropy": "h(1/n)", "three_tangle_n3": 0}),
    *[
        CatalogueEntry(f"dicke_k{k}", f"Dicke state D(n,{k})", "dicke", 2 * k, None, (lambda kk: (lambda n: F.dicke_state(n, kk)))(k),
                       f"Symmetric state with {k} excitations.",
                       [{"citation": "R. H. Dicke, Coherence in spontaneous radiation processes, Phys. Rev. 93, 99 (1954)"}])
        for k in (2, 3)
    ],
    CatalogueEntry("cluster_linear", "Linear cluster state", "cluster", 3, None, lambda n: F.cluster_state(n, "linear"),
                   "Graph state of a path graph; 1D resource for MBQC of single-qubit gates.",
                   [{"citation": "H. J. Briegel, R. Raussendorf, Persistent entanglement in arrays of interacting particles, Phys. Rev. Lett. 86, 910 (2001)"}, REF_GRAPH]),
    CatalogueEntry("cluster_ring", "Ring cluster state", "cluster", 4, None, lambda n: F.cluster_state(n, "ring"),
                   "Graph state of a cycle graph.", [REF_GRAPH]),
    CatalogueEntry("ame_5_2", "AME(5,2) / five-qubit code state", "ame", 5, 5, lambda n: F.generate("ame", 5),
                   "5-cycle graph state; every 2-qubit marginal is maximally mixed.",
                   [{"citation": "R. Laflamme, C. Miquel, J. P. Paz, W. H. Zurek, Perfect quantum error correcting code, Phys. Rev. Lett. 77, 198 (1996)"},
                    {"citation": "W. Helwig et al., Absolute maximal entanglement and quantum secret sharing, Phys. Rev. A 86, 052335 (2012)"}],
                   {"k_uniformity": 2}),
    CatalogueEntry("hypergraph_ccz", "Complete 3-uniform hypergraph state", "hypergraph", 3, 3,
                   lambda n: F.hypergraph_state(3, [[0, 1, 2]]),
                   "CCZ|+++>; a non-stabilizer hypergraph state.",
                   [{"citation": "M. Rossi, M. Huber, D. Bruss, C. Macchiavello, Quantum hypergraph states, New J. Phys. 15, 113022 (2013)"}]),
]


def entries_for(n: int) -> list[CatalogueEntry]:
    return [e for e in CATALOGUE if e.applies(n)]


def get_entry(key: str) -> CatalogueEntry | None:
    return next((e for e in CATALOGUE if e.key == key), None)
