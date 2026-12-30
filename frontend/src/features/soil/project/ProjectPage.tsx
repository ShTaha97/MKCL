// One soil request: its facts, the 10-stage bar with the allowed moves, location, deed,
// plot, and its history (P6-T01..T03); from the driller's log on, the office panels:
// description, recommendations, settlement and the report (P7); once there are
// recommendations, the level-receipt requests (P8).
import { Button } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { SoilProjectDetail } from '@/api/generated/model';
import { useSoilProjectsRetrieve } from '@/api/generated/soil/soil';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { DetailHeader, Facts, RecordLink } from '@/features/master/Detail';
import { recordPath, useCan } from '@/features/master/shared';
import { ProjectReceipts } from '@/features/receipts/ProjectReceipts';
import { formatDate, formatNumber } from '@/i18n/format';

import { ProjectForm } from '../ProjectForm';
import { SOIL_ROUTES, useRefreshSoil } from '../shared';
import { StageBadge, TrialBadge } from '../StageBadge';
import { DescriptionPanel } from '../office/DescriptionPanel';
import { RecommendationsCard } from '../office/RecommendationsCard';
import { ReportPanel } from '../office/ReportPanel';
import { SettlementPanel } from '../office/SettlementPanel';
import { DeedPanel } from './DeedPanel';
import { HistoryPanel } from './HistoryPanel';
import { LocationPanel } from './LocationPanel';
import { PlotPanel } from './PlotPanel';
import { StagePanel } from './StagePanel';

function yes(value: boolean | undefined, t: (key: string) => string): string {
  return value ? t('soil.yes') : '';
}

function ProjectSheet({ project }: { project: SoilProjectDetail }) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshSoil();
  const [message, setMessage] = useState('');
  const [editing, setEditing] = useState(false);
  const label = (name: string) => t(`soil.form.${name}`);
  const changed = (text: string) => {
    setMessage(text);
    void refresh();
  };
  const money = can('lab.money.view');
  const stage = project.stage ?? 1;
  // The office panels, from the driller's log on.
  const office = stage >= 5;

  return (
    <div className={classes.sheet}>
      <DetailHeader
        title={project.customer_name}
        code={project.mg}
        archived={false}
        message={message}
        actions={
          can('lab.soil.register') && (
            <Button
              mih={44}
              variant="default"
              onClick={() => {
                setMessage('');
                setEditing(true);
              }}
            >
              {t('master.edit')}
            </Button>
          )
        }
      >
        <div className={classes.tags}>
          <StageBadge stage={project.stage ?? 1} delivered={Boolean(project.delivered_at)} />
          {project.is_trial && <TrialBadge />}
          {project.is_big && <span className={classes.muted}>{t('soil.form.is_big')}</span>}
        </div>
        <Facts
          items={[
            {
              label: t('soil.list.customer'),
              value: (
                <RecordLink to={recordPath('customers', project.customer)}>
                  {project.customer_name}
                </RecordLink>
              ),
            },
            { label: label('customerMobile'), value: project.customer_mobile, ltr: true },
            {
              label: t('soil.project.masterProject'),
              value: project.project ? (
                <RecordLink to={recordPath('projects', project.project)}>
                  {t('soil.project.openMaster')}
                </RecordLink>
              ) : (
                ''
              ),
            },
            { label: t('soil.project.city'), value: project.city },
            { label: label('district'), value: project.district },
            { label: label('plan'), value: project.plan, ltr: true },
            { label: label('plot_number'), value: project.plot_number, ltr: true },
            {
              label: label('boreholes'),
              value: project.boreholes ? formatNumber(project.boreholes) : '',
              ltr: true,
            },
            { label: label('borehole_plan'), value: project.borehole_plan },
            { label: label('building_type'), value: project.building_type },
            { label: label('floors'), value: project.floors },
            {
              label: label('party_type'),
              value: t(`soil.parties.${project.party_type ?? 'client'}`),
            },
            { label: label('party_name'), value: project.party_name },
            {
              label: label('priority'),
              value: t(`soil.priorities.${project.priority ?? 'normal'}`),
            },
            ...(money
              ? [
                  { label: label('price'), value: project.price ?? '', ltr: true },
                  {
                    label: label('pay_status'),
                    value: project.pay_status ? t(`soil.pay.${project.pay_status}`) : '',
                  },
                  { label: label('pay_exception'), value: project.pay_exception },
                ]
              : []),
            { label: label('client_attends'), value: yes(project.client_attends, t) },
            { label: label('consultant_attends'), value: yes(project.consultant_attends, t) },
            { label: label('bentonite'), value: yes(project.bentonite, t) },
            { label: label('notes'), value: project.notes },
            {
              label: t('soil.project.opened'),
              value: project.created_at ? formatDate(new Date(project.created_at)) : '',
              ltr: true,
            },
          ]}
        />
      </DetailHeader>
      <StagePanel project={project} onChanged={changed} />
      {office && project.has_log && <DescriptionPanel project={project} onChanged={changed} />}
      {project.recommendations && (
        <RecommendationsCard project={project} recs={project.recommendations} onChanged={changed} />
      )}
      {project.recommendations && <ProjectReceipts mg={project.mg} />}
      {office && project.recommendations && (
        <SettlementPanel project={project} onChanged={changed} />
      )}
      {office && (project.report !== null || stage === 6) && (
        <ReportPanel project={project} onChanged={changed} />
      )}
      <LocationPanel project={project} onChanged={changed} />
      <DeedPanel project={project} onChanged={changed} />
      <PlotPanel project={project} onChanged={changed} />
      <HistoryPanel project={project} />
      {editing && (
        <ProjectForm
          project={project}
          onClose={() => setEditing(false)}
          onDone={() => setMessage(t('master.saved'))}
        />
      )}
    </div>
  );
}

export function ProjectPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useSoilProjectsRetrieve(id);

  return (
    <div className={classes.page}>
      <Link to={SOIL_ROUTES.projects} className={classes.link}>
        {t('soil.project.back')}
      </Link>
      {data ? <ProjectSheet key={data.id} project={data} /> : <QueryPending error={error} />}
    </div>
  );
}
