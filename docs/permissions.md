# Permissions and default roles

Generated from `backend/apps/access/catalogue.py` and `seed.py`. Those files are the source of truth (D-003, D-039, D-042, D-046–D-048).

Superusers (admins) hold every permission. The seeded roles are defaults: nobody holds them until an admin assigns them, and admins can edit them afterwards.

## Permission catalogue

### Administration / الإدارة

| Code | English | العربية |
| --- | --- | --- |
| `admin.users.manage` | Manage user accounts and their roles | إدارة حسابات المستخدمين وأدوارهم |
| `admin.roles.manage` | Manage roles and their permissions | إدارة الأدوار وصلاحياتها |
| `admin.audit.view` | View the audit log | عرض سجل التدقيق |
| `admin.settings.manage` | Manage system settings | إدارة إعدادات النظام |
| `admin.trial.delete` | Delete all trial records | حذف جميع السجلات التجريبية |

### Master data / البيانات الأساسية

| Code | English | العربية |
| --- | --- | --- |
| `master.customer.create` | Add customers | إضافة العملاء |
| `master.customer.edit` | Edit and archive customers | تعديل العملاء وأرشفتهم |
| `master.customer.view_ids` | See customer ID numbers | عرض أرقام هويات العملاء |
| `master.project.delete` | Delete projects that nothing is linked to | حذف المشاريع غير المرتبطة |
| `master.office.manage` | Manage engineering offices | إدارة المكاتب الهندسية |
| `master.plot.edit` | Register and edit plots | تسجيل القطع وتعديلها |
| `master.plot.approve` | Approve plots | اعتماد القطع |

### Barcode & reports / الباركود والتقارير

| Code | English | العربية |
| --- | --- | --- |
| `barcode.access` | Use the barcode & reports section | الدخول إلى قسم الباركود والتقارير |
| `barcode.report.view_all` | See all reports (otherwise only their own) | عرض جميع التقارير (وإلا تقاريره فقط) |
| `barcode.report.view_deleted` | See deleted reports | عرض التقارير المحذوفة |
| `barcode.report.create` | Add reports | إضافة التقارير |
| `barcode.report.manage` | Edit any report's number, type, office and project | تعديل رقم ونوع ومكتب ومشروع أي تقرير |
| `barcode.report.edit_people` | Change the responsible employee and approver of any report | تغيير الموظف المسؤول والمعتمد لأي تقرير |
| `barcode.report.replace_file` | Replace the file or upload a new version of any report | استبدال ملف أي تقرير أو رفع نسخة جديدة |
| `barcode.report.view_versions` | See previous versions | عرض النسخ السابقة |
| `barcode.report.delete` | Delete reports and previous versions | حذف التقارير والنسخ السابقة |
| `barcode.report.final_approve` | Give final approval (and receive its alerts) | الاعتماد النهائي (واستلام تنبيهاته) |
| `barcode.report.restamp` | Re-stamp approved reports | إعادة ختم التقارير المعتمدة |
| `barcode.type.manage` | Manage report types | إدارة أنواع التقارير |
| `barcode.verify_photos.manage` | Manage the photos of the public verification page | إدارة صور صفحة التحقق العامة |

### Internal lab / المختبر الداخلي

| Code | English | العربية |
| --- | --- | --- |
| `lab.access` | Use the internal lab | الدخول إلى المختبر الداخلي |
| `lab.tasks.assign` | Assign tasks to others | توجيه المهام |
| `lab.alerts.view_all` | See every department's alerts and tasks | عرض تنبيهات ومهام جميع الأقسام |
| `lab.money.view` | See prices and payments | عرض الأسعار والمدفوعات |
| `lab.inbox.manage` | Intake inbox: pasted WhatsApp requests | صندوق الطلبات: رسائل الواتساب الملصقة |
| `lab.settings.manage` | Lab settings: stamp, templates and receipts | إعدادات المختبر: الختم والقوالب والاستلامات |
| `lab.final_approve` | Give final approval to lab reports | الاعتماد النهائي لتقارير المختبر |
| `lab.soil.view` | See soil projects | عرض مشاريع التربة |
| `lab.soil.register` | Register soil projects (MG numbers) | تسجيل مشاريع التربة (أرقام MG) |
| `lab.soil.dispatch` | Schedule boreholes and distribute them to rigs | جدولة الجسات وتوزيعها على الحفارات |
| `lab.soil.drill` | Driller screens: route and borehole log | شاشات الحفار: المسار واللوج |
| `lab.soil.describe` | Soil description and recommendations | توصيف التربة والتوصيات |
| `lab.soil.review` | Review logs, calculations and reports; assign writers | مراجعة اللوج والحسابات والتقارير وتعيين الكاتب |
| `lab.soil.calculate` | Run settlement calculations | حسابات الهبوط |
| `lab.soil.write` | Write and upload soil reports | كتابة تقارير التربة ورفعها |
| `lab.soil.deliver` | Archive and deliver soil reports | أرشفة تقارير التربة وتسليمها |
| `lab.receipts.view` | See level receipts | عرض استلامات المنسوب |
| `lab.receipts.register` | Register level-receipt requests and record their payment | تسجيل طلبات استلام المنسوب وسدادها |
| `lab.receipts.manage` | Distribute level receipts, confirm summaries and decide | توزيع استلامات المنسوب وتأكيد الملخصات والقرار |
| `lab.receipts.perform` | Level-receipt technician screen | شاشة فني استلام المنسوب |
| `lab.compaction.manage` | Compaction tests | اختبارات الدمك |
| `lab.samples.manage` | Samples | العينات |
| `lab.samples.approve` | Samples: assign tests, approve extra tests and issue | العينات: توجيه الاختبارات واعتماد الإضافة والإصدار |
| `lab.concrete.manage` | Concrete: officer (all concrete work) | الخرسانة: المسؤول (جميع الأعمال) |
| `lab.concrete.pour` | Concrete: pouring | الخرسانة: الصب |
| `lab.concrete.receive` | Concrete: receiving samples | الخرسانة: استلام العينات |
| `lab.concrete.code` | Concrete: coding samples | الخرسانة: ترميز العينات |
| `lab.concrete.store` | Concrete: storage and extraction | الخرسانة: التخزين والاستخراج |
| `lab.concrete.crush` | Concrete: crushing tests | الخرسانة: اختبار الكسر |
| `lab.field.manage` | Field tests | الاختبارات الحقلية |
| `lab.calibration.manage` | Calibration | المعايرة |
| `lab.finance.manage` | Finance | المالية |
| `lab.geo_tools.use` | GeoSystem trial tools | أدوات GeoSystem التجريبية |

## Default roles

| Role | الدور | Old-system mapping | Permissions |
| --- | --- | --- | --- |
| Administrator | مدير النظام | - | `admin.audit.view`, `admin.roles.manage`, `admin.settings.manage`, `admin.trial.delete`, `admin.users.manage` |
| Barcode: approver | الباركود: المعتمد | bcr:0 | `barcode.access`, `barcode.report.create`, `barcode.report.manage`, `barcode.report.view_all`, `master.customer.create`, `master.customer.view_ids` |
| Barcode: department manager | الباركود: مدير قسم | bcr:2 | `barcode.access`, `barcode.report.create`, `barcode.report.manage`, `barcode.report.view_all`, `master.customer.create`, `master.customer.view_ids` |
| Barcode: accountant | الباركود: محاسب | bcr:3 | `barcode.access`, `barcode.report.create`, `barcode.report.view_all`, `master.customer.create`, `master.customer.view_ids` |
| Barcode: engineer | الباركود: مهندس | bcr:4 | `barcode.access`, `barcode.report.create` |
| Barcode: manager | الباركود: مدير | bcr:5 | `barcode.access`, `barcode.report.create`, `barcode.report.manage`, `barcode.report.view_all`, `master.customer.create`, `master.customer.view_ids` |
| Barcode: full rights | الباركود: صلاحيات كاملة | bcfull | `barcode.report.delete`, `barcode.report.edit_people`, `barcode.report.replace_file`, `barcode.report.view_versions`, `barcode.type.manage`, `master.customer.edit`, `master.office.manage`, `master.project.delete` |
| Barcode: final approver | الباركود: الاعتماد النهائي | final | `barcode.access`, `barcode.report.delete`, `barcode.report.edit_people`, `barcode.report.final_approve`, `barcode.report.replace_file`, `barcode.report.restamp`, `barcode.report.view_all`, `barcode.report.view_versions`, `barcode.type.manage`, `master.customer.edit`, `master.office.manage`, `master.project.delete` |
| Lab access | الدخول إلى المختبر | lab | `lab.access` |
| Lab manager | مدير المختبر | - | `lab.access`, `lab.alerts.view_all`, `lab.calibration.manage`, `lab.compaction.manage`, `lab.concrete.code`, `lab.concrete.crush`, `lab.concrete.manage`, `lab.concrete.pour`, `lab.concrete.receive`, `lab.concrete.store`, `lab.field.manage`, `lab.finance.manage`, `lab.geo_tools.use`, `lab.inbox.manage`, `lab.money.view`, `lab.receipts.manage`, `lab.receipts.perform`, `lab.receipts.register`, `lab.receipts.view`, `lab.samples.approve`, `lab.samples.manage`, `lab.settings.manage`, `lab.soil.calculate`, `lab.soil.deliver`, `lab.soil.describe`, `lab.soil.dispatch`, `lab.soil.drill`, `lab.soil.register`, `lab.soil.review`, `lab.soil.view`, `lab.soil.write`, `lab.tasks.assign`, `master.customer.create`, `master.plot.approve`, `master.plot.edit` |
| Lab: executive (final approval) | المختبر: الاعتماد النهائي | - | `lab.access`, `lab.alerts.view_all`, `lab.final_approve`, `lab.money.view`, `lab.receipts.view`, `lab.settings.manage`, `lab.soil.view`, `lab.tasks.assign`, `master.plot.approve`, `lab.samples.approve`, `lab.samples.manage` |
| Soil: project registration | التربة: تسجيل المشاريع | - | `lab.access`, `lab.inbox.manage`, `lab.money.view`, `lab.receipts.register`, `lab.soil.deliver`, `lab.soil.register`, `lab.soil.view`, `master.customer.create`, `master.plot.edit` |
| Soil: scheduling | التربة: الجدولة والتوزيع | - | `lab.access`, `lab.money.view`, `lab.receipts.register`, `lab.soil.dispatch`, `lab.soil.view`, `master.plot.approve` |
| Soil: description | التربة: التوصيف والتوصيات | - | `lab.access`, `lab.soil.describe`, `lab.soil.view` |
| Soil: review | التربة: المراجعة والحسابات | - | `lab.access`, `lab.money.view`, `lab.receipts.register`, `lab.soil.calculate`, `lab.soil.describe`, `lab.soil.review`, `lab.soil.view`, `master.plot.approve` |
| Soil: report writer | التربة: كاتب التقارير | - | `lab.access`, `lab.soil.view`, `lab.soil.write` |
| Driller | الحفار | - | `lab.access`, `lab.soil.drill` |
| Field technician | فني ميداني | - | `lab.access`, `lab.samples.manage`, `lab.soil.drill` |
| Contracts & distribution | العقود والتوزيع | - | `lab.access`, `lab.compaction.manage`, `lab.concrete.manage`, `lab.money.view`, `lab.receipts.manage`, `lab.receipts.register`, `lab.receipts.view`, `lab.samples.approve`, `lab.samples.manage` |
| Level-receipt technician | فني استلام المنسوب | - | `lab.access`, `lab.receipts.perform` |
| Compaction & field lead | مسؤول الدمك والاختبارات الحقلية | - | `lab.access`, `lab.compaction.manage`, `lab.field.manage` |
| Concrete officer | مسؤول الخرسانة | - | `lab.access`, `lab.concrete.code`, `lab.concrete.crush`, `lab.concrete.manage`, `lab.concrete.pour`, `lab.concrete.receive`, `lab.concrete.store`, `lab.money.view` |
| Concrete: pouring technician | الخرسانة: فني الصب | - | `lab.access`, `lab.concrete.pour` |
| Concrete: receiving technician | الخرسانة: فني الاستلام | - | `lab.access`, `lab.concrete.receive` |
| Concrete: coding engineer | الخرسانة: مهندس الترميز | - | `lab.access`, `lab.concrete.code` |
| Concrete: storage & extraction | الخرسانة: التخزين والاستخراج | - | `lab.access`, `lab.concrete.store` |
| Concrete: crushing technician | الخرسانة: فني الكسر | - | `lab.access`, `lab.concrete.crush` |
| Calibration | المعايرة | - | `lab.access`, `lab.calibration.manage` |
| Finance | المالية | - | `lab.access`, `lab.finance.manage`, `lab.money.view`, `lab.receipts.view`, `lab.soil.view` |
