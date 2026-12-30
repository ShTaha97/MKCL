// P6-T05: one borehole in the driller's log — GPS, groundwater, layers and SPT readings.
import { fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { setLanguage } from '@/i18n';
import { renderApp } from '@/test/render';

import { BoreholeEditor } from './field/BoreholeEditor';
import { emptyBorehole, emptySpt, type BoreholeDraft } from './field/logDraft';

let latest: BoreholeDraft;

function Harness({ start, disabled = false }: { start: BoreholeDraft; disabled?: boolean }) {
  const [hole, setHole] = useState(start);
  return (
    <BoreholeEditor
      hole={hole}
      saved={{ easting: 561930, northing: 2706090 } as never}
      disabled={disabled}
      onChange={(next) => {
        latest = next;
        setHole(next);
      }}
    />
  );
}

function fieldIn(group: HTMLElement, name: string) {
  return within(group).getByRole('textbox', { name });
}

beforeEach(async () => {
  await setLanguage('en');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

describe('borehole editor', () => {
  it('fills the location from the GPS and shows the accuracy and UTM', async () => {
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 24.123456789, longitude: 39.5, accuracy: 4.26 } } as never),
    );
    vi.stubGlobal('navigator', { geolocation: { getCurrentPosition } });
    renderApp(<Harness start={emptyBorehole('B1')} />);
    expect(screen.getByText('E 561930 · N 2706090')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Use my location: B1' }));
    expect(screen.getByRole('textbox', { name: 'Latitude' })).toHaveValue('24.1234568');
    expect(screen.getByText('Accuracy ±4.3 m')).toBeInTheDocument();
    expect(latest.gps_source).toBe('gps');

    fireEvent.change(screen.getByRole('textbox', { name: 'Longitude' }), {
      target: { value: '39.6' },
    });
    expect(latest).toMatchObject({ lng: '39.6', gps_source: 'manual' });
  });

  it('says so when the location fails or the device has no GPS', async () => {
    vi.stubGlobal('navigator', {
      geolocation: { getCurrentPosition: (_: unknown, fail: () => void) => fail() },
    });
    const { unmount } = renderApp(<Harness start={emptyBorehole('B1')} />);
    await userEvent.click(screen.getByRole('button', { name: 'Use my location: B1' }));
    expect(screen.getByText(/Could not find the location/)).toBeInTheDocument();
    unmount();

    vi.stubGlobal('navigator', {});
    renderApp(<Harness start={emptyBorehole('B2')} />);
    await userEvent.click(screen.getByRole('button', { name: 'Use my location: B2' }));
    expect(screen.getByText('This device cannot find its location.')).toBeInTheDocument();
  });

  it('records groundwater, layers and their removal', async () => {
    renderApp(<Harness start={emptyBorehole('B1')} />);
    fireEvent.change(screen.getByRole('textbox', { name: 'Groundwater level (m)' }), {
      target: { value: '3.2' },
    });
    fireEvent.change(screen.getByRole('textbox', { name: 'Borehole level' }), {
      target: { value: '+0.4' },
    });
    fireEvent.change(screen.getByRole('textbox', { name: 'Why drilled outside the plot' }), {
      target: { value: 'سور' },
    });
    await userEvent.click(
      screen.getByRole('checkbox', { name: 'Measure the water again tomorrow' }),
    );
    expect(latest).toMatchObject({
      water_depth: '3.2',
      ground_level: '+0.4',
      outside_reason: 'سور',
      water_remeasure: true,
    });

    const first = screen.getByRole('group', { name: 'B1 — layer 1' });
    fireEvent.change(fieldIn(first, 'To (m)'), { target: { value: '2' } });
    for (const [label, value] of [
      ['Stones / boulders', 'قليل'],
      ['Percent %', '10'],
      ['RQD (every 1.5 m)', '40'],
      ['Core recovery', '80'],
      ['Description / note', 'ok'],
    ] as const) {
      fireEvent.change(fieldIn(first, label), { target: { value } });
    }
    for (const label of ['Soil type', 'Colour', 'Moisture']) {
      fireEvent.change(within(first).getByRole('combobox', { name: label }), {
        target: { value: 'طين' },
      });
    }
    expect(latest.layers[0]).toMatchObject({
      depth_to: '2',
      soil_type: 'طين',
      colour: 'طين',
      moisture: 'طين',
      boulders: 'قليل',
      boulders_percent: '10',
      rqd: '40',
      core_recovery: '80',
      note: 'ok',
    });

    await userEvent.click(screen.getByRole('button', { name: 'Add a layer in B1' }));
    const second = screen.getByRole('group', { name: 'B1 — layer 2' });
    expect(fieldIn(second, 'From (m)')).toHaveValue('2');
    fireEvent.change(fieldIn(second, 'From (m)'), { target: { value: '2.5' } });
    expect(latest.layers[1]?.depth_from).toBe('2.5');
    await userEvent.click(screen.getByRole('button', { name: 'Remove B1 layer 1' }));
    expect(latest.layers).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Remove B1 layer 1' })).not.toBeInTheDocument();
  });

  it('adds SPT readings with N and the reasons a reading was skipped', async () => {
    renderApp(<Harness start={{ ...emptyBorehole('B1'), spt: [emptySpt('1.5')] }} />);
    const reading = screen.getByRole('group', { name: 'B1 — SPT 1' });
    fireEvent.change(fieldIn(reading, 'To (m)'), { target: { value: '1.95' } });
    for (const [label, value] of [
      ['N1', '5'],
      ['N2', '7'],
      ['N3', '9'],
    ] as const) {
      fireEvent.change(fieldIn(reading, label), { target: { value } });
    }
    expect(within(reading).getByText('N = 16')).toBeInTheDocument();

    await userEvent.click(within(reading).getByRole('combobox', { name: 'Not done because' }));
    await userEvent.click(await screen.findByRole('option', { name: 'Refusal' }));
    fireEvent.change(fieldIn(reading, 'Blows'), { target: { value: '50' } });
    fireEvent.change(fieldIn(reading, 'cm'), { target: { value: '8' } });
    expect(latest.spt[0]).toMatchObject({ skip: 'ref', skip_blows: '50', skip_cm: '8' });

    await userEvent.click(within(reading).getByRole('combobox', { name: 'Not done because' }));
    await userEvent.click(await screen.findByRole('option', { name: 'Other reason' }));
    fireEvent.change(fieldIn(reading, 'Reason'), { target: { value: 'ماء' } });
    expect(latest.spt[0]).toMatchObject({ skip: 'oth', skip_text: 'ماء' });

    fireEvent.change(fieldIn(reading, 'From (m)'), { target: { value: '1.6' } });
    await userEvent.click(screen.getByRole('button', { name: 'Add an SPT reading in B1' }));
    expect(latest.spt).toHaveLength(2);
    expect(latest.spt[1]?.depth_from).toBe('3.1');
    await userEvent.click(screen.getByRole('button', { name: 'Remove B1 SPT 1' }));
    expect(latest.spt).toHaveLength(1);
  });

  it('locks every input when the log is read only', () => {
    renderApp(<Harness start={emptyBorehole('B1')} disabled />);
    expect(screen.getByRole('button', { name: 'Use my location: B1' })).toBeDisabled();
    expect(screen.getByRole('textbox', { name: 'Latitude' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Add a layer in B1' })).toBeDisabled();
  });
});
