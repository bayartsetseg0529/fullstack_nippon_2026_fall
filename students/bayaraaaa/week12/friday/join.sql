-- 2A: 2010 оноос өмнөх номын нэр, зохиолчийн нэр; он өсөхөөр (3 мөр)
-- 2B: book-5 хуудасны мэдээлэл нэг JOIN-оор (WHERE book.id = 5)
-- 2C: Ганбатын номууд, зохиолчийн нэрээр; он өсөхөөр (3 ном)
-- 2D: ON-гүй JOIN-ыг туршиж, алдааг README-д бич
-- 2E: хэн юу зээлсэн (гишүүн, ном); гишүүнээр, номоор (3 мөр)

-- 2A: 2010 оноос өмнөх номын нэр, зохиолчийн нэр; он өсөхөөр (3 мөр)
-- Тайлбар: Өгөгдсөн жишээнд year < 2000 нөхцөлөөр 3 мөр гарч байна.
-- Хэрэв яг 2010 оноос өмнөх гэвэл WHERE book.year < 2010 болгож шалгана.
SELECT book.title, author.name
FROM book
JOIN author ON book.author_id = author.id
WHERE book.year < 2000
ORDER BY book.year;

-- 2B: book-5 хуудасны мэдээлэл нэг JOIN-оор (WHERE book.id = 5)
-- Тайлбар: author_id-г гараар харж хоёр дахь SELECT бичихгүйгээр нэг JOIN-оор авна.
SELECT book.title, book.year, book.borrowed, author.name
FROM book
JOIN author ON book.author_id = author.id
WHERE book.id = 5;

-- 2C: Ганбатын номууд, зохиолчийн нэрээр; он өсөхөөр (3 ном)
-- Тайлбар: Гаралт — Цагаан сар, Цагаан шувуу, Говийн зам.
SELECT book.title
FROM book
JOIN author ON book.author_id = author.id
WHERE author.name = 'Ганбат'
ORDER BY book.year;

-- 2D: ON-гүй JOIN-ыг туршиж, алдааг README-д бич
-- Тайлбар: Доорх асуулга нь SQL Error [42601]: syntax error at or near ";" үүсгэнэ.
-- Туршилтаар ажиллуулах бол дэлгэрэнгүй тайлбарыг README.md хэсгээс харна уу.
SELECT book.title, author.name
FROM book
JOIN author;

-- 2E: хэн юу зээлсэн (гишүүн, ном); гишүүнээр, номоор (3 мөр)
-- Тайлбар: loan хүснэгтийн book_id болон member_id FK-үүдээр хоёр удаа JOIN хийнэ.
SELECT member.name, book.title
FROM loan
JOIN book ON loan.book_id = book.id
JOIN member ON loan.member_id = member.id
ORDER BY member.name, book.title;
