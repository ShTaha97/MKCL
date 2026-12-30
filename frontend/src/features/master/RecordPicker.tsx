// A searchable select backed by a master-data list. The lists leave archived records out,
// so a picker never offers one (D-104); a record already linked stays shown.
import { Select } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  masterCustomersList,
  masterOfficesList,
  masterPlotsList,
  masterProjectsList,
} from '@/api/generated/master/master';

export interface PickedRecord {
  id: number;
  label: string;
  /** A project's office, which a new report starts from (D-117). */
  office?: { id: number; name: string } | null;
}

export type PickerKind = 'customers' | 'offices' | 'plots' | 'projects';

/** Narrows the choices, e.g. a customer's projects. */
export type PickerFilter = { customer?: number };

const SEARCH: Record<PickerKind, (q: string, filter: PickerFilter) => Promise<PickedRecord[]>> = {
  customers: async (q) =>
    (await masterCustomersList(q ? { q } : {})).results.map((row) => ({
      id: row.id,
      label: `${row.name} (${row.code})`,
    })),
  offices: async (q) =>
    (await masterOfficesList(q ? { q } : {})).results.map((row) => ({
      id: row.id,
      label: row.name,
    })),
  plots: async (q) =>
    (await masterPlotsList(q ? { q } : {})).results.map((row) => ({
      id: row.id,
      label: `${row.key} · ${row.city}`,
    })),
  projects: async (q, filter) =>
    (await masterProjectsList({ ...filter, ...(q && { q }) })).results.map((row) => ({
      id: row.id,
      label: row.name,
      office: row.office,
    })),
};

interface RecordPickerProps {
  kind: PickerKind;
  label: string;
  value: PickedRecord | null;
  onChange: (value: PickedRecord | null) => void;
  error?: string | undefined;
  description?: string | undefined;
  required?: boolean;
  filter?: PickerFilter;
}

export function RecordPicker({
  kind,
  label,
  value,
  onChange,
  error,
  description,
  required = false,
  filter = {},
}: RecordPickerProps) {
  const { t } = useTranslation();
  const [search, setSearch] = useState(value?.label ?? '');
  // A value set from outside (a record just added, a project picked for you) shows its label.
  const [shown, setShown] = useState(value?.id);
  if (shown !== value?.id) {
    setShown(value?.id);
    setSearch(value?.label ?? '');
  }
  // The box shows the chosen record's label: that is not a search.
  const typed = search === value?.label ? '' : search.trim();
  const [q] = useDebouncedValue(typed, 250);
  const found = useQuery({
    queryKey: ['master-picker', kind, q, filter],
    queryFn: () => SEARCH[kind](q, filter),
    placeholderData: keepPreviousData,
  });

  const options = [...(found.data ?? [])];
  if (value && !options.some((option) => option.id === value.id)) options.unshift(value);

  return (
    <Select
      label={label}
      description={description}
      placeholder={t('master.pickerPlaceholder')}
      nothingFoundMessage={t('master.pickerEmpty')}
      searchable
      clearable={!required}
      aria-required={required || undefined}
      searchValue={search}
      onSearchChange={setSearch}
      // The server has already filtered.
      filter={({ options: all }) => all}
      data={options.map((option) => ({ value: String(option.id), label: option.label }))}
      value={value ? String(value.id) : null}
      error={error}
      onChange={(id) => onChange(options.find((option) => String(option.id) === id) ?? null)}
      // The box never scrolls away from its list; detection only hides it in tests.
      comboboxProps={{ hideDetached: false }}
    />
  );
}
