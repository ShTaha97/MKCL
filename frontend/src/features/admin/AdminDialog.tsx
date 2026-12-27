import { Modal } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import classes from '@/features/admin/admin.module.css';

interface AdminDialogProps {
  title: string;
  /** Set while closing would lose something: a request in flight, a password. */
  locked?: boolean;
  onClose: () => void;
  children: ReactNode;
}

/** Mounted only while open, so nothing typed or received outlives it. */
export function AdminDialog({ title, locked = false, onClose, children }: AdminDialogProps) {
  const { t } = useTranslation();

  return (
    <Modal
      opened
      onClose={onClose}
      title={title}
      closeOnEscape={!locked}
      closeOnClickOutside={!locked}
      withCloseButton={!locked}
      closeButtonProps={{ 'aria-label': t('common.close'), className: classes.close }}
    >
      {children}
    </Modal>
  );
}
