import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

export function UserStatus({ active }: { active: boolean }) {
  const { t } = useTranslation();

  return (
    <Badge color={active ? 'green' : 'gray'} variant="light" tt="none">
      {t(active ? 'admin.users.active' : 'admin.users.suspended')}
    </Badge>
  );
}
