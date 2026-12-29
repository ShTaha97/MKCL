// A QR code drawn as SVG in the browser (qrcode-generator, MIT, no dependencies): the
// receipt letter is a print page, so its verification link is printed by the page itself.
import qrcode from 'qrcode-generator';

/** The dark modules as one SVG path, one unit per module. */
function qrPath(value: string): { size: number; path: string } {
  const code = qrcode(0, 'M');
  code.addData(value);
  code.make();
  const size = code.getModuleCount();
  let path = '';
  for (let row = 0; row < size; row += 1) {
    for (let col = 0; col < size; col += 1) {
      if (code.isDark(row, col)) path += `M${String(col)} ${String(row)}h1v1h-1z`;
    }
  }
  return { size, path };
}

export function QrCode({ value, label }: { value: string; label: string }) {
  const { size, path } = qrPath(value);
  const quiet = 2;
  const box = size + quiet * 2;
  return (
    <svg
      viewBox={`${String(-quiet)} ${String(-quiet)} ${String(box)} ${String(box)}`}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
    >
      <rect x={-quiet} y={-quiet} width={box} height={box} fill="#fff" />
      <path d={path} fill="#000" />
    </svg>
  );
}
