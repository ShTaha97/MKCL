// «تقرير الخرسانة (ASTM C39)» of one age: the printable sheet (Doc.# MKCL-P-18-F02) and its
// steps: send to review → review approval → final approval with the report number; either
// reviewer can send it back with a reason, which unlocks the results (D-147). It prints the
// real receipt and crushing dates (D-147 #3).
import { Button, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { ConcreteReport } from '@/api/generated/model';
import {
  concreteApproveReview,
  concreteFinal,
  concreteReturn,
  concreteSend,
  useConcreteReport,
} from '@/api/generated/concrete/concrete';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';

import { TextDialog } from '../soil/TextDialog';
import { StatusBadge } from './AgesPanel';
import classes from './concrete.module.css';
import { CRUSH, crushPath, FINAL, MANAGE, pourPath, useRefreshConcrete } from './shared';

const FRACTURE_TEXT = [
  'Less than 1 inch of cracking through caps',
  'Vertical cracks running through caps',
  'Columnar Vertical Cracking through both ends',
  'Diagonal fracture with no cracking through ends',
  'Side fractures at top or bottom',
  'Similar to type 5 but end of cylinder is pointed',
];

function Sheet({ data, age }: { data: ConcreteReport; age: number }) {
  const { pour, report } = data;
  const info: [string, string][] = [
    ['Client', pour.customer_name],
    ['Project', pour.project_text],
    ['Consultant', pour.consultant],
    ['Location', pour.pour_location],
    ['Batching Plant', pour.batching_plant],
    ['Specified Strength', data.spec_strength ? `${data.spec_strength} MPa` : pour.strength],
    ['Cement Type', pour.cement_type],
    ['Cement Content', pour.cement_content],
    ['Casting Date', data.cast_date ?? ''],
    ['Received Date', data.received_date ?? ''],
    ['Testing Date', data.tested_date ?? ''],
    ['Age (days)', String(age)],
    ['Slump (mm)', data.slump],
    ['Concrete Temp. (°C)', data.concrete_temp],
    ['Sample Code', pour.code],
    ['Report No.', report.number || '—'],
  ];
  const rows: [string, string][][] = [];
  for (let i = 0; i < info.length; i += 2) rows.push(info.slice(i, i + 2));

  return (
    <article className={classes.sheet} dir="ltr" lang="en" aria-label="C39 report">
      <header className={classes.sheetHead}>
        <h3 className={classes.sheetTitle}>
          Compressive Strength of Cylindrical Concrete Specimens (ASTM C39)
        </h3>
        <span>Doc.# MKCL-P-18-F02</span>
      </header>
      {report.status !== 'done' && <p className={classes.draft}>DRAFT — مسودة</p>}
      <table className={classes.info}>
        <tbody>
          {rows.map((pair) => (
            <tr key={pair[0]?.[0]}>
              {pair.map(([label, value]) => (
                <Fragment2 key={label} label={label} value={value} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <table>
        <thead>
          <tr>
            <th>Sample ID</th>
            <th>Location</th>
            <th>Age</th>
            <th>Weight (g)</th>
            <th>Density (kg/m³)</th>
            <th>Diameter (mm)</th>
            <th>Length (mm)</th>
            <th>Area (mm²)</th>
            <th>Load (kN)</th>
            <th>MPa</th>
            <th>kgf/cm²</th>
            <th>Fracture</th>
          </tr>
        </thead>
        <tbody>
          {data.specimens.map((s) => (
            <tr key={s.id}>
              <td>{s.code}</td>
              <td>{pour.pour_location}</td>
              <td>{s.age}</td>
              <td>{s.weight ?? ''}</td>
              <td>{s.density ?? ''}</td>
              <td>{s.diameter ?? ''}</td>
              <td>{s.length ?? ''}</td>
              <td>{s.area ?? ''}</td>
              <td>{s.load ?? ''}</td>
              <td>{s.mpa ?? ''}</td>
              <td>{s.kgf ?? ''}</td>
              <td>{s.fracture ? `Type ${String(s.fracture)}` : ''}</td>
            </tr>
          ))}
          <tr>
            <th colSpan={9}>Average</th>
            <th data-testid="avg-mpa">{data.avg_mpa ?? ''}</th>
            <th>{data.avg_kgf ?? ''}</th>
            <th />
          </tr>
        </tbody>
      </table>
      <ul className={classes.remarks}>
        <li>Ambient temperature: 25° C - 26° C. Curing: 23±2 °C. Sampling: ASTM C-172.</li>
        <li>
          * These results relate only to the samples tested. This report shall not be reproduced
          except in full, without written approval of MAJAZ AL KHALIG CO.
        </li>
      </ul>
      <table>
        <thead>
          <tr>
            <th colSpan={2}>TYPES OF FRACTURE (ASTM C39)</th>
          </tr>
        </thead>
        <tbody>
          {FRACTURE_TEXT.map((text, i) => (
            <tr key={text}>
              <td>TYPE {i + 1}</td>
              <td>{text}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className={classes.signs}>
        <div>
          Performed by
          <br />
          <strong>{data.performed_by}</strong>
        </div>
        <div>
          Checked by
          <br />
          <strong>{data.checked_by}</strong>
        </div>
        <div>
          Approved by
          <br />
          <strong>{report.status === 'done' ? data.approver_name : ''}</strong>
          <br />
          {data.approver_title}
        </div>
      </div>
      <p className={classes.end}>─ ─ ─ END OF REPORT ─ ─ ─</p>
    </article>
  );
}

function Fragment2({ label, value }: { label: string; value: string }) {
  return (
    <>
      <th>{label}</th>
      <td>{value || '—'}</td>
    </>
  );
}

export function ReportPage() {
  const { t } = useTranslation();
  const can = useCan();
  const params = useParams();
  const id = Number(params.id);
  const age = Number(params.age);
  const refresh = useRefreshConcrete();
  const [returning, setReturning] = useState(false);
  const { data, error } = useConcreteReport(id, age, { query: { staleTime: 0 } });
  const done = () => refresh();
  const send = useMutation({ mutationFn: () => concreteSend(id, age), onSuccess: done });
  const review = useMutation({ mutationFn: () => concreteApproveReview(id, age), onSuccess: done });
  const final = useMutation({ mutationFn: () => concreteFinal(id, age), onSuccess: done });
  if (!data) return <QueryPending error={error} />;
  const { report, pour } = data;
  const allCrushed = data.specimens.every((s) => s.crushed);
  const mayReturn =
    (report.status === 'review' && can(MANAGE)) ||
    (report.status === 'final' && (can(MANAGE) || can(FINAL)));
  const failure = send.error ?? review.error ?? final.error;

  return (
    <div className={classes.page}>
      <div className={[classes.head, classes.noPrint].join(' ')}>
        <h2 className={classes.title}>{t('concrete.report.title', { age })}</h2>
        <Link to={pourPath(id)}>
          <bdi dir="ltr">{pour.ref}</bdi>
        </Link>
        <StatusBadge status={report.status} />
        {report.number && (
          <strong data-testid="report-number">
            <bdi dir="ltr">{report.number}</bdi>
          </strong>
        )}
      </div>
      <div className={[classes.head, classes.noPrint].join(' ')}>
        {report.note && (
          <Text c="red">
            {t('concrete.ages.returned')}: {report.note}
          </Text>
        )}
        {report.status === 'draft' && !allCrushed && (
          <Text c="orange">{t('concrete.report.waiting', { age })}</Text>
        )}
        {report.status === 'draft' && (can(CRUSH) || can(MANAGE)) && pour.state === 'tank' && (
          <>
            <Button component={Link} to={crushPath(id, age)} variant="default" mih={44}>
              {t('concrete.report.edit')}
            </Button>
            <Button
              mih={44}
              disabled={!allCrushed}
              loading={send.isPending}
              onClick={() => send.mutate()}
            >
              {t('concrete.report.send', { age })}
            </Button>
          </>
        )}
        {report.status === 'review' && can(MANAGE) && (
          <Button mih={44} loading={review.isPending} onClick={() => review.mutate()}>
            {t('concrete.report.review')}
          </Button>
        )}
        {report.status === 'final' && can(FINAL) && (
          <Button mih={44} color="green" loading={final.isPending} onClick={() => final.mutate()}>
            {t('concrete.report.final')}
          </Button>
        )}
        {mayReturn && (
          <Button mih={44} variant="default" color="red" onClick={() => setReturning(true)}>
            {t('concrete.report.return')}
          </Button>
        )}
        <Button mih={44} variant="subtle" onClick={() => window.print()}>
          {t('concrete.report.print')}
        </Button>
      </div>
      {failure ? (
        <Text c="clay" role="alert" className={classes.noPrint}>
          {errorMessage(failure)}
        </Text>
      ) : null}
      {data.specimens.length === 0 ? (
        <Text c="dimmed">{t('concrete.report.empty')}</Text>
      ) : (
        <Sheet data={data} age={age} />
      )}
      {returning && (
        <TextDialog
          title={t('concrete.report.returnTitle', { age })}
          label={t('concrete.report.returnReason')}
          submitLabel={t('concrete.report.return')}
          field="reason"
          required
          run={(reason) => concreteReturn(id, age, { reason })}
          onDone={() => void done()}
          onClose={() => setReturning(false)}
        />
      )}
    </div>
  );
}
