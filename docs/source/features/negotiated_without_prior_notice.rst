.. _negotiated_without_prior_notice:

negotiatedWithoutPriorNotice (DRAFT)
====================================

Загальний опис
--------------

- Створити новий тип закупівлі (``procurementMethodType``) ``negotiatedWithoutPriorNotice`` - переговорна процедура без попередньої публікації відповідно до Закону №4888 (набирає чинності 01.03.2027).
- Новий тип живе в модулі ``openprocurement.tender.limited`` поряд з ``reporting``, ``negotiation`` та ``negotiation.quick`` і базується на ``negotiation``.
- Об'єднати стандартну та скорочену переговорну процедуру в один тип. Вид процедури задається полем ``procurementAspects`` (``["quick"]`` / ``["standard"]``). Різниця - тільки строки: оскарження аварду (5 / 10 к.д.) та укладання договору (20 / 35 к.д.).
- Фіксувати в системі всіх учасників, з якими проводились переговори, а не тільки переможця (новий кінцевий статус аварду ``considered``). Аварди створюються в чернетці тендера, активація переможця автоматично публікує тендер (``active.awarded``).
- Статуси тендера: ``draft`` → ``active.awarded`` → ``complete`` (або ``cancelled``). Статусу ``unsuccessful`` немає ні в тендера, ні в лотів, ні в авардів.

`Закон України №4888-IX «Про публічні закупівлі», стаття 51 <https://zakon.rada.gov.ua/laws/show/4888-20#n1057>`_


Загальний план
--------------

Standards
~~~~~~~~~

- Конфігурація нової процедури
- Словник підстав ``causeDetails``
- Правила критеріїв
- Дозволені типи замовників
- Новий тип у словнику ``procurementMethodType``
- Новий статус аварду
- Значення ``quick`` / ``standard`` у словнику ``procurementAspects``
- Реліз standards і оновлення версії в ``pyproject.toml`` та ``uv.lock`` ЦБД

API ЦБД
~~~~~~~

- Створити новий тип тендера в модулі limited

  - Зареєструвати новий ``procurementMethodType``
  - Додати новий тип у переліки limited процедур
  - Підстави ``causeDetails`` за схемою ``LAW4888``
  - Статус тендера ``active.awarded`` замість ``active``
  - Обов'язкове повідомлення з КЕП і поле ``noticePublicationDate``
  - Створення авардів у чернетці, автоматичний перехід в ``active.awarded`` при активації переможця
  - Новий статус аварду ``considered``, заборона ``unsuccessful``
  - Стандартна / скорочена процедура: ``procurementAspects`` + ``awardComplainDuration``
  - Підстави скасування (``dateViolation`` без перевірки строку)
  - Повний набір тестів процедури по аналогії з ``negotiation``

- Налаштувати роботу контрактів
- Оновлення документації

  - Туторіал нової процедури
  - Конфігурація нової процедури

Standards - Налаштувати для нового типу процедури словники
-----------------------------------------------------------

1. Налаштувати конфігурації для створення процедури відповідно до ТЗ
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/tree/master/data_model/schema/TenderConfig

``negotiatedWithoutPriorNotice.json`` - копія ``negotiation.json``, крім ``awardComplainDuration``:

.. code-block:: json

   "awardComplainDuration": {
     "type": "integer",
     "enum": [5, 10],
     "default": 10
   }

- ``10`` - стандартна процедура
- ``5`` - скорочена процедура (раніше ``negotiation.quick``)

2. Налаштувати словник підстав
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/tree/master/codelists/tender/tender_cause_details

``negotiatedWithoutPriorNotice.json`` - 13 підстав статті 51, ``scheme: "LAW4888"``:

- ``twiceUnsuccessful``
- ``artPurchase``
- ``technicalReasons``
- ``intProperty``
- ``urgentNecessity``
- ``researchAndDevelopment``
- ``additionalPurchase``
- ``gasExchangeTrading``
- ``supplierUnderLiquidation``
- ``contestWinner``
- ``additionalConstruction``
- ``managedAccessMedicines``
- ``timberExchangeTrading``

3. Налаштувати перелік критеріїв
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Обов'язкових критеріїв немає, тому зробити пустим масивом (як у ``negotiation``)

https://github.com/ProzorroUKR/standards/tree/master/criteria/rules

4. Налаштувати перелік дозволених типів організацій
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/blob/master/organizations/kind_procurementMethodType_mapping.json

Перелік значень для нового типу процедури (як у ``negotiation``, але без ``social``):

.. code-block:: json

   [
     "authority",
     "general",
     "special",
     "defense"
   ]

5. Додати новий тип у словник типів процедур
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/blob/master/codelists/tender/tender_procurement_method_type.json

.. code-block:: json

   {
     "negotiatedWithoutPriorNotice": {
       "autoInitiated": false,
       "procurementMethod": "limited",
       "name_uk": "Переговорна процедура без попередньої публікації",
       "name_en": "Negotiated procedure without prior publication"
     }
   }

6. Додати новий статус аварду
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/blob/master/data_model/schema/Award.json

Додати ``considered`` («Розглянуто») до переліку статусів аварду.

7. Додати значення ``procurementAspects``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

https://github.com/ProzorroUKR/standards/blob/master/codelists/tender/tender_procurement_aspects.json

Поле тендера ``procurementAspects`` і словник ``tender_procurement_aspects.json`` додаються задачею CS-22762 (відкриті торги, значення ``UA`` / ``EU``). Додати в словник два значення для нового типу:

.. code-block:: json

   {
     "quick": {
       "procurementMethodType": ["negotiatedWithoutPriorNotice"],
       "name_uk": "Скорочена переговорна процедура",
       "name_en": "Accelerated negotiated procedure"
     },
     "standard": {
       "procurementMethodType": ["negotiatedWithoutPriorNotice"],
       "name_uk": "Стандартна переговорна процедура",
       "name_en": "Standard negotiated procedure"
     }
   }

Опис (``description_uk`` / ``description_en``) - за аналогією з ``UA`` / ``EU``.


ЦБД - Зареєструвати новий ``procurementMethodType``
---------------------------------------------------

Новий тип додається в модуль ``openprocurement.tender.limited`` так само, як ``negotiation.quick``.

1. Константа в ``tender/limited/constants.py``:

.. code-block:: python

   NEGOTIATED_WITHOUT_PRIOR_NOTICE = "negotiatedWithoutPriorNotice"

2. Плагін в ``tender/limited/includeme.py``:

.. code-block:: python

   def includeme_negotiated_without_prior_notice(config):
       LOGGER.info("Init tender.limited.negotiatedWithoutPriorNotice plugin.")
       config.scan("openprocurement.tender.limited.procedure.views")

3. Реєстрація плагіна в ``pyproject.toml`` (``[tool.openprocurement.modules]``) та в ``plugins =`` файлів ``tests.ini``:

- ``tender/limited/tests/tests.ini``
- ``planning/api/tests/tests.ini``
- ``relocation/api/tests/tests.ini``

4. В'юхи

Кожна в'юха в ``tender/limited/procedure/views/`` має окремий ``@resource`` на кожен ``procurementMethodType``. Додати ресурс для нового типу у всіх в'юхах, де є ``negotiation.quick``, з новими стейт класами:

.. code-block:: python

   @resource(
       name="negotiatedWithoutPriorNotice:Tenders",
       collection_path="/tenders",
       path="/tenders/{tender_id}",
       procurementMethodType=NEGOTIATED_WITHOUT_PRIOR_NOTICE,
       description="negotiatedWithoutPriorNotice tenders",
       accept="application/json",
   )
   class NegotiatedWithoutPriorNoticeTenderResource(TendersResource):
       state_class = NegotiatedWithoutPriorNoticeTenderDetailsState
       serializer_class = LimitedTenderBaseSerializer

5. Стейт класи

Унаслідувати стейт класи нового типу від стейт класів ``negotiation`` (``NegotiationTenderDetailsState``, ``NegotiationAwardState``, ``NegotiationCancellationState`` і т.д.) і перевизначити тільки атрибути, описані нижче.

ЦБД - Переліки limited процедур
---------------------------------------------

Додати новий тип у:

- ``tender/core/constants.py``: ``LIMITED_PROCUREMENT_METHOD_TYPES``, ``FIRST_STAGE_PROCUREMENT_TYPES``
- ``planning/api/constants.py``: ``PROCEDURES["limited"]``
- ``relocation/api/procedure/validation.py``: мапінг типу на стейт клас
- ``api/constants.py``:

  - ``TENDER_CONFIG_JSONSCHEMAS``
  - ``PROCUREMENT_METHOD_TYPE_TO_CAUSE_DETAILS_MAPPING`` та ``PROCUREMENT_METHOD_TYPE_TO_CAUSE_DETAILS_MAPPING_ALL``
  - ``TENDER_CRITERIA_RULES``

- ``contracting/core/procedure/state/contract.py``:

  - ``check_tender_status_method`` (мапінг типу на ``check_negotiation_tender_status_method``)
  - ``validate_contract_pending_patch`` (перевірка ``tender_type in ("negotiation", "negotiation.quick")``)

- ``contracting/core/procedure/validation.py``: ``limited_procedures``

ЦБД - Підстави ``causeDetails``
-------------------------------

1. Додати нову схему в ``LimitedCauseScheme`` (``tender/limited/procedure/models/tender_base.py``) та в ``choices`` поля ``LimitedCauseDetails.scheme``:

.. code-block:: python

   class LimitedCauseScheme(StrEnum):
       DECREE_1178 = "DECREE1178"
       LAW_922 = "LAW922"
       DECREE_1275 = "DECREE1275"
       LAW_4888 = "LAW4888"

2. Для нового типу ``causeDetails`` обов'язкове; поля ``cause``, ``causeDescription*`` заборонені (працює наявний ``LimitedCauseDetailsMixin``).
   Довідник у новому форматі: ``title``, ``title_en``, ``archive``, ``accelerated``, ``legislation``. Модель
   ``NegotiatedWithoutPriorNoticeCauseDetails``: ``code``, ``title`` (обов'язкові), ``title_en``, ``scheme``,
   ``legislation``; ``description`` та ``uri`` відсутні. ``enrich_cause_details`` для записів з ``legislation``
   копіює ``title_en``, ``legislation`` та бере ``scheme`` з ``legislation[0].scheme``; ``title`` зберігається як передано.

3. Підстави для змін до договору: окремого словника для ``LAW4888`` поки немає, тому використати типи ``DECREE1178`` (аналогічно до ``DECREE1275`` → ``DECREE1178``):

.. code-block:: python

   CAUSE_TO_RATIONALE_TYPES_MAPPING = {
       "LAW922": RATIONALE_TYPES_LAW_922,
       "DECREE1178": RATIONALE_TYPES_DECREE_1178,
       "DECREE1275": RATIONALE_TYPES_DECREE_1178,
       "LAW4888": RATIONALE_TYPES_DECREE_1178,
   }

Те саме для ``CAUSE_TO_RATIONALE_TYPES_MAPPING_ALL`` (``RATIONALE_TYPES_DECREE_1178_ALL``).

ЦБД - Стандартна / скорочена процедура
--------------------------------------

Вид процедури позначається полем тендера ``procurementAspects``, яке додається для ``openTendering`` в CS-22762:

- ``["standard"]`` - стандартна процедура
- ``["quick"]`` - скорочена процедура



- ``ProcurementAspectsRulesMixin`` уже входить в ``TenderDetailsMixin``, від якого наслідуються стейт класи limited. Достатньо задати комбінації:

  .. code-block:: python

     procurement_aspects_combinations = (["quick"], ["standard"])

- поле не додається в patch модель, тому змінити його після створення не можна (як в ``openTendering``)
- поле вже є в ``listing_allowed_fields`` фіду тендерів

Що додати:

- поле в моделі ``PostTender`` і ``Tender`` нового типу (як в ``openTendering``): ``procurementAspects = ListType(StringType(choices=["quick", "standard"]), required=True, min_size=1)``; в інших limited типах поля немає, тому там воно буде ``Rogue field``
- тривалість ``award.complaintPeriod`` визначається конфігурацією ``awardComplainDuration`` (5 або 10 к.д.), тому перевірити відповідність при створенні: ``["quick"]`` ↔ ``5``, ``["standard"]`` ↔ ``10``. Конфіг після створення не змінюється, тому перевірки на POST достатньо

Як в ``openTendering`` (``openTendering.UA`` / ``.EU``), для варіантів є окремі схеми конфігурації в стандартах: ``negotiatedWithoutPriorNotice.accelerated`` (``awardComplainDuration`` = 5) і ``negotiatedWithoutPriorNotice.standard`` (= 10), а базова ``negotiatedWithoutPriorNotice`` дозволяє обидва значення. Окремі стейт класи не потрібні: стейт обирає додаткову схему за ``procedure.accelerated`` (``get_extra_config_schema_name``), і ядро перевіряє конфіг за нею.

ЦБД - Статуси тендера
---------------------

Нова процедура не має статусу ``active``. Тендер публікується автоматично - при активації першого аварду (переможця):

- ``draft`` → ``active.awarded`` - автоматично при ``pending`` → ``active`` першого аварду (див. «Аварди»); PATCH статусу тендера замовником не використовується
- ``active.awarded`` → ``complete`` - автоматично після активації контрактів
- ``draft`` / ``active.awarded`` → ``cancelled`` - скасування

Ні тендер, ні лот, ні авард не можуть мати статус ``unsuccessful``:

- в ``negotiation`` лот стає ``unsuccessful``, тільки якщо його останній авард ``unsuccessful``, а тендер - коли всі лоти ``unsuccessful`` / ``cancelled`` (``check_contracts_lot_statuses``); тендер без лотів ``unsuccessful`` не стає ніколи
- в новому типі перехід аварду ``pending`` → ``unsuccessful`` заборонено (його замінює ``considered``), тому ``unsuccessful`` лотів і тендерів немає
- якщо договір не укладено - лот / тендер скасовується (в т.ч. з підставою ``dateViolation``)

Атрибути стейт класів, де ``"active"`` треба замінити на ``"active.awarded"``:

.. code-block:: python

   # tender details
   patch_status_choices = ("draft",)  # в active.awarded тендер переходить тільки через активацію аварду
   tender_patch_allowed_statuses = ("draft", "active.awarded")
   lot_operation_allowed_tender_statuses = ("draft", "active.awarded")
   contract_template_name_patch_statuses = ("draft", "active.awarded")

   # awards
   award_post_allowed_tender_statuses = ("draft",)
   award_patch_allowed_tender_statuses = ("draft", "active.awarded")
   award_document_allowed_tender_statuses = ("draft", "active.awarded")

Також перевірити дозволені статуси тендера в стейт класах:

- документів тендера
- документів, майлстоунів та скарг аварду
- скарг на скасування та їх документів

ЦБД - Повідомлення і ``noticePublicationDate``
----------------------------------------------

Тендер публікується при активації першого аварду, тому перевірки публікації виконуються в цей момент (в стейт класі аварду), а не при PATCH статусу тендера:

- вимагати документ повідомлення з КЕП (логіка ``validate_notice_doc_required``, ``notice_doc_required_check = True``)
- встановити ``noticePublicationDate`` = ``datePublished`` першої версії документа підпису повідомлення (якщо їх кілька - найраніша). Зараз ``validate_notice_doc_required`` встановлює туди поточний час запиту - для нового типу перевизначити.

Активація також вимагає підпис рішення по аварду (``sign_award_required``), тобто в момент публікації перевіряються обидва документи.

ЦБД - Аварди
------------

Авардами фіксуються всі учасники переговорів. Переможець отримує ``active``, решта - ``considered``. Результат переговорів записується в ``award.description``.

Флоу
~~~~

1. ``draft`` (тендер не оприлюднений):

   - замовник створює аварди всіх учасників переговорів по всіх лотах (``pending``), редагує їх і додає документи
   - приймає рішення тільки по одному аварду - активує переможця (``pending`` → ``active``); позначати ``considered`` в ``draft`` не можна
   - активація переможця автоматично переводить тендер в ``active.awarded`` (див. «Повідомлення і ``noticePublicationDate``»), створюються ``complaintPeriod`` і контракт

2. ``active.awarded`` (тендер оприлюднений):

   - створювати аварди не можна
   - рішення по решті авардів: ``considered`` для учасників, що не стали переможцями; ``active`` для переможців інших лотів
   - якщо авард переможця скасовано (``active`` → ``cancelled``), можна активувати інший ``pending`` авард цього лоту; якщо ``pending`` авардів не залишилось - лот / тендер тільки скасовується

.. note::
    В ``negotiation`` аварди створюються тільки в ``active`` (``award_post_allowed_tender_statuses = ("active",)``). Жодна процедура зараз не дозволяє створювати аварди в ``draft``.

Перехід в ``active.awarded``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

В core тендер переходить в ``active.awarded`` в ``recalculate_period_and_change_tender_status`` (``tender/core/procedure/awarding.py``), але цю логіку не можна перевикористати:

- вона викликається тільки з ``add_next_award`` - генерації авардів по ставках; в процедурі без ставок вона переводить лоти в ``unsuccessful``
- в core тендер переходить, коли переможець є в кожному лоті, а тут - при першій активації
- core переходить з ``active.qualification``, пише ``awardPeriod.endDate`` (в limited немає ``awardPeriod``) і повертає тендер в ``active.qualification`` при скасуванні переможця

Тому в ``award_status_up`` нового типу: при ``pending`` → ``active``, якщо тендер в ``draft`` - перевірки публікації і ``self.get_change_tender_status_handler("active.awarded")(tender)`` (так само award змінює статус тендера в ``cfaselectionua``).

Стейт клас
~~~~~~~~~~

Стейт клас аварду наслідувати від core ``AwardStateMixin``, а не від ``NegotiationAwardState`` - так більше логіки береться з core і менше коду:

.. code-block:: python

   class NegotiatedWithoutPriorNoticeAwardState(AwardStateMixin, NegotiationTenderState):
       post_data_model = ...  # limited award models + "considered"
       patch_data_model = ...
       data_model = ...

       award_post_allowed_tender_statuses = ("draft",)
       award_patch_allowed_tender_statuses = ("draft", "active.awarded")
       award_next_award_on_status_change = False  # core generates awards from bids
       award_items_allowed = False  # no bids -> no award items (as limited)
       award_eligible_required_for_activation = False  # as negotiation: eligible is not required for activation
       award_cancel_lot_awards_on_satisfied_complaint = False  # see the note below

       def award_status_up(self, before, after, award):
           ...  # considered, no unsuccessful, draft -> active.awarded

Що береться з core без коду:

- ``award.period`` - 5 робочих днів на рішення від створення аварду (``award_has_period``). Як і в інших процедурах, період інформаційний: ні валідації, ні хронограф його не перевіряють, рішення після ``endDate`` не блокується. Період стартує зі створення аварду, тобто ще в ``draft``, до оприлюднення тендера
- продовження розгляду до 20 робочих днів майлстоуном ``extensionPeriod`` (:ref:`awarding_prolongation`): в ``@resource`` майлстоунів аварду вказати ``state_class = AwardExtensionMilestoneState`` з core як є, без підкласу (тільки ``extensionPeriod``, без ``24h`` - учасники переговорної процедури не мають доступу до системи). Його статуси ``("active.qualification", "active.awarded")`` не перевизначаємо, тому продовження доступне тільки в ``active.awarded``. Для переможця в ``draft`` воно не потрібне: тендер ще не оприлюднений, а ``award.period`` ні на що не впливає
- підпис рішення при активації (``sign_award_required``), ``qualified = true`` для ``active``
- не більше одного ``active`` аварду на лот (``check_active_awards``)
- ``complaintPeriod`` і створення контракту при активації
- скарги на авард в ``active.awarded`` (стейт класи скарг - з core, без звуження limited до ``("active",)``)

Що не переносимо з ``NegotiationAwardState``:

- ``validate_create_new_award``, ``validate_award_same_lot_id`` - забороняють другий ``pending`` авард у лоті, а тут в ``draft`` створюються аварди всіх учасників
- ``validate_award_lot_cancellation`` (тільки для тендерів до 2020 року)
- атрибути, що не мають сенсу без ``unsuccessful`` авардів: ``award_unsuccessful_cancel_allowed``, ``award_complaint_period_on_unsuccessful``, ``award_stand_still_working_days``, ``generate_award_milestones``

Моделі
~~~~~~

Нові моделі аварду в ``tender/limited/procedure/models/award.py`` на основі ``LimitedAward``, ``LimitedPatchAward``:

.. code-block:: python

   status = StringType(choices=["pending", "active", "considered", "cancelled"])

Переходи статусів
~~~~~~~~~~~~~~~~~

Перевизначити ``award_status_up``:

- ``pending`` → ``active`` - переможець (в ``draft`` - тільки один, з публікацією тендера); далі логіка core: підпис, ``complaintPeriod``, контракт
- ``pending`` → ``considered`` - тільки в ``active.awarded``
- ``active`` → ``cancelled`` - логіка core
- ``pending`` → ``unsuccessful`` - заборонено: закон не передбачає дискваліфікації учасників переговорної процедури

``considered`` - кінцевий статус (як ``unsuccessful``, ``cancelled``): з нього немає переходів, в т.ч. в ``cancelled``.

Валідації
~~~~~~~~~

- ``description`` обов'язковий при виході з ``pending``
- один постачальник не може мати більше одного аварду на лот
- скарги на ``considered`` аварди заборонені

ЦБД - Завершення лоту / тендеру
-------------------------------

``LimitedContractStateMixing.check_contracts_lot_statuses`` (``contracting/core/procedure/state/contract.py``) визначає результат лоту за **останнім** авардом лоту. Для нового типу останнім може бути ``considered`` авард, створений після переможця.

Змінити логіку: лот завершується, якщо в ньому є ``active`` авард з ``active`` контрактом, незалежно від порядку авардів.

OCDS (``tender/core/procedure/schema/ocds.py``): статус аварду передається як є. ``considered`` не входить в OCDS codelist статусів аварду - мапити в ``unsuccessful``.

ЦБД - Строки укладання та оприлюднення договору
-----------------------------------------------

Строки і як вони покриваються в ЦБД:

.. list-table::
   :header-rows: 1

   * - Параметр
     - ``quick``
     - ``standard``
     - ЦБД
   * - Період оскарження
     - 5 к.д.
     - 10 к.д.
     - ``config.awardComplainDuration``
   * - Укладання договору: не раніше
     - 5 к.д.
     - 10 к.д.
     - вже працює: ``_validate_contract_signing_before_due_date`` не дає активувати контракт до ``award.complaintPeriod.endDate``
   * - Укладання договору: не пізніше
     - 20 к.д.
     - 35 к.д.
     - не відстежується (як у ТЗ)
   * - Доступність підстави п.5 ч.8 ст.51 (``dateViolation``)
     - 20 к.д.
     - 35 к.д.
     - не відстежується: підстава доступна в будь-який момент, як у ``negotiation``
   * - Оприлюднення інформації про укладений договір
     - 5 к.д.
     - 10 к.д.
     - не відстежується; обидві дати є в даних (``contract.dateSigned`` і дата активації контракту), тому порушення строку може визначити моніторинг / майданчик

ЦБД - Скасування
----------------

Перелік підстав скасування для нового типу:

- ``noObjectiveness`` - п.1 ч.8 ст.51
- ``unFixable`` - п.2 ч.8 ст.51
- ``noDemand`` - п.3 ч.8 ст.51
- ``expensesCut`` - п.4 ч.8 ст.51
- ``dateViolation`` - п.5 ч.8 ст.51

Це той самий перелік, що й ``NegotiationCancellationStateMixin._after_release_reason_types``, але без ``noLocalization``: зараз ``validate_possible_reason_types`` додає ``noLocalization`` для всіх типів після ``NO_LOCALIZATION_CANCELLATION_REASON_FROM``. Перевизначити ``validate_possible_reason_types`` в стейт класі скасування нового типу, щоб прибрати ``noLocalization``.

Строк для ``dateViolation`` (20 / 35 к.д.) не перевіряється - як у ``negotiation``, підстава доступна в будь-який момент.

.. note::
    Дата набрання чинності Законом №4888 (заборона створення старих типів процедур і т.п.) буде додана пізніше однією константою для всіх нових процедур. В рамках цієї задачі константа не додається.

Тести та документація
---------------------

- Тести нового типу на основі тестів ``negotiation`` (``tender/limited/tests``); тендер в ``active.awarded`` отримується активацією аварду в ``draft``
- Тести на створення авардів у ``draft``, автоматичний перехід в ``active.awarded`` (і заборону рішень ``considered`` / другої активації в ``draft``), скасування переможця після задоволеної скарги, ``award.period`` і ``extensionPeriod``, ``considered`` авард, заборону ``unsuccessful``, ``procurementAspects``, ``noticePublicationDate``, підстави скасування, завершення лоту з довільним порядком авардів
- Тести контрактінгу та планування для нового типу
- Туторіал: ``docs/tests/test_tender_limited.py`` + сторінка в ``docs/source/tendering/limited``
- Конфігурація: ``docs/tests/test_tender_config.py`` (``pmts``)
- Переклади ``.po``
