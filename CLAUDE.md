# فهرست دیده‌شده‌ها

مخزن فهرست فیلم، سریال و انیمه‌هایی که کاربر دیده. کاربر فقط اسم‌ها را (معمولاً فارسی و از کلاینت اندروید) می‌گوید.

## روند افزودن
1. `git pull`
2. اطلاعات و شناسه‌ها را با جست‌وجوی وب پیدا و تأیید کن؛ از حافظه ننویس.
3. اگر عنوان چند گزینه داشت (بازسازی، هم‌نام، فصل نامشخص) بپرس. بقیه‌ی موارد را معطل نکن.
4. اگر مورد از قبل هست، همان را به‌روز کن.
5. `python3 build.py` (اعتبارسنجی و ساخت README.md)
6. کامیت و push روی `main`.
7. کوتاه گزارش بده: چه اضافه شد و چه چیزی مبهم ماند.

README.md خودکار است؛ دستی ویرایش نکن.

## دسته‌بندی
- `anime.json`: انیمه‌ی ژاپنی و دانگوا (انیمیشن چینی).
- `movies.json`: فیلم‌ها، از جمله انیمیشن غیر از ژاپنی و چینی.
- `series.json`: سریال‌ها؛ هر سریال یک مورد.

## قالب مشترک
| فیلد | توضیح |
|---|---|
| `title_original` | نام اصلی به زبان و خط خود اثر |
| `title_en` | نام انگلیسی؛ اگر اثر انگلیسی است همان نام اصلی |
| `title_fa` | نام رایج فارسی یا `null` |
| `year` | سال اولین پخش |
| `country` | فهرست کدهای دوحرفی کشور سازنده، مثل `["US", "GB"]` |
| `genres` | فهرست ژانرهای انگلیسی. فیلم و سریال: IMDb یا TMDB. انیمه: ژانرهای AniList (اولین فصل؛ در داده‌های قدیمی از برچسب‌های MAL) |
| `ids` | `imdb` (مثل `tt0816692`)، `tvdb` (عدد)، `tmdb` (عدد). شناسه‌ای که وجود ندارد ننویس و در گزارش بگو |
| `status` | `completed`، `watching`، `on_hold`، `dropped`؛ پیش‌فرض `completed` |
| `my_rating` | ۱ تا ۱۰ یا `null` |
| `watched_at` | `YYYY` یا `YYYY-MM` یا `YYYY-MM-DD` یا `null` |
| `note` | یادداشت کاربر |
| `added_at` | تاریخ افزودن به فهرست `YYYY-MM-DD` |
| `progress` | سریال نصفه: `{"season": 2, "episode": 5}`؛ اگر کامل دیده `null` |

## انیمه
هر اثر یک مورد با قالب مشترک و `format` برابر `series` یا `movie`.

- `movie` (فیلم مستقل): `ids` علاوه بر سه شناسه‌ی بالا `mal` و `anilist` دارد.
- `series`: شناسه‌های کل سریال در `ids` و فصل‌ها در `seasons`. هر مدخل MAL (فصل، OVA، ویژه، فیلم وابسته) یک عضو است، فقط اگر کاربر دیده:

| فیلد فصل | توضیح |
|---|---|
| `number` | شماره‌ی فصل؛ برای OVA و مانند آن `null` |
| `format` | `tv`، `ova`، `ona`، `special`، `movie` |
| `title_en`، `year` | نام و سال همان مدخل |
| `ids` | `mal` و `anilist` (و `imdb`/`tvdb`/`tmdb` فقط اگر مدخل جداگانه دارد) |
| `status`، `my_rating`، `watched_at`، `note` | مثل بالا |
| `progress` | فصل نصفه: `{"episode": 5}` |

امتیاز، تاریخ تماشا و یادداشت فقط از گفته‌ی کاربر؛ حدس نزن.

## اسکریپت `add.py` (برای Termux)
شناسه‌ها و فیلدها را از TMDB، AniList و (اختیاری) TheTVDB می‌گیرد و در JSON می‌نویسد. بدون وابستگی.

راه‌اندازی یک‌بار:
```
pkg install python git
git clone https://github.com/a-zangooei/watched && cd watched
mkdir -p ~/.config
printf 'TMDB_KEY=...\nTVDB_KEY=...\n' > ~/.config/watched.env
```
`TMDB_KEY` از themoviedb.org (Settings ← API) و `TVDB_KEY` از thetvdb.com؛ دومی اختیاری است.

استفاده:
```
python3 add.py "Interstellar" --rating 9
python3 add.py "Death Note" --type anime --seasons main
python3 add.py -f list.txt --yes --commit     # خط‌ها: عنوان | year=2014 | rating=9 | type=anime
python3 add.py "..." --dry-run                # فقط نشان بده
python3 -m unittest tests.test_add            # آزمون بدون شبکه
```
- نوع خودکار تشخیص داده می‌شود؛ انیمیشن ژاپنی/چینی به `anime.json` می‌رود. نوع اشتباه را با `--type` بده.
- فصل‌های انیمه از روابط AniList ساخته می‌شود؛ `number` ترتیبی است و اگر با شماره‌گذاری رایج فرق دارد باید دستی اصلاح شود.
- امتیاز، تاریخ و یادداشت فقط از گزینه‌های خط فرمان؛ اسکریپت حدس نمی‌زند.
- اگر مورد از قبل باشد به‌روز می‌شود، نه تکراری.
