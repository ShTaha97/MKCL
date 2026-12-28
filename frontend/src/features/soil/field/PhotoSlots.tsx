// The 4 mandatory site photos (N/S/E/W) and a borehole's photos (2–3 each). A photo is
// kept on the device first and sent by the queue, so it is never lost offline (D-125).
import { FileButton, Text } from '@mantine/core';
import { IconCamera, IconCircleCheck, IconClockHour4 } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilPhoto } from '@/api/generated/model';
import { loadPhotos } from '@/features/offline/draftStore';

import classes from '../soil.module.css';
import { logUrl, queuePhoto, sendNow, type PhotoBody } from './fieldQueue';

const SITE_SLOTS = ['N', 'S', 'E', 'W'] as const;
const MAX_BOREHOLE_PHOTOS = 3;

interface Pending extends PhotoBody {
  id: string;
  refused: boolean;
}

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
        // Not a blob this browser can show (storage gave back something else): no preview.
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
  log,
  slot,
  borehole,
  title,
  photo,
  pending,
  disabled,
}: {
  log: number;
  slot: PhotoBody['slot'];
  borehole: string;
  title: string;
  photo: SoilPhoto | undefined;
  pending: Pending | undefined;
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const local = useLocalUrl(pending?.photoDraft);
  const src = local ?? (photo ? logUrl(log, `photos/${String(photo.id)}/`) : undefined);
  const state = pending ? 'pending' : photo ? 'done' : 'empty';

  return (
    <FileButton
      accept="image/*"
      capture="environment"
      disabled={disabled}
      onChange={(file) => {
        if (file) void queuePhoto(log, slot, borehole, file).then(() => sendNow());
      }}
    >
      {(props) => (
        <button
          {...props}
          type="button"
          className={classes.photo}
          data-done={state === 'done' || undefined}
          data-pending={state === 'pending' || undefined}
          aria-label={`${title}: ${t(`soil.photos.${state}`)}`}
        >
          {src ? <img src={src} alt="" /> : <IconCamera size={36} aria-hidden="true" />}
          <Text fw={600}>{title}</Text>
          <Text size="sm" c={state === 'done' ? 'green' : 'dimmed'}>
            {state === 'done' && <IconCircleCheck size={14} aria-hidden="true" />}
            {state === 'pending' && <IconClockHour4 size={14} aria-hidden="true" />}{' '}
            {t(`soil.photos.${pending?.refused ? 'refused' : state}`)}
          </Text>
        </button>
      )}
    </FileButton>
  );
}

interface SlotsProps {
  log: number;
  photos: readonly SoilPhoto[];
  pending: Pending[];
  disabled: boolean;
}

export function SitePhotos({ log, photos, pending, disabled }: SlotsProps) {
  const { t } = useTranslation();
  return (
    <div className={classes.photos}>
      {SITE_SLOTS.map((slot) => (
        <Slot
          key={slot}
          log={log}
          slot={slot}
          borehole=""
          title={t(`soil.photos.slots.${slot}`)}
          photo={photos.find((photo) => photo.slot === slot)}
          pending={[...pending].reverse().find((item) => item.slot === slot)}
          disabled={disabled}
        />
      ))}
    </div>
  );
}

export function BoreholePhotos({
  log,
  borehole,
  photos,
  pending,
  disabled,
}: SlotsProps & { borehole: string }) {
  const { t } = useTranslation();
  const own = photos.filter((photo) => photo.slot === 'B' && photo.borehole_name === borehole);
  const waiting = pending.filter((item) => item.slot === 'B' && item.borehole === borehole);
  const count = own.length + waiting.length;
  const slots = Array.from(
    { length: Math.min(MAX_BOREHOLE_PHOTOS, count + 1) },
    (_, index) => index,
  );

  return (
    <div className={classes.photos}>
      {slots.map((index) => {
        const photo = own[index];
        const item = photo ? undefined : waiting[index - own.length];
        return (
          <Slot
            key={index}
            log={log}
            slot="B"
            borehole={borehole}
            title={t('soil.photos.borehole', { name: borehole, number: index + 1 })}
            photo={photo}
            pending={item}
            disabled={disabled || Boolean(photo) || Boolean(item)}
          />
        );
      })}
    </div>
  );
}
