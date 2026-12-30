.. _framework_dps_tutorial:

Туторіал
========

Життєвий цикл відбору
---------------------

Відбір проходить такі статуси:

`draft` -> `active.tendering` -> `active.qualification` -> `active` -> `complete`

і може бути відмінений (`cancelled`) із `active.tendering` або `active.qualification`. Статусу
`unsuccessful` у ДСЗ немає: відбір, який не відбувся, отримує `cancelled` із відповідною причиною
відміни.

.. list-table::
   :header-rows: 1

   * - Статус
     - Що відбувається
   * - `draft`
     - чернетка, редагується будь-яке поле
   * - `active.tendering`
     - відбір опубліковано, постачальники подають заявки (`initialTenderPeriod`)
   * - `active.qualification`
     - строк подання ранніх заявок завершився, заявки розкрито, замовник їх розглядає
   * - `active`
     - усі ранні заявки розглянуто, система працює й приймає нові (пізні) заявки
   * - `complete`
     - завершено з настанням `qualificationPeriod.endDate`
   * - `cancelled`
     - відмінено замовником або системою (подано менше трьох заявок)

Створення відбору
-----------------

Відбір створює адміністратор електронного каталогу: `procuringEntity.identifier.id` звіряється
з довідником `authorized_cpb`, і відбір може створити лише активний адміністратор каталогу.

Обов'язкові строки задає замовник:

* `initialTenderPeriod.endDate` - до коли подаються ранні заявки;
* `qualificationPeriod.endDate` - до коли працює система.

Перелік категорій (`items`) обов'язковий (`config.hasItems: true`). У кожного `item` має бути
`category`, а хоча б в одного активного - ще й `profile` (`config.hasMarketplace: true`).

.. http:example:: tutorial/create-framework.http
   :code:

Ми отримали код відповіді `201 Created`, заголовок `Location` і тіло з додатковими полями.

Відбір створено у статусі `draft`. У цьому статусі можна змінити будь-яке поле, окрім технічних:

.. http:example:: tutorial/patch-framework-draft.http
   :code:

Завантаження документації
-------------------------

Замовник може завантажити файл до створеного відбору. Завантаження повинно відбуватись згідно
правил :ref:`upload`.

.. http:example:: tutorial/upload-framework-document.http
   :code:

Код відповіді `201 Created` та заголовок `Location` підтверджують, що документ було створено.
Додатково можна зробити запит точки входу API колекції документів, щоб підтвердити дію:

.. http:example:: tutorial/framework-documents.http
   :code:

Публікація відбору
------------------

Наступний крок - перевести відбір у статус `active.tendering`.

На публікації перевіряються строки:

* `initialTenderPeriod.endDate` - не менше 30 календарних днів від моменту публікації;
* `qualificationPeriod.endDate` - від 365 до 1461 календарного дня.

Спробуємо опублікувати відбір із закоротким строком подання заявок:

.. http:example:: tutorial/publish-framework-short-period.http
   :code:

Тепер опублікуємо відбір:

.. http:example:: tutorial/publish-framework.http
   :code:

Після публікації розраховуються періоди:

.. list-table::
   :header-rows: 1

   * - Період
     - Формула
   * - `period`
     - від публікації до `qualificationPeriod.endDate`
   * - `enquiryPeriod`
     - до `initialTenderPeriod.endDate` мінус 10 календарних днів
   * - `complaintPeriod`
     - до `initialTenderPeriod.endDate` мінус 4 календарні дні

Поле `next_check` показує, коли відбором займеться система: на публікації це завершення
`initialTenderPeriod`.

Перевіримо, що містить реєстр відборів:

.. http:example:: tutorial/framework-listing.http
   :code:

Подання заявки
--------------

Після публікації постачальники подають заявки. Заявка, подана до `initialTenderPeriod.endDate`,
є **ранньою**: вона отримує `config.initialSubmission: true` і її зміст не розкривається, поки
строк подання не завершиться.

.. http:example:: tutorial/register-submission.http
   :code:

Документи можливо завантажити лише до заявки у статусі `draft`:

.. http:example:: tutorial/upload-submission-document.http
   :code:

Рання заявка подається переходом у статус `pending`:

.. http:example:: tutorial/activate-submission.http
   :code:

Зміна умов відбору
------------------

Поки відбір у статусі `active.tendering`, замовник може змінювати його тіло безпосередньо.
Кожна така зміна:

* фіксує `enquiryPeriod.invalidationDate` і знецінює всі подані заявки;
* вимагає, щоб до `initialTenderPeriod.endDate` лишалось не менше 14 календарних днів, інакше
  строк подання треба продовжити тим самим запитом.

.. http:example:: tutorial/patch-framework-tendering.http
   :code:

Подана заявка перейшла у статус `invalid`, а її `date` дорівнює даті інвалідації:

.. http:example:: tutorial/get-invalidated-submission.http
   :code:

Учасник переглядає заявку й подає її повторно:

.. http:example:: tutorial/restore-submission.http
   :code:

Розкриття заявок
----------------

На `initialTenderPeriod.endDate` система перевіряє кількість поданих заявок:

* якщо їх менше трьох - відбір відміняється (`cancelled`);
* якщо три або більше - усі ранні заявки розкриваються одночасно, за кожною створюється
  рішення (`qualification`), а відбір переходить у `active.qualification`.

Подивимось на відбір після розкриття:

.. http:example:: tutorial/get-framework-active-qualification.http
   :code:

Розкритим заявкам проставляється `datePublished`, що дорівнює `initialTenderPeriod.endDate`:
для майданчиків розкриття є одномоментною подією, навіть якщо заявок тисячі.

.. http:example:: tutorial/get-submissions-by-framework-id.http
   :code:

За кожною розкритою заявкою система створила рішення у статусі `pending`:

.. http:example:: tutorial/get-qualifications-by-framework-id.http
   :code:

Розгляд заявки
--------------

Рішення по заявці має власний строк: `period` - 20 робочих днів від створення рішення.

.. http:example:: tutorial/get-qualification.http
   :code:

Замовник може один раз продовжити розгляд до 30 робочих днів, додавши майлстоун
`extensionPeriod`. Після цього `period.endDate` рішення дорівнює `dueDate` майлстоуна:

.. http:example:: tutorial/post-qualification-milestone.http
   :code:

Пізня заявка
------------

Заявка, подана після розкриття, є **пізньою**: вона отримує `config.initialSubmission: false`.

.. http:example:: tutorial/register-late-submission.http
   :code:

Пізня заявка не проходить через `pending`: вона активується одразу, і рішення за нею
створюється тієї ж миті.

.. http:example:: tutorial/activate-late-submission.http
   :code:

У вікні між `initialTenderPeriod.endDate` і розкриттям заявок жодна заявка не активується:
ранню вже не подати, пізню - ще не подати.

Рішення по заявці
-----------------

Рішення ухвалює власник відбору. Перед цим до рішення треба додати документ із
`documentType: evaluationReports` та підписом (`*.p7s`), інакше побачимо помилку:

.. http:example:: tutorial/qualification-sign-document-required.http
   :code:

Додамо такий документ:

.. http:example:: tutorial/upload-qualification-document.http
   :code:

Тепер можна включити постачальника до системи:

.. http:example:: tutorial/activate-qualification.http
   :code:

Після рішення відкривається `complaintPeriod` - 10 календарних днів
(`config.qualificationComplainDuration`). Якщо замовник не ухвалив рішення до `period.endDate`,
строк оскарження відкривається від `period.endDate`, а після рішення перераховується.

Звернення щодо рішення
----------------------

Звернення по рішенню подають:

* на `active` - будь-хто, окрім власника заявки (звернення щодо включення конкурента);
* на `unsuccessful` або на `pending` після завершення `period` - лише власник заявки
  (звернення щодо відхилення чи бездіяльності замовника).

.. http:example:: tutorial/ask-qualification-question.http
   :code:

Відповідає завжди власник відбору. Поки є звернення без відповіді, заявка не завершується:
`next_check` рішення знімається і повертається разом із відповіддю.

.. http:example:: tutorial/answer-qualification-question.http
   :code:

Відхилення заявки
-----------------

Відхилення оформлюється так само - з документом `evaluationReports`:

.. http:example:: tutorial/reject-qualification.http
   :code:

Власник відхиленої заявки може поставити запитання щодо рішення:

.. http:example:: tutorial/ask-rejection-question.http
   :code:

Скасувати власне рішення (`active`/`unsuccessful` -> `cancelled`) замовник може, лише поки
заявка в статусі `active`, тобто поки постачальник ще не потрапив до угоди. На скасування
система створює нове рішення `pending` за тією самою заявкою.

Перехід відбору в active
------------------------

Коли ухвалено рішення за останньою ранньою заявкою, відбір переходить у статус `active`. Це не
робота хронографа: перехід відбувається в тому ж запиті, що й останнє рішення.

.. http:example:: tutorial/get-framework-active.http
   :code:

У відборі з'явилось поле `agreementID`. Угода створюється на першому позитивному рішенні й
одразу активна, але контрактів у ній ще немає:

.. http:example:: tutorial/get-agreement.http
   :code:

Завершення заявки
-----------------

Заявка переходить у `complete` після завершення `complaintPeriod` рішення - і лише тоді, коли
всі звернення по рішенню мають відповідь.

.. http:example:: tutorial/get-complete-submission.http
   :code:

Саме на цьому переході в угоді з'являється контракт постачальника:

.. http:example:: tutorial/get-agreement-with-contract.http
   :code:

Закупівлі другого етапу можна оголошувати, лише коли відбір у статусі `active` і в угоді є
щонайменше три активні контракти.

Завершення відбору
------------------

Відбір завершується автоматично з настанням `qualificationPeriod.endDate`.

.. http:example:: tutorial/get-framework-complete.http
   :code:

Зміни до відбору
----------------

Після переходу в `active.qualification` тіло відбору більше не редагується: умови змінюються
через ресурс змін. Зміна створюється у статусі `pending`, набуває чинності після
`complaintPeriod` (10 календарних днів) і до того моменту може бути скасована власником.

Підстава зміни жорстко визначає поле `modifications`:

.. list-table::
   :header-rows: 1

   * - Підстава (`rationaleType`)
     - Поле `modifications`
   * - `prolongationFramework`
     - `qualificationPeriod`
   * - `noDemandFramework`
     - `qualificationPeriod`
   * - `forceMajeureFramework`
     - `qualificationPeriod`
   * - `addCategoriesFramework`
     - `items`
   * - `removeCategoriesFramework`
     - `items`

Будь-яке інше поле в `modifications` відхиляється як `Rogue field`, а `rationale` має дорівнювати
тексту підстави з довідника `framework_period_change_causes`.

Створимо зміну, яка продовжує строк дії системи:

.. http:example:: tutorial/create-change.http
   :code:

До зміни можна додати документи:

.. http:example:: tutorial/upload-change-document.http
   :code:

Поки зміна в статусі `pending`, щодо неї можна поставити запитання:

.. http:example:: tutorial/ask-change-question.http
   :code:

Відповідає власник відбору:

.. http:example:: tutorial/answer-change-question.http
   :code:

Після завершення `complaintPeriod` зміна застосовується. Поле `previous` заповнюється саме на
застосуванні й містить попередні значення змінених полів:

.. http:example:: tutorial/get-change.http
   :code:

Нові строки відбору перераховано, а разом із ними - і період угоди:

.. http:example:: tutorial/get-framework-after-change.http
   :code:

Додавання категорії
~~~~~~~~~~~~~~~~~~~

У `modifications.items` передається повне тіло лише тих `item`, яких стосується зміна: вони
зливаються з переліком відбору за `id`.

.. http:example:: tutorial/create-change-add-categories.http
   :code:

Після застосування зміни нова категорія стоїть у переліку відбору:

.. http:example:: tutorial/get-framework-with-added-item.http
   :code:

Видалення категорії
~~~~~~~~~~~~~~~~~~~

Видалення категорії - це не видалення запису, а `active: false`: на категорію можуть посилатись
закупівлі другого етапу.

.. http:example:: tutorial/create-change-remove-categories.http
   :code:

Категорія лишилась у відборі, але вже неактивна:

.. http:example:: tutorial/get-framework-with-removed-item.http
   :code:

Скасування зміни
~~~~~~~~~~~~~~~~

Поки зміна в `pending`, власник відбору може її скасувати. Строк оскарження такої зміни
закривається поточним часом:

.. http:example:: tutorial/cancel-change.http
   :code:

Одночасно може існувати будь-яка кількість змін у `pending`. Зміни одного поля застосовуються в
порядку створення, тож виграє остання. Незастосовані зміни закриваються разом із завершенням або
відміною відбору.

Перевіримо перелік змін відбору:

.. http:example:: tutorial/changes-listing.http
   :code:

Відміна відбору
---------------

Відміну створює власник відбору у статусах `active.tendering` і `active.qualification`. Відбір,
який дійшов до `active`, відмінити вже не можна.

Відміна проходить статуси `draft` -> `pending` -> `active`; за задоволеною скаргою вона може
стати `unsuccessful`.

`reason` має дорівнювати тексту причини з довідника `cancellation_reason_type`. Замовнику
доступні `noDemand` і `forceMajeure`, причина `insufficientSubmissions` належить системі.

.. http:example:: tutorial/create-cancellation.http
   :code:

Поки відміна у статусі `draft`, вона нічого не блокує, а її підставу ще можна правити. До
відміни додаються документи:

.. http:example:: tutorial/upload-cancellation-document.http
   :code:

Подання відміни - це перехід у `pending`, з якого починається `complaintPeriod` (10 календарних
днів):

.. http:example:: tutorial/activate-cancellation.http
   :code:

Щодо поданої відміни можна поставити запитання:

.. http:example:: tutorial/ask-cancellation-question.http
   :code:

Відповідає власник відбору:

.. http:example:: tutorial/answer-cancellation-question.http
   :code:

Поки відміна в `pending`, відбір завмирає: не редагується його тіло, не створюються й не
застосовуються зміни, не подається друга відміна і не відбувається перехід
`active.qualification` -> `active`.

.. http:example:: tutorial/patch-framework-with-pending-cancellation.http
   :code:

Після завершення `complaintPeriod` відміна набуває чинності:

.. http:example:: tutorial/get-cancellation.http
   :code:

Відбір переходить у статус `cancelled`. Разом із цим:

* угода термінується;
* незастосовані зміни переходять у `cancelled`;
* рішення у статусі `pending` переходять у `cancelled`;
* заявки у статусах `pending` та `invalid` лишаються без змін.

.. http:example:: tutorial/get-framework-cancelled.http
   :code:

Відміна через недостатню кількість заявок
-----------------------------------------

Якщо на момент завершення `initialTenderPeriod` подано менше трьох заявок, відбір відміняє
система. Причину відміни видно в тому самому об'єкті `cancellations`: вона створюється одразу у
статусі `active` з `reasonType: insufficientSubmissions`.

.. http:example:: tutorial/get-framework-auto-cancelled.http
   :code:
