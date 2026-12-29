// A checklist whose every box is required (D-139 #6): the log approval's 6, the writer's 9
// and the reviewer's 10. The items are the server's own words, verbatim.
import { Checkbox, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import adminClasses from '@/features/admin/admin.module.css';

interface ChecklistProps {
  legend: string;
  items: readonly string[];
  checked: boolean[];
  onChange: (checked: boolean[]) => void;
  error?: string | undefined;
}

export function Checklist({ legend, items, checked, onChange, error }: ChecklistProps) {
  const { t } = useTranslation();
  const done = items.every((_, index) => checked[index]);

  return (
    <fieldset className={adminClasses.fieldset}>
      <legend>{legend}</legend>
      {items.map((item, index) => (
        <Checkbox
          key={item}
          label={item}
          checked={checked[index] ?? false}
          classNames={{
            root: adminClasses.check,
            label: adminClasses.checkLabel,
            inner: adminClasses.checkInner,
          }}
          onChange={(event) => {
            const next = items.map((_, at) => checked[at] ?? false);
            next[index] = event.currentTarget.checked;
            onChange(next);
          }}
        />
      ))}
      {/* A refusal stays shown until every box is ticked. */}
      <Text
        size="sm"
        c={error && !done ? 'clay' : 'dimmed'}
        role={error && !done ? 'alert' : undefined}
      >
        {done ? t('soil.office.checksDone') : (error ?? t('soil.office.checksAll'))}
      </Text>
    </fieldset>
  );
}
