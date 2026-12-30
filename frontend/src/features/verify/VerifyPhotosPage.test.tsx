// P4-T01 / D-115: the verification-page photos admin.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Photo } from '@/api/generated/model';
import {
  VERIFY_NAV_ITEM,
  VERIFY_PHOTOS_PATH,
  VERIFY_PHOTOS_PERMISSION,
  verifyRoutes,
} from '@/features/verify/routes';
import { verifyStrings } from '@/features/verify/strings';
import { VerifyPhotosPage } from '@/features/verify/VerifyPhotosPage';
import { setLanguage } from '@/i18n';
import { FakeApi, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

vi.setConfig({ testTimeout: 20_000 });

const BASE = '/api/v1/verify/photos/';
const UPLOAD_ID = '0b6f2d9e-1111-4222-8333-944455556666';

function photo(id: number, overrides: Partial<Photo> = {}): Photo {
  return {
    id,
    alt: '',
    position: id,
    is_active: true,
    name: `lab${String(id)}.png`,
    size: 100,
    url: `${BASE}${String(id)}/image/`,
    ...overrides,
  };
}

let api: FakeApi;
let photos: Photo[];

beforeEach(() => {
  photos = [photo(1, { alt: 'مبنى الشركة' }), photo(2, { is_active: false })];
  api = new FakeApi();
  api.on(`GET ${BASE}`, () => json(200, photos));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

function rows(): HTMLElement[] {
  return within(screen.getByRole('list')).getAllByRole('listitem');
}

function at<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) throw new Error(`No item ${String(index)}`);
  return item;
}

/** The photo rows once they are on screen. */
async function shownRows(): Promise<HTMLElement[]> {
  return waitFor(() => rows());
}

function fileInput(): HTMLInputElement {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error('No file input');
  return input;
}

describe('verification photos', () => {
  it('lists the photos in order with their state', async () => {
    renderApp(<VerifyPhotosPage />);

    expect(await screen.findByRole('heading', { name: 'صور صفحة التحقق' })).toBeInTheDocument();
    const shown = await shownRows();
    const first = at(shown, 0);
    const second = at(shown, 1);
    expect(first).toHaveAccessibleName('الصورة 1');
    expect(within(first).getByRole('img', { name: 'مبنى الشركة' })).toHaveAttribute(
      'src',
      `${BASE}1/image/`,
    );
    expect(within(first).getByRole('switch', { name: 'ظاهرة في الصفحة' })).toBeChecked();
    expect(within(second).getByRole('switch', { name: 'ظاهرة في الصفحة' })).not.toBeChecked();
    expect(within(first).getByRole('button', { name: 'نقل الصورة 1 إلى الأعلى' })).toBeDisabled();
    expect(within(second).getByRole('button', { name: 'نقل الصورة 2 إلى الأسفل' })).toBeDisabled();
  });

  it('says so when there are no photos', async () => {
    photos = [];
    renderApp(<VerifyPhotosPage />);

    expect(await screen.findByText('لا توجد صور بعد.')).toBeInTheDocument();
  });

  it('uploads an image and adds it', async () => {
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: UPLOAD_ID, part_size: 4096, part_count: 1, expires_at: '' }),
    );
    api.on(`PUT /api/v1/uploads/${UPLOAD_ID}/parts/0/`, () => json(200, { received: 1 }));
    api.on(`POST /api/v1/uploads/${UPLOAD_ID}/complete/`, () =>
      json(201, { file: { id: 'f-9', name: 'lab.png', size: 4, kind: 'image' } }),
    );
    api.on(`POST ${BASE}`, () => {
      photos = [...photos, photo(3)];
      return json(201, photo(3));
    });
    renderApp(<VerifyPhotosPage />);
    await waitFor(() => rows());

    const u = userEvent.setup({ applyAccept: false });
    await u.upload(fileInput(), new File(['\u0089PNG'], 'lab.png', { type: 'image/png' }));

    expect(await screen.findByText('أُضيفت الصورة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/uploads/')[0]?.body).toMatchObject({ kind: 'image' });
    expect(api.called(`POST ${BASE}`)[0]?.body).toEqual({ file: 'f-9' });
    await waitFor(() => expect(rows()).toHaveLength(3));
  });

  it('explains a file that is not an image', async () => {
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: UPLOAD_ID, part_size: 4096, part_count: 1, expires_at: '' }),
    );
    api.on(`PUT /api/v1/uploads/${UPLOAD_ID}/parts/0/`, () => json(200, { received: 1 }));
    api.on(`POST /api/v1/uploads/${UPLOAD_ID}/complete/`, () =>
      json(422, { code: 'upload_bad_type', detail: '' }),
    );
    renderApp(<VerifyPhotosPage />);
    await waitFor(() => rows());

    const u = userEvent.setup({ applyAccept: false });
    await u.upload(fileInput(), new File(['text'], 'note.png', { type: 'image/png' }));

    expect(
      await screen.findByText('الملف ليس صورة PNG أو JPEG أو WebP صحيحة. اختر صورة أخرى.'),
    ).toBeInTheDocument();
  });

  it('saves a description and shows or hides a photo', async () => {
    api.on(`PATCH ${BASE}2/`, (call) => {
      photos = [at(photos, 0), { ...at(photos, 1), ...(call.body as Partial<Photo>) }];
      return json(200, photos[1]);
    });
    renderApp(<VerifyPhotosPage />);
    const second = at(await shownRows(), 1);
    const u = userEvent.setup();

    await u.type(within(second).getByRole('textbox', { name: /وصف الصورة/ }), 'المختبر');
    await u.click(within(second).getByRole('button', { name: 'حفظ الوصف' }));
    await waitFor(() => expect(api.called(`PATCH ${BASE}2/`)[0]?.body).toEqual({ alt: 'المختبر' }));
    expect(await screen.findByText('حُفظ التغيير.')).toBeInTheDocument();

    await u.click(within(at(rows(), 1)).getByRole('switch', { name: 'ظاهرة في الصفحة' }));
    await waitFor(() =>
      expect(api.called(`PATCH ${BASE}2/`)[1]?.body).toEqual({ is_active: true }),
    );
  });

  it('moves a photo and sends the whole order', async () => {
    api.on(`POST ${BASE}order/`, () => {
      photos = [at(photos, 1), at(photos, 0)];
      return json(200, photos);
    });
    renderApp(<VerifyPhotosPage />);
    const first = at(await shownRows(), 0);

    await userEvent
      .setup()
      .click(within(first).getByRole('button', { name: 'نقل الصورة 1 إلى الأسفل' }));

    await waitFor(() => expect(api.called(`POST ${BASE}order/`)[0]?.body).toEqual({ ids: [2, 1] }));
    await waitFor(() =>
      expect(within(at(rows(), 1)).getByRole('img', { name: 'مبنى الشركة' })).toBeInTheDocument(),
    );
  });

  it('explains an order that no longer matches', async () => {
    api.on(`POST ${BASE}order/`, () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: { ids: [{ code: 'order_mismatch', message: '' }] },
      }),
    );
    renderApp(<VerifyPhotosPage />);
    const first = at(await shownRows(), 0);

    await userEvent
      .setup()
      .click(within(first).getByRole('button', { name: 'نقل الصورة 1 إلى الأسفل' }));

    expect(
      await screen.findByText('تغيّرت قائمة الصور. حدّث الصفحة وأعد الترتيب.'),
    ).toBeInTheDocument();
  });

  it('deletes a photo after confirming', async () => {
    api.on(`DELETE ${BASE}1/`, () => {
      photos = [at(photos, 1)];
      return json(204);
    });
    renderApp(<VerifyPhotosPage />);
    const first = at(await shownRows(), 0);
    const u = userEvent.setup();

    await u.click(within(first).getByRole('button', { name: 'حذف' }));
    const dialog = await screen.findByRole('dialog', { name: 'حذف الصورة' });
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));

    expect(await screen.findByText('حُذفت الصورة.')).toBeInTheDocument();
    expect(api.called(`DELETE ${BASE}1/`)).toHaveLength(1);
    await waitFor(() => expect(rows()).toHaveLength(1));
  });

  it('speaks English too', async () => {
    await setLanguage('en');
    renderApp(<VerifyPhotosPage />);

    expect(
      await screen.findByRole('heading', { name: 'Verification page photos' }),
    ).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Move photo 1 down' })).toBeEnabled();
  });
});

describe('verify wiring', () => {
  it('exports the route and the menu item behind the photos permission', () => {
    expect(verifyRoutes.map((route) => route.path)).toEqual([VERIFY_PHOTOS_PATH]);
    expect(VERIFY_NAV_ITEM).toMatchObject({
      to: '/barcode/verify-photos',
      label: 'nav.verifyPhotos',
      permission: VERIFY_PHOTOS_PERMISSION,
    });
    expect(VERIFY_PHOTOS_PERMISSION).toBe('barcode.verify_photos.manage');
  });

  it('has every text in both languages', () => {
    const keys = (value: object, prefix = ''): string[] =>
      Object.entries(value).flatMap(([key, item]) =>
        typeof item === 'object' && item !== null
          ? keys(item as object, `${prefix}${key}.`)
          : [`${prefix}${key}`],
      );
    expect(keys(verifyStrings.en).sort()).toEqual(keys(verifyStrings.ar).sort());
  });
});
