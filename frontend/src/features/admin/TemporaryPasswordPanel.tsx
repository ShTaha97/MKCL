// The one time a temporary password is visible (D-072).
import { Button, Group, Stack, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import classes from '@/features/admin/admin.module.css';

interface TemporaryPasswordPanelProps {
  password: string;
  onDone: () => void;
}

export function TemporaryPasswordPanel({ password, onDone }: TemporaryPasswordPanelProps) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState<boolean>();

  const copy = async () => {
    try {
      // Missing on a plain-HTTP address: the person then selects the text by hand.
      await navigator.clipboard.writeText(password);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <Stack gap="md">
      <code className={classes.password} dir="ltr">
        {password}
      </code>
      <Text>{t('admin.password.note')}</Text>
      <Text role="status" c="dimmed">
        {copied === undefined ? '' : t(copied ? 'admin.password.copied' : 'admin.password.noCopy')}
      </Text>
      <Group justify="flex-end">
        <Button variant="default" mih={44} onClick={() => void copy()}>
          {t('admin.password.copy')}
        </Button>
        <Button mih={44} onClick={onDone}>
          {t('admin.password.done')}
        </Button>
      </Group>
    </Stack>
  );
}
