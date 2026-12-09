.. _negotiatedwithoutpriornotice_tutorial_standard:

Туторіал: стандартна переговорна процедура (``procedure.accelerated`` = ``false``)
==================================================================================

.. index:: Tender

Конфігурація
------------

Набір можливих значень конфігурації для ``negotiatedWithoutPriorNotice``:

.. csv-table::
   :file: csv/standard/config.csv
   :header-rows: 1

Для стандартної процедури ``awardComplainDuration`` = ``10``.

Ви можете ознайомитись з деталями в секції :ref:`config`.

Дозволені значення `procuringEntity.kind`
-----------------------------------------

.. csv-table::
   :file: csv/standard/kind.csv
   :header-rows: 1

Створення закупівлі
-------------------

Особливість переговорної процедури за Законом № 4888 в тому, що разом з ``procurementMethodType`` =
``negotiatedWithoutPriorNotice`` обов'язково передається об'єкт ``procedure`` з полем ``accelerated``, що
визначає вид процедури (``false`` - стандартна, ``true`` - скорочена). Без нього закупівлю створити не вдасться:

.. http:example:: http/standard/tender-post-without-procedure.http
   :code:

Структура об'єкта ``procedure`` перевіряється схемою ``procedureExtensionScheme`` типу процедури зі standards:
``accelerated`` має бути булевим значенням, інші поля не допускаються:

.. http:example:: http/standard/tender-post-invalid-procedure.http
   :code:

Значення конфігурації мають відповідати обраному виду. Спробуємо передати для стандартної процедури період
оскарження рішення про переможця скороченої:

.. http:example:: http/standard/tender-post-invalid-config.http
   :code:

Введемо коректні data та config атрибути у поданому тілі:

.. http:example:: http/standard/tender-post-attempt-json-data.http
   :code:

Новий об’єкт було створено. Код відповіді `201` та заголовок відповіді `Location` вказує місце розташування створеного об’єкта. Тіло відповіді показує інформацію про створену закупівлю, її внутрішнє `id` (яке співпадає з сегментом `Location`), її офіційне `tenderID` та `dateModified` дату, що показує час, коли закупівля востаннє модифікувалась. Зверніть увагу, що закупівля створюється зі статусом `draft`. Підстава ``causeDetails`` доповнюється даними з довідника.

Використаємо URL створеного об’єкта (заголовок відповіді `Location`):

.. http:example:: http/standard/blank-tender-view.http
   :code:

Ми бачимо ту ж відповідь, що і після створення закупівлі.

Вид процедури не можна змінити після створення закупівлі:

.. http:example:: http/standard/patch-procedure.http
   :code:

Подивимось, що показує список закупівель:

.. http:example:: http/standard/tender-listing-no-auth.http
   :code:

Ми поки не бачимо внутрішнього `id` закупівлі, тому що у списку відображаються закупівлі лише після оприлюднення.

Закупівля може складатись із декількох лотів. Додаткові лоти можна створити таким чином:

.. http:example:: http/standard/tender-add-lot-2.http
   :code:

Закупівля оприлюднюється замовником (``PATCH`` зі статусом ``active.awarded``) лише після визначення переможців
у всіх лотах, тому активувати закупівлю без переможців не вдасться:

.. http:example:: http/standard/tender-activating.http
   :code:


.. index:: Awarding

Додавання учасників переговорів
-------------------------------

Поки закупівля в статусі ``draft``, замовник додає всіх учасників, з якими проводились переговори. Учасник
додається до лоту (``lotID``):

.. http:example:: http/standard/create-award-lot-1-winner.http
   :code:

.. http:example:: http/standard/create-award-lot-1-other.http
   :code:

.. http:example:: http/standard/create-award-lot-2-winner.http
   :code:

.. http:example:: http/standard/create-award-lot-2-other.http
   :code:

Можна переглянути всіх учасників:

.. http:example:: http/standard/awards-listing.http
   :code:

Помилково доданого учасника (авард у статусі ``pending``) можна видалити:

.. http:example:: http/standard/delete-award.http
   :code:

Поки жоден учасник не визначений переможцем, закупівлю, її лоти та критерії можна змінювати. Не можна лише
видалити лот, до якого додані учасники (спочатку потрібно видалити їх аварди):

.. http:example:: http/standard/tender-patch-with-pending-awards.http
   :code:


Визначення переможців
---------------------

Перед прийняттям рішення по переможцю необхідно обов'язково додати файл підпису до аварду. Якщо такого документу нема, під час активації буде помилка:

.. http:example:: http/standard/award-notice-document-required.http
   :code:

Файл підпису повинен мати `documentType: notice` та `title: *.p7s`. Додамо такий документ:

.. http:example:: http/standard/award-add-notice-document.http
   :code:

Підпис має бути накладений після останньої зміни закупівлі (``dateModified``), тобто будь-яка зміна закупівлі,
її лотів, критеріїв, авардів чи документів після підпису вимагає повторного підпису. Тому підпис аварду
накладається безпосередньо перед визначенням переможця. Наприклад, змінимо закупівлю після підпису:

.. http:example:: http/standard/tender-patch-after-award-sign.http
   :code:

Тепер визначити переможця з цим підписом не вдасться:

.. http:example:: http/standard/award-notice-signed-before-changes.http
   :code:

Аварду дозволений лише один файл підпису, тому повторний підпис завантажується новою версією документа:

.. http:example:: http/standard/award-sign-again.http
   :code:

Замовник визначає переможця лоту №1. Для переможця розпочався період оскарження ``complaintPeriod``
(10 календарних днів) та створено договір:

.. http:example:: http/standard/confirm-winner.http
   :code:

Після визначення переможця змінювати закупівлю, її лоти та критерії не можна (поки рішення про переможця не
скасоване):

.. http:example:: http/standard/tender-patch-with-active-award.http
   :code:

Закупівлю не можна оприлюднити, поки не визначені переможці всіх лотів:

.. http:example:: http/standard/tender-activating-lot-without-winner.http
   :code:

Визначимо переможця лоту №2:

.. http:example:: http/standard/confirm-winner-lot-2.http
   :code:


Оприлюднення закупівлі
----------------------

Закупівля оприлюднюється замовником. Файл підпису до закупівлі не потрібен, ``noticePublicationDate`` -
дата оприлюднення:

.. http:example:: http/standard/tender-activate.http
   :code:

.. http:example:: http/standard/tender-active-awarded.http
   :code:

Подивимось, що показує список закупівель. Вид процедури доступний у списку через ``opt_fields=procedure``:

.. http:example:: http/standard/active-tender-listing-no-auth.http
   :code:

Після оприлюднення нових учасників додати не можна:

.. http:example:: http/standard/create-award-after-publication.http
   :code:

У лоті може бути лише один переможець:

.. http:example:: http/standard/confirm-second-winner.http
   :code:

Учасники, які не стали переможцями, залишаються в статусі ``pending``.

При оприлюдненні закупівля перевіряється за загальними правилами: вона має містити лоти (``lots``) та предмети
закупівлі, пов'язані з лотами (``relatedLot``). Наприклад, закупівлю без лотів оприлюднити не вдасться:

.. http:example:: http/standard/tender-activating-without-lots.http
   :code:


Скасування рішення про переможця
--------------------------------

Рішення про переможця можна скасувати:

.. http:example:: http/standard/award-cancel-winner.http
   :code:

Разом з ним скасовується договір:

.. http:example:: http/standard/contracts-after-cancel.http
   :code:

Після цього переможцем лоту можна визначити іншого учасника:

.. http:example:: http/standard/confirm-new-winner.http
   :code:


.. index:: Налаштування угоди

Налаштування угоди
------------------

В режимі Е-Контрактінгу угода створюється безпосередньо в системі угод. Угоду можна активувати лише після завершення періоду оскарження рішення про переможця.

Більше дізнатись про роботу з Е-Контрактінгом в системі угод можна в розділі :ref:`contracting_tutorial`.

Після активації угод по всіх лотах закупівля переходить у ``complete``:

.. http:example:: http/standard/tender-complete.http
   :code:


Скасування закупівлі
--------------------

Замовник може скасувати оприлюднену закупівлю (у статусі `active.awarded`).

Для цього потрібно виконати наступні кроки:

1. Підготувати запит на скасування.
2. Наповнити його протоколом про причини скасування.
3. Пройти період оскарження (триває 10 днів).
4. Скасувати закупівлю через подані причини.

Запит на скасування, який не пройшов активації (4-й крок), не матиме сили, тобто, для скасування закупівлі буде обов’язковим не тільки створити заявку, але і активувати її.

Для відміни скасування закупівлі, вам потрібно оновити статус скасування до `unsuccessful` з `draft` чи `pending`.

Дивіться структуру запиту :ref:`cancellation` для більш детальної інформації.

Формування запиту на скасування
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Необхідно передати змінні `reason` та `reasonType`, `status` у стані `draft`.

При скасуванні, замовник має визначити один з типів reasonType: `noObjectiveness`, `unFixable`, `noDemand`, `expensesCut`, `dateViolation` або `noLocalization`. Інші типи не приймаються:

.. http:example:: http/standard/prepare-cancellation-invalid-reason.http
   :code:

`id` генерується автоматично і повертається у додатковому заголовку відповіді `Location`.

.. http:example:: http/standard/prepare-cancellation.http
   :code:

Можна виправити тип на будь-який що вказаний вище.

.. http:example:: http/standard/update-cancellation-reasonType.http
   :code:

Наповнення протоколом та іншою супровідною документацією
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Цей крок обов'язковий. Без документів не можна оновити статус скасування.

Завантажити вміст файлу

.. http:example:: http/standard/upload-cancellation-doc.http
   :code:

Проходження періоду оскарження
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Для того щоб перейти до періоду оскарження потрібно змінити статус скасування з `draft` на `pending`.

Перед активацією запиту на скасування закупівлі необхідно додати файл підпису до `cancellation`. Якщо нема файлу підпису під час активації скасування, ми побачимо помилку:

.. http:example:: http/standard/cancellation-sign-doc-is-required.http
   :code:

Файл підпису повинен мати `documentType: cancellationReport` та `title: *.p7s`. Додамо такий документ:

.. http:example:: http/standard/upload-cancellation-report-doc.http
   :code:

Змінимо статус скасування з `draft` на `pending`:

.. http:example:: http/standard/pending-cancellation.http
   :code:

Коли скасування закупівлі в статусі `pending` замовнику забороняються всі дії по закупівлі.

Активація запиту та скасування закупівлі
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Якщо період оскарження (триває 10 днів) скінчився та не було ніяких скарг на скасування закупівлі або скарги були скасовані, то скасування автоматично змінює статус на `active`:

.. http:example:: http/standard/active-cancellation.http
   :code:

Закупівля переходить у статус `cancelled`:

.. http:example:: http/standard/tender-cancelled.http
   :code:
