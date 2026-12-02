.. _kind-details:


Назви типу замовника (kindDetails)
==================================

Поруч з полем ``kind`` в об'єктах ``procuringEntity`` та ``buyers`` вказується поле :ref:`KindDetails` з назвами типу замовника з довідника `organizations/kind.json <https://github.com/ProzorroUKR/standards/blob/master/organizations/kind.json>`_:

* ``title`` - назва українською мовою, обов'язкова
* ``title_en`` - назва англійською мовою, обов'язкова для тендерів, що публікуються англійською мовою (``procedure.euPublished: true``)

Поле ``kindDetails`` обов'язкове для тендерів, планів та рамкових угод, створених після релізу. Для об'єктів, створених раніше, ``kindDetails`` не вимагається, в тому числі при їх редагуванні.

Якщо ``kindDetails`` не вказано, ми побачимо помилку:

.. http:example:: ./http/kind-details/tender-post-kind-details-required.http
   :code:

Значення ``title`` та ``title_en`` мають збігатися зі значеннями довідника для вказаного ``kind``:

.. http:example:: ./http/kind-details/tender-post-kind-details-invalid.http
   :code:

Успішне створення тендера з ``kindDetails``:

.. http:example:: ./http/kind-details/tender-post-kind-details.http
   :code:

Поля ``kind`` та ``kindDetails`` можна змінювати лише поки тендер перебуває в статусі ``draft``. При зміні ``kind`` необхідно змінити і ``kindDetails``:

.. http:example:: ./http/kind-details/tender-patch-kind-without-kind-details.http
   :code:

.. http:example:: ./http/kind-details/tender-patch-kind-details.http
   :code:

Після публікації тендера зміна ``procuringEntity.kind`` чи ``procuringEntity.kindDetails`` неможлива, система повертає помилку ``Can't change procuringEntity.kindDetails in a public tender``.

Договір успадковує ``kindDetails`` з тендера (``buyer``), угода - з рамкової угоди (``procuringEntity``). Якщо в тендері чи рамковій угоді є лише ``kind``, ``kindDetails`` не успадковується.
