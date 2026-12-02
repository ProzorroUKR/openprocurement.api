.. _negotiatedwithoutpriornotice_tutorial_accelerated:

Туторіал: скорочена переговорна процедура (``procedure.accelerated`` = ``true``)
================================================================================

.. index:: Tender

Конфігурація
------------

Набір можливих значень конфігурації для ``negotiatedWithoutPriorNotice``:

.. csv-table::
   :file: csv/accelerated/config.csv
   :header-rows: 1

Для скороченої процедури ``awardComplainDuration`` = ``5``.

Дозволені значення `procuringEntity.kind`
-----------------------------------------

.. csv-table::
   :file: csv/accelerated/kind.csv
   :header-rows: 1

Створення закупівлі
-------------------

Разом з ``procurementMethodType`` = ``negotiatedWithoutPriorNotice`` обов'язково передається вид
``procedure.accelerated`` = ``true``. Значення конфігурації мають відповідати виду: для скороченої процедури
період оскарження рішення про переможця - 5 днів, тому ``awardComplainDuration`` = ``10`` відхиляється:

.. http:example:: http/accelerated/tender-post-invalid-config.http
   :code:

Підстава ``urgentNecessity`` (нагальна потреба) дозволена лише для скороченої процедури. Для стандартної
процедури вона відхиляється:

.. http:example:: http/accelerated/tender-post-invalid-cause.http
   :code:

Введемо коректні data та config атрибути у поданому тілі:

.. http:example:: http/accelerated/tender-post-attempt-json-data.http
   :code:

Закупівля створена в статусі `draft`.

Подальші кроки збігаються зі стандартною процедурою (:ref:`negotiatedwithoutpriornotice_tutorial_standard`),
відрізняється лише тривалість періоду оскарження рішення про переможця.


.. index:: Awarding

Додавання учасників переговорів
-------------------------------

Поки закупівля в статусі ``draft``, замовник додає всіх учасників, з якими проводились переговори:

.. http:example:: http/accelerated/create-award.http
   :code:

.. http:example:: http/accelerated/create-award-2.http
   :code:


Визначення переможця та оприлюднення
------------------------------------

Додамо файл підпису до аварду переможця:

.. http:example:: http/accelerated/award-add-notice-document.http
   :code:

Та файл підпису повідомлення до закупівлі:

.. http:example:: http/accelerated/add-notice-document.http
   :code:

Замовник визначає переможця. Період оскарження ``complaintPeriod`` для скороченої процедури - 5 календарних днів:

.. http:example:: http/accelerated/confirm-winner.http
   :code:

Закупівля оприлюднена:

.. http:example:: http/accelerated/tender-active-awarded.http
   :code:


Розгляд інших учасників
-----------------------

Учасник, який не став переможцем, переводиться в статус ``considered``:

.. http:example:: http/accelerated/award-considered.http
   :code:


.. index:: Налаштування угоди

Налаштування угоди
------------------

В режимі Е-Контрактінгу угода створюється безпосередньо в системі угод. Угоду можна активувати лише після завершення періоду оскарження рішення про переможця.

Більше дізнатись про роботу з Е-Контрактінгом в системі угод можна в розділі :ref:`contracting_tutorial`.

Після активації угоди закупівля переходить у ``complete``:

.. http:example:: http/accelerated/tender-complete.http
   :code:
