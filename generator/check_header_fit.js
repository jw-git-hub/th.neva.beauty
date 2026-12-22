// Замер шапки одной страницы на одной ширине. Возвращает числа и признаки видимости;
// решение «помещается или нет» принимает check_header_fit.py.
// Аргумент {extraItems, withDropdown}: сколько копий самого длинного пункта меню добавить
// в меню перед замером (проверка запаса: в шапку должен поместиться ещё один пункт) и
// какого вида пункт копировать — с выпадающим списком (шеврон, подменю) или без него.
// Вид определяется по разметке: у пункта с выпадающим списком внутри есть .nav__menu.
async ({extraItems, withDropdown}) => {
  await document.fonts.ready;
  const HEADER_SELECTOR = ".site-header";
  const INNER_SELECTOR = ".site-header__inner";
  const NAV_SELECTOR = ".nav";
  const DROPDOWN_SELECTOR = ".nav__menu";
  const BURGER_SELECTOR = "[data-drawer-open]";
  const LOGO_FLOWER_SELECTOR = ".brand-mark__flower";
  const ITEM_SELECTORS = {
    logo: ".loc",
    nav: NAV_SELECTOR,
    langPill: ".lang-pill",
    cta: ".site-header__cta",
  };

  const header = document.querySelector(HEADER_SELECTOR);
  if (!header) return {hasHeader: false};
  const find = (selector) => header.querySelector(selector);
  const nav = find(NAV_SELECTOR);
  const widthOf = (element) => element.getBoundingClientRect().width;

  const hasDropdown = (item) => item.querySelector(DROPDOWN_SELECTOR) !== null;
  const widestItem = (kind) => [...nav.children]
    .filter((child) => hasDropdown(child) === kind)
    .reduce((widest, child) => (!widest || widthOf(child) > widthOf(widest)) ? child : widest, null);
  let spareItemMissing = false;
  if (extraItems > 0 && nav.checkVisibility()) {
    const widest = widestItem(withDropdown);
    spareItemMissing = widest === null;
    for (let copy = 0; copy < extraItems && widest; copy++) nav.appendChild(widest.cloneNode(true));
  }

  const inner = find(INNER_SELECTOR);
  const style = getComputedStyle(inner);
  const box = inner.getBoundingClientRect();
  const contentLeft = box.left + parseFloat(style.paddingLeft);
  const contentRight = box.right - parseFloat(style.paddingRight);
  const minGap = parseFloat(style.columnGap);
  const items = {};
  for (const [name, selector] of Object.entries(ITEM_SELECTORS)) {
    const element = find(selector);
    const rect = element.getBoundingClientRect();
    items[name] = {left: rect.left, right: rect.right, visible: element.checkVisibility()};
  }

  // Знак логотипа ужимается первым, когда места мало. Сжатие — разница между его
  // собственной шириной и той, что получилась в шапке. Запас считается при несжатом знаке:
  // свободное место внутри контейнера после ширин четырёх элементов и трёх минимальных зазоров.
  const flower = find(LOGO_FLOWER_SELECTOR);
  const squeezedWidth = widthOf(flower);
  flower.style.flexShrink = "0";
  const naturalWidth = widthOf(flower);
  const itemsWidth = Object.values(ITEM_SELECTORS).reduce((sum, selector) => sum + widthOf(find(selector)), 0);
  const freeSpace = contentRight - contentLeft - itemsWidth - minGap * (Object.keys(ITEM_SELECTORS).length - 1);
  flower.style.flexShrink = "";

  return {
    hasHeader: true,
    items,
    spareItemMissing,
    burgerVisible: find(BURGER_SELECTOR).checkVisibility(),
    contentLeft,
    contentRight,
    minGap,
    freeSpace,
    logoSqueeze: naturalWidth - squeezedWidth,
    navHeight: nav.getBoundingClientRect().height,
    tallestNavItemHeight: Math.max(...[...nav.children].map((child) => child.getBoundingClientRect().height)),
    navItemCount: nav.children.length,
    documentOverflow: document.documentElement.scrollWidth - innerWidth,
  };
}
