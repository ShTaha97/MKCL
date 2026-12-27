import type { PatchedUserUpdateRequest } from '@/api/generated/model';

export const DETAIL_FIELDS = [
  { name: 'display_name', label: 'admin.users.displayName', ltr: false, required: true },
  { name: 'email', label: 'admin.users.email', ltr: true, required: false },
  { name: 'mobile', label: 'admin.users.mobile', ltr: true, required: false },
  { name: 'barcode_display_name', label: 'admin.users.barcodeName', ltr: false, required: false },
] as const;

export type Details = Required<PatchedUserUpdateRequest>;

export const EMPTY_DETAILS: Details = {
  display_name: '',
  email: '',
  mobile: '',
  barcode_display_name: '',
};
