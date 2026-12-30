// «PARTICLE SIZE DISTRIBUTION REPORT» (old `sievePreview`, doc70): the open sample's curve,
// results and data on one sheet the browser prints. The form's labels are English, as before.
import adminClasses from '@/features/admin/admin.module.css';

import classes from './geo.module.css';
import { GradingChart } from './GradingChart';
import { GEO_ROUTES } from './paths';
import { PrintBar } from './shared';
import { fixed, sieveCalc, SIEVE_SET } from './sieve';
import { sieveStore, useStored } from './storage';
import { num } from './uscs';

function percent(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)}%`;
}

export function SievePrintPage() {
  const [book] = useStored(sieveStore);
  const sample = book.items[book.cur] ?? book.items[0];
  if (!sample) return null;
  const result = sieveCalc(sample);
  const ll = num(sample.ll);
  const pl = num(sample.pl);
  const facts: [string, string][] = [
    ['Sample ID', sample.id],
    ['Boring', sample.boring],
    ['Depth (m)', sample.depth],
    ['Sample No.', sample.snum],
    ['LL', sample.ll],
    ['PL', sample.pl],
    ['PI', ll !== null && pl !== null ? (ll - pl).toFixed(1) : ''],
  ];
  const results: [string, string][] = [
    ['D10 (mm)', fixed(result.D10, 3)],
    ['D30 (mm)', fixed(result.D30, 3)],
    ['D60 (mm)', fixed(result.D60, 3)],
    ['Cu', fixed(result.Cu, 2)],
    ['Cc', fixed(result.Cc, 2)],
    ['Gravel', percent(result.gravel)],
    ['Sand', percent(result.sand)],
    ['Fines', percent(result.fines)],
  ];

  return (
    <div className={adminClasses.page}>
      <PrintBar back={GEO_ROUTES.sieve} />
      <div className={classes.sheets}>
        <section className={classes.paper} dir="ltr" lang="en" aria-label="PSD report">
          <header className={classes.psdHead}>
            <div>
              <h1 className={classes.paperTitle}>PARTICLE SIZE DISTRIBUTION REPORT</h1>
              <div>ASTM D422 / D2487</div>
            </div>
            <div className={classes.psdSymbol}>{result.uscs?.symbol ?? '—'}</div>
          </header>
          <table className={classes.table}>
            <tbody>
              <tr>
                {facts.map(([name]) => (
                  <th key={name}>{name}</th>
                ))}
              </tr>
              <tr>
                {facts.map(([name, value]) => (
                  <td key={name}>{value}</td>
                ))}
              </tr>
            </tbody>
          </table>
          <GradingChart pass={sample.pass} label="Grain size distribution" />
          <div className={classes.tables}>
            <table className={classes.table}>
              <tbody>
                {results.map(([name, value]) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    <td>{value}</td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">USCS</th>
                  <td>{result.uscs ? `${result.uscs.symbol} — ${result.uscs.name.en}` : '—'}</td>
                </tr>
              </tbody>
            </table>
            <table className={classes.table}>
              <thead>
                <tr>
                  <th>Sieve</th>
                  <th>Size (mm)</th>
                  <th>% Passing</th>
                </tr>
              </thead>
              <tbody>
                {SIEVE_SET.map((sieve) => (
                  <tr key={sieve.mm}>
                    <td>{sieve.label}</td>
                    <td>{sieve.mm}</td>
                    <td>{sample.pass[String(sieve.mm)] ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
