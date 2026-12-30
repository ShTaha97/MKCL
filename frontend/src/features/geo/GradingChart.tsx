// The grain-size distribution curve (old `sieveChart`): log x from 100 mm to 0.001 mm, the
// #4 and #200 lines with the GRAVEL / SAND / SILT / CLAY zones, the points joined. Its labels
// are the printed form's, in English, as on the old sheet.
import classes from './geo.module.css';
import { CHART, chartX, chartY, DECADES, MINORS, points, type Passing } from './sieve';

const W = CHART.width;
const H = CHART.height;
const BOTTOM = H - CHART.bottom;
const RIGHT = W - CHART.right;

const ZONES = [
  { label: 'GRAVEL', from: 100, to: 4.75 },
  { label: 'SAND', from: 4.75, to: 0.075 },
  { label: 'SILT', from: 0.075, to: 0.002 },
  { label: 'CLAY', from: 0.002, to: 0.001 },
] as const;

function decadeLabel(mm: number): string {
  return String(mm);
}

export function GradingChart({ pass, label }: { pass: Passing; label: string }) {
  const pts = points(pass);
  const line = pts.map(({ mm, p }) => `${chartX(mm).toFixed(1)},${chartY(p).toFixed(1)}`).join(' ');

  return (
    <svg
      className={classes.chart}
      viewBox={[0, 0, W, H].join(' ')}
      role="img"
      aria-label={label}
      direction="ltr"
      fontFamily="Arial, Helvetica, sans-serif"
    >
      <rect
        x={CHART.left}
        y={CHART.top}
        width={RIGHT - CHART.left}
        height={BOTTOM - CHART.top}
        fill="#fff"
        stroke="#333"
      />
      {MINORS.map((mm) => (
        <line
          key={`m${String(mm)}`}
          x1={chartX(mm)}
          x2={chartX(mm)}
          y1={CHART.top}
          y2={BOTTOM}
          stroke="#e3e3e3"
        />
      ))}
      {DECADES.map((mm) => (
        <g key={`d${String(mm)}`}>
          <line x1={chartX(mm)} x2={chartX(mm)} y1={CHART.top} y2={BOTTOM} stroke="#b5b5b5" />
          <text x={chartX(mm)} y={BOTTOM + 14} fontSize="10" textAnchor="middle" fill="#333">
            {decadeLabel(mm)}
          </text>
        </g>
      ))}
      {Array.from({ length: 11 }, (_, i) => i * 10).map((p) => (
        <g key={`p${String(p)}`}>
          <line x1={CHART.left} x2={RIGHT} y1={chartY(p)} y2={chartY(p)} stroke="#e3e3e3" />
          <text x={CHART.left - 6} y={chartY(p) + 3} fontSize="10" textAnchor="end" fill="#333">
            {p}
          </text>
        </g>
      ))}
      {[4.75, 0.075].map((mm) => (
        <line
          key={`z${String(mm)}`}
          x1={chartX(mm)}
          x2={chartX(mm)}
          y1={CHART.top}
          y2={BOTTOM}
          stroke="#555"
          strokeDasharray="5 4"
        />
      ))}
      {ZONES.map((zone) => (
        <text
          key={zone.label}
          x={(chartX(zone.from) + chartX(zone.to)) / 2}
          y={CHART.top + 12}
          fontSize="9"
          fontWeight="700"
          textAnchor="middle"
          fill="#555"
        >
          {zone.label}
        </text>
      ))}
      <text x={(CHART.left + RIGHT) / 2} y={H - 6} fontSize="10" textAnchor="middle" fill="#333">
        Grain size (mm)
      </text>
      <text
        x={12}
        y={(CHART.top + BOTTOM) / 2}
        fontSize="10"
        textAnchor="middle"
        fill="#333"
        transform={`rotate(-90 12 ${String((CHART.top + BOTTOM) / 2)})`}
      >
        Percent passing (%)
      </text>
      {pts.length > 1 && <polyline points={line} fill="none" stroke="#2f5d9e" strokeWidth="1.8" />}
      {pts.map(({ mm, p }) => (
        <circle key={mm} cx={chartX(mm)} cy={chartY(p)} r={2.6} fill="#2f5d9e" />
      ))}
    </svg>
  );
}
