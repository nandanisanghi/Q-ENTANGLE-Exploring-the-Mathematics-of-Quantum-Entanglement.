/* 3D visualisation of |rho_ij| (Plotly, lazily loaded to keep the main bundle small). */
import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";

const Plot = createPlotlyComponent(Plotly);

export default function Plot3D({ z, title }: { z: number[][]; title: string }) {
  return (
    <Plot
      data={[{ type: "surface", z, colorscale: [[0, "#0a1022"], [0.5, "#22d3ee"], [1, "#a78bfa"]], showscale: false }]}
      layout={{
        title: { text: title, font: { color: "#e6ecff", size: 12 } },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        margin: { l: 0, r: 0, t: 30, b: 0 },
        height: 340,
        scene: {
          xaxis: { title: { text: "j" }, color: "#8b98c2", gridcolor: "#1c2a52" },
          yaxis: { title: { text: "i" }, color: "#8b98c2", gridcolor: "#1c2a52" },
          zaxis: { title: { text: "|ρ_ij|" }, color: "#8b98c2", gridcolor: "#1c2a52" },
        },
      }}
      config={{ displaylogo: false, responsive: true }}
      style={{ width: "100%" }}
    />
  );
}
