// Previous versions, full depth (D-116, D-118 §1): every upload with its files. The
// current file and the copy the barcode opens now cannot be deleted (`version_live`).
import { Alert, Badge, Button, Group, Stack, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  useBarcodeReportsVersions,
  useBarcodeReportsVersionsDestroy,
} from '@/api/generated/barcode/barcode';
import type { Report, Version } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import classes from '@/features/barcode/barcode.module.css';
import { downloadUrl, useRefreshBarcode } from '@/features/barcode/shared';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

function VersionLine({
  report,
  version,
  onDelete,
}: {
  report: Report;
  version: Version;
  onDelete: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string, values: Record<string, unknown> = {}) =>
    t(`barcode.versions.${name}`, values);
  const kept = version.is_current || version.is_live;

  return (
    <li className={classes.version}>
      <div className={classes.versionName}>
        <div className={adminClasses.tags}>
          <Text fw={600} className="num">
            {label('number', { number: version.number })}
          </Text>
          {version.is_current && (
            <Badge variant="light" color="oxford" tt="none">
              {label('current')}
            </Badge>
          )}
          {version.is_live && (
            <Badge variant="light" color="green" tt="none">
              {label('live')}
            </Badge>
          )}
        </div>
        <Text size="sm">
          <bdi>{version.original_name}</bdi>
        </Text>
        <Text size="sm" c="dimmed">
          <bdi>{version.uploaded_by?.display_name}</bdi>{' '}
          <bdi dir="ltr" className="num">
            {formatDateTime(new Date(version.uploaded_at))}
          </bdi>
          {version.confirmed_at && (
            <>
              {' · '}
              {label('approvedAt')}{' '}
              <bdi dir="ltr" className="num">
                {formatDateTime(new Date(version.confirmed_at))}
              </bdi>
            </>
          )}
        </Text>
      </div>
      <Group gap="xs">
        {version.has_original && (
          <Button
            component="a"
            href={downloadUrl(report.id, 'original', { version: version.number })}
            variant="default"
            mih={44}
          >
            {t('barcode.report.original')}
          </Button>
        )}
        {version.has_stamped && (
          <Button
            component="a"
            href={downloadUrl(report.id, 'stamped', { version: version.number })}
            variant="default"
            mih={44}
          >
            {t('barcode.report.stamped')}
          </Button>
        )}
        {report.flags.vdel && !kept && (
          <Button variant="default" color="clay" mih={44} onClick={onDelete}>
            {label('delete')}
          </Button>
        )}
      </Group>
    </li>
  );
}

export function Versions({ report }: { report: Report }) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { data, error } = useBarcodeReportsVersions(report.id);
  const [deleting, setDeleting] = useState<Version | null>(null);
  const [message, setMessage] = useState('');
  const destroy = useBarcodeReportsVersionsDestroy({
    mutation: {
      onSuccess: async () => {
        setDeleting(null);
        setMessage(t('barcode.versions.deleted'));
        await refresh();
      },
    },
  });

  return (
    <section className={adminClasses.section} aria-labelledby="versions-heading">
      <h3 id="versions-heading" className={adminClasses.heading}>
        {t('barcode.versions.title')}
      </h3>
      {!data ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t('barcode.versions.empty')}</Text>
      ) : (
        <ul className={classes.versions}>
          {data.map((version) => (
            <VersionLine
              key={version.number}
              report={report}
              version={version}
              onDelete={() => {
                destroy.reset();
                setMessage('');
                setDeleting(version);
              }}
            />
          ))}
        </ul>
      )}
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {deleting && (
        <AdminDialog
          title={t('barcode.versions.delete')}
          locked={destroy.isPending}
          onClose={() => setDeleting(null)}
        >
          <Stack gap="md">
            {Boolean(destroy.error) && (
              <Alert color="clay" variant="light">
                {errorMessage(destroy.error)}
              </Alert>
            )}
            <Text>{t('barcode.versions.deleteText', { number: deleting.number })}</Text>
            <Group justify="flex-end">
              <Button
                variant="default"
                mih={44}
                disabled={destroy.isPending}
                onClick={() => setDeleting(null)}
              >
                {t('common.cancel')}
              </Button>
              <Button
                color="clay"
                mih={44}
                loading={destroy.isPending}
                onClick={() => destroy.mutate({ id: report.id, number: deleting.number })}
              >
                {t('barcode.versions.delete')}
              </Button>
            </Group>
          </Stack>
        </AdminDialog>
      )}
    </section>
  );
}
