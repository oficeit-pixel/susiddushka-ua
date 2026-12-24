# Аудит SEO та UX · СусіДДушка
2026-12-24 · інформаційна вітрина, без оформлення замовлень.
## Зміни
- `index.html`: метадані, canonical, Open Graph/X, статична добірка й Product/ItemList, фільтр бренду, лише фото, швидкий перегляд, список запиту, FAQ, інформативні alt.
- `full-catalog.html`: метадані, Organization/WebSite/CollectionPage, JSON-LD ItemList/Product лише реально показаних позицій, фільтри, швидкий перегляд і список запиту, fallback для JavaScript.
- `request-list.js` / `request-list.css`: спільний список запиту в localStorage, модальні вікна, текстовий експорт, ручне поширення, доступність і стилі.
- `robots.txt`, `sitemap.xml`: дві канонічні URL з префіксом /susiddushka-ua/.
- `full-catalog.json`: без змін, 5262 унікальні SD-SKU.
## Ризики та обмеження
GitHub Pages проект розміщений у підкаталозі. Роботи читають robots.txt в корені origin (/robots.txt); файл під /susiddushka-ua/ сам по собі не керує скануванням хоста. Подати sitemap.xml через Search Console для перевіреної властивості URL-prefix; на власному домені перенести robots.txt до кореня. Пошукова індексація JS-каталогу не гарантована; для масштабованої індексації варто генерувати окремі статичні URL товарів у майбутньому. Розмітка Product описова, без Offers, aggregateRating, availability, checkout. Не стверджує право на rich results. Невідомі габарити, об'єм і комплектацію не вигадуємо. Список не є кошиком: ніякі відомості не відправляються до натискання користувачем кнопки поширення.
## Чекліст перед деплоєм
- [ ] Дві сторінки: HTTP 200, canonical, title/description, OG та JSON-LD; sitemap XML валідний, лише канонічні URL.
- [ ] Рівно один H1, відсутність помилок CSP, коректна вкладеність заголовків.
- [ ] Пошук SD-SKU, фільтри за категорією, брендом, віком, доступністю та фото; комбінація фільтрів; порожні результати, очищення, сортування, сторінки.
- [ ] Швидкий перегляд із фото та без; невідомі параметри позначені; Escape/Tab і повернення фокуса.
- [ ] Додати, видалити і повторно додати товар; число у шапці; переходи між сторінками й перезавантаження; порожній список, зіпсоване/заблоковане localStorage.
- [ ] Текстовий експорт має лише публічні SD-SKU; Telegram відкривається тільки за дією користувача. Не надсилати тестових заявок.
- [ ] Перевірити 320, 390, 768 та 1280 px: відсутність горизонтального прокручування, видимість клавіатурного фокуса.
- [ ] Наявність і ціни довідкові; відсутність кнопки оформлення/оплати; приватні коди і джерело фіда не розкриваються.

## CRO / SEO-UX, 24.12.2026 — clean informational showcase

**Scope:** both pages under `/susiddushka-ua/`. 50 featured cards, 5 470 in the full data file (5 246 with actual photo), unchanged SKU/price/description/availability/photo paths and gallery ordering. No checkout, order creation, payments or promised stock.

### Changed files
- `index.html`: quiet status badge, clean brand banner (pause remains in footer), four scenario presets, grouped advanced filters, consistent placeholders/card priorities/Telegram controls, FAQ, all 50 featured Product records and stable anchors.
- `full-catalog.html`: same clean card layout and presets, compact informative status, collapsible additional filters, lookup URL `?sku=SD-…`, per-item inquiry action, FAQ, dynamic ItemList/Product without Offers.
- `storefront-cro.css`: shared responsive, keyboard-focusable controls, image ratios, title/description clamp, contrast, action hierarchy, reduced-motion.
- `catalog-presets.js`: explicit-only specs, deterministic scenario selection, safe local photo URLs and neutral category placeholders.
- `request-list.js`: compatible localStorage list, name/brand/SKU/indicative UAH price, copy and Telegram draft, quick-view details, empty and oversized lists, existing gallery and focus restoration.
- `SEO-UX-REPORT.md`: this report. Existing `robots.txt` and `sitemap.xml`, canonical, Open Graph/Twitter and informational Organization/WebSite schema retained. Project-path robots file does not control the domain-root robots policy; sitemap URLs are project-scoped.

### Checks before release
- JS syntax, exact CSP inline hashes and self-only external scripts.
- 7 categories/51 subcategories, 5 470 SKU/5 246 with photographs unchanged, all 50 featured product JSON records and original photo references exactly unchanged.
- Presets on the full data: 10 verified 3–5-year toys (review excluded), 21 glass/kitchen, 36 bathroom/storage, 1 376 school/creative items (review excluded). No age or dimensions inferred.
- 1 H1 per page, unique HTML IDs, descriptive title/metadata, 50 stable featured Product anchors, canonical URLs, no fake Offers or in-stock markup.
- Safe photo path accepts numbered gallery angles; rejects remote/path traversal. Spec extraction tested for litres, dimensions, battery capacity and watts.
- Telegram share links follow https://core.telegram.org/api/links#share-links: prepared text with product name, brand, SKU, indicative price; user selects a writable chat. The public news channel is not confirmed as a writable customer chat. No automatic message is sent. Long links fall back to full text copy. Direct delivery requires a verified seller chat or bot.

### Post-deploy manual checklist
1. Open both pages; confirm the hero, photos, price and short informational status; open FAQ and price details.
2. Use each preset, combine brand/photo/age/season, reset, price sort, SKU lookup, 25 per page and zero results.
3. Test both quick views: explicit size/volume, notes without pen or bowl, SKU, price basis, actual status. Show next photo and zoom, then Escape.
4. Add/remove an item, open list, copy, reload/navigate between pages, check empty state and old localStorage entry. Open Telegram composer without sending; test overflow with a long list.
5. Check 320–390px and desktop for horizontal overflow, contrast, focus visibility and dialog escape; check images and browser console.
6. Verify sitemap/canonical URLs, JSON-LD count and absence of Offers; confirm no purchase/stock promise. Compare deployed data hash to base.
