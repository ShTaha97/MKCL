// A dialog that asks for one text (a reason, a note) and runs an action with it.
import { Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';

import { FormDialog } from '@/features/master/FormDialog';
import { fieldErrors } from '@/i18n/errors';

interface TextDialogProps {
  title: string;
  label: string;
  submitLabel: string;
  /** The server field the text goes to, for its errors. */
  field: string;
  required?: boolean;
  description?: string;
  run: (text: string) => Promise<unknown>;
  onDone: () => void;
  onClose: () => void;
}

export function TextDialog({
  title,
  label,
  submitLabel,
  field,
  required = false,
  description,
  run,
  onDone,
  onClose,
}: TextDialogProps) {
  const [text, setText] = useState('');
  const action = useMutation({
    mutationFn: () => run(text.trim()),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={title}
      submitLabel={submitLabel}
      pending={action.isPending}
      error={action.error}
      fields={[field]}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <Textarea
        label={label}
        description={description}
        aria-required={required || undefined}
        autosize
        minRows={2}
        value={text}
        error={errors[field]?.join(' ')}
        onChange={(event) => setText(event.currentTarget.value)}
        data-autofocus
      />
    </FormDialog>
  );
}
