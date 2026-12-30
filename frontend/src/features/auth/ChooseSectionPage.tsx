// Which part of the system to work in (D-068).
import { Title, UnstyledButton } from '@mantine/core';
import { IconFlask2, IconQrcode } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Navigate, useLocation, useNavigate } from 'react-router';

import classes from '@/features/auth/ChooseSectionPage.module.css';
import { GateFrame } from '@/features/auth/GateFrame';
import {
  afterChoosing,
  allowedSections,
  storeSection,
  type Section,
} from '@/features/auth/section';
import { useCurrentUser } from '@/features/auth/session';

const ICONS = { barcode: IconQrcode, lab: IconFlask2 };

export function ChooseSectionPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const state = useLocation().state as { from?: unknown } | null;
  const { data: user } = useCurrentUser();

  if (!user) return null;
  const sections = allowedSections(user);
  if (sections.length < 2) return <Navigate to="/" replace />;

  const choose = (section: Section) => {
    storeSection(section);
    // A deep link opened before choosing (GuardedLayout) is where the person meant to go.
    void navigate(afterChoosing(section, state?.from));
  };

  return (
    <GateFrame>
      <Title order={1} size="h3" mb="md">
        {t('sections.heading')}
      </Title>
      <div className={classes.options}>
        {sections.map((section) => {
          const Icon = ICONS[section];
          return (
            <UnstyledButton
              key={section}
              className={classes.option}
              onClick={() => {
                choose(section);
              }}
            >
              <Icon size={28} stroke={1.6} aria-hidden="true" />
              <span>
                <span className={classes.name}>{t(`sections.${section}.name`)}</span>
                <span className={classes.description}>{t(`sections.${section}.description`)}</span>
              </span>
            </UnstyledButton>
          );
        })}
      </div>
    </GateFrame>
  );
}
