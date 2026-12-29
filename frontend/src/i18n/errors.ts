// Texts for the API's error codes: `{code, detail, fields?}` (D-040..D-065).
// The server's `detail` is never shown; each code has its own `errors.<code>` text.
import { ApiError } from '@/api/http';
import i18n from '@/i18n';

export const ERROR_CODES = [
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
  'method_not_allowed',
  'parse_error',
  'unsupported_media_type',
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
  'not_for_self',
  'unique',
  'required',
  'blank',
  'null',
  'max_length',
  'min_length',
  'max_value',
  'min_value',
  'invalid_choice',
  'does_not_exist',
  'in_use',
  'invalid_id_number',
  'duplicate',
  'invalid_plot',
  'outside_ksa',
  'archived',
  'max_digits',
  'max_decimal_places',
  'max_whole_digits',
  // Barcode & reports (P3).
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
  // Public verification (P4).
  'verify_not_found',
  'verify_throttled',
  'order_mismatch',
  // Lab common machinery and the Claude service (P5).
  'ai_not_configured',
  'ai_rate_limited',
  'ai_key_invalid',
  'ai_model_unknown',
  'ai_timeout',
  'ai_unavailable',
  'ai_no_answer',
  'ai_bad_file',
  'task_not_yours',
  'already_closed',
  'inbox_not_open',
  'not_lab_member',
  'not_dismissed',
  'unknown_setting',
  'out_of_range',
  'confirm_word',
  'invalid_client_uuid',
  // Soil lifecycle A (P6): workflow, location and deed, dispatch, field.
  'stage_transition_invalid',
  'stage_transition_not_manual',
  'stage_not_allowed',
  'stage_changed',
  'already_delivered',
  'deed_missing',
  'plot_missing',
  'dispatch_plots_unapproved',
  'dispatch_empty',
  'payment_required',
  'not_schedulable',
  'already_scheduled',
  'rig_off',
  'stop_not_waiting',
  'stop_not_on_board',
  'stop_visited',
  'dispatch_not_approved',
  'log_not_open',
  'not_on_hold',
  'location_not_found',
  'utm_invalid',
  'temporary_stop',
  'too_many_photos',
  // The driller's submission gate (verbatim Arabic from the old system).
  'site_photos',
  'ground_level',
  'borehole_undescribed',
  'layer_type',
  'layer_other_note',
  'layer_colour',
  'boulders_percent',
  'spt_missing',
  'rqd_missing',
  'borehole_location',
  'borehole_photos',
  // Soil lifecycle B (P7): description, log approval, report, final approval, settlement.
  'log_not_reviewable',
  'samples_pending',
  'not_samples_hold',
  'description_incomplete',
  'recommendations_missing',
  'recommendations_frozen',
  'calculation_required',
  'rock_file_required',
  'report_not_writer',
  'report_missing',
  'report_not_issued',
  'checklist_incomplete',
  'layers_mismatch',
  'invalid_writer',
  'payment_reason_required',
  'header_not_english',
  'no_workbook',
  'inputs_incomplete',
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
  // Level receipts (P8).
  'receipt_wrong_state',
  'summary_unconfirmed',
  'receipt_not_yours',
  'receipt_approved',
  'recheck_not_allowed',
  'no_mismatch',
  'readings_invalid',
  'photos_missing',
  'letter_text_edit_required',
  'not_a_technician',
  'already_today',
  'receipt_reason_required',
  // Compaction (P10).
  'compaction_wrong_state',
  'compaction_unpaid',
  'compaction_not_yours',
  'compaction_photo_limit',
  'compaction_incomplete',
  'compaction_reason_required',
  'compaction_not_technician',
  'compaction_no_level',
  'compaction_level_taken',
  // Lab samples (P9).
  'sample_wrong_state',
  'sample_not_received',
  'sample_photos_missing',
  'sample_tests_required',
  'sample_not_tester',
  'sample_test_exists',
] as const;

type ErrorCode = (typeof ERROR_CODES)[number];

function isKnown(code: unknown): code is ErrorCode {
  return (ERROR_CODES as readonly unknown[]).includes(code);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** The API's error code, if this is an API error that carries one. */
export function errorCode(error: unknown): string | undefined {
  if (!(error instanceof ApiError) || !isRecord(error.body)) return undefined;
  return typeof error.body.code === 'string' ? error.body.code : undefined;
}

function codeText(code: unknown, retryAfter?: number): string {
  if (!isKnown(code)) return i18n.t('errors.unknown');
  const minutes = Math.max(1, Math.ceil((retryAfter ?? 0) / 60));
  return i18n.t(`errors.${code}`, { minutes });
}

/** The text for an error code given on its own, e.g. a bulk job's failures. */
export function codeMessage(code: string): string {
  return codeText(code);
}

export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return i18n.t('errors.network');
  return codeText(errorCode(error), error.retryAfter);
}

export function fieldErrors(error: unknown): Record<string, string[]> {
  if (!(error instanceof ApiError) || !isRecord(error.body)) return {};
  const { fields } = error.body;
  if (!isRecord(fields)) return {};
  return Object.fromEntries(
    Object.entries(fields).map(([name, list]) => [
      name,
      Array.isArray(list)
        ? list.map((item: unknown) => codeText(isRecord(item) ? item.code : undefined))
        : [codeText(undefined)],
    ]),
  );
}
