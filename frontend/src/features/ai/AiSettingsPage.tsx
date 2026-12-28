// The Claude settings (D-011, D-124; spec §5.3 accounts screen): the API key, stored
// encrypted and never shown again; the model (default claude-sonnet-5-5); a connection test.
import { Alert, Badge, Button, Group, PasswordInput, Text, TextInput } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  getAiSettingsRetrieveQueryKey,
  getAiStatusQueryKey,
  useAiKeyDestroy,
  useAiSettingsRetrieve,
  useAiSettingsUpdate,
  useAiTestConnection,
} from '@/api/generated/ai/ai';
import type { AiSettings } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage, fieldErrors } from '@/i18n/errors';

function SettingsForm({ settings }: { settings: AiSettings }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [model, setModel] = useState(settings.model);
  const [key, setKey] = useState('');
  const [message, setMessage] = useState('');
  const [confirming, setConfirming] = useState(false);
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: getAiSettingsRetrieveQueryKey() });
    await client.invalidateQueries({ queryKey: getAiStatusQueryKey() });
  };
  const update = useAiSettingsUpdate({
    mutation: {
      onSuccess: async () => {
        setKey('');
        await refresh();
        setMessage(t('ai.saved'));
      },
    },
  });
  const test = useAiTestConnection({
    mutation: { onSuccess: (body) => setMessage(t('ai.testOk', { model: body.model })) },
  });
  const remove = useAiKeyDestroy({
    mutation: {
      onSuccess: async () => {
        setConfirming(false);
        await refresh();
        setMessage(t('ai.keyDeleted'));
      },
    },
  });
  const errors = fieldErrors(update.error);
  const failure = [update, test, remove].find((mutation) => mutation.error)?.error;
  const label = (name: string) => t(`ai.${name}`);

  return (
    <form
      className={adminClasses.sheet}
      onSubmit={(event) => {
        event.preventDefault();
        setMessage('');
        update.mutate({
          data: {
            ...(model.trim() !== settings.model && { model: model.trim() }),
            ...(key && { api_key: key }),
          },
        });
      }}
    >
      <div className={adminClasses.section}>
        <Group gap="xs" mb="sm">
          <Text fw={600}>{label('keyState')}</Text>
          <Badge color={settings.has_key ? 'green' : 'gray'} variant="light" tt="none">
            {label(settings.has_key ? 'keySet' : 'keyMissing')}
          </Badge>
        </Group>
        <Text size="sm" c="dimmed" mb="md">
          {label(settings.has_key ? 'keySetHint' : 'keyMissingHint')}
        </Text>
        <PasswordInput
          label={label(settings.has_key ? 'newKey' : 'key')}
          description={label('keyHint')}
          dir="ltr"
          autoComplete="off"
          value={key}
          error={errors.api_key?.join(' ')}
          onChange={(event) => setKey(event.currentTarget.value)}
        />
        <TextInput
          mt="sm"
          label={label('model')}
          description={t('ai.modelHint', { model: settings.default_model })}
          dir="ltr"
          autoComplete="off"
          value={model}
          error={errors.model?.join(' ')}
          onChange={(event) => setModel(event.currentTarget.value)}
        />
      </div>
      <div className={adminClasses.section}>
        {failure && Object.keys(errors).length === 0 ? (
          <Alert color="clay" variant="light" mb="sm">
            {errorMessage(failure)}
          </Alert>
        ) : null}
        <Group gap="xs">
          <Button type="submit" mih={44} loading={update.isPending}>
            {label('save')}
          </Button>
          <Button
            variant="default"
            mih={44}
            disabled={!settings.has_key}
            loading={test.isPending}
            onClick={() => {
              setMessage('');
              test.mutate();
            }}
          >
            {label('test')}
          </Button>
          <Button
            variant="subtle"
            color="clay"
            mih={44}
            disabled={!settings.has_key}
            onClick={() => setConfirming(true)}
          >
            {label('deleteKey')}
          </Button>
        </Group>
        <Text role="status" size="sm" c="green" mt="xs">
          {message}
        </Text>
      </div>
      {confirming && (
        <AdminDialog
          title={label('deleteTitle')}
          locked={remove.isPending}
          onClose={() => setConfirming(false)}
        >
          <Text mb="md">{label('deleteText')}</Text>
          <Group justify="flex-end">
            <Button variant="default" mih={44} onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="clay"
              mih={44}
              loading={remove.isPending}
              onClick={() => remove.mutate()}
            >
              {label('deleteKey')}
            </Button>
          </Group>
        </AdminDialog>
      )}
    </form>
  );
}

export function AiSettingsPage() {
  const { t } = useTranslation();
  const { data, error } = useAiSettingsRetrieve({ query: { staleTime: 0 } });
  return (
    <div className={adminClasses.page}>
      <Text c="dimmed">{t('ai.intro')}</Text>
      {data ? (
        <SettingsForm key={data.updated_at ?? ''} settings={data} />
      ) : (
        <QueryPending error={error} />
      )}
    </div>
  );
}
