// The crush calculation, as the server does it (apps/concrete/rules.py, old lab.js
// 22598-22602), for the live line under each specimen. The server's numbers are the record.

export interface CrushResult {
  area: string;
  mpa: string;
  kgf: string;
  density: number;
}

function positive(raw: string): number | null {
  const value = Number(raw.trim().replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660)));
  return Number.isFinite(value) && value > 0 ? value : null;
}

/** Area mm², MPa, kgf/cm² (1 decimal) and density kg/m³ (to the nearest 10); null if a
 * measurement is missing. */
export function crush(input: {
  weight: string;
  diameter: string;
  length: string;
  load: string;
}): CrushResult | null {
  const w = positive(input.weight);
  const d = positive(input.diameter);
  const l = positive(input.length);
  const load = positive(input.load);
  if (w === null || d === null || l === null || load === null) return null;
  const area = (Math.PI * d * d) / 4;
  return {
    area: area.toFixed(1),
    mpa: ((load / area) * 1000).toFixed(1),
    kgf: (((load * 102) / area) * 100).toFixed(1),
    density: Math.round(((w / (area * l)) * 1e6) / 10) * 10,
  };
}
