// Pieces shared by the three trial tools: a numeric field, the trial notice and the print bar.
import { Button, Group, TextInput, type TextInputProps } from '@mantine/core';
import { IconPrinter } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import adminClasses from '@/features/admin/admin.module.css';

import classes from './geo.module.css';

/** A number typed as text (kept as typed, Latin digits, left to right). */
export function NumberField(
  props: Omit<TextInputProps, 'onChange'> & { onValue: (value: string) => void },
) {
  const { onValue, ...rest } = props;
  return (
    <TextInput
      inputMode="decimal"
      dir="ltr"
      autoComplete="off"
      className={classes.number}
      onChange={(event) => onValue(event.currentTarget.value)}
      {...rest}
    />
  );
}

export function TrialNotice() {
  const { t } = useTranslation();
  return <p className={adminClasses.notice}>{t('geo.trialNote')}</p>;
}

/** Back to the tool, and print. */
export function PrintBar({ back, disabled = false }: { back: string; disabled?: boolean }) {
  const { t } = useTranslation();
  return (
    <Group className={classes.noPrint} justify="space-between">
      <Link to={back} className={adminClasses.link}>
        {t('geo.back')}
      </Link>
      <Button
        mih={44}
        leftSection={<IconPrinter size={18} />}
        disabled={disabled}
        onClick={() => window.print()}
      >
        {t('geo.print')}
      </Button>
    </Group>
  );
}
