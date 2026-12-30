// A list of tasks with their "done" button (D-123). Used by «لوحة اليوم» and the tasks screen.
import { Badge, Button, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useLabTasksDone } from '@/api/generated/lab/lab';
import type { Task } from '@/api/generated/model';
import { errorMessage } from '@/i18n/errors';
import { projectPath } from '@/features/soil/shared';
import { formatDate, formatDateTime } from '@/i18n/format';

import classes from './lab.module.css';
import { useRefreshLab } from './shared';

/** The server's name for tasks the system opened (D-123), shown in the reader's language. */
const SYSTEM_LABEL = 'النظام';

interface TaskListProps {
  tasks: readonly Task[];
  /** Show who the task is for (team tasks). */
  showAssignee?: boolean;
  empty: string;
}

function TaskRow({ task, showAssignee }: { task: Task; showAssignee: boolean }) {
  const { t } = useTranslation();
  const refresh = useRefreshLab();
  const [message, setMessage] = useState('');
  const done = useLabTasksDone({
    mutation: {
      onSuccess: async () => {
        setMessage(t('lab.tasks.doneMessage'));
        await refresh();
      },
    },
  });
  const owner = task.assignee?.display_name ?? t('lab.tasks.everyoneWith', { code: task.audience });

  return (
    <li className={classes.row}>
      <div className={classes.rowText}>
        <Text fw={500}>
          <bdi>{task.text}</bdi>
        </Text>
        <Text className={classes.meta}>
          {t('lab.tasks.from', {
            name: task.from_label === SYSTEM_LABEL ? t('lab.tasks.system') : task.from_label,
          })}
          {showAssignee && ` · ${t('lab.tasks.for', { name: owner })}`}
          {task.due && ` · ${t('lab.tasks.due', { date: formatDate(new Date(task.due)) })}`}
          {task.done_at &&
            ` · ${t(task.closed_automatically ? 'lab.tasks.closedAuto' : 'lab.tasks.closedOn', {
              date: formatDateTime(new Date(task.done_at)),
            })}`}
        </Text>
        {done.error ? (
          <Text role="alert" size="sm" c="clay">
            {errorMessage(done.error)}
          </Text>
        ) : (
          message && (
            <Text role="status" size="sm" c="green">
              {message}
            </Text>
          )
        )}
      </div>
      {task.link_type === 'soilproject' && task.link_id && (
        <Link to={projectPath(Number(task.link_id))} className={classes.open}>
          {t('lab.tasks.open')}
        </Link>
      )}
      {task.overdue && (
        <Badge color="clay" variant="light" tt="none">
          {t('lab.tasks.overdue')}
        </Badge>
      )}
      {!task.done_at && (
        <Button
          variant="default"
          mih={44}
          loading={done.isPending}
          onClick={() => done.mutate({ id: task.id })}
        >
          {t('lab.tasks.markDone')}
        </Button>
      )}
    </li>
  );
}

export function TaskList({ tasks, showAssignee = false, empty }: TaskListProps) {
  if (tasks.length === 0) {
    return (
      <Text c="dimmed" p="md">
        {empty}
      </Text>
    );
  }
  return (
    <ul className={classes.list}>
      {tasks.map((task) => (
        <TaskRow key={task.id} task={task} showAssignee={showAssignee} />
      ))}
    </ul>
  );
}
