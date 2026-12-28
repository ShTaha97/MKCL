// Pieces of the record pages: the header, a list of facts, and linked projects.
import { Badge, Button, Group, Stack, Text } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useMasterProjectsList } from '@/api/generated/master/master';
import type { MasterProjectsListParams } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { recordPath } from '@/features/master/shared';

export function ArchivedBadge() {
  const { t } = useTranslation();
  return (
    <Badge color="gray" variant="light" tt="none">
      {t('master.archived')}
    </Badge>
  );
}

interface DetailHeaderProps {
  title: string;
  code?: string;
  archived: boolean;
  /** Announced after an action: "Saved.", "Archived." */
  message: string;
  actions: ReactNode;
  children: ReactNode;
}

export function DetailHeader({
  title,
  code,
  archived,
  message,
  actions,
  children,
}: DetailHeaderProps) {
  const { t } = useTranslation();

  return (
    <div className={classes.section}>
      <div className={classes.tags}>
        <h2 className={classes.title}>
          <bdi>{title}</bdi>
        </h2>
        {code && (
          <Badge variant="outline" tt="none" className="num">
            <bdi dir="ltr">{code}</bdi>
          </Badge>
        )}
        {archived && <ArchivedBadge />}
      </div>
      {children}
      {archived && <p className={classes.notice}>{t('master.archivedNotice')}</p>}
      <Group mt="md" gap="sm">
        {actions}
      </Group>
      {/* Kept mounted so that results are announced. */}
      <Text role="status" c="green" fw={500} mt={message ? 'sm' : 0}>
        {message}
      </Text>
    </div>
  );
}

export interface Fact {
  label: string;
  value: ReactNode;
  /** Digits, codes and phones: left to right. */
  ltr?: boolean;
}

export function Facts({ items }: { items: Fact[] }) {
  const { t } = useTranslation();

  return (
    <dl className={classes.facts}>
      {items.map((fact) => (
        <div key={fact.label}>
          <dt>{fact.label}</dt>
          <dd className={fact.ltr ? 'num' : undefined}>
            {fact.value === '' || fact.value === null || fact.value === undefined ? (
              t('master.none')
            ) : fact.ltr ? (
              <bdi dir="ltr">{fact.value}</bdi>
            ) : (
              fact.value
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function RecordLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className={classes.link}>
      <bdi>{children}</bdi>
    </Link>
  );
}

interface LinkedProjectsProps {
  filter: MasterProjectsListParams;
  onAdd?: (() => void) | undefined;
}

export function LinkedProjects({ filter, onAdd }: LinkedProjectsProps) {
  const { t } = useTranslation();
  const { data, error } = useMasterProjectsList(filter);

  return (
    <section className={classes.section}>
      <Group justify="space-between" align="center">
        <h3 className={classes.heading}>{t('master.linkedProjects')}</h3>
        {onAdd && (
          <Button variant="default" mih={44} onClick={onAdd}>
            {t('master.projects.add')}
          </Button>
        )}
      </Group>
      {!data ? (
        <QueryPending error={error} />
      ) : data.results.length === 0 ? (
        <Text c="dimmed">{t('master.noProjects')}</Text>
      ) : (
        <Stack gap={0}>
          {data.results.map((project) => (
            <Group key={project.id} gap="sm">
              <RecordLink to={recordPath('projects', project.id)}>{project.name}</RecordLink>
              {project.district && (
                <Text size="sm" c="dimmed">
                  {project.district}
                </Text>
              )}
            </Group>
          ))}
        </Stack>
      )}
    </section>
  );
}
