// «طلب استلام لهذا المشروع» on a soil project page (old rcvProjectBtn): the three request
// buttons «منسوب / قاع حفر / بعد الإحلال», which open the new-request form filled from the
// project, and the project's receipt requests so far. The recommendations must exist.
import { Button, Group, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useReceiptsList } from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { useCan } from '@/features/master/shared';

import { StateBadge } from './Badges';
import classes from './receipts.module.css';
import { newRequestPath, READERS, receiptPath, REGISTER, REQUEST_KINDS } from './shared';

export function ProjectReceipts({ mg }: { mg: string }) {
  const { t } = useTranslation();
  const can = useCan();
  const reader = READERS.some((code) => can(code));
  const { data } = useReceiptsList({ q: mg }, { query: { enabled: reader && mg !== '' } });
  const mine = (data?.results ?? []).filter((row) => row.mg === mg);
  if (!can(REGISTER) && mine.length === 0) return null;

  return (
    <section className={adminClasses.sheet} aria-labelledby="project-receipts">
      <div className={adminClasses.section}>
        <h3 id="project-receipts" className={adminClasses.heading}>
          {t('receipts.project.title')}
        </h3>
        {can(REGISTER) && (
          <Group gap="sm">
            {REQUEST_KINDS.map((kind) => (
              <Button
                key={kind}
                component={Link}
                to={newRequestPath(mg, kind)}
                variant="default"
                mih={44}
              >
                {t(`receipts.requestKinds.${kind}`)}
              </Button>
            ))}
          </Group>
        )}
        {mine.length > 0 && (
          <ul className={classes.lines}>
            {mine.map((row) => (
              <li key={row.id} className={classes.line}>
                <Link to={receiptPath(row.id)} className={adminClasses.link}>
                  <bdi dir="ltr">{row.letter_number}</bdi>
                </Link>
                <Text span size="sm">
                  {t(`receipts.kinds.${row.kind}`)}
                </Text>
                <StateBadge state={row.state} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
