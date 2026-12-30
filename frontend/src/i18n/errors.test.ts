// P1-T09: every API error code has Arabic and English text (written first, by Opus).
// `@/i18n/errors` exports ERROR_CODES (every code the backend can send, see
// DECISIONS D-040..D-065), errorMessage(error) for the main message and
// fieldErrors(error) for per-field messages. The spec's Arabic wording is kept
// exactly where the spec gives one (§2.4, §5.2).
import { afterEach, describe, expect, it } from 'vitest';

import { ApiError } from '@/api/http';
import i18n, { setLanguage } from '@/i18n';
import { ERROR_CODES, errorMessage, fieldErrors } from '@/i18n/errors';

afterEach(async () => {
  await setLanguage('ar');
});

const BACKEND_CODES = [
  'invalid',
  'invalid_credentials',
  'throttled',
  'not_authenticated',
  'permission_denied',
  'password_change_required',
  'csrf_failed',
  'request_refused',
  'request_too_large',
  'not_found',
  'server_error',
  'wrong_password',
  'password_unchanged',
  'password_too_short',
  'password_too_long',
  'password_too_common',
  'password_entirely_numeric',
  'password_too_similar',
  'upload_out_of_order',
  'upload_part_mismatch',
  'upload_part_size',
  'upload_expired',
  'upload_incomplete',
  'upload_bad_type',
  'too_many_uploads',
  'file_too_large',
  'permission_not_held',
  'superuser_protected',
  'role_seeded',
  'role_in_use',
  'unknown_permission',
  'unique',
  'required',
  'blank',
  // P3 barcode (apps/barcode/services.py, views.py).
  'edit_denied',
  'people_denied',
  'upload_denied',
  'reupload_denied',
  'send_denied',
  'reject_denied',
  'final_denied',
  'restamp_denied',
  'delete_denied',
  'version_delete_denied',
  'versions_denied',
  'version_not_found',
  'file_not_found',
  'version_live',
  'pdf_encrypted',
  'pdf_unreadable',
  'stamp_caption_invalid',
  'stamp_failed',
  'invalid_number',
  'number_taken',
  'not_member',
  'file_not_usable',
  'reason_required',
  'invalid_code',
  // Concrete pours (P11).
  'pour_wrong_state',
  'pour_photo_missing',
  'pour_cylinders_missing',
  'pour_person_invalid',
  'pour_count_invalid',
  'pour_checks_missing',
  'pour_reason_required',
  'age_unknown',
  'age_not_due',
  'age_not_extracted',
  'age_not_crushed',
  'results_locked',
  'report_wrong_status',
  // Lab samples (P9).
  'sample_wrong_state',
  'sample_not_received',
  'sample_photos_missing',
  'sample_tests_required',
  'sample_not_tester',
  'sample_test_exists',
  // apps/accounts.
  'not_for_self',
  // AI assistant (apps/ai).
  'ai_bad_file',
  'ai_key_invalid',
  'ai_model_unknown',
  'ai_no_answer',
  'ai_not_configured',
  'ai_rate_limited',
  'ai_timeout',
  'ai_unavailable',
  // Compaction (P10, apps/compaction).
  'compaction_not_yours',
  'compaction_photo_limit',
  'compaction_unpaid',
  'compaction_wrong_state',
  // apps/core.
  'confirm_word',
  'invalid_client_uuid',
  // apps/lab.
  'already_closed',
  'inbox_not_open',
  'task_not_yours',
  // apps/master.
  'archived',
  'in_use',
  'outside_ksa',
  // Level receipts (P8, apps/receipts).
  'no_mismatch',
  'receipt_approved',
  'receipt_not_yours',
  'receipt_wrong_state',
  'recheck_not_allowed',
  'recommendations_missing',
  'summary_unconfirmed',
  // apps/settlement.
  'header_not_english',
  'inputs_incomplete',
  'no_workbook',
  // apps/soil.
  'already_delivered',
  'already_scheduled',
  'calculation_required',
  'checklist_incomplete',
  'deed_missing',
  'description_incomplete',
  'dispatch_empty',
  'dispatch_not_approved',
  'dispatch_plots_unapproved',
  'log_not_open',
  'log_not_reviewable',
  'not_on_hold',
  'not_samples_hold',
  'not_schedulable',
  'payment_required',
  'plot_missing',
  'recommendations_frozen',
  'report_missing',
  'report_not_issued',
  'report_not_writer',
  'rig_off',
  'rock_file_required',
  'samples_pending',
  'stage_changed',
  'stage_not_allowed',
  'stage_transition_invalid',
  'stage_transition_not_manual',
  'stop_not_on_board',
  'stop_not_waiting',
  'stop_visited',
];

describe('error texts', () => {
  it('covers every code the backend sends', () => {
    expect([...ERROR_CODES].sort()).toEqual(expect.arrayContaining([...BACKEND_CODES].sort()));
  });

  it.each(['ar', 'en'])('has non-empty %s text for every code', async (lang) => {
    await setLanguage(lang as 'ar' | 'en');
    for (const code of ERROR_CODES) {
      const key = `errors.${code}`;
      expect(i18n.exists(key), key).toBe(true);
      expect(i18n.t(key, { minutes: 5 }).trim(), key).not.toBe('');
    }
  });

  it.each([
    ['request_refused', 'طلب مرفوض'],
    ['not_found', 'غير موجود'],
    ['server_error', 'خطأ في السيرفر'],
    ['upload_out_of_order', 'ترتيب الأجزاء غير صحيح، أعد الرفع'],
    ['upload_expired', 'حدّث الصفحة ثم أعد الرفع'],
    ['upload_incomplete', 'الملف وصل ناقصًا أو تغيّر أثناء الرفع، أعد الرفع'],
    ['upload_bad_type', 'الملف ليس PDF صحيحًا'],
  ])('keeps the spec wording for %s', (code, text) => {
    expect(i18n.t(`errors.${code}`)).toBe(text);
  });

  it('turns an API error into its text', () => {
    const error = new ApiError(400, { code: 'invalid_credentials', detail: 'x' });
    expect(errorMessage(error)).toBe(i18n.t('errors.invalid_credentials'));
  });

  it('says how many minutes to wait when throttled', () => {
    const error = new ApiError(429, { code: 'throttled', detail: 'x' }, 300);
    expect(errorMessage(error)).toContain('5');
  });

  it('falls back to a generic text for unknown codes and network failures', () => {
    expect(errorMessage(new ApiError(418, { code: 'teapot' }))).toBe(i18n.t('errors.unknown'));
    expect(errorMessage(new TypeError('Failed to fetch'))).toBe(i18n.t('errors.network'));
  });

  it('maps field errors to texts', () => {
    const error = new ApiError(400, {
      code: 'invalid',
      detail: 'x',
      fields: {
        new_password: [
          { code: 'password_too_short', message: 'x' },
          { code: 'password_entirely_numeric', message: 'y' },
        ],
      },
    });
    expect(fieldErrors(error)).toEqual({
      new_password: [
        i18n.t('errors.password_too_short'),
        i18n.t('errors.password_entirely_numeric'),
      ],
    });
  });

  it('switches with the language', async () => {
    await setLanguage('en');
    const error = new ApiError(403, { code: 'request_refused', detail: 'x' });
    expect(errorMessage(error)).toBe('Request refused.');
  });
});
