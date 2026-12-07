// The printable book page is only built when BOOK=1 (see tools/make_book.py).
export default { permalink: process.env.BOOK === "1" ? "/book/" : false };
