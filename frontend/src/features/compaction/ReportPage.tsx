// The F08 report (old dmkReport, Doc.# MKCL-P-18-F08, ASTM D6938-23): an A4 page the browser
// prints, in English as the old one. The first 6 points in at least 5 columns; the material
// line with ⬤/◯; signatures from the real people. «مسودة» until the final approval, «تجريبي»
// on trial requests (D-147 #3). The QR comes later.
import { Badge, Button, Group } from '@mantine/core';
import { IconPrinter } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { useCompactionReport } from '@/api/generated/compaction/compaction';
import type { CompactionReport } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import classes from './report.module.css';
import { MATERIALS, requestPath } from './shared';

const ROWS = [
  ['wc', 'WATER CONTENT (%)'],
  ['wet', 'FILL WET DENSITY (g/cm³)'],
  ['dry', 'FILL DRY DENSITY (g/cm³)'],
  ['mdd', 'MAXIMUM DRY DENSITY (g/cm³)'],
  ['pct', 'PERCENT COMPACTION (%)'],
  ['required', 'REQUIRED COMPACTION (%)'],
  ['result', 'RESULT'],
] as const;

function Page({ report }: { report: CompactionReport }) {
  const left: [string, string][] = [
    ['Report No.', report.number],
    ['Client', report.client_name],
    ['Client ID', report.customer_code],
    ['Project', report.project],
    ['Location', report.address || report.test_location],
    ['Plot No.', report.plot_number],
  ];
  const right: [string, string][] = [
    ['Test Date', report.test_date ?? ''],
    ['Layer Thickness (cm)', String(report.layer_thk)],
    ['Surface', report.surface],
    ['OMC (%)', report.omc],
    ...(report.template === 'company'
      ? ([['Permit No.', report.permit_no]] as [string, string][])
      : []),
    ...(report.template === 'plan'
      ? ([
          ['Road No.', report.road_no],
          ['Station', report.station],
          ['Road Width', report.road_width],
        ] as [string, string][])
      : []),
  ];
  const kv = (rows: [string, string][]) => (
    <table className={classes.kv}>
      <tbody>
        {rows.map(([key, value]) => (
          <tr key={key}>
            <th scope="row">{key}</th>
            <td>{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );

  return (
    <article className={classes.page} lang="en" dir="ltr" aria-label={`F08 ${report.number}`}>
      {report.watermark && (
        <div className={classes.watermark} lang="ar" aria-hidden="true">
          {report.watermark}
        </div>
      )}
      <header className={classes.head}>
        <div>
          <strong>Majaz Al-Khalij Co. Ltd. (MKCL)</strong>
          <div>Geotechnical &amp; Materials Testing Laboratory</div>
        </div>
        <div>
          <div>Doc.# MKCL-P-18-F08</div>
          <div>ASTM D6938-23</div>
        </div>
      </header>
      <h1 className={classes.title}>FIELD DENSITY BY NUCLEAR GAUGE METHODS REPORT</h1>
      <div className={classes.tables}>
        {kv(left)}
        {kv(right)}
      </div>
      <div className={classes.materials}>
        <strong>Material:</strong>
        {MATERIALS.map((material) => (
          <span key={material}>
            {material === report.material ? '⬤' : '◯'} {material}
          </span>
        ))}
      </div>
      <table className={classes.results}>
        <thead>
          <tr>
            <th scope="col">TEST NO.</th>
            {report.points.map((point, index) => (
              <th key={index} scope="col">
                {point.label || index + 1}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([key, title]) => (
            <tr key={key}>
              <th scope="row">{title}</th>
              {report.points.map((point, index) => (
                <td
                  key={index}
                  className={
                    key === 'result'
                      ? point.result === 'PASS'
                        ? classes.pass
                        : point.result === 'FAIL'
                          ? classes.fail
                          : undefined
                      : undefined
                  }
                >
                  {point[key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p lang="ar" dir="rtl">
        النتيجة: <strong>{report.result_label || '—'}</strong>
      </p>
      <div className={classes.signs}>
        <div>
          <p>Tested By</p>
          <p>{report.tested_by}</p>
        </div>
        <div>
          <p>Checked By</p>
          <p>{report.checked_by}</p>
        </div>
        <div>
          <p>Approved By</p>
          <p>{report.approved_by}</p>
        </div>
      </div>
      <footer className={classes.footer}>
        © Majaz Al-Khalij Co. Ltd. (MKCL). This report relates only to the items tested.
      </footer>
    </article>
  );
}

export function ReportPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useCompactionReport(id, { query: { staleTime: 0 } });

  return (
    <div className={adminClasses.page}>
      <Group className={classes.noPrint} justify="space-between">
        <Link to={requestPath(id)} className={adminClasses.link}>
          {t('compaction.report.back')}
        </Link>
        <Group gap="sm">
          {data && (
            <Badge
              size="lg"
              color={data.approved ? 'green' : 'sand'}
              variant="light"
              tt="none"
              role="status"
            >
              {t(data.approved ? 'compaction.report.issued' : 'compaction.report.draft')}
            </Badge>
          )}
          <Button
            mih={44}
            leftSection={<IconPrinter size={18} aria-hidden="true" />}
            disabled={!data}
            onClick={() => window.print()}
          >
            {t('compaction.report.print')}
          </Button>
        </Group>
      </Group>
      {data ? <Page report={data} /> : <QueryPending error={error} />}
    </div>
  );
}
