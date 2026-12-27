import { Button, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import classes from '@/features/admin/admin.module.css';

// DRF's PAGE_SIZE.
const PAGE_SIZE = 50;

interface PageControlsProps {
  page: number;
  count: number;
  hasPrevious: boolean;
  hasNext: boolean;
  onChange: (page: number) => void;
}

export function PageControls({ page, count, hasPrevious, hasNext, onChange }: PageControlsProps) {
  const { t } = useTranslation();
  const pages = Math.max(page, Math.ceil(count / PAGE_SIZE));

  return (
    <div className={classes.pager}>
      <Button variant="default" mih={44} disabled={!hasPrevious} onClick={() => onChange(page - 1)}>
        {t('common.previous')}
      </Button>
      <Text className="num">{t('common.pageOf', { page, pages })}</Text>
      <Button variant="default" mih={44} disabled={!hasNext} onClick={() => onChange(page + 1)}>
        {t('common.next')}
      </Button>
    </div>
  );
}
