// One report (spec §4.4): its details and edit panel, the file actions its flags allow,
// downloads and an in-page view, previous versions, and the history with notes.
import { Badge, Button, Group, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import { useBarcodeReportsRetrieve } from '@/api/generated/barcode/barcode';
import type { Report } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { FileActions } from '@/features/barcode/report/FileActions';
import { History } from '@/features/barcode/report/History';
import { PdfView } from '@/features/barcode/report/PdfView';
import { PeopleForm, ReportEditForm } from '@/features/barcode/report/ReportForms';
import { Versions } from '@/features/barcode/report/Versions';
import { BARCODE_ROUTES, downloadUrl } from '@/features/barcode/shared';
import { Facts, RecordLink } from '@/features/master/Detail';
import { recordPath } from '@/features/master/shared';
import { formatDateTime } from '@/i18n/format';
import { ReportStatusBadge } from '@/shared/ReportStatusBadge';

function when(value: string | null | undefined): string {
  return value ? formatDateTime(new Date(value)) : '';
}

function Files({ report }: { report: Report }) {
  const { t } = useTranslation();
  const [viewing, setViewing] = useState(false);
  const stamped = report.served_version !== null;
  // People who may not open originals get the stamped copy anyway (spec §4.2).
  const original = report.has_file && (report.may_open_original || !stamped);
  if (!report.has_file && !stamped) {
    return <Text c="dimmed">{t('barcode.report.noFile')}</Text>;
  }
  const shown = stamped ? 'stamped' : 'original';

  return (
    <>
      <Group gap="sm">
        {original && (
          <Button
            component="a"
            href={downloadUrl(report.id, 'original')}
            variant="default"
            mih={44}
          >
            {t('barcode.report.downloadOriginal')}
          </Button>
        )}
        {stamped && (
          <Button component="a" href={downloadUrl(report.id, 'stamped')} variant="default" mih={44}>
            {t('barcode.report.downloadStamped')}
          </Button>
        )}
        <Button variant="default" mih={44} onClick={() => setViewing((old) => !old)}>
          {t(viewing ? 'barcode.report.hide' : 'barcode.report.view')}
        </Button>
      </Group>
      {viewing && (
        <PdfView
          url={downloadUrl(report.id, shown, { inline: true })}
          title={t(`barcode.report.${shown}`)}
        />
      )}
    </>
  );
}

function ReportSheet({ report }: { report: Report }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [message, setMessage] = useState('');
  const [editing, setEditing] = useState<'report' | 'people' | null>(null);
  const label = (name: string) => t(`barcode.report.${name}`);
  const { flags } = report;
  const version = report.current_version;

  return (
    <div className={adminClasses.sheet}>
      <section className={adminClasses.section}>
        <div className={adminClasses.tags}>
          <h2 className={adminClasses.title}>
            <bdi dir="ltr" className="num">
              {report.number}
            </bdi>
          </h2>
          <ReportStatusBadge status={report.status} />
          {report.restamped && (
            <Badge variant="outline" color="gray" tt="none">
              {label('restamped')}
            </Badge>
          )}
          {report.old && (
            <Badge variant="outline" color="gray" tt="none">
              {label('imported')}
            </Badge>
          )}
        </div>
        <Facts
          items={[
            { label: t('barcode.add.type'), value: report.type.name },
            {
              label: t('barcode.add.project'),
              value: report.project && (
                <RecordLink to={recordPath('projects', report.project.id)}>
                  {report.project.name}
                </RecordLink>
              ),
            },
            {
              label: t('barcode.add.customer'),
              value: report.project && (
                <RecordLink to={recordPath('customers', report.project.customer.id)}>
                  {report.project.customer.name}
                </RecordLink>
              ),
            },
            { label: t('barcode.add.office'), value: report.office?.name },
            { label: t('barcode.add.responsible'), value: report.responsible?.display_name },
            { label: t('barcode.add.approver'), value: report.approver?.display_name },
            { label: label('createdBy'), value: report.created_by?.display_name },
            { label: label('createdAt'), value: when(report.created_at), ltr: true },
            { label: label('confirmedBy'), value: report.confirmed_by?.display_name },
            { label: label('confirmedAt'), value: when(report.confirmed_at), ltr: true },
            {
              label: label('file'),
              value: version && (
                <bdi>
                  {t('barcode.versions.number', { number: version.number })} ·{' '}
                  {version.original_name}
                </bdi>
              ),
            },
          ]}
        />
        <Group mt="md" gap="sm">
          {flags.edit && (
            <Button
              variant="default"
              mih={44}
              onClick={() => {
                setMessage('');
                setEditing('report');
              }}
            >
              {t('master.edit')}
            </Button>
          )}
          {flags.editppl && (
            <Button
              variant="default"
              mih={44}
              onClick={() => {
                setMessage('');
                setEditing('people');
              }}
            >
              {label('people')}
            </Button>
          )}
        </Group>
      </section>
      <section className={adminClasses.section} aria-labelledby="file-heading">
        <h3 id="file-heading" className={adminClasses.heading}>
          {label('fileTitle')}
        </h3>
        <Group gap="sm" mb="sm">
          <FileActions
            report={report}
            onDone={setMessage}
            onDeleted={() => void navigate(BARCODE_ROUTES.reports)}
          />
        </Group>
        <Text role="status" c="green" fw={500} mb={message ? 'sm' : 0}>
          {message}
        </Text>
        <Files report={report} />
      </section>
      {flags.versions && <Versions report={report} />}
      <History report={report} />
      {editing === 'report' && (
        <ReportEditForm
          report={report}
          onClose={() => setEditing(null)}
          onSaved={() => setMessage(t('master.saved'))}
        />
      )}
      {editing === 'people' && (
        <PeopleForm
          report={report}
          onClose={() => setEditing(null)}
          onSaved={() => setMessage(t('master.saved'))}
        />
      )}
    </div>
  );
}

export function ReportPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useBarcodeReportsRetrieve(id);

  return (
    <div className={adminClasses.page}>
      <Link to={BARCODE_ROUTES.reports} className={adminClasses.link}>
        {t('barcode.report.back')}
      </Link>
      {data ? <ReportSheet key={data.id} report={data} /> : <QueryPending error={error} />}
    </div>
  );
}
