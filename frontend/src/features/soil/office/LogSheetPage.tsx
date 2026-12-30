// «SOIL BOREHOLES FORM IN SITE» (boreLog, D-139 #1): the borehole log as an A4 page the
// browser prints. Page 1: the project table, each borehole's layers and SPT, the UTM 37N
// table, the site photos and the signature lines. Page 2: the descriptions and the
// recommendations. The form's labels are bilingual, as on the old sheet, in either language.
import { Button, Group } from '@mantine/core';
import { IconPrinter } from '@tabler/icons-react';
import { Fragment, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { SoilDescribedBorehole, SoilLogSheet } from '@/api/generated/model';
import { useSoilLogSheet } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import { projectPath } from '../shared';
import classes from './logSheet.module.css';

/** The sheet's fixed bilingual labels (Arabic / English), as printed on the old form. */
const L = {
  title: ['نموذج الجسات في الموقع', 'SOIL BOREHOLES FORM IN SITE'],
  page2: ['وصف الطبقات والتوصيات', 'SOIL DESCRIPTION AND RECOMMENDATIONS'],
  project: ['رقم المشروع', 'Project No.'],
  date: ['تاريخ التنفيذ', 'Site date'],
  client: ['العميل', 'Client'],
  office: ['المكتب الهندسي', 'Consultant'],
  party: ['المالك / الجهة', 'Owner'],
  building: ['نوع المبنى', 'Building type'],
  floors: ['عدد الأدوار', 'Floors'],
  city: ['المدينة', 'City'],
  district: ['الحي', 'District'],
  plan: ['المخطط', 'Plan'],
  plot: ['القطعة', 'Plot'],
  holes: ['عدد الجسات', 'Boreholes'],
  driller: ['الحفار', 'Driller'],
  ground: ['منسوب الأرض', 'Ground level'],
  notes: ['ملاحظات', 'Notes'],
  borehole: ['الجسة', 'Borehole'],
  depth: ['العمق (م)', 'Depth (m)'],
  type: ['نوع التربة', 'Soil type'],
  colour: ['اللون', 'Colour'],
  spt: ['اختبار الاختراق', 'SPT'],
  blows: ['الضربات', 'Blows'],
  water: ['المياه (م)', 'Water (m)'],
  utm: ['الإحداثيات UTM — المنطقة 37 شمال', 'UTM coordinates — Zone 37N'],
  lat: ['خط العرض', 'Latitude'],
  lng: ['خط الطول', 'Longitude'],
  easting: ['الشرقي', 'Easting'],
  northing: ['الشمالي', 'Northing'],
  photos: ['صور الموقع', 'Site photos'],
  N: ['الشمال', 'North'],
  S: ['الجنوب', 'South'],
  E: ['الشرق', 'East'],
  W: ['الغرب', 'West'],
  sign: ['التوقيع', 'Signature'],
  engineer: ['المهندس', 'Engineer'],
  reviewer: ['المراجع', 'Reviewer'],
  description: ['الوصف', 'Description'],
  recs: ['التوصيات', 'Recommendations'],
  trial: ['تجريبي — ليس نموذجًا رسميًا', 'TRIAL — not an official form'],
} as const;

const SIDES = ['N', 'S', 'E', 'W'] as const;

/** A site photo's direction; null for a borehole photo. */
function sideOf(slot: string): (typeof SIDES)[number] | null {
  return SIDES.find((side) => side === slot) ?? null;
}

function Both({ name }: { name: keyof typeof L }) {
  const [ar, en] = L[name];
  return (
    <>
      <span lang="ar" dir="rtl">
        {ar}
      </span>
      <span className={classes.en} lang="en" dir="ltr">
        {en}
      </span>
    </>
  );
}

function Row({ name, children }: { name: keyof typeof L; children: ReactNode }) {
  return (
    <tr>
      <th scope="row">
        <Both name={name} />
      </th>
      <td>{children}</td>
    </tr>
  );
}

function Ltr({ children }: { children: ReactNode }) {
  return <bdi dir="ltr">{children}</bdi>;
}

function HoleLog({ hole }: { hole: SoilDescribedBorehole }) {
  return (
    <div className={classes.hole}>
      <h3 className={classes.holeName}>
        <Both name="borehole" /> <Ltr>{hole.name}</Ltr>
      </h3>
      <table className={classes.table}>
        <thead>
          <tr>
            <th>
              <Both name="depth" />
            </th>
            <th>
              <Both name="type" />
            </th>
            <th>
              <Both name="colour" />
            </th>
          </tr>
        </thead>
        <tbody>
          {hole.layers.map((layer) => (
            <tr key={layer.position}>
              <td className="num">
                <Ltr>
                  {layer.depth_from}–{layer.depth_to ?? 'End'}
                </Ltr>
              </td>
              <td>{layer.soil_type}</td>
              <td>{layer.colour}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {hole.spt.length > 0 && (
        <table className={classes.table}>
          <thead>
            <tr>
              <th>
                <Both name="depth" />
              </th>
              <th>
                <Both name="blows" />
              </th>
              <th>N</th>
            </tr>
          </thead>
          <tbody>
            {hole.spt.map((reading) => (
              <tr key={reading.depth_from}>
                <td className="num">
                  <Ltr>
                    {reading.depth_from}–{reading.depth_to ?? ''}
                  </Ltr>
                </td>
                <td className="num">
                  <Ltr>
                    {reading.skip_text ||
                      [reading.n1, reading.n2, reading.n3]
                        .map((n) => (n === null || n === undefined ? '-' : String(n)))
                        .join(' / ')}
                  </Ltr>
                </td>
                <td className="num">{reading.n ?? (reading.skip ? 'R' : '')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className={classes.small}>
        <Both name="water" />: <Ltr>{hole.water_depth || '—'}</Ltr>
      </p>
    </div>
  );
}

function Sheet({ sheet }: { sheet: SoilLogSheet }) {
  const { project, log, recommendations } = sheet;
  const holes = log.boreholes;

  return (
    <div className={classes.sheet}>
      <section className={classes.page} aria-label={L.title[1]}>
        <header className={classes.header}>
          <h1 className={classes.title}>
            <span className={classes.en}>{L.title[1]}</span>
            <span>{L.title[0]}</span>
          </h1>
          <p className={classes.mg}>
            <Ltr>{project.mg}</Ltr>
          </p>
          {project.is_trial && (
            <p className={classes.trial}>
              <Both name="trial" />
            </p>
          )}
        </header>
        <table className={classes.facts}>
          <tbody>
            <Row name="project">
              <Ltr>{project.mg}</Ltr>
            </Row>
            <Row name="date">
              <Ltr>{sheet.site_date ?? ''}</Ltr>
            </Row>
            <Row name="client">{project.customer_name}</Row>
            <Row name="office">{project.office_name}</Row>
            <Row name="party">{project.party_name}</Row>
            <Row name="building">{project.building_type}</Row>
            <Row name="floors">{project.floors}</Row>
            <Row name="city">{project.city}</Row>
            <Row name="district">{project.district}</Row>
            <Row name="plan">
              <Ltr>{project.plan}</Ltr>
            </Row>
            <Row name="plot">
              <Ltr>{project.plot_number}</Ltr>
            </Row>
            <Row name="holes">
              <Ltr>{holes.length}</Ltr>
            </Row>
            <Row name="driller">{sheet.driller_name}</Row>
            <Row name="ground">{log.ground_level}</Row>
            {log.notes && <Row name="notes">{log.notes}</Row>}
          </tbody>
        </table>
        <div className={classes.holes}>
          {holes.map((hole) => (
            <HoleLog key={hole.name} hole={hole} />
          ))}
        </div>
        <h2 className={classes.subtitle}>
          <Both name="utm" />
        </h2>
        <table className={classes.table}>
          <thead>
            <tr>
              <th>
                <Both name="borehole" />
              </th>
              <th>
                <Both name="lat" />
              </th>
              <th>
                <Both name="lng" />
              </th>
              <th>
                <Both name="easting" />
              </th>
              <th>
                <Both name="northing" />
              </th>
            </tr>
          </thead>
          <tbody>
            {holes.map((hole) => (
              <tr key={hole.name}>
                <td>
                  <Ltr>{hole.name}</Ltr>
                </td>
                <td className="num">
                  <Ltr>{hole.lat ?? ''}</Ltr>
                </td>
                <td className="num">
                  <Ltr>{hole.lng ?? ''}</Ltr>
                </td>
                <td className="num">
                  <Ltr>{hole.easting ?? ''}</Ltr>
                </td>
                <td className="num">
                  <Ltr>{hole.northing ?? ''}</Ltr>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {sheet.photos.length > 0 && (
          <>
            <h2 className={classes.subtitle}>
              <Both name="photos" />
            </h2>
            <div className={classes.photos}>
              {sheet.photos.map((photo) => {
                // The server orders them N, S, E, W, then by borehole.
                const side = sideOf(photo.slot);
                return (
                  <figure key={photo.id} className={classes.photo}>
                    <img src={photo.url} alt={side ? L[side].join(' — ') : photo.borehole_name} />
                    <figcaption>
                      {side ? <Both name={side} /> : <Ltr>{photo.borehole_name}</Ltr>}
                    </figcaption>
                  </figure>
                );
              })}
            </div>
          </>
        )}
        <div className={classes.signatures}>
          {(['driller', 'engineer', 'reviewer'] as const).map((who) => (
            <div key={who} className={classes.signature}>
              <Both name={who} />
              <span className={classes.signLine}>
                <Both name="sign" />
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className={classes.page} aria-label={L.page2[1]}>
        <header className={classes.header}>
          <h1 className={classes.title}>
            <span className={classes.en}>{L.page2[1]}</span>
            <span>{L.page2[0]}</span>
          </h1>
          <p className={classes.mg}>
            <Ltr>{project.mg}</Ltr>
          </p>
        </header>
        <table className={classes.table}>
          <thead>
            <tr>
              <th>
                <Both name="borehole" />
              </th>
              <th>
                <Both name="depth" />
              </th>
              <th>
                <Both name="type" />
              </th>
              <th>
                <Both name="description" />
              </th>
            </tr>
          </thead>
          <tbody>
            {holes.map((hole) => (
              <Fragment key={hole.name}>
                {hole.layers.map((layer, index) => (
                  <tr key={layer.position}>
                    {index === 0 && (
                      <td rowSpan={hole.layers.length}>
                        <Ltr>{hole.name}</Ltr>
                      </td>
                    )}
                    <td className="num">
                      <Ltr>
                        {layer.depth_from}–{layer.depth_to ?? 'End'}
                      </Ltr>
                    </td>
                    <td>{layer.soil_type}</td>
                    <td lang="en" dir="ltr">
                      {layer.english}
                    </td>
                  </tr>
                ))}
              </Fragment>
            ))}
          </tbody>
        </table>
        <h2 className={classes.subtitle}>
          <Both name="recs" />
        </h2>
        {recommendations ? (
          <p className={classes.recs}>{recommendations.summary}</p>
        ) : (
          <p className={classes.small}>—</p>
        )}
        <div className={classes.signatures}>
          {(['engineer', 'reviewer'] as const).map((who) => (
            <div key={who} className={classes.signature}>
              <Both name={who} />
              <span className={classes.signLine}>
                <Both name="sign" />
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

export function LogSheetPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useSoilLogSheet(id);

  return (
    <div className={adminClasses.page}>
      <Group className={classes.noPrint} justify="space-between">
        <Link to={projectPath(id)} className={adminClasses.link}>
          {t('soil.sheet.back')}
        </Link>
        <Button
          mih={44}
          leftSection={<IconPrinter size={18} />}
          disabled={!data}
          onClick={() => window.print()}
        >
          {t('soil.sheet.print')}
        </Button>
      </Group>
      {data ? <Sheet sheet={data} /> : <QueryPending error={error} />}
    </div>
  );
}
