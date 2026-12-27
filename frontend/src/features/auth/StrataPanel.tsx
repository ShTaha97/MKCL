import { useTranslation } from 'react-i18next';

import classes from '@/features/auth/LoginPage.module.css';

// Layer tops of a soil section, surface downwards: sand, clay, silt, rock.
const LAYERS = [
  ['sand', 'M0 40 C80 18 150 62 240 46 S390 16 480 38 S570 52 600 44 V420 H0 Z'],
  ['clay', 'M0 122 C90 142 170 92 270 112 S420 156 510 128 S580 108 600 114 V420 H0 Z'],
  ['silt', 'M0 214 C110 190 190 236 300 220 S450 182 600 212 V420 H0 Z'],
  ['rock', 'M0 300 L70 282 L150 310 L236 288 L330 318 L430 286 L520 306 L600 290 V420 H0 Z'],
] as const;

/** The brand side of the sign-in screen: the product's one bold element. */
export function StrataPanel() {
  const { t } = useTranslation();

  return (
    <header className={classes.brand}>
      <div className={classes.brandText}>
        <p className={classes.product}>{t('app.name')}</p>
        <p className={classes.company}>{t('auth.company')}</p>
        <p className={classes.tagline}>{t('auth.tagline')}</p>
      </div>
      <svg
        className={classes.strata}
        viewBox="0 0 600 420"
        preserveAspectRatio="none"
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <pattern id="strata-grains" width="14" height="14" patternUnits="userSpaceOnUse">
            <circle cx="3" cy="4" r="1.2" />
            <circle cx="10" cy="11" r="0.9" />
          </pattern>
          <pattern id="strata-dashes" width="26" height="14" patternUnits="userSpaceOnUse">
            <path d="M2 4h11M15 11h9" />
          </pattern>
        </defs>
        {LAYERS.map(([soil, outline]) => (
          <g key={soil} data-soil={soil}>
            <path className={classes.layer} d={outline} />
            <path
              className={classes.texture}
              d={outline}
              fill={`url(#${soil === 'clay' || soil === 'silt' ? 'strata-dashes' : 'strata-grains'})`}
            />
          </g>
        ))}
      </svg>
      {/* A borehole drilled through the section, marked every metre. */}
      <span className={classes.borehole} aria-hidden="true" />
    </header>
  );
}
