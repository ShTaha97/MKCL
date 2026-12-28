// Report types (D-114): name, number prefix and responsible users (stored and shown,
// D-118 §8). A type in use cannot be deleted: it can be archived instead.
import { Badge, Button, Group, Table, Text, TextInput } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  barcodeTypesDestroy,
  barcodeTypesPartialUpdate,
  getBarcodeTypesListQueryKey,
  useBarcodeTypesCreate,
  useBarcodeTypesList,
  useBarcodeTypesPartialUpdate,
} from '@/api/generated/barcode/barcode';
import type { ReportType } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { PeopleSelect } from '@/features/barcode/PersonSelect';
import { ArchivedBadge } from '@/features/master/Detail';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordActions } from '@/features/master/RecordActions';
import { fieldErrors } from '@/i18n/errors';

function useRefreshTypes() {
  const client = useQueryClient();
  return ({ active = true }: { active?: boolean } = {}) =>
    client.invalidateQueries({
      queryKey: getBarcodeTypesListQueryKey(),
      refetchType: active ? 'active' : 'none',
    });
}

function TypeForm({ type, onClose }: { type?: ReportType; onClose: () => void }) {
  const { t } = useTranslation();
  const refresh = useRefreshTypes();
  const [name, setName] = useState(type?.name ?? '');
  const [code, setCode] = useState(type?.code ?? '');
  const [people, setPeople] = useState<number[]>(
    type?.responsible_users.map((person) => person.id) ?? [],
  );
  const done = {
    mutation: {
      onSuccess: async () => {
        await refresh();
        onClose();
      },
    },
  };
  const create = useBarcodeTypesCreate(done);
  const update = useBarcodeTypesPartialUpdate(done);
  const mutation = type ? update : create;
  const errors = fieldErrors(mutation.error);
  const label = (key: string) => t(`barcode.types.${key}`);

  const submit = () => {
    const data = { name: name.trim(), code: code.trim(), responsible_users: people };
    if (type) update.mutate({ id: type.id, data });
    else create.mutate({ data });
  };

  return (
    <FormDialog
      title={label(type ? 'editTitle' : 'add')}
      submitLabel={t(type ? 'master.save' : 'barcode.types.create')}
      pending={mutation.isPending}
      error={mutation.error}
      fields={['name', 'code', 'responsible_users']}
      onSubmit={submit}
      onClose={onClose}
    >
      <TextInput
        label={label('name')}
        aria-required
        autoComplete="off"
        value={name}
        error={errors.name?.join(' ')}
        onChange={(event) => setName(event.currentTarget.value)}
      />
      <TextInput
        label={label('code')}
        description={label('codeHint')}
        aria-required
        dir="ltr"
        autoComplete="off"
        value={code}
        error={errors.code?.join(' ')}
        onChange={(event) => setCode(event.currentTarget.value)}
      />
      <PeopleSelect
        label={label('responsible')}
        value={people}
        current={type?.responsible_users ?? []}
        onChange={setPeople}
        error={errors.responsible_users?.join(' ')}
      />
    </FormDialog>
  );
}

function TypeRow({ type, onEdit }: { type: ReportType; onEdit: () => void }) {
  const { t } = useTranslation();
  const refresh = useRefreshTypes();
  const [message, setMessage] = useState('');
  const label = (key: string) => t(`barcode.types.${key}`);

  return (
    <Table.Tr>
      <Table.Td data-label={label('name')} className={adminClasses.primary}>
        <span className={adminClasses.tags}>
          <bdi>{type.name}</bdi>
          {type.is_archived && <ArchivedBadge />}
        </span>
      </Table.Td>
      <Table.Td data-label={label('code')}>
        <bdi dir="ltr" className="num">
          {type.code}
        </bdi>
      </Table.Td>
      <Table.Td data-label={label('responsible')}>
        <span className={adminClasses.tags}>
          {type.responsible_users.map((person) => (
            <Badge key={person.id} color="gray" variant="light" tt="none">
              {person.display_name}
            </Badge>
          ))}
        </span>
      </Table.Td>
      <Table.Td data-label={label('actions')}>
        <Group gap="xs">
          <Button variant="default" mih={44} onClick={onEdit}>
            {t('master.edit')}
          </Button>
          <RecordActions
            archived={type.is_archived}
            run={{
              archive: () => barcodeTypesPartialUpdate(type.id, { is_archived: true }),
              restore: () => barcodeTypesPartialUpdate(type.id, { is_archived: false }),
              delete: () => barcodeTypesDestroy(type.id),
            }}
            refresh={async (options) => {
              await refresh(options);
            }}
            onDeleted={() => undefined}
            onDone={setMessage}
          />
        </Group>
        <Text role="status" size="sm" c="green">
          {message}
        </Text>
      </Table.Td>
    </Table.Tr>
  );
}

export function TypesPage() {
  const { t } = useTranslation();
  const { data, error } = useBarcodeTypesList({ query: { staleTime: 0 } });
  const [editing, setEditing] = useState<ReportType | 'new' | null>(null);
  const label = (key: string) => t(`barcode.types.${key}`);

  return (
    <div className={adminClasses.page}>
      <div className={adminClasses.toolbar}>
        <Text c="dimmed">{label('intro')}</Text>
        <div className={adminClasses.end}>
          <Button mih={44} onClick={() => setEditing('new')}>
            {label('add')}
          </Button>
        </div>
      </div>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.length === 0 ? (
            <Text c="dimmed" p="lg">
              {label('empty')}
            </Text>
          ) : (
            <Table className={adminClasses.table}>
              <Table.Thead>
                <Table.Tr>
                  {['name', 'code', 'responsible', 'actions'].map((key) => (
                    <Table.Th key={key}>{label(key)}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.map((type) => (
                  <TypeRow key={type.id} type={type} onEdit={() => setEditing(type)} />
                ))}
              </Table.Tbody>
            </Table>
          )}
        </div>
      )}
      {editing !== null && (
        <TypeForm {...(editing !== 'new' && { type: editing })} onClose={() => setEditing(null)} />
      )}
    </div>
  );
}
