// «TEST BORING LOG» (old `blogPreview`): every boring on its own page, rows by depth at 74 px a
// metre, strata hatched by USCS class, the N-value curve, `PAGE i of N`. The form's labels are
// English, as on the GeoSystem sheet.
import adminClasses from '@/features/admin/admin.module.css';

import {
  CURVE_GRID,
  CURVE_WIDTH,
  curveX,
  depthText,
  logRows,
  strataKind,
  type Boring,
} from './boringLog';
import classes from './geo.module.css';
import { GEO_ROUTES } from './paths';
import { PrintBar } from './shared';
import { logStore, useStored } from './storage';

const HATCH: Record<ReturnType<typeof strataKind>, string | undefined> = {
  clay: classes.clay,
  silt: classes.silt,
  sand: classes.sand,
  gravel: classes.gravel,
  rock: classes.rock,
  fill: classes.fill,
  peat: classes.peat,
  other: undefined,
};

/** A column cell with its width class (and hatching). */
function cell(...names: (string | undefined)[]): string {
  return [classes.cell, ...names].filter(Boolean).join(' ');
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <td>
      <span>{label}</span> <b>{value}</b>
    </td>
  );
}

function Sheet({ boring, page, pages }: { boring: Boring; page: number; pages: number }) {
  const { h, p } = boring;
  const rows = logRows(boring.layers);
  return (
    <section
      className={classes.paper}
      dir="ltr"
      lang="en"
      aria-label={`TEST BORING LOG ${h.boring}`}
    >
      <div className={classes.logHead}>
        <div className={classes.logBrand}>
          <strong>MKCL</strong>
          <div className={classes.paperTitle}>TEST BORING LOG</div>
          <div>
            <b>BORING NO.: {h.boring}</b>
          </div>
        </div>
        <table className={classes.logInfo}>
          <tbody>
            <tr>
              <Info label="PROJECT:" value={p.project} />
              <Info label="PROJECT NO.:" value={p.projnum} />
            </tr>
            <tr>
              <Info label="CLIENT:" value={p.client} />
              <Info label="DATE:" value={h.bdate} />
            </tr>
            <tr>
              <Info label="LOCATION:" value={h.location} />
              <Info label="ELEVATION:" value={h.elev} />
            </tr>
            <tr>
              <Info label="DRILLER:" value={h.driller} />
              <Info label="LOGGED BY:" value={h.logger} />
            </tr>
            <tr>
              <Info label="DRILL RIG:" value={h.rig} />
              <Info label="DATUM:" value={h.datum} />
            </tr>
            <tr>
              <Info label="DEPTH TO WATER> INITIAL:" value={h.wd1} />
              <Info label="AT COMPLETION:" value={h.wd2} />
            </tr>
          </tbody>
        </table>
      </div>
      {h.notes && (
        <div className={classes.logNotes}>
          <b>NOTES:</b> {h.notes}
        </div>
      )}
      <div className={classes.logBody}>
        <div className={classes.logSide}>
          This information pertains only to this boring and should not be interpreted as being
          indicative of the site.
        </div>
        <div className={classes.logMain}>
          <div className={classes.logCols}>
            <div className={cell(classes.cellDepth)}>
              DEPTH
              <br />
              (m)
            </div>
            <div className={cell(classes.cellSymb)}>
              SOIL
              <br />
              SYMB.
            </div>
            <div className={cell(classes.cellSamp)}>SAMP.</div>
            <div className={cell(classes.cellUscs)}>USCS</div>
            <div className={classes.cellDesc}>DESCRIPTION</div>
            <div className={cell(classes.cellNarrow)}>
              W.C
              <br />
              (%)
            </div>
            <div className={cell(classes.cellNarrow)}>
              LL
              <br />
              (%)
            </div>
            <div className={cell(classes.cellNarrow)}>
              PI
              <br />
              (%)
            </div>
            <div className={cell(classes.cellSample)}>
              SAMPLE
              <br />
              NO.
            </div>
            <div className={classes.cellCurve}>
              C U R V E (N-Value)
              <div className={classes.curveScale}>
                {CURVE_GRID.map((n) => (
                  <span key={n} style={{ left: curveX(n) - 5 }}>
                    {n}
                  </span>
                ))}
              </div>
            </div>
          </div>
          {rows.length === 0 && <div className={classes.empty}>No layers</div>}
          {rows.map((row) => (
            <div key={row.layer.key} className={classes.logRow} style={{ minHeight: row.height }}>
              <div className={cell(classes.cellDepth)}>
                <span className={classes.depthTop}>{depthText(row.top)}</span>
                {row.last && <span className={classes.depthBottom}>{depthText(row.bottom)}</span>}
              </div>
              <div
                className={cell(classes.cellSymb, HATCH[strataKind(row.layer.uscs)])}
                data-strata={strataKind(row.layer.uscs)}
              />
              <div className={cell(classes.cellSamp)}>
                {row.layer.snum && (
                  <>
                    {row.layer.stype}
                    <div className={classes.sampMark} />
                  </>
                )}
              </div>
              <div className={cell(classes.cellUscs)}>{row.layer.uscs}</div>
              <div className={classes.cellDesc}>{row.layer.desc}</div>
              <div className={cell(classes.cellNarrow)}>{row.layer.nm}</div>
              <div className={cell(classes.cellNarrow)}>{row.layer.ll}</div>
              <div className={cell(classes.cellNarrow)}>{row.layer.pi}</div>
              <div className={cell(classes.cellSample)}>{row.layer.snum}</div>
              <div className={classes.cellCurve}>
                {CURVE_GRID.map((n) => (
                  <span key={n} className={classes.curveGrid} style={{ left: curveX(n) }} />
                ))}
                {row.n !== null && (
                  <>
                    <span className={classes.curveDot} style={{ left: curveX(row.n) - 3 }} />
                    <span
                      className={classes.curveValue}
                      style={{ left: Math.min(CURVE_WIDTH - 26, curveX(row.n) + 6) }}
                    >
                      {row.layer.nval}
                    </span>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className={classes.logFoot}>
        <b>MAJAZ AL KHALIG CO.</b>
        <span>Figure</span>
        <span>
          PAGE {page} of {pages}
        </span>
      </div>
    </section>
  );
}

export function LogPrintPage() {
  const [book] = useStored(logStore);
  return (
    <div className={adminClasses.page}>
      <PrintBar back={GEO_ROUTES.log} />
      <div className={classes.sheets}>
        {book.items.map((boring, index) => (
          <Sheet key={boring.key} boring={boring} page={index + 1} pages={book.items.length} />
        ))}
      </div>
    </div>
  );
}
