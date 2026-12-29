// The 8 mandatory visit photos (old RVSHOTS): the ground, then the staff «المتر», in each
// direction. A photo is kept on the device first and sent by the queue, so it is never
// lost offline (D-125); a new photo replaces the slot's earlier one on the server.
import { Badge, FileButton, Group, Text } from '@mantine/core';
import { IconCamera, IconCircleCheck, IconClockHour4 } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { ReceiptPhoto, ReceiptPhotoSlotEnum } from '@/api/generated/model';
import { loadPhotos } from '@/features/offline/draftStore';

import classes from '../receipts.module.css';
import { PHOTO_SLOTS } from '../shared';
import { takenCount } from './visitDraft';
import { queuePhoto, sendNow, type PendingPhoto } from './visitQueue';

/** An object URL for a photo still on the device, released when it is no longer shown. */
function useLocalUrl(draft: string | undefined): string | undefined {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!draft || typeof URL.createObjectURL !== 'function') return undefined;
    let made: string | undefined;
    let live = true;
    void loadPhotos(draft).then(({ file }) => {
      if (!live || !file) return;
      try {
        made = URL.createObjectURL(file);
        setUrl(made);
      } catch {
        // Not a blob this browser can show: no preview.
      }
    });
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [draft]);
  return url;
}

function Slot({
  receipt,
  slot,
  photo,
  pending,
  disabled,
}: {
  receipt: number;
  slot: ReceiptPhotoSlotEnum;
  photo: ReceiptPhoto | undefined;
  pending: PendingPhoto | undefined;
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const local = useLocalUrl(pending?.photoDraft);
  const src = local ?? photo?.url;
  const state = pending ? 'pending' : photo ? 'done' : 'empty';
  const title = t(`receipts.slots.${slot}`);

  return (
    <FileButton
      accept="image/*"
      capture="environment"
      disabled={disabled}
      onChange={(file) => {
        if (file) void queuePhoto(receipt, slot, file).then(() => sendNow());
      }}
    >
      {(props) => (
        <button
          {...props}
          type="button"
          className={classes.photo}
          data-slot={slot}
          data-done={state === 'done' || undefined}
          data-pending={state === 'pending' || undefined}
          aria-label={`${title}: ${t(`receipts.photo.${pending?.refused ? 'refused' : state}`)}`}
        >
          {src ? <img src={src} alt="" /> : <IconCamera size={36} aria-hidden="true" />}
          <Text fw={600}>{title}</Text>
          <Text size="sm" c={state === 'done' ? 'green' : 'dimmed'}>
            {state === 'done' && <IconCircleCheck size={14} aria-hidden="true" />}
            {state === 'pending' && <IconClockHour4 size={14} aria-hidden="true" />}{' '}
            {t(`receipts.photo.${pending?.refused ? 'refused' : state}`)}
          </Text>
        </button>
      )}
    </FileButton>
  );
}

export function VisitPhotos({
  receipt,
  photos,
  pending,
  disabled,
}: {
  receipt: number;
  photos: readonly ReceiptPhoto[];
  pending: PendingPhoto[];
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const taken = takenCount(photos, pending);
  const complete = taken === PHOTO_SLOTS.length;

  return (
    <>
      <Group gap="sm" mb="xs">
        <Text>{t('receipts.photo.hint')}</Text>
        <Badge color={complete ? 'green' : 'clay'} variant="light" tt="none" className="num">
          {complete
            ? t('receipts.photo.complete')
            : t('receipts.photo.count', { taken, total: PHOTO_SLOTS.length })}
        </Badge>
      </Group>
      <div className={classes.photos}>
        {PHOTO_SLOTS.map((slot) => (
          <Slot
            key={slot}
            receipt={receipt}
            slot={slot}
            photo={photos.find((photo) => photo.slot === slot)}
            pending={[...pending].reverse().find((item) => item.slot === slot)}
            disabled={disabled}
          />
        ))}
      </div>
    </>
  );
}
