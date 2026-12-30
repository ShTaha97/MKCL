// Tasks (D-123): mine, the team's (managers) and finished ones, and «توجيه مهمة».
import { Button, SegmentedControl, Select, Text, TextInput, Textarea } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useLabAssignees, useLabTasksAssign, useLabTasksList } from '@/api/generated/lab/lab';
import type { LabTasksListScope } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

import { useRefreshLab } from './shared';
import { TaskList } from './TaskList';

function AssignDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t } = useTranslation();
  const refresh = useRefreshLab();
  const { data: people } = useLabAssignees();
  const [assignee, setAssignee] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [due, setDue] = useState('');
  const assign = useLabTasksAssign({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onDone();
        onClose();
      },
    },
  });
  const errors = fieldErrors(assign.error);
  const label = (key: string) => t(`lab.tasks.${key}`);

  return (
    <FormDialog
      title={label('assignTitle')}
      submitLabel={label('assignSubmit')}
      pending={assign.isPending}
      error={assign.error}
      fields={['assignee', 'text', 'due']}
      onSubmit={() =>
        assign.mutate({
          data: {
            assignee: Number(assignee ?? 0),
            text: text.trim(),
            due: due || null,
          },
        })
      }
      onClose={onClose}
    >
      <Select
        label={label('assignee')}
        aria-required
        searchable
        // The box never scrolls away from its list; detection only hides it in tests.
        comboboxProps={{ hideDetached: false }}
        data={(people ?? []).map((person) => ({
          value: String(person.id),
          label: person.display_name,
        }))}
        value={assignee}
        onChange={setAssignee}
        error={errors.assignee?.join(' ')}
      />
      <Textarea
        label={label('text')}
        aria-required
        autosize
        minRows={2}
        value={text}
        onChange={(event) => setText(event.currentTarget.value)}
        error={errors.text?.join(' ')}
      />
      <TextInput
        type="date"
        label={label('dueLabel')}
        dir="ltr"
        value={due}
        onChange={(event) => setDue(event.currentTarget.value)}
        error={errors.due?.join(' ')}
      />
    </FormDialog>
  );
}

export function TasksPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [scope, setScope] = useState<LabTasksListScope>('mine');
  const [assigning, setAssigning] = useState(false);
  const [message, setMessage] = useState('');
  const { data, error } = useLabTasksList({ scope }, { query: { staleTime: 0 } });
  const scopes: LabTasksListScope[] = can('lab.alerts.view_all')
    ? ['mine', 'team', 'done']
    : ['mine', 'done'];

  return (
    <div className={adminClasses.page}>
      <div className={adminClasses.toolbar}>
        <SegmentedControl
          className={adminClasses.segments}
          aria-label={t('lab.tasks.scopeLabel')}
          value={scope}
          onChange={setScope}
          data={scopes.map((value) => ({ value, label: t(`lab.tasks.scopes.${value}`) }))}
        />
        {can('lab.tasks.assign') && (
          <div className={adminClasses.end}>
            <Button mih={44} onClick={() => setAssigning(true)}>
              {t('lab.tasks.assign')}
            </Button>
          </div>
        )}
      </div>
      <Text role="status" size="sm" c="green">
        {message}
      </Text>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          <TaskList
            tasks={data.results}
            showAssignee={scope !== 'mine'}
            empty={t(`lab.tasks.empty.${scope}`)}
          />
        </div>
      )}
      {assigning && (
        <AssignDialog
          onClose={() => setAssigning(false)}
          onDone={() => setMessage(t('lab.tasks.assigned'))}
        />
      )}
    </div>
  );
}
