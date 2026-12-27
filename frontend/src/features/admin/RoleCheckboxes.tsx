import { Checkbox, Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { RoleOption } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { useLocalText } from '@/features/admin/useLocalText';

interface RoleCheckboxesProps {
  options: RoleOption[];
  value: number[];
  onChange: (value: number[]) => void;
  disabled?: boolean;
}

/** The roles a person holds. Those the admin may not give are shown but fixed (D-050). */
export function RoleCheckboxes({
  options,
  value,
  onChange,
  disabled = false,
}: RoleCheckboxesProps) {
  const { t } = useTranslation();
  const local = useLocalText();

  return (
    <Checkbox.Group
      label={t('admin.users.roles')}
      value={value.map(String)}
      onChange={(next) => onChange(next.map(Number).sort((a, b) => a - b))}
      classNames={{ label: classes.groupLabel }}
    >
      <Stack gap={0} className={classes.checks}>
        {options.map((role) => (
          <Checkbox
            key={role.id}
            value={String(role.id)}
            label={local(role.name_ar, role.name_en)}
            description={role.assignable ? undefined : t('admin.users.notAssignable')}
            disabled={disabled || !role.assignable}
            classNames={{
              root: classes.check,
              label: classes.checkLabel,
              inner: classes.checkInner,
            }}
          />
        ))}
      </Stack>
    </Checkbox.Group>
  );
}
