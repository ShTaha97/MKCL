// The receipt letter «محضر استلام» (old rcvLetter, D-143 #1): an A4 page the browser prints,
// on the company letterhead with the stamp and signature (D-143 #2). Dated by the visit, in
// Gregorian and Umm al-Qura Hijri made here in the browser, both in Latin digits (D-033).
// «مسودة» until approved and paid (D-015), «تجريبي» on trial letters; the QR only on the
// clean letter. The letter itself is Arabic in either interface language.
import { Badge, Button, Group } from '@mantine/core';
import { IconPrinter } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { Letter } from '@/api/generated/model';
import { useReceiptsLetter } from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import classes from './letter.module.css';
import { QrCode } from './QrCode';
import { hijriDate, receiptPath } from './shared';

const WATERMARKS: Record<string, string> = { draft: 'مـسـودة', trial: 'تـجـريـبـي' };

const STATUS_COLOURS: Record<string, string> = {
  not_approved: 'sand',
  unpaid: 'clay',
  approved: 'green',
};

function Page({ letter }: { letter: Letter }) {
  const watermark = WATERMARKS[letter.watermark];
  return (
    <article
      className={classes.page}
      lang="ar"
      dir="rtl"
      aria-label={`${letter.title} ${letter.letter_number}`}
    >
      {/* An image, not a CSS background: browsers leave backgrounds out of print by default. */}
      <img src={letter.assets.letterhead} alt="" className={classes.letterhead} />
      {watermark && (
        <div className={classes.watermark} data-kind={letter.watermark} aria-hidden="true">
          {watermark}
        </div>
      )}
      <div className={classes.text}>
        <p className={classes.line}>
          التاريخ: <bdi dir="ltr">{letter.date}</bdi> م
        </p>
        <p className={classes.line}>
          الموافق: <bdi>{hijriDate(letter.date)}</bdi> هـ
        </p>
        <p className={classes.line}>
          تقرير رقم: <bdi dir="ltr">{letter.letter_number}</bdi>
        </p>
        <div className={classes.addressee}>
          <span>
            {letter.addressee_prefix}: <bdi>{letter.client_name}</bdi>
          </span>
          <span>{letter.addressee_suffix}</span>
        </div>
        <h1 className={classes.title}>{letter.title}</h1>
        <p className={classes.greeting}>{letter.greeting}</p>
        {letter.paragraphs.map((paragraph, index) => (
          <p key={index} className={classes.paragraph}>
            {paragraph}
          </p>
        ))}
        <p className={classes.closing}>{letter.closing}</p>
      </div>
      <div className={classes.signature}>
        <p>{letter.company_name}</p>
        <p dir="ltr">{letter.company_short}</p>
        <img src={letter.assets.signature} alt="" className={classes.signImage} />
        {letter.signatory_name && <p>{letter.signatory_name}</p>}
        {letter.signatory_title && <p>{letter.signatory_title}</p>}
        {letter.phones && (
          <p>
            جوال رقم: <bdi dir="ltr">{letter.phones}</bdi>
          </p>
        )}
      </div>
      <img src={letter.assets.stamp} alt="" className={classes.stamp} />
      {letter.qr_url && (
        <div className={classes.qr}>
          <QrCode value={letter.qr_url} label={`باركود التحقق ${letter.letter_number}`} />
        </div>
      )}
    </article>
  );
}

export function LetterPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useReceiptsLetter(id, { query: { staleTime: 0 } });

  return (
    <div className={adminClasses.page}>
      <Group className={classes.noPrint} justify="space-between">
        <Link to={receiptPath(id)} className={adminClasses.link}>
          {t('receipts.letter.back')}
        </Link>
        <Group gap="sm">
          {data && (
            <Badge
              size="lg"
              color={STATUS_COLOURS[data.status] ?? 'gray'}
              variant="light"
              tt="none"
              role="status"
            >
              {t(`receipts.letter.status.${data.status}`)}
            </Badge>
          )}
          <Button
            mih={44}
            leftSection={<IconPrinter size={18} aria-hidden="true" />}
            disabled={!data}
            onClick={() => window.print()}
          >
            {t('receipts.letter.print')}
          </Button>
        </Group>
      </Group>
      {data ? <Page letter={data} /> : <QueryPending error={error} />}
    </div>
  );
}
