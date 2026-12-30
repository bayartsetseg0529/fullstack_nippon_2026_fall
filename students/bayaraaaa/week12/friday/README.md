# W12D05 · JOIN ба хувийн каталог

— 2D-ийн алдаа, 3A–3C-ийн үр дүн, 4A-ийн дөрвөн засвар, шалгасан холбоосууд.

## 2A–2E Асуулгуудын Шалгалт
- **2A (3 мөр):** `Хөх тэнгэр` — Номин, `Говийн шөнө` — Номин, `Цагаан сар` — Ганбат (`ORDER BY book.year`).
- **2B (1 JOIN):** `book.id = 5` үед `Хөх тэнгэр | 1987 | true | Номин`.
- **2C (3 ном):** `Цагаан сар`, `Цагаан шувуу`, `Говийн зам`. Java дээр `Author` нь номуудаа хадгалдаггүй бол `for (Book book : books)` давталтаар `book.getAuthor().getName().equals("Ганбат")` гэж шүүнэ.
- **2D (`ON`-гүй `JOIN`):** `SELECT book.title, author.name FROM book JOIN author;` -> `SQL Error [42601]: syntax error at or near ";"` (бичлэгийн дүрмийн алдаа).
- **2E (3 мөр):** Дорж (`Тал нутаг`, `Цагаан шувуу`), Оюун (`Хөх тэнгэр`).

## 3A–3C Үр Дүн
- **3A (4 мөр, нийлбэр 10):** Болд `2`, Ганбат `3`, Номин `3`, Сараа `2`.
- **3B (3 мөр):** Ганбат `1`, Номин `1`, Сараа `1`. **Болд гарахгүй** — `WHERE book.borrowed = TRUE` нь `GROUP BY`-ээс өмнө ажиллаж мөрүүдийг шүүсэн тул `0` мөр ч үүсээгүй.
- **3C (Index):** Эхэнд зөвхөн `book_pkey`; `CREATE INDEX book_author_id_idx ON book (author_id);` дараа `book_author_id_idx`, `book_pkey`.

## 4A Засвар ба Шалгасан Холбоосууд
- **4A засвар:** `<title>` нэмсэн, `<li>`-г `<p>` болгосон, `<label for="query">` болгож `id="query"`-тай тааруулсан, давхардсан `id="search"`-ийг `id="example"` болгосон.
- **Шалгасан холбоосууд:**
  - `book.author_id = author.id`
  - `loan.book_id = book.id`
  - `loan.member_id = member.id`


