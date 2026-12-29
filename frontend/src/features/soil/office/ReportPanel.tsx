// «التقرير» (stages 6–10, P7-T03, D-139): the writer is chosen with a due date once a
// settlement result or file exists; the writer uploads the PDF with the 9 checks; the
// reviewer approves with the 10 or sends it back (counted). After the first approval the
// working file is chased (red after 24 h, never blocking). Every version keeps its original,
// and the issued ones their stamped copy; the QR always opens the latest approved one.
import {
  Alert,
  Badge,
  Button,
  FileButton,
  FileInput,
  Group,
  Select,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilProjectDetail, SoilReport } from '@/api/generated/model';
import {
  soilReportApprove,
  soilReportAssign,
  soilReportReturn,
  soilReportUpload,
  soilReportWorkingFileAdd,
  useSoilWritersList,
} from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { useCurrentUser } from '@/features/auth/session';
import { Facts } from '@/features/master/Detail';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';
import { uploadFile } from '@/lib/upload';

import { today, useRefreshSoil } from '../shared';
import { TextDialog } from '../TextDialog';
import { Checklist } from './Checklist';
import { FinalActions } from './FinalActions';
import classes from './office.module.css';
import { fileKind, versionUrl, workingFileUrl } from './officeShared';

function AssignDialog({
  project,
  report,
  onDone,
  onClose,
}: {
  project: SoilProjectDetail;
  report: SoilReport | null;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.report.${name}`);
  const { data: writers } = useSoilWritersList({ query: { staleTime: 60_000 } });
  const [writer, setWriter] = useState<string | null>(
    report?.writer === null || report?.writer === undefined ? null : String(report.writer),
  );
  const [due, setDue] = useState(report?.due ?? today());
  const [note, setNote] = useState(report?.note ?? '');
  const action = useMutation({
    mutationFn: () =>
      soilReportAssign(project.id, {
        writer: Number(writer),
        due,
        note: note.trim(),
        expected: project.stage ?? 6,
      }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);
  const options = (writers ?? []).map((person) => ({
    value: String(person.id),
    label: person.name,
  }));
  if (report?.writer && !options.some((option) => option.value === String(report.writer))) {
    options.push({ value: String(report.writer), label: report.writer_name });
  }

  return (
    <FormDialog
      title={report?.writer ? label('change') : label('assign')}
      submitLabel={label('assignSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['writer', 'due', 'note']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <Select
        label={label('writer')}
        aria-required
        searchable
        nothingFoundMessage={t('master.pickerEmpty')}
        data={options}
        value={writer}
        onChange={setWriter}
        error={errors.writer?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      <TextInput
        label={label('due')}
        type="date"
        dir="ltr"
        aria-required
        value={due}
        error={errors.due?.join(' ')}
        onChange={(event) => setDue(event.currentTarget.value)}
      />
      <Textarea
        label={label('note')}
        autosize
        minRows={2}
        maxLength={300}
        value={note}
        error={errors.note?.join(' ')}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

function UploadDialog({
  project,
  report,
  onDone,
  onClose,
}: {
  project: SoilProjectDetail;
  report: SoilReport;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.report.${name}`);
  const [file, setFile] = useState<File | null>(null);
  const [checks, setChecks] = useState<boolean[]>([]);
  const [missing, setMissing] = useState(false);
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const action = useMutation({
    mutationFn: async () => {
      const id = await uploadFile(file as File, {
        kind: 'pdf',
        onProgress: (sent, total) => setProgress([sent, total]),
      });
      return soilReportUpload(project.id, {
        file: id,
        checks: report.writer_checks.map((_, index) => checks[index] ?? false),
        expected: 7,
      });
    },
    onSettled: () => setProgress(null),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={label('upload')}
      submitLabel={label('uploadSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['file', 'checks']}
      onSubmit={() => {
        if (file === null) setMissing(true);
        else action.mutate();
      }}
      onClose={onClose}
    >
      <FileInput
        label={label('pdf')}
        accept="application/pdf,.pdf"
        aria-required
        clearable
        value={file}
        onChange={(value) => {
          setFile(value);
          setMissing(false);
        }}
        error={missing ? t('errors.required') : errors.file?.join(' ')}
      />
      {progress && (
        <Text size="sm" c="dimmed" className="num">
          {t('barcode.actions.progress', { sent: progress[0], total: progress[1] })}
        </Text>
      )}
      <Checklist
        legend={label('writerChecks')}
        items={report.writer_checks}
        checked={checks}
        onChange={setChecks}
        error={errors.checks?.join(' ')}
      />
    </FormDialog>
  );
}

function ReviewDialog({
  project,
  report,
  onDone,
  onClose,
}: {
  project: SoilProjectDetail;
  report: SoilReport;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.report.${name}`);
  const [checks, setChecks] = useState<boolean[]>([]);
  const action = useMutation({
    mutationFn: () =>
      soilReportApprove(project.id, {
        checks: report.review_checks.map((_, index) => checks[index] ?? false),
        expected: 8,
      }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={label('review')}
      submitLabel={label('reviewSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['checks']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      {report.current_number !== null && (
        <Button
          component="a"
          href={versionUrl(project.id, report.current_number)}
          variant="default"
          mih={44}
        >
          {label('openCurrent')}
        </Button>
      )}
      <Checklist
        legend={label('reviewChecks')}
        items={report.review_checks}
        checked={checks}
        onChange={setChecks}
        error={errors.checks?.join(' ')}
      />
    </FormDialog>
  );
}

function WorkingFiles({
  project,
  report,
  canAdd,
  onDone,
}: {
  project: SoilProjectDetail;
  report: SoilReport;
  canAdd: boolean;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.report.${name}`);
  const [wrongKind, setWrongKind] = useState(false);
  const add = useMutation({
    mutationFn: async (file: File) => {
      const kind = fileKind(file);
      if (kind === null) throw new Error('kind');
      const id = await uploadFile(file, { kind });
      return soilReportWorkingFileAdd(project.id, { file: id });
    },
    onSuccess: () => onDone(label('workingAdded')),
  });

  return (
    <>
      <Group gap="sm" mt="md" mb="xs">
        <Text fw={600}>{label('working')}</Text>
        {report.working_red ? (
          <Badge color="clay" variant="filled" tt="none">
            {label('workingRed')}
          </Badge>
        ) : report.working_needed ? (
          <Badge color="sand" variant="light" tt="none">
            {label('workingNeeded')}
          </Badge>
        ) : null}
      </Group>
      {report.working_files.length === 0 ? (
        <Text size="sm" c="dimmed">
          {label('noWorking')}
        </Text>
      ) : (
        <ul className={classes.rows}>
          {report.working_files.map((file) => (
            <li key={file.id} className={classes.row}>
              <div className={classes.rowText}>
                <Text size="sm">
                  <bdi>{file.name}</bdi>
                </Text>
                <Text size="xs" c="dimmed">
                  <bdi>{file.uploaded_by_name}</bdi> ·{' '}
                  <bdi dir="ltr">{formatDateTime(new Date(file.uploaded_at))}</bdi>
                </Text>
              </div>
              <Button
                component="a"
                href={workingFileUrl(project.id, file.id)}
                size="sm"
                mih={44}
                variant="default"
              >
                {label('download')}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {canAdd && (
        <Group mt="sm">
          <FileButton
            accept="application/pdf,.pdf,image/*,.xlsx"
            onChange={(file) => {
              if (!file) return;
              setWrongKind(fileKind(file) === null);
              if (fileKind(file) !== null) add.mutate(file);
            }}
          >
            {(props) => (
              <Button {...props} mih={44} variant="default" loading={add.isPending}>
                {label('workingAdd')}
              </Button>
            )}
          </FileButton>
          <Text size="sm" c="dimmed">
            {label('workingKinds')}
          </Text>
        </Group>
      )}
      {(wrongKind || add.error) && (
        <Alert color="clay" variant="light" mt="xs">
          {wrongKind ? label('workingKinds') : errorMessage(add.error)}
        </Alert>
      )}
    </>
  );
}

function Versions({ project, report }: { project: SoilProjectDetail; report: SoilReport }) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.report.${name}`, options);
  if (report.versions.length === 0) return null;

  return (
    <>
      <Text fw={600} mt="md" mb="xs">
        {label('versions')}
      </Text>
      <ol className={classes.rows}>
        {[...report.versions].reverse().map((version) => (
          <li key={version.number} className={classes.row}>
            <div className={classes.rowText}>
              <div className={adminClasses.tags}>
                <Text fw={600} size="sm" className="num">
                  {label('version', { number: version.number })}
                </Text>
                {version.number === report.current_number && (
                  <Badge variant="light" color="oxford" tt="none">
                    {label('current')}
                  </Badge>
                )}
                {version.number === report.served_number && (
                  <Badge variant="light" color="green" tt="none">
                    {label('served')}
                  </Badge>
                )}
                {version.is_correction && (
                  <Badge variant="light" color="clay" tt="none">
                    {label('correction')}
                  </Badge>
                )}
              </div>
              <Text size="sm">
                <bdi>{version.original_name}</bdi>
              </Text>
              <Text size="xs" c="dimmed">
                <bdi>{version.uploaded_by_name}</bdi> ·{' '}
                <bdi dir="ltr">{formatDateTime(new Date(version.uploaded_at))}</bdi>
                {version.approved_at && (
                  <>
                    {' · '}
                    {label('issuedBy', { name: version.approved_by_name })}{' '}
                    <bdi dir="ltr">{formatDateTime(new Date(version.approved_at))}</bdi>
                  </>
                )}
              </Text>
              {version.correction_reason && (
                <Text size="sm" className={classes.reason}>
                  {version.correction_reason}
                </Text>
              )}
            </div>
            <Group gap="xs">
              <Button
                component="a"
                href={versionUrl(project.id, version.number)}
                size="sm"
                mih={44}
                variant="default"
                aria-label={label('originalOf', { number: version.number })}
              >
                {label('original')}
              </Button>
              {version.has_stamped && (
                <Button
                  component="a"
                  href={versionUrl(project.id, version.number, true)}
                  size="sm"
                  mih={44}
                  aria-label={label('stampedOf', { number: version.number })}
                >
                  {label('stamped')}
                </Button>
              )}
            </Group>
          </li>
        ))}
      </ol>
    </>
  );
}

type Dialog = 'assign' | 'upload' | 'review' | 'return' | null;

export function ReportPanel({
  project,
  onChanged,
}: {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const { data: me } = useCurrentUser();
  const refresh = useRefreshSoil();
  const [dialog, setDialog] = useState<Dialog>(null);
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.report.${name}`, options);
  const stage = project.stage ?? 1;
  const { report } = project;
  const reviewer = can('lab.soil.review');
  const manager = can('lab.alerts.view_all');
  const isWriter = report?.writer !== null && report?.writer === me?.id;
  const mayAssign = reviewer && stage >= 6 && stage <= 8;
  const mayUpload =
    stage === 7 && report !== null && can('lab.soil.write') && (isWriter || manager);
  const mayReview = stage === 8 && report !== null && reviewer;
  const done = (message: string) => {
    void refresh();
    onChanged(message);
  };
  const paid =
    project.pay_status === undefined || !can('lab.money.view')
      ? null
      : project.pay_status === 'paid';
  const finalApprover = can('lab.final_approve');
  const issued = Boolean(report?.issued_at);
  const refusal = stage === 6 && !project.calculation_ready;

  return (
    <section id="soil-report" className={adminClasses.section} aria-labelledby="soil-report-title">
      <h3 id="soil-report-title" className={adminClasses.heading}>
        {label('title')}
      </h3>
      {report === null ? (
        <Text size="sm" c="dimmed">
          {label('noWriter')}
        </Text>
      ) : (
        <>
          <div className={adminClasses.tags}>
            {report.returns > 0 && (
              <Badge color="clay" variant="light" tt="none">
                {label('returns', { count: report.returns })}
              </Badge>
            )}
            {issued && (
              <Badge color="green" variant="filled" tt="none">
                {label('issued')}
              </Badge>
            )}
          </div>
          <Facts
            items={[
              { label: label('writer'), value: report.writer_name },
              { label: label('due'), value: report.due ?? '', ltr: true },
              { label: label('note'), value: report.note },
              {
                label: label('issuedAt'),
                value: report.issued_at ? formatDateTime(new Date(report.issued_at)) : '',
                ltr: true,
              },
            ]}
          />
          {report.return_note && stage === 7 && (
            <Text size="sm" mt="xs" className={classes.reason}>
              {label('returnNote')}: {report.return_note}
            </Text>
          )}
          {report.final_reject_reason && stage === 8 && (
            <Text size="sm" mt="xs" className={classes.reason}>
              {label('finalRejected')}: {report.final_reject_reason}
            </Text>
          )}
          {report.unpaid_reason && (
            <Text size="sm" mt="xs" className={classes.reason}>
              {label('unpaidReason')}: {report.unpaid_reason}
            </Text>
          )}
          {report.verify_url && (
            <Text size="sm" mt="xs">
              {label('verify')}:{' '}
              <a href={report.verify_url} target="_blank" rel="noreferrer" dir="ltr">
                {report.verify_url}
              </a>
            </Text>
          )}
        </>
      )}
      {refusal && mayAssign && (
        <Alert color="sand" variant="light" mt="sm">
          {project.recommendations?.base === 'rock'
            ? t('errors.rock_file_required')
            : t('errors.calculation_required')}
        </Alert>
      )}
      <Group gap="sm" mt="sm">
        {mayAssign && (
          <Button
            mih={44}
            variant={report?.writer ? 'default' : 'filled'}
            onClick={() => setDialog('assign')}
          >
            {report?.writer ? label('change') : label('assign')}
          </Button>
        )}
        {mayUpload && (
          <Button mih={44} onClick={() => setDialog('upload')}>
            {label('upload')}
          </Button>
        )}
        {mayReview && (
          <>
            <Button mih={44} color="green" onClick={() => setDialog('review')}>
              {label('review')}
            </Button>
            <Button mih={44} variant="default" color="clay" onClick={() => setDialog('return')}>
              {label('return')}
            </Button>
          </>
        )}
        {finalApprover && ((stage === 9 && report !== null) || (stage === 10 && issued)) && (
          <FinalActions
            target={{ id: project.id, mg: project.mg, paid }}
            waiting={stage === 9}
            issued={stage === 10 && issued}
            onDone={done}
          />
        )}
      </Group>
      {stage === 7 && report !== null && !mayUpload && can('lab.soil.write') && (
        <Text size="sm" c="dimmed" mt="xs">
          {t('errors.report_not_writer')}
        </Text>
      )}
      {report !== null && <Versions project={project} report={report} />}
      {report !== null && (report.working_since !== null || report.working_files.length > 0) && (
        <WorkingFiles
          project={project}
          report={report}
          canAdd={can('lab.soil.write') || reviewer}
          onDone={done}
        />
      )}
      {dialog === 'assign' && (
        <AssignDialog
          project={project}
          report={report}
          onDone={() => done(label('assigned'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'upload' && report && (
        <UploadDialog
          project={project}
          report={report}
          onDone={() => done(label('uploaded'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'review' && report && (
        <ReviewDialog
          project={project}
          report={report}
          onDone={() => done(label('reviewed'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'return' && (
        <TextDialog
          title={label('return')}
          label={label('returnReason')}
          submitLabel={label('returnSubmit')}
          field="note"
          required
          run={(note) => soilReportReturn(project.id, { note, expected: 8 })}
          onDone={() => done(label('returned'))}
          onClose={() => setDialog(null)}
        />
      )}
    </section>
  );
}
