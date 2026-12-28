// The «اتفاق» form: register a soil request (MG number), convert a WhatsApp message into
// one, or edit a registered request. Registering sends one id per form, so a second
// click or a resend never makes a second request (D-125).
import {
  Checkbox,
  Fieldset,
  NumberInput,
  SegmentedControl,
  Select,
  SimpleGrid,
  TextInput,
  Textarea,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import type {
  CustomerKindEnum,
  InboxItem,
  PartyTypeEnum,
  PayStatusEnum,
  PriorityEnum,
  SoilProjectDetail,
  SoilProjectWriteRequest,
} from '@/api/generated/model';
import {
  soilInboxConvert,
  soilProjectsCreate,
  soilProjectsPartialUpdate,
} from '@/api/generated/soil/soil';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { useCan } from '@/features/master/shared';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { fieldErrors } from '@/i18n/errors';

import { projectPath, useRefreshSoil } from './shared';

const KINDS: CustomerKindEnum[] = ['individual', 'company', 'government', 'office', 'other'];
const PARTIES: PartyTypeEnum[] = ['client', 'office', 'contractor'];
const PAY: PayStatusEnum[] = ['paid', 'partly_paid', 'unpaid', 'deferred', 'cancelled', 'unknown'];

const TEXTS = [
  'party_name',
  'agreed_by',
  'building_type',
  'floors',
  'district',
  'plan',
  'plot_number',
  'borehole_plan',
  'consultant_number',
  'notes',
  'pay_exception',
] as const;
type TextName = (typeof TEXTS)[number];

const FLAGS = [
  'is_big',
  'client_attends',
  'consultant_attends',
  'bentonite',
  'engineer_attends',
] as const;
type FlagName = (typeof FLAGS)[number];

const FIELDS = [
  'customer',
  'new_customer',
  'new_customer.name',
  'new_customer.mobile',
  'office',
  ...TEXTS,
  'boreholes',
  'priority',
  'party_type',
  'price',
  'pay_status',
  'location',
  'is_trial',
];

interface ProjectFormProps {
  /** Given: edit this request. */
  project?: SoilProjectDetail;
  /** Given: open the request from this WhatsApp message. */
  inbox?: InboxItem;
  onClose: () => void;
  onDone?: (project: SoilProjectDetail) => void;
}

function startText(project?: SoilProjectDetail, inbox?: InboxItem): Record<TextName, string> {
  const suggestion = inbox?.suggestion;
  const base = Object.fromEntries(TEXTS.map((name) => [name, project?.[name] ?? ''])) as Record<
    TextName,
    string
  >;
  if (suggestion) {
    base.district = suggestion.district;
    base.plan = suggestion.plan;
    base.plot_number = suggestion.plot;
    base.notes = [suggestion.service, suggestion.notes].filter(Boolean).join('\n');
  }
  return base;
}

export function ProjectForm({ project, inbox, onClose, onDone }: ProjectFormProps) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const refresh = useRefreshSoil();
  const money = can('lab.money.view');
  const mayAddCustomer = can('master.customer.create');
  // One id per form: the server makes at most one request for it.
  const [key] = useState(() => crypto.randomUUID());
  const [initial] = useState(() => startText(project, inbox));
  const [text, setText] = useState(initial);
  const [flags, setFlags] = useState<Record<FlagName, boolean>>(
    () =>
      Object.fromEntries(FLAGS.map((name) => [name, project?.[name] ?? false])) as Record<
        FlagName,
        boolean
      >,
  );
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [newCustomer, setNewCustomer] = useState(Boolean(inbox) && mayAddCustomer);
  const [customerName, setCustomerName] = useState(
    inbox?.suggestion?.customer_name || inbox?.sender_name || '',
  );
  const [customerMobile, setCustomerMobile] = useState(
    inbox?.suggestion?.mobile || inbox?.sender_phone || '',
  );
  const [customerKind, setCustomerKind] = useState<CustomerKindEnum>('individual');
  const [office, setOffice] = useState<PickedRecord | null>(null);
  const [boreholes, setBoreholes] = useState<number | string>(project?.boreholes ?? 1);
  const [priority, setPriority] = useState<PriorityEnum>(project?.priority ?? 'normal');
  const [party, setParty] = useState<PartyTypeEnum>(project?.party_type ?? 'client');
  const [price, setPrice] = useState(project?.price ?? '');
  const [pay, setPay] = useState<PayStatusEnum>(project?.pay_status ?? 'unknown');
  const [location, setLocation] = useState('');
  const [trial, setTrial] = useState(inbox?.is_trial ?? false);
  const label = (name: string) => t(`soil.form.${name}`);

  const save = useMutation({
    mutationFn: (data: SoilProjectWriteRequest) => {
      if (project) return soilProjectsPartialUpdate(project.id, data);
      if (inbox) return soilInboxConvert(inbox.id, data);
      return soilProjectsCreate(data, { headers: { [IDEMPOTENCY_HEADER]: key } });
    },
    onSuccess: async (saved) => {
      await refresh();
      onClose();
      if (onDone) onDone(saved);
      else void navigate(projectPath(saved.id));
    },
  });
  const errors = fieldErrors(save.error);
  const error = (name: string) => errors[name]?.join(' ');

  const build = (): SoilProjectWriteRequest => {
    const data: SoilProjectWriteRequest = {
      party_type: party,
      priority,
      ...flags,
      ...(typeof boreholes === 'number' && { boreholes }),
    };
    for (const name of TEXTS) {
      // An edit sends only what changed.
      if (!project || text[name] !== initial[name]) data[name] = text[name].trim();
    }
    if (money) {
      data.price = price.trim() === '' ? null : price.trim();
      data.pay_status = pay;
    } else {
      delete data.pay_exception;
    }
    if (project) {
      if (office) data.office = office.id;
      return data;
    }
    if (newCustomer) {
      data.new_customer = {
        kind: customerKind,
        name: customerName.trim(),
        mobile: customerMobile.trim(),
      };
    } else {
      data.customer = customer?.id ?? null;
    }
    // Left out, the server takes the customer's usual office.
    if (office) data.office = office.id;
    if (location.trim()) data.location = location.trim();
    data.is_trial = trial;
    return data;
  };

  const field = (name: TextName, extra: { ltr?: boolean; hint?: string } = {}) => (
    <TextInput
      key={name}
      label={label(name)}
      description={extra.hint}
      dir={extra.ltr ? 'ltr' : undefined}
      autoComplete="off"
      value={text[name]}
      error={error(name)}
      onChange={(event) => {
        const { value } = event.currentTarget;
        setText((old) => ({ ...old, [name]: value }));
      }}
    />
  );

  const title = project ? 'editTitle' : inbox ? 'convertTitle' : 'registerTitle';
  const submit = project ? 'save' : inbox ? 'convertSubmit' : 'registerSubmit';

  return (
    <FormDialog
      title={label(title)}
      submitLabel={label(submit)}
      pending={save.isPending}
      error={save.error}
      fields={FIELDS}
      onSubmit={() => save.mutate(build())}
      onClose={onClose}
    >
      {!project && (
        <Fieldset legend={label('customer')}>
          {mayAddCustomer && (
            <SegmentedControl
              fullWidth
              mb="xs"
              aria-label={label('customer')}
              value={newCustomer ? 'new' : 'existing'}
              onChange={(value) => setNewCustomer(value === 'new')}
              data={[
                { value: 'existing', label: label('existingCustomer') },
                { value: 'new', label: label('newCustomer') },
              ]}
            />
          )}
          {newCustomer ? (
            <>
              <TextInput
                label={label('customerName')}
                aria-required
                autoComplete="off"
                value={customerName}
                error={error('new_customer.name') ?? error('new_customer')}
                onChange={(event) => setCustomerName(event.currentTarget.value)}
              />
              <TextInput
                label={label('customerMobile')}
                dir="ltr"
                inputMode="tel"
                autoComplete="off"
                value={customerMobile}
                error={error('new_customer.mobile')}
                onChange={(event) => setCustomerMobile(event.currentTarget.value)}
              />
              <Select
                label={label('customerKind')}
                allowDeselect={false}
                value={customerKind}
                onChange={(value) => setCustomerKind(value ?? 'individual')}
                data={KINDS.map((kind) => ({
                  value: kind,
                  label: t(`master.customers.kinds.${kind}`),
                }))}
              />
            </>
          ) : (
            <RecordPicker
              kind="customers"
              label={label('customer')}
              value={customer}
              onChange={setCustomer}
              error={error('customer')}
              required
            />
          )}
        </Fieldset>
      )}
      <RecordPicker
        kind="offices"
        label={label('office')}
        description={project ? undefined : label('officeHint')}
        value={office}
        onChange={setOffice}
        error={error('office')}
      />
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
        <Select
          label={label('party_type')}
          allowDeselect={false}
          value={party}
          onChange={(value) => setParty(value ?? 'client')}
          data={PARTIES.map((value) => ({ value, label: t(`soil.parties.${value}`) }))}
        />
        {field('party_name')}
        {field('agreed_by')}
        {field('building_type')}
        {field('floors')}
        {field('district')}
        {field('plan', { ltr: true })}
        {field('plot_number', { ltr: true })}
        <NumberInput
          label={label('boreholes')}
          min={1}
          max={50}
          allowDecimal={false}
          value={boreholes}
          error={error('boreholes')}
          onChange={setBoreholes}
        />
        <Select
          label={label('priority')}
          allowDeselect={false}
          value={priority}
          onChange={(value) => setPriority(value ?? 'normal')}
          data={(['normal', 'urgent'] as const).map((value) => ({
            value,
            label: t(`soil.priorities.${value}`),
          }))}
        />
      </SimpleGrid>
      {field('borehole_plan')}
      {money && (
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
          <TextInput
            label={label('price')}
            dir="ltr"
            inputMode="decimal"
            autoComplete="off"
            value={price}
            error={error('price')}
            onChange={(event) => setPrice(event.currentTarget.value)}
          />
          <Select
            label={label('pay_status')}
            description={label('payHint')}
            allowDeselect={false}
            value={pay}
            onChange={(value) => setPay(value ?? 'unknown')}
            data={PAY.map((value) => ({ value, label: t(`soil.pay.${value}`) }))}
          />
          {field('pay_exception')}
        </SimpleGrid>
      )}
      {!project && (
        <TextInput
          label={label('location')}
          description={label('locationHint')}
          dir="ltr"
          autoComplete="off"
          value={location}
          error={error('location')}
          onChange={(event) => setLocation(event.currentTarget.value)}
        />
      )}
      {FLAGS.map((name) => (
        <Checkbox
          key={name}
          label={label(name)}
          description={name === 'is_big' ? label('bigHint') : undefined}
          checked={flags[name]}
          onChange={(event) => {
            const { checked } = event.currentTarget;
            setFlags((old) => ({ ...old, [name]: checked }));
          }}
        />
      ))}
      {field('consultant_number', { ltr: true })}
      <Textarea
        label={label('notes')}
        autosize
        minRows={2}
        value={text.notes}
        error={error('notes')}
        onChange={(event) => {
          const { value } = event.currentTarget;
          setText((old) => ({ ...old, notes: value }));
        }}
      />
      {!project && (
        <Checkbox
          label={label('trial')}
          description={label('trialHint')}
          checked={trial}
          onChange={(event) => setTrial(event.currentTarget.checked)}
        />
      )}
    </FormDialog>
  );
}
