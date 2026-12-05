/* eslint-disable @typescript-eslint/no-explicit-any */
export type Json = any;

export interface ComplexVec {
  real: number[];
  imag: number[];
}

export interface QState {
  id: string;
  name: string;
  family: string;
  qubit_count: number;
  generation_method: string;
  generation_parameters: Record<string, Json>;
  random_seed: number | null;
  circuit: Circuit | null;
  circuit_metrics?: { depth: number; gate_count: number; entangling_gate_count: number; gate_counts: Record<string, number> };
  structure: Record<string, Json>;
  source: string;
  signature_summary: { mean_entropy: number; max_entropy: number; min_entropy: number; genuinely_multipartite_entangled: boolean } | null;
  created_at: string;
  checksum: string;
  vector?: ComplexVec;
  norm_squared?: number;
  validation?: Record<string, Json>;
}

export interface Gate {
  name: string;
  qubits: number[];
  params?: number[];
}
export interface Circuit {
  num_qubits: number;
  gates: Gate[];
}

export interface Metric {
  metric: string;
  value: Json;
  definition: string;
  formula: string;
  assumptions: string[];
  interpretation: string;
  limitations: string[];
  method: string;
  tolerance: number;
  subsystem: number[] | null;
  extra: Record<string, Json>;
}

export interface Bipartition {
  subsystem: number[];
  complement: number[];
  entropy: number;
  max_entropy: number;
  schmidt_rank: number;
  schmidt_spectrum: number[];
  purity: number;
  linear_entropy: number;
  negativity: number;
  log_negativity: number;
}

export interface Job {
  id: string;
  name: string;
  configuration: Record<string, Json>;
  status: string;
  progress: number;
  message: string | null;
  summary: Record<string, Json> | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  accepted_count?: number;
  rejected_count?: number;
}

export interface Candidate {
  id: string;
  job_id: string;
  state_id: string | null;
  index: number;
  strategy: string;
  accepted: boolean;
  rejection_reason: string | null;
  weighted_score: number | null;
  scores: Record<string, number | null> | null;
  classification_status: string;
  verification_status: string;
  name: string | null;
  family: string | null;
  verdict: string | null;
  k_uniformity: number | null;
  novelty_assessment: Record<string, Json>;
  metadata?: Record<string, Json>;
  ranking_metrics?: Record<string, Json>;
  references?: { id: string; citation: string; identifier: string | null; notes: string | null; reviewer: string | null; relevance: string }[];
}

export interface Experiment {
  id: string;
  name: string;
  experiment_type: string;
  configuration: Record<string, Json>;
  input_state_id: string | null;
  num_qubits: number | null;
  software_version: string;
  random_seed: number | null;
  runtime: number;
  verification_status: string;
  created_at: string;
  headline: Record<string, Json>;
  results?: Record<string, Json>;
}

export interface Check {
  claim: string;
  definition: string;
  method: string;
  evidence: Record<string, Json>;
  tolerance: number | null;
  result: string;
  limitations: string[];
}

export interface VerificationResult {
  run_id: string;
  overall: string;
  checks: Check[];
  counts: Record<string, number>;
}

export interface Meta {
  version: string;
  families: string[];
  gates: string[];
  noise_channels: Record<string, string>;
  discovery_strategies: string[];
  default_weights: Record<string, number>;
  score_definitions: Record<string, string>;
  catalogue: { key: string; name: string; family: string; min_qubits: number; max_qubits: number | null; description: string; references: { citation: string }[] }[];
  limits: Record<string, number>;
  tolerance: number;
  independent_libraries: Record<string, Json>;
  memory_estimates: { qubits: number; representation: string; estimated_mb: number }[];
}
