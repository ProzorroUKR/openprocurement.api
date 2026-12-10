
.. include:: defs.hrst

.. index:: KindDetails

.. _KindDetails:

KindDetails
===========

Назви типу замовника (поле ``kind``) з довідника `organizations/kind.json <https://github.com/ProzorroUKR/standards/blob/master/organizations/kind.json>`_.

Значення полів мають збігатися зі значеннями довідника для вказаного ``kind``.

Схема
-----

:title:
    рядок, обов’язковий

    Назва типу замовника українською мовою.

:title_en:
    рядок

    Назва типу замовника англійською мовою.

    Обов’язкове для тендерів, що публікуються англійською мовою (``procedure.euPublished: true``).

Правила
-------

* ``kindDetails`` обов’язкове поруч з ``kind`` для :ref:`tender`, :ref:`plan` та :ref:`framework`, створених після релізу (константа ``KIND_DETAILS_REQUIRED_FROM``). Для об’єктів, створених раніше, ``kindDetails`` не вимагається, в тому числі при їх редагуванні.
* У тендері ``procuringEntity.kind`` та ``procuringEntity.kindDetails`` можна змінювати лише в статусі ``draft``.
* Договори (``contracts``) успадковують ``kindDetails`` з тендера, угоди (``agreements``) - з рамкової угоди (``frameworks``). Якщо в джерелі є лише ``kind``, ``kindDetails`` не успадковується.
