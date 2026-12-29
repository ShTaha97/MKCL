// A photo field for a stage («صورة»): the camera on a tablet, a file on a computer. The
// photos are uploaded when the step is sent, then their ids go with it.
import { useId } from 'react';
import { useTranslation } from 'react-i18next';

import classes from './concrete.module.css';

interface PhotoInputProps {
  label: string;
  files: readonly File[];
  onChange: (files: File[]) => void;
  multiple?: boolean;
  disabled?: boolean;
}

export function PhotoInput({
  label,
  files,
  onChange,
  multiple = false,
  disabled,
}: PhotoInputProps) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <div className={classes.photoInput}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="file"
        accept="image/*"
        capture="environment"
        multiple={multiple}
        disabled={disabled}
        onChange={(event) => onChange(Array.from(event.currentTarget.files ?? []))}
      />
      <span aria-live="polite">
        {files.length > 0 ? t('concrete.photos.chosen', { count: files.length }) : ''}
      </span>
    </div>
  );
}
