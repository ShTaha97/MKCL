// The report's history lines and notes, oldest first, with a form to add a note.
// Anyone who can see the report may add one (spec §4.2 §9).
import { Button, Stack, Text, Textarea } from '@mantine/core';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';

import {
  useBarcodeReportsHistory,
  useBarcodeReportsNotesCreate,
} from '@/api/generated/barcode/barcode';
import type { Report } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import classes from '@/features/barcode/barcode.module.css';
import { useRefreshBarcode } from '@/features/barcode/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

export function History({ report }: { report: Report }) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { data, error } = useBarcodeReportsHistory(report.id, { query: { staleTime: 0 } });
  const [text, setText] = useState('');
  const add = useBarcodeReportsNotesCreate({
    mutation: {
      onSuccess: async () => {
        setText('');
        await refresh();
      },
    },
  });

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (!add.isPending && text.trim() !== '') add.mutate({ id: report.id, data: { text } });
  };
  const textError = fieldErrors(add.error).text?.join(' ');

  return (
    <section className={adminClasses.section} aria-labelledby="history-heading">
      <h3 id="history-heading" className={adminClasses.heading}>
        {t('barcode.history.title')}
      </h3>
      {!data ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t('barcode.history.empty')}</Text>
      ) : (
        <ol className={classes.timeline}>
          {data.map((entry) => (
            <li
              key={entry.id}
              className={classes.entry}
              data-note={entry.kind === 'note' || undefined}
            >
              <time dateTime={entry.at} dir="ltr" className={`num ${classes.when ?? ''}`}>
                {formatDateTime(new Date(entry.at))}
              </time>
              <div>
                <Text size="sm" fw={600}>
                  {entry.kind === 'note' && `${t('barcode.history.note')} · `}
                  <bdi>{entry.author?.display_name ?? entry.author_label}</bdi>
                </Text>
                <Text style={{ whiteSpace: 'pre-line' }}>
                  <bdi>{entry.text}</bdi>
                </Text>
              </div>
            </li>
          ))}
        </ol>
      )}
      {report.flags.note && (
        <form onSubmit={submit} noValidate>
          <Stack gap="xs" mt="md" maw={640}>
            <Textarea
              label={t('barcode.history.addNote')}
              autosize
              minRows={2}
              maxLength={2000}
              value={text}
              error={textError ?? (add.error ? errorMessage(add.error) : undefined)}
              onChange={(event) => setText(event.currentTarget.value)}
            />
            <Button
              type="submit"
              mih={44}
              loading={add.isPending}
              disabled={text.trim() === ''}
              className={adminClasses.submit}
            >
              {t('barcode.history.save')}
            </Button>
          </Stack>
        </form>
      )}
    </section>
  );
}
