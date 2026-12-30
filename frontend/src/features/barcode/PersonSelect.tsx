// The section's people (`members/`), for the responsible employee and approver pickers.
// The list is short, so it is loaded once and searched in the browser.
import { MultiSelect, Select } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { useBarcodeMembers } from '@/api/generated/barcode/barcode';
import type { Person } from '@/api/generated/model';

function useOptions(keep: readonly (Person | null | undefined)[]) {
  const { data } = useBarcodeMembers({ query: { staleTime: 5 * 60_000 } });
  const people = [...(data ?? [])];
  // Someone already chosen stays shown, even if no longer a member.
  for (const person of keep) {
    if (person && !people.some((member) => member.id === person.id)) people.push(person);
  }
  return people.map((person) => ({ value: String(person.id), label: person.display_name }));
}

interface PersonSelectProps {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  /** The person as the report shows them, kept in the options. */
  current?: Person | null;
  error?: string | undefined;
  placeholder?: string;
}

export function PersonSelect({
  label,
  value,
  onChange,
  current,
  error,
  placeholder,
}: PersonSelectProps) {
  const { t } = useTranslation();
  const options = useOptions([current]);

  return (
    <Select
      label={label}
      placeholder={placeholder ?? t('barcode.nobody')}
      nothingFoundMessage={t('master.pickerEmpty')}
      searchable
      clearable
      data={options}
      value={value === null ? null : String(value)}
      error={error}
      onChange={(id) => onChange(id === null ? null : Number(id))}
      comboboxProps={{ hideDetached: false }}
    />
  );
}

interface PeopleSelectProps {
  label: string;
  value: number[];
  onChange: (value: number[]) => void;
  current: readonly Person[];
  error?: string | undefined;
}

export function PeopleSelect({ label, value, onChange, current, error }: PeopleSelectProps) {
  const { t } = useTranslation();
  const options = useOptions(current);

  return (
    <MultiSelect
      label={label}
      nothingFoundMessage={t('master.pickerEmpty')}
      searchable
      clearable
      data={options}
      value={value.map(String)}
      error={error}
      onChange={(ids) => onChange(ids.map(Number))}
      comboboxProps={{ hideDetached: false }}
    />
  );
}
