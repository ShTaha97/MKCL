// Texts of the verification-photos screen (P4-T01, D-115), until they are merged into
// src/i18n/locales/{ar,en}.json and src/i18n/errors.ts. Arabic is the source (D-007).
// Keys are full paths: `verify.photos.*`, `nav.verifyPhotos`, `errors.<code>`.
export const verifyStrings = {
  ar: {
    nav: { verifyPhotos: 'صور صفحة التحقق' },
    verify: {
      photos: {
        title: 'صور صفحة التحقق',
        intro:
          'تظهر هذه الصور في صفحة التحقق العامة التي يفتحها باركود التقارير، بالترتيب الظاهر هنا. إن لم تكن هناك صورة ظاهرة فلا يُعرض شريط صور.',
        add: 'إضافة صورة',
        accepts: 'PNG أو JPEG أو WebP',
        progress: 'جارٍ الرفع: {{sent}} من {{total}}',
        empty: 'لا توجد صور بعد.',
        image: 'الصورة {{position}}',
        alt: 'وصف الصورة',
        altHint: 'يقرؤه قارئ الشاشة لمن لا يرى الصورة، مثل: مبنى الشركة.',
        save: 'حفظ الوصف',
        shown: 'ظاهرة في الصفحة',
        moveUp: 'نقل الصورة {{position}} إلى الأعلى',
        moveDown: 'نقل الصورة {{position}} إلى الأسفل',
        delete: 'حذف',
        deleteTitle: 'حذف الصورة',
        deleteText: 'تُزال الصورة من صفحة التحقق. لا يمكن التراجع عن ذلك.',
        added: 'أُضيفت الصورة.',
        saved: 'حُفظ التغيير.',
        deleted: 'حُذفت الصورة.',
        badImage: 'الملف ليس صورة PNG أو JPEG أو WebP صحيحة. اختر صورة أخرى.',
      },
    },
    errors: {
      verify_not_found: 'لم نجد تقريرًا معتمدًا بهذا الرمز.',
      verify_throttled: 'محاولات كثيرة من هذا الجهاز. حاول بعد ساعة.',
      order_mismatch: 'تغيّرت قائمة الصور. حدّث الصفحة وأعد الترتيب.',
    },
  },
  en: {
    nav: { verifyPhotos: 'Verification photos' },
    verify: {
      photos: {
        title: 'Verification page photos',
        intro:
          'These photos appear on the public verification page that report QR codes open, in the order shown here. With no shown photo, the page has no slideshow.',
        add: 'Add a photo',
        accepts: 'PNG, JPEG or WebP',
        progress: 'Uploading: {{sent}} of {{total}}',
        empty: 'No photos yet.',
        image: 'Photo {{position}}',
        alt: 'Photo description',
        altHint:
          'Read aloud by screen readers for people who cannot see it, e.g. "The company building".',
        save: 'Save description',
        shown: 'Shown on the page',
        moveUp: 'Move photo {{position}} up',
        moveDown: 'Move photo {{position}} down',
        delete: 'Delete',
        deleteTitle: 'Delete the photo',
        deleteText: 'The photo is removed from the verification page. This cannot be undone.',
        added: 'The photo was added.',
        saved: 'The change was saved.',
        deleted: 'The photo was deleted.',
        badImage: 'The file is not a valid PNG, JPEG or WebP image. Choose another one.',
      },
    },
    errors: {
      verify_not_found: 'We found no approved report with this code.',
      verify_throttled: 'Too many attempts from this device. Try again in an hour.',
      order_mismatch: 'The photo list has changed. Reload the page and reorder.',
    },
  },
} as const;
