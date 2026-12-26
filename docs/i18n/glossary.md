# English glossary (fixed vocabulary)

From the project owner. This file is the base for every English translation in the app:
any Arabic word below, singular or plural, is translated to the term on the right, exactly.

| Arabic | English |
| --- | --- |
| بجزة / بجزات | B.B |
| شيكارة / شكاير | S.B |
| تصدير | EXP |
| محلي | DOM |
| كنسة | KANSA |
| إخطار / إخطارات | Order |
| إخطارات المبيعات | seals Order |

## How to apply it

- The glossary term is used as-is inside longer labels: keep the term, put the English words around it.
  - «تجهيز بجزات التصدير» → EXP B.B preparation
  - «تجهيز شكاير التصدير» → EXP S.B preparation
  - «تجهيز شكاير المحلي» → DOM S.B preparation
  - «تحميل بجزات تصدير» → EXP B.B loading
  - «شكاير محلي» → DOM S.B
- It applies to every surface: nav labels, page titles, card and tile titles, table headers, status badges, units, hints and message strings.
- The Arabic source string never changes. Only the English value changes; the catalog key stays the Arabic text.
- Words not in the table are translated normally (طن → ton, هادر → waste, مخزن → store, وردية → shift, تجهيز → preparation, تسليم → delivery, تحميل → loading, مرتجع → return).
- Existing English that conflicts with this table is a defect: report it, then fix it once approved.
