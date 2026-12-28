// The rigs (P6-T04): name, order on the board, the driller who drives it, and whether it
// is in service. A rig is never deleted, only taken out of service (its days keep it).
import {
  Badge,
  Button,
  Checkbox,
  NumberInput,
  Select,
  Table,
  Text,
  TextInput,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useLabAssignees } from '@/api/generated/lab/lab';
import type { SoilRig } from '@/api/generated/model';
import { soilRigsCreate, soilRigsPartialUpdate, useSoilRigsList } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { useRefreshSoil } from '../shared';

function RigForm({
  rig,
  onClose,
  onDone,
}: {
  rig?: SoilRig;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshSoil();
  // The driller list is the lab's members, which only task assigners may read.
  const mayPick = can('lab.tasks.assign');
  const { data: people } = useLabAssignees({ query: { enabled: mayPick } });
  const [name, setName] = useState(rig?.name ?? '');
  const [order, setOrder] = useState<number | string>(rig?.order ?? 0);
  const [active, setActive] = useState(rig?.is_active ?? true);
  const [driller, setDriller] = useState<string | null>(rig?.driller ? String(rig.driller) : null);
  const save = useMutation({
    mutationFn: () => {
      const data = {
        name: name.trim(),
        order: typeof order === 'number' ? order : 0,
        is_active: active,
        ...(mayPick && { driller: driller ? Number(driller) : null }),
      };
      return rig ? soilRigsPartialUpdate(rig.id, data) : soilRigsCreate(data);
    },
    onSuccess: async () => {
      await refresh();
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(save.error);
  const label = (key: string) => t(`soil.rigs.${key}`);
  const options = (people ?? []).map((person) => ({
    value: String(person.id),
    label: person.display_name,
  }));
  if (rig?.driller && !options.some((option) => option.value === String(rig.driller))) {
    options.push({ value: String(rig.driller), label: rig.driller_name });
  }

  return (
    <FormDialog
      title={label(rig ? 'editTitle' : 'addTitle')}
      submitLabel={rig ? t('master.save') : label('create')}
      pending={save.isPending}
      error={save.error}
      fields={['name', 'order', 'driller']}
      onSubmit={() => save.mutate()}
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
      <NumberInput
        label={label('order')}
        description={label('orderHint')}
        min={0}
        allowDecimal={false}
        value={order}
        error={errors.order?.join(' ')}
        onChange={setOrder}
      />
      {mayPick ? (
        <Select
          label={label('driller')}
          description={label('drillerHint')}
          clearable
          searchable
          data={options}
          value={driller}
          error={errors.driller?.join(' ')}
          onChange={setDriller}
          comboboxProps={{ hideDetached: false }}
        />
      ) : (
        <Text size="sm" c="dimmed">
          {label('drillerReadOnly')}
          {rig?.driller_name && (
            <>
              {' '}
              <bdi>{rig.driller_name}</bdi>
            </>
          )}
        </Text>
      )}
      <Checkbox
        label={label('active')}
        description={label('activeHint')}
        checked={active}
        onChange={(event) => setActive(event.currentTarget.checked)}
      />
    </FormDialog>
  );
}

export function RigsPage() {
  const { t } = useTranslation();
  const { data, error } = useSoilRigsList({ query: { staleTime: 0 } });
  const [editing, setEditing] = useState<SoilRig | 'new' | null>(null);
  const [message, setMessage] = useState('');
  const refresh = useRefreshSoil();
  const toggle = useMutation({
    mutationFn: (rig: SoilRig) => soilRigsPartialUpdate(rig.id, { is_active: !rig.is_active }),
    onSuccess: async () => {
      setMessage(t('master.saved'));
      await refresh();
    },
  });
  const label = (key: string) => t(`soil.rigs.${key}`);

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
      <Text role="status" size="sm" c="green">
        {message}
      </Text>
      {toggle.error ? (
        <Text role="alert" c="clay">
          {errorMessage(toggle.error)}
        </Text>
      ) : null}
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
                  <Table.Th>{label('name')}</Table.Th>
                  <Table.Th>{label('order')}</Table.Th>
                  <Table.Th>{label('driller')}</Table.Th>
                  <Table.Th>{label('state')}</Table.Th>
                  <Table.Th>{label('actions')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.map((rig) => (
                  <Table.Tr key={rig.id}>
                    <Table.Td className={adminClasses.primary} data-label={label('name')}>
                      <bdi>{rig.name}</bdi>
                    </Table.Td>
                    <Table.Td data-label={label('order')} className="num">
                      {String(rig.order ?? 0)}
                    </Table.Td>
                    <Table.Td data-label={label('driller')}>
                      {rig.driller_name ? <bdi>{rig.driller_name}</bdi> : label('noDriller')}
                    </Table.Td>
                    <Table.Td data-label={label('state')}>
                      <Badge color={rig.is_active ? 'green' : 'gray'} variant="light" tt="none">
                        {rig.is_active ? label('inService') : label('outOfService')}
                      </Badge>
                    </Table.Td>
                    <Table.Td data-label={label('actions')}>
                      <span className={adminClasses.tags}>
                        <Button
                          variant="default"
                          mih={44}
                          aria-label={`${t('master.edit')}: ${rig.name}`}
                          onClick={() => {
                            setMessage('');
                            setEditing(rig);
                          }}
                        >
                          {t('master.edit')}
                        </Button>
                        <Button
                          variant="subtle"
                          color={rig.is_active ? 'clay' : 'green'}
                          mih={44}
                          loading={toggle.isPending && toggle.variables.id === rig.id}
                          onClick={() => toggle.mutate(rig)}
                        >
                          {rig.is_active ? label('deactivate') : label('activate')}
                        </Button>
                      </span>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
        </div>
      )}
      {editing && (
        <RigForm
          rig={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onDone={() => setMessage(t('master.saved'))}
        />
      )}
    </div>
  );
}
