/* Circuit diagram rendered with React Flow: gates are nodes placed by ASAP layer and qubit row. */
import { useMemo } from "react";
import { ReactFlow, Background, type Edge, type Node, Handle, Position, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { Circuit } from "@/types/api";
import { EmptyState } from "@/components/science";

const COL = 64;
const ROW = 46;
const ENTANGLING = new Set(["cx", "cy", "cz", "swap", "crx", "cry", "crz", "cp", "ccx", "ccz", "mcz"]);

type GateData = { label: string; entangling: boolean; params?: number[]; span: number };

function GateNode({ data }: NodeProps<Node<GateData>>) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-md border font-mono text-[10px] font-semibold ${data.entangling ? "border-violet/70 bg-violet/15 text-violet" : "border-cyan/60 bg-cyan/10 text-cyan"}`}
      style={{ width: 44, height: 30 + (data.span - 1) * ROW }}
      title={data.params?.length ? `${data.label}(${data.params.map((p) => p.toFixed(3)).join(", ")})` : data.label}
    >
      <Handle type="target" position={Position.Left} style={{ opacity: 0 }} />
      {data.label.toUpperCase()}
      {data.params?.length ? <span className="text-[8px] font-normal opacity-70">{data.params[0].toFixed(2)}</span> : null}
      <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
    </div>
  );
}

function WireLabel({ data }: NodeProps<Node<{ label: string }>>) {
  return (
    <div className="font-mono text-[10px] text-muted">
      {data.label}
      <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
    </div>
  );
}

const nodeTypes = { gate: GateNode, wire: WireLabel };

export function CircuitDiagram({ circuit, height = 260 }: { circuit: Circuit | null | undefined; height?: number }) {
  const { nodes, edges } = useMemo(() => {
    if (!circuit) return { nodes: [], edges: [] };
    const n = circuit.num_qubits;
    const level = new Array(n).fill(0);
    const last: string[] = Array.from({ length: n }, (_, q) => `w${q}`);
    const nodes: Node[] = Array.from({ length: n }, (_, q) => ({
      id: `w${q}`,
      type: "wire",
      position: { x: 0, y: q * ROW + 8 },
      data: { label: `q${q} |0⟩` },
      draggable: false,
    }));
    const edges: Edge[] = [];
    circuit.gates.slice(0, 400).forEach((g, i) => {
      const lv = Math.max(...g.qubits.map((q) => level[q])) + 1;
      const lo = Math.min(...g.qubits);
      const hi = Math.max(...g.qubits);
      for (let q = lo; q <= hi; q++) level[q] = Math.max(level[q], lv);
      const id = `g${i}`;
      nodes.push({
        id,
        type: "gate",
        position: { x: 40 + lv * COL, y: lo * ROW },
        data: { label: g.name, entangling: ENTANGLING.has(g.name), params: g.params, span: hi - lo + 1 },
        draggable: false,
      });
      g.qubits.forEach((q) => {
        edges.push({ id: `e${i}-${q}`, source: last[q], target: id, style: { stroke: "#2a3b6b" } });
        last[q] = id;
      });
    });
    return { nodes, edges };
  }, [circuit]);

  if (!circuit) return <EmptyState title="No preparation circuit">This state was not generated from a circuit (e.g. Dicke / custom vector).</EmptyState>;
  return (
    <div className="grid-bg rounded-lg border border-lab-700 bg-lab-950/60" style={{ height }} data-testid="circuit-diagram">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.1} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
        <Background color="#1c2a52" gap={24} />
      </ReactFlow>
      {circuit.gates.length > 400 && <p className="px-2 text-[10px] text-muted">showing first 400 of {circuit.gates.length} gates</p>}
    </div>
  );
}
