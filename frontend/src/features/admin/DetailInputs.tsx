import { TextInput } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { DETAIL_FIELDS, type Details } from '@/features/admin/userFields';

interface DetailInputsProps {
  values: Details;
  errors: Record<string, string[]>;
  disabled?: boolean;
  onChange: (name: keyof Details, value: string) => void;
}

export function DetailInputs({ values, errors, disabled = false, onChange }: DetailInputsProps) {
  const { t } = useTranslation();

  return DETAIL_FIELDS.map((field) => (
    <TextInput
      key={field.name}
      label={t(field.label)}
      value={values[field.name]}
      error={errors[field.name]?.join(' ')}
      disabled={disabled}
      aria-required={field.required || undefined}
      dir={field.ltr ? 'ltr' : undefined}
      autoComplete="off"
      onChange={(event) => onChange(field.name, event.currentTarget.value)}
    />
  ));
}
