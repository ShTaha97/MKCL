// The public verification page's photos (P4-T01, D-115): add, describe, show or hide,
// order and delete. The page itself is rendered by the server at /mkcl-lab/v.php.

import { Alert, Button, FileButton, Group, Switch, Text, TextInput } from '@mantine/core';
import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ApiError } from '@/api/http';
import {
  getVerifyPhotosListQueryKey,
  useVerifyPhotosList,
  verifyPhotosCreate,
  verifyPhotosDestroy,
  verifyPhotosOrder,
  verifyPhotosUpdate,
} from '@/api/generated/verify/verify';
import type { Photo } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import styles from '@/features/verify/verify.module.css';
import { errorMessage } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

const ACCEPT = 'image/png,image/jpeg,image/webp';
const IMAGE_CODES = new Set(['upload_bad_type', 'file_not_usable']);

/** Codes inside a validation error's fields, or the error's own code. */
function codesOf(error: unknown): string[] {
  if (!(error instanceof ApiError) || typeof error.body !== 'object' || !error.body) return [];
  const body = error.body as { code?: unknown; fields?: Record<string, unknown> };
  const codes = typeof body.code === 'string' ? [body.code] : [];
  for (const list of Object.values(body.fields ?? {})) {
    if (!Array.isArray(list)) continue;
    for (const item of list as { code?: unknown }[]) {
      if (typeof item.code === 'string') codes.push(item.code);
    }
  }
  return codes;
}

function usePhotoError(): (error: unknown) => string {
  const { t } = useTranslation();
  return (error) => {
    const codes = codesOf(error);
    if (codes.some((code) => IMAGE_CODES.has(code))) return t('verify.photos.badImage');
    if (codes.includes('order_mismatch')) return t('errors.order_mismatch');
    return errorMessage(error);
  };
}

interface RowProps {
  photo: Photo;
  index: number;
  count: number;
  busy: boolean;
  onChange: (id: number, change: { alt?: string; is_active?: boolean }) => void;
  onMove: (index: number, step: -1 | 1) => void;
  onDelete: (photo: Photo) => void;
}

function PhotoRow({ photo, index, count, busy, onChange, onMove, onDelete }: RowProps) {
  const { t } = useTranslation();
  const [alt, setAlt] = useState(photo.alt);
  const position = index + 1;
  const heading = t('verify.photos.image', { position });

  return (
    <li className={styles.row} aria-label={heading}>
      <img
        className={styles.thumb}
        src={photo.url}
        alt={photo.alt}
        width={160}
        height={90}
        loading="lazy"
      />
      <div className={styles.fields}>
        <Text fw={700} className="num">
          {heading}
        </Text>
        <form
          className={styles.altForm}
          onSubmit={(event) => {
            event.preventDefault();
            onChange(photo.id, { alt });
          }}
        >
          <TextInput
            label={t('verify.photos.alt')}
            description={t('verify.photos.altHint')}
            value={alt}
            maxLength={200}
            onChange={(event) => setAlt(event.currentTarget.value)}
            className={styles.altInput}
          />
          <Button type="submit" variant="default" mih={44} disabled={busy || alt === photo.alt}>
            {t('verify.photos.save')}
          </Button>
        </form>
        <Switch
          label={t('verify.photos.shown')}
          checked={photo.is_active}
          disabled={busy}
          onChange={(event) => onChange(photo.id, { is_active: event.currentTarget.checked })}
        />
      </div>
      <Group gap="xs" className={styles.actions}>
        <Button
          variant="default"
          mih={44}
          disabled={busy || index === 0}
          aria-label={t('verify.photos.moveUp', { position })}
          onClick={() => onMove(index, -1)}
        >
          <IconArrowUp size={18} aria-hidden />
        </Button>
        <Button
          variant="default"
          mih={44}
          disabled={busy || index === count - 1}
          aria-label={t('verify.photos.moveDown', { position })}
          onClick={() => onMove(index, 1)}
        >
          <IconArrowDown size={18} aria-hidden />
        </Button>
        <Button
          color="clay"
          variant="light"
          mih={44}
          disabled={busy}
          onClick={() => onDelete(photo)}
        >
          {t('verify.photos.delete')}
        </Button>
      </Group>
    </li>
  );
}

export function VerifyPhotosPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const photoError = usePhotoError();
  const { data, error } = useVerifyPhotosList();
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const [message, setMessage] = useState('');
  const [deleting, setDeleting] = useState<Photo | null>(null);

  const listKey = getVerifyPhotosListQueryKey();
  const refresh = () => queryClient.invalidateQueries({ queryKey: listKey });
  const done = async (text: string) => {
    await refresh();
    setMessage(text);
  };

  const add = useMutation({
    mutationFn: async (file: File) => {
      const id = await uploadFile(file, {
        kind: 'image',
        onProgress: (sent, total) => setProgress([sent, total]),
      });
      return verifyPhotosCreate({ file: id });
    },
    onSettled: () => setProgress(null),
    onSuccess: () => done(t('verify.photos.added')),
  });
  const change = useMutation({
    mutationFn: ({ id, ...values }: { id: number; alt?: string; is_active?: boolean }) =>
      verifyPhotosUpdate(id, values),
    onSuccess: () => done(t('verify.photos.saved')),
  });
  const order = useMutation({
    mutationFn: (ids: number[]) => verifyPhotosOrder({ ids }),
    onSuccess: (photos) => {
      queryClient.setQueryData(listKey, photos);
      setMessage(t('verify.photos.saved'));
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => verifyPhotosDestroy(id),
    onSuccess: async () => {
      setDeleting(null);
      await done(t('verify.photos.deleted'));
    },
  });

  const busy = add.isPending || change.isPending || order.isPending || remove.isPending;
  const failure = add.error ?? change.error ?? order.error;

  const move = (index: number, step: -1 | 1) => {
    if (!data) return;
    const ids = data.map((photo) => photo.id);
    const target = index + step;
    const [moved] = ids.splice(index, 1);
    if (moved === undefined) return;
    ids.splice(target, 0, moved);
    setMessage('');
    order.mutate(ids);
  };

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <h1 className={classes.title}>{t('verify.photos.title')}</h1>
        <div className={classes.end}>
          <FileButton
            accept={ACCEPT}
            onChange={(file) => {
              if (file) {
                setMessage('');
                add.mutate(file);
              }
            }}
          >
            {(props) => (
              <Button {...props} mih={44} loading={add.isPending}>
                {t('verify.photos.add')}
              </Button>
            )}
          </FileButton>
        </div>
      </div>
      <Text c="dimmed" size="sm">
        {t('verify.photos.intro')} {t('verify.photos.accepts')}.
      </Text>
      {progress && (
        <Text size="sm" c="dimmed" className="num">
          {t('verify.photos.progress', { sent: progress[0], total: progress[1] })}
        </Text>
      )}
      <Text role="status" size="sm">
        {message}
      </Text>
      {Boolean(failure) && (
        <Alert color="clay" variant="light">
          {photoError(failure)}
        </Alert>
      )}
      {!data ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <div className={`${classes.sheet ?? ''} ${styles.empty ?? ''}`}>
          {t('verify.photos.empty')}
        </div>
      ) : (
        <ol className={`${classes.sheet ?? ''} ${styles.list ?? ''}`}>
          {data.map((photo, index) => (
            <PhotoRow
              // The alt field starts from the saved text again after each change.
              key={`${String(photo.id)}:${photo.alt}`}
              photo={photo}
              index={index}
              count={data.length}
              busy={busy}
              onChange={(id, values) => {
                setMessage('');
                change.mutate({ id, ...values });
              }}
              onMove={move}
              onDelete={(chosen) => {
                remove.reset();
                setDeleting(chosen);
              }}
            />
          ))}
        </ol>
      )}
      {deleting && (
        <AdminDialog
          title={t('verify.photos.deleteTitle')}
          locked={remove.isPending}
          onClose={() => setDeleting(null)}
        >
          <Text mb="md">{t('verify.photos.deleteText')}</Text>
          {Boolean(remove.error) && (
            <Alert color="clay" variant="light" mb="md">
              {photoError(remove.error)}
            </Alert>
          )}
          <Group justify="flex-end">
            <Button
              variant="default"
              mih={44}
              disabled={remove.isPending}
              onClick={() => setDeleting(null)}
            >
              {t('common.cancel')}
            </Button>
            <Button
              color="clay"
              mih={44}
              loading={remove.isPending}
              onClick={() => remove.mutate(deleting.id)}
            >
              {t('verify.photos.delete')}
            </Button>
          </Group>
        </AdminDialog>
      )}
    </div>
  );
}
