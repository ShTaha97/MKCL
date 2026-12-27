// Development-only showcase of docs/design-system.md §4 (D-030). Sample data is fake.
import {
  Alert,
  Button,
  Group,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
  useComputedColorScheme,
  useDirection,
  useMantineColorScheme,
} from '@mantine/core';
import { useEffect, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { AppShellLayout } from '@/app/AppShellLayout';
import i18n, { setLanguage } from '@/i18n';
import { formatDate, formatNumber } from '@/i18n/format';
import classes from '@/pages/DesignPage.module.css';
import ar from '@/pages/design-locales/ar.json';
import en from '@/pages/design-locales/en.json';
import { ReportStatusBadge, type ReportStatus } from '@/shared/ReportStatusBadge';
import { contrastRatio } from '@/theme/contrast';
import { tokens, type SchemeTokens } from '@/theme/tokens';

// A separate namespace keeps the showcase copy out of the production bundle.
i18n.addResourceBundle('ar', 'design', ar);
i18n.addResourceBundle('en', 'design', en);

type Token = keyof SchemeTokens;

const PAIRS: [Token, Token, 'text' | 'mark'][] = [
  ['ink', 'page', 'text'],
  ['ink', 'sheet', 'text'],
  ['muted', 'sheet', 'text'],
  ['railText', 'rail', 'text'],
  ['railMuted', 'rail', 'text'],
  ['sandText', 'sheet', 'text'],
  ['onPrimary', 'primary', 'text'],
  ['sand', 'rail', 'mark'],
  ['primary', 'sheet', 'mark'],
];

const TYPE_SCALE = [34, 28, 22, 18, 15, 13, 12];
const STATUSES: ReportStatus[] = [0, 1, 2, 3, 4, 5, 6, 7];
const TYPES = ['soil', 'compaction', 'concrete', 'asphalt'] as const;

const REPORTS = (
  [
    [1530, 'soil', 1, 'villa', 1, new Date(2026, 11, 27)],
    [1531, 'compaction', 2, 'road', 3, new Date(2026, 11, 26)],
    [1532, 'concrete', 3, 'school', 5, new Date(2026, 11, 24)],
    [1533, 'asphalt', 4, 'road', 4, new Date(2026, 11, 23)],
    [1534, 'soil', 2, 'tower', 0, new Date(2026, 11, 22)],
    [1535, 'concrete', 1, 'villa', 2, new Date(2026, 11, 20)],
    [1536, 'compaction', 4, 'school', 6, new Date(2026, 11, 17)],
    [1537, 'soil', 3, 'tower', 7, new Date(2026, 11, 16)],
  ] as const
).map(([serial, type, customer, project, status, date]) => ({
  number: `MGQO-0${String(serial)}`,
  type,
  customer,
  project,
  status,
  date,
}));

// ?lang=en&scheme=dark set the view on load, so reviews and screenshots can link to it.
function useViewFromUrl() {
  const { setColorScheme } = useMantineColorScheme();

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const lang = params.get('lang');
    const scheme = params.get('scheme');
    if (lang === 'ar' || lang === 'en') void setLanguage(lang);
    if (scheme === 'light' || scheme === 'dark') setColorScheme(scheme);
    // Once, on load: afterwards the header switches are in charge.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper withBorder component="section" p={{ base: 'md', lg: 'lg' }}>
      <Title order={2} size="h3" mb="md">
        {title}
      </Title>
      {children}
    </Paper>
  );
}

function Palette() {
  const { t } = useTranslation('design');
  const scheme = tokens[useComputedColorScheme('light')];

  return (
    <Section title={t('palette.heading')}>
      <Text c="dimmed" mb="sm">
        {t('palette.intro')}
      </Text>
      <Table className={classes.palette} verticalSpacing={6}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('palette.pair')}</Table.Th>
            <Table.Th>{t('palette.ratio')}</Table.Th>
            <Table.Th>{t('palette.minimum')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {PAIRS.map(([fg, bg, use]) => (
            <Table.Tr key={`${fg}-${bg}`}>
              <Table.Td>
                <span
                  className={classes.swatch}
                  style={{ color: scheme[fg], background: scheme[bg] }}
                >
                  {use === 'text' ? t('palette.sample') : '▮▮▮'}
                </span>
                <Text size="xs" c="dimmed" className="num">
                  <bdi dir="ltr">
                    {fg} {scheme[fg]} / {bg} {scheme[bg]}
                  </bdi>
                </Text>
              </Table.Td>
              <Table.Td className="num">
                <bdi dir="ltr">
                  {formatNumber(contrastRatio(scheme[fg], scheme[bg]), {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                  :1
                </bdi>
              </Table.Td>
              <Table.Td className="num">
                {t(`palette.${use}`)}{' '}
                <bdi dir="ltr">{formatNumber(use === 'text' ? 4.5 : 3)}:1</bdi>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Text size="sm" mt="sm" c="var(--mkcl-sand-text)">
        {t('palette.strata')}
      </Text>
    </Section>
  );
}

function TypeScale() {
  const { t } = useTranslation('design');
  // Each sentence keeps its own direction but lines up on the page's start edge.
  const textAlign = useDirection().dir === 'rtl' ? 'right' : 'left';

  return (
    <Section title={t('type.heading')}>
      <Stack gap="md">
        {TYPE_SCALE.map((size) => (
          <Group key={size} align="baseline" wrap="nowrap" gap="md">
            <Text size="sm" c="dimmed" className="num" w={24} style={{ flexShrink: 0 }}>
              {formatNumber(size)}
            </Text>
            <div style={{ fontSize: size, fontWeight: size >= 18 ? 600 : 400, lineHeight: 1.6 }}>
              <div lang="ar" dir="rtl" style={{ textAlign }}>
                {t('type.arabic')}
              </div>
              <div lang="en" dir="ltr" style={{ textAlign }}>
                {t('type.english')}
              </div>
            </div>
          </Group>
        ))}
      </Stack>
    </Section>
  );
}

function Buttons() {
  const { t } = useTranslation('design');

  return (
    <Section title={t('buttons.heading')}>
      <Group>
        <Button>{t('buttons.primary')}</Button>
        <Button variant="default">{t('buttons.default')}</Button>
        <Button variant="subtle">{t('buttons.subtle')}</Button>
        <Button color="clay">{t('buttons.danger')}</Button>
        <Button loading>{t('buttons.loading')}</Button>
        <Button disabled>{t('buttons.disabled')}</Button>
      </Group>
    </Section>
  );
}

function FormControls() {
  const { t, i18n: instance } = useTranslation('design');
  const textAlign = useDirection().dir === 'rtl' ? 'right' : 'left';

  return (
    <Section title={t('form.heading')}>
      {/* Remount on language change so the uncontrolled sample values follow it. */}
      <SimpleGrid key={instance.language} cols={{ base: 1, md: 2 }}>
        <TextInput label={t('form.project')} defaultValue={t('form.projectValue')} />
        <Select
          label={t('form.type')}
          placeholder={t('form.typePlaceholder')}
          data={TYPES.map((value) => ({ value, label: t(`types.${value}`) }))}
        />
        <TextInput
          label={t('form.depth')}
          defaultValue="2,,5"
          error={t('form.depthError')}
          // Numbers read left to right, or bidi reordering shows them backwards in Arabic.
          styles={{ input: { direction: 'ltr', textAlign } }}
        />
        <Textarea label={t('form.notes')} placeholder={t('form.notesPlaceholder')} />
      </SimpleGrid>
    </Section>
  );
}

function Register() {
  const { t } = useTranslation('design');
  const columns = ['number', 'type', 'customer', 'project', 'status', 'date'] as const;
  const label = (column: (typeof columns)[number]) => t(`table.${column}`);

  return (
    <Section title={t('table.heading')}>
      <Table
        className={classes.register}
        fz="md"
        stickyHeader
        stickyHeaderOffset={56}
        highlightOnHover
        horizontalSpacing="xs"
      >
        <Table.Thead>
          <Table.Tr>
            {columns.map((column) => (
              <Table.Th key={column} className={column === 'date' ? classes.end : undefined}>
                {label(column)}
              </Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {REPORTS.map((report) => (
            <Table.Tr key={report.number}>
              <Table.Td data-label={label('number')} className={`num ${classes.number ?? ''}`}>
                <bdi dir="ltr">{report.number}</bdi>
              </Table.Td>
              <Table.Td data-label={label('type')}>{t(`types.${report.type}`)}</Table.Td>
              <Table.Td data-label={label('customer')}>
                {t(`customers.${String(report.customer)}`)}
              </Table.Td>
              <Table.Td data-label={label('project')}>{t(`projects.${report.project}`)}</Table.Td>
              <Table.Td data-label={label('status')} className={classes.status}>
                <ReportStatusBadge status={report.status} />
              </Table.Td>
              <Table.Td data-label={label('date')} className={`num ${classes.end ?? ''}`}>
                <bdi dir="ltr">{formatDate(report.date)}</bdi>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Section>
  );
}

export function DesignPage() {
  const { t } = useTranslation('design');
  useViewFromUrl();

  return (
    <AppShellLayout title={t('title')} active="reports">
      <Stack gap="lg">
        <Register />
        <Section title={t('badges.heading')}>
          <Group>
            {STATUSES.map((status) => (
              <ReportStatusBadge key={status} status={status} />
            ))}
          </Group>
        </Section>
        <Buttons />
        <FormControls />
        <Section title={t('empty.heading')}>
          <Stack align="flex-start" gap="xs">
            <Title order={3} size="h4">
              {t('empty.title')}
            </Title>
            <Text c="dimmed">{t('empty.body')}</Text>
            <Button variant="default">{t('empty.action')}</Button>
          </Stack>
        </Section>
        <Section title={t('alert.heading')}>
          <Alert color="sand" title={t('alert.title')}>
            {t('alert.body')}
          </Alert>
        </Section>
        <Palette />
        <TypeScale />
      </Stack>
    </AppShellLayout>
  );
}
