"""Ядро поиска цен: магазины, товары, оркестрация по сетям.

Каждая сеть реализует два шага:
  - ``find_stores(chain, lat, lng, city)`` — магазины рядом с точкой;
  - ``search_products(chain, store, term)`` — товары по термину в магазине.

Ошибки одной сети не ломают остальные: каждая изолирована try/except.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import httpx

from price_tools import config


# --------------------------------------------------------------------------- #
# Модель данных
# --------------------------------------------------------------------------- #
@dataclass
class Store:
    chain: str
    code: str
    name: str
    address: str
    lat: float
    lng: float
    meters: float = 0.0


@dataclass
class Product:
    chain: str
    store_code: str
    store_address: str
    name: str
    price: float          # в рублях
    available: bool = True
    url: str = ""


@dataclass
class ChainResult:
    chain: str
    label: str
    stores: list[Store] = field(default_factory=list)
    products: list[Product] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class ChainUnavailable(RuntimeError):
    """Сеть недоступна (нет сессии, блок, ошибка API)."""


# --------------------------------------------------------------------------- #
# HTTP-хелперы
# --------------------------------------------------------------------------- #
def _client(headers: dict | None = None) -> httpx.Client:
    h = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    if headers:
        h.update(headers)
    return httpx.Client(headers=h, timeout=config.TIMEOUT, follow_redirects=False)


def _haversine(lat1, lng1, lat2, lng2) -> float:
    """Расстояние в метрах."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _sort_stores(stores: list[Store]) -> list[Store]:
    return sorted(stores, key=lambda s: s.meters)


def _within(stores: list[Store], meters: float) -> list[Store]:
    return [s for s in stores if s.meters <= meters]


# --------------------------------------------------------------------------- #
# Магнит
# --------------------------------------------------------------------------- #
def _magnit_stores(lat, lng, city) -> list[Store]:
    url = "https://magnit.ru/webgate/v1/stores-facade/search/detail"
    body = {
        "filters": {"query": city, "storeTypeListV2": ["MM", "GM", "ME"]},
        "pagination": {"offset": 0, "size": 200},
        "sorting": {"sortBy": "SORT_BY_CITY", "sortType": "SORT_TYPE_ASC"},
    }
    with _client(config.MAGNIT_HEADERS) as c:
        r = c.post(url, json=body)
        r.raise_for_status()
        data = r.json()
    out = []
    for it in data.get("data", []):
        if not it.get("isActive"):
            continue
        st = it.get("storeTypeV2")
        if st not in ("MM", "GM", "ME"):
            continue
        ext = it.get("externalId", {})
        code = ext.get("storeCode")
        coords = it.get("coordinates", {})
        la, lo = coords.get("latitude"), coords.get("longitude")
        if not code or la is None or lo is None:
            continue
        out.append(Store(
            chain="magnit", code=code, name="Магнит",
            address=it.get("address", ""), lat=la, lng=lo,
            meters=_haversine(lat, lng, la, lo),
        ))
    return _sort_stores(out)


def _magnit_products(store: Store, term: str) -> list[Product]:
    url = "https://magnit.ru/webgate/v2/goods/search"
    body = {
        "filters": [],
        "includeAdultGoods": True,
        "pagination": {"offset": 0, "limit": 36},
        "sort": {"order": "asc", "type": "price"},
        "term": term,
        "storeCode": store.code,
        "storeType": "1",
        "catalogType": "1",
    }
    with _client(config.MAGNIT_HEADERS) as c:
        r = c.post(url, json=body)
        r.raise_for_status()
        data = r.json()
    out = []
    for it in data.get("items", []):
        price = it.get("price")
        if not price:
            continue
        out.append(Product(
            chain="magnit", store_code=store.code, store_address=store.address,
            name=it.get("name", ""), price=price / 100.0,
            available=(it.get("quantity") or 0) > 0,
            url=f"https://magnit.ru/product/{it.get('id')}",
        ))
    return out


# --------------------------------------------------------------------------- #
# Лента
# --------------------------------------------------------------------------- #
def _lenta_mcp(client: httpx.Client, name: str, arguments: dict) -> dict:
    """Вызов инструмента MCP-сервера Ленты (JSON-RPC) с повтором на 429."""
    import time as _time
    url = "https://mcp.lenta.com/mcp"
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    r = None
    for attempt in range(4):
        r = client.post(url, json=payload)
        if r.status_code != 429:
            break
        _time.sleep(1.5 * (attempt + 1))  # экспоненциальный бэк-офф
    r.raise_for_status()
    body = r.json()
    if body.get("error"):
        raise ChainUnavailable(f"MCP Лента: {body['error']}")
    result = body.get("result", {})
    if result.get("isError"):
        raise ChainUnavailable("MCP Лента: ошибка инструмента")
    content = result.get("content", [])
    texts = [c for c in content if c.get("type") == "text"]
    if not texts:
        raise ChainUnavailable("MCP Лента: пустой ответ")
    import json as _json
    data = _json.loads(texts[0]["text"])
    if not data.get("ok"):
        raise ChainUnavailable(f"MCP Лента: {data.get('error')}")
    return data.get("data", {})


def _lenta_stores(lat, lng, city) -> list[Store]:
    out = []
    with _client() as c:
        page = 1
        while page <= 100:
            data = _lenta_mcp(c, "storefront_stores_list", {"city": city, "page": page})
            items = data.get("items", [])
            for it in items:
                if not it.get("pickupAvailable"):
                    continue
                la, lo = it.get("latitude"), it.get("longitude")
                if la is None or lo is None:
                    continue
                out.append(Store(
                    chain="lenta", code=str(it.get("id")), name="Лента",
                    address=it.get("address", ""), lat=la, lng=lo,
                    meters=_haversine(lat, lng, la, lo),
                ))
            total = data.get("total", 0)
            if page * 10 >= total or not items:
                break
            page += 1
    return _sort_stores(out)


def _lenta_products(store: Store, term: str) -> list[Product]:
    url = "https://integration.api.lenta.com/catalog/v1/items"
    params = {
        "stores": int(store.code), "channel": "locc", "retailBrand": "lo",
        "query": term, "limit": 100, "offset": 0,
    }
    with _client() as c:
        r = c.get(url, params=params)
        r.raise_for_status()
        data = r.json()
    out = []
    for it in data.get("items", []):
        prices = it.get("prices", {})
        price = prices.get("price")
        if not price:
            continue
        slug = it.get("slug", "")
        out.append(Product(
            chain="lenta", store_code=store.code, store_address=store.address,
            name=it.get("name", ""), price=price / 100.0,
            available=(it.get("count") or 0) > 0,
            url=f"https://lenta.com/product/{slug}-{it.get('id')}/" if slug else "",
        ))
    return out


# --------------------------------------------------------------------------- #
# АШАН
# --------------------------------------------------------------------------- #
def _auchan_stores(lat, lng, city) -> list[Store]:
    url = "https://www.auchan.ru/v3/shops/"
    with _client() as c:
        r = c.get(url)
        r.raise_for_status()
        data = r.json()
    out = []
    for it in data.get("shops", []):
        if it.get("is_visible") is False:
            continue
        if it.get("pickup") is None:
            continue
        la, lo = it.get("geo_lat"), it.get("geo_lon")
        if la is None or lo is None:
            continue
        la, lo = float(la), float(lo)
        out.append(Store(
            chain="auchan", code=str(it.get("merchant_id")), name=it.get("name", "АШАН"),
            address=it.get("address_string", ""), lat=la, lng=lo,
            meters=_haversine(lat, lng, la, lo),
        ))
    return _sort_stores(out)


def _auchan_products(store: Store, term: str) -> list[Product]:
    url = "https://www.auchan.ru/v3/search/"
    params = {"query": term, "merchant_id": int(store.code), "channel": "W"}
    body = {"sort": "default", "filters": {}, "pagination": {"limit": 40, "offset": 0}}
    with _client() as c:
        r = c.post(url, params=params, json=body)
        r.raise_for_status()
        data = r.json()
    out = []
    for it in data.get("products", []):
        price = (it.get("price") or {}).get("value")
        if not price:
            continue
        stock = it.get("stock", {})
        available = (
            it.get("active") is True
            and (stock.get("qty") or 0) > 0
            and not stock.get("not_available")
        )
        out.append(Product(
            chain="auchan", store_code=store.code, store_address=store.address,
            name=it.get("name", ""), price=float(price), available=available,
            url=f"https://www.auchan.ru/product/{it.get('code')}/" if it.get("code") else "",
        ))
    return out


# --------------------------------------------------------------------------- #
# METRO
# --------------------------------------------------------------------------- #
def _metro_stores(lat, lng, city) -> list[Store]:
    url = ("https://api.metro-cc.ru/api/v1/"
           "C98BB1B547ECCC17D8AEBEC7116D6/tradecenters?dark_stores=1")
    with _client() as c:
        r = c.get(url)
        r.raise_for_status()
        data = r.json()
    if not data.get("success"):
        raise ChainUnavailable("METRO: справочник магазинов не подтверждён")
    out = []
    for it in data.get("data", []):
        if it.get("dark_store"):
            continue
        coords = it.get("coordinates", {})
        la, lo = coords.get("latitude"), coords.get("longitude")
        if la is None or lo is None:
            continue
        out.append(Store(
            chain="metro", code=str(it.get("store_id")), name="METRO",
            address=it.get("address", ""), lat=la, lng=lo,
            meters=_haversine(lat, lng, la, lo),
        ))
    return _sort_stores(out)


def _metro_products(store: Store, term: str) -> list[Product]:
    url = "https://supergraph.metro-cc.ru/graphql"
    query = (
        "query { search(text:\"" + term + "\",type:searchAsYouType) { products("
        f"storeId:{store.code},from:0,size:100,inStock:true,sort:name,"
        'fieldFilters:[{field:"main_article",value:"0"}]) { total products { '
        "id name url images barcodes category{name} "
        "stocks{store_id value prices{offline{price}}} } } } }"
    )
    with _client() as c:
        r = c.post(url, json={"query": query})
        r.raise_for_status()
        data = r.json()
    if data.get("errors"):
        raise ChainUnavailable(f"METRO GraphQL: {data['errors']}")
    products = data["data"]["search"]["products"]["products"]
    out = []
    for it in products:
        stock = None
        for s in it.get("stocks", []):
            if str(s.get("store_id")) == store.code:
                stock = s
                break
        if stock is None:
            continue
        price = (stock.get("prices", {}).get("offline") or {}).get("price")
        if price is None:
            continue
        path = it.get("url", "")
        out.append(Product(
            chain="metro", store_code=store.code, store_address=store.address,
            name=it.get("name", ""), price=float(price),
            available=(stock.get("value") or 0) > 0,
            url=("https://online.metro-cc.ru" + path) if path else "",
        ))
    return out


# --------------------------------------------------------------------------- #
# Пятёрочка (нужна сессия)
# --------------------------------------------------------------------------- #
def _load_session(chain: str) -> dict:
    from price_tools import session_io

    try:
        return session_io.load_session(chain)
    except session_io.SessionError as e:
        raise ChainUnavailable(str(e)) from e


def _pyaterochka_stores(lat, lng, city) -> list[Store]:
    session = _load_session("pyaterochka")
    d = 2500.0 / 111320.0
    url = ("https://5d.5ka.ru/api/cita/v1/stores/map"
           f"?top_latitude={lat + d:.6f}&bottom_latitude={lat - d:.6f}"
           f"&left_longitude={lng - d:.6f}&right_longitude={lng + d:.6f}")
    with session_io_client(session) as c:
        r = c.get(url)
        _raise_if_blocked(r)
        data = r.json()
    items = None
    for key in ("shops", "items", "stores", "results", "data"):
        if isinstance(data.get(key), list):
            items = data[key]
            break
    if items is None:
        raise ChainUnavailable("Пятёрочка: не подтверждён формат списка магазинов")
    out = []
    for it in items:
        if it.get("has_store_catalog") is False:
            continue
        code = it.get("sap_code") or it.get("sapCode")
        coords = it.get("coordinates") or it.get("location") or it
        la, lo = coords.get("latitude", coords.get("lat")), coords.get("longitude", coords.get("lon"))
        if not code or la is None or lo is None:
            continue
        addr = it.get("address")
        if isinstance(addr, dict):
            addr = addr.get("full") or addr.get("formatted_address")
        out.append(Store(
            chain="pyaterochka", code=str(code), name="Пятёрочка",
            address=addr or "", lat=float(la), lng=float(lo),
            meters=_haversine(lat, lng, float(la), float(lo)),
        ))
    return _sort_stores(out)


def _pyaterochka_products(store: Store, term: str) -> list[Product]:
    session = _load_session("pyaterochka")
    url = (f"https://5d.5ka.ru/api/catalog/v3/stores/{store.code}/search"
           f"?q={term}&mode=store&include_restrict=true&limit=100&offset=0")
    with session_io_client(session) as c:
        r = c.get(url)
        _raise_if_blocked(r)
        data = r.json()
    items = data.get("products") or data.get("items") or []
    out = []
    for it in items:
        price = (it.get("prices") or {}).get("regular")
        if not price:
            continue
        slug = (it.get("slug") or "").strip("/")
        plu = it.get("plu", "")
        out.append(Product(
            chain="pyaterochka", store_code=store.code, store_address=store.address,
            name=it.get("name", ""), price=price / 100.0,
            available=it.get("is_available", False),
            url=f"https://5ka.ru/product/{slug}-{plu}/" if slug else "",
        ))
    return out


# --------------------------------------------------------------------------- #
# Перекрёсток (нужна сессия + заголовки)
# --------------------------------------------------------------------------- #
def _perekrestok_city_id(city: str, session: dict) -> int:
    url = f"https://www.perekrestok.ru/api/customer/1.4.1.0/geo/city?search={city}&limit=100"
    with session_io_client(session) as c:
        r = c.get(url)
        _raise_if_blocked(r)
        data = r.json()
    matches = [it for it in data.get("items", [])
               if _fold(it.get("title", "")) == _fold(city)]
    if len(matches) != 1:
        raise ChainUnavailable("Перекрёсток: город не подтверждён однозначно")
    return matches[0]["id"]


def _perekrestok_stores(lat, lng, city) -> list[Store]:
    session = _load_session("perekrestok")
    city_id = _perekrestok_city_id(city, session)
    out = []
    with session_io_client(session) as c:
        page = 1
        while page <= 1000:
            url = ("https://www.perekrestok.ru/api/customer/1.4.1.0/shop"
                   f"?cityId={city_id}&page={page}&perPage=100"
                   f"&orderBy=distance&orderDirection=asc&lat={lat}&lng={lng}")
            r = c.get(url)
            _raise_if_blocked(r)
            data = r.json()
            items = data.get("items", [])
            for it in items:
                if (it.get("city") or {}).get("id") != city_id:
                    continue
                coords = (it.get("location") or {}).get("coordinates", [0, 0])
                lo, la = coords[0], coords[1]
                out.append(Store(
                    chain="perekrestok", code=str(it.get("id")), name="Перекрёсток",
                    address=it.get("address", ""), lat=la, lng=lo,
                    meters=_haversine(lat, lng, la, lo),
                ))
            if not data.get("paginator", {}).get("nextPageExists"):
                break
            page += 1
    return _sort_stores(out)


def _perekrestok_products(store: Store, term: str) -> list[Product]:
    session = _load_session("perekrestok")
    with session_io_client(session) as c:
        r = c.get("https://www.perekrestok.ru/api/customer/1.4.1.0/catalog/tree")
        _raise_if_blocked(r)
        tree = r.json()
    nodes = tree.get("items") or tree.get("categories") or []
    cats = _find_categories(nodes, term)
    if not cats:
        raise ChainUnavailable(f"Перекрёсток: категория «{term}» не найдена")
    out = []
    with session_io_client(session) as c:
        for cid, _title in cats[:5]:
            url = ("https://www.perekrestok.ru/api/customer/1.4.1.0/catalog/product/feed"
                   f"?filter={{\"category\": {cid}}}&page=1&perPage=100"
                   "&orderBy=price&orderDirection=asc&withBestProductReviews=false")
            r = c.get(url)
            _raise_if_blocked(r)
            data = r.json()
            for it in data.get("items", []):
                pt = it.get("priceTag") or {}
                price = pt.get("grossPrice") or pt.get("price")
                if not price:
                    continue
                slug = (it.get("masterData") or {}).get("slug", "")
                pid = it.get("id")
                out.append(Product(
                    chain="perekrestok", store_code=store.code,
                    store_address=store.address, name=it.get("title", ""),
                    price=price / 100.0,
                    available=(it.get("balanceState") not in ("many", "few")),
                    url=f"https://www.perekrestok.ru/cat/{cid}/p/{slug}-{pid}" if slug else "",
                ))
    return out


def _fold(s: str) -> str:
    return (s or "").strip().lower().replace("ё", "е")


def _find_categories(nodes, term):
    """Рекурсивный поиск категорий по термину. Возвращает [(id, title)]."""
    found = []

    def walk(items):
        for node in items or []:
            cat = node.get("category") or node
            title = (cat.get("title") or "").lower()
            cid = cat.get("id")
            if term in title and cid is not None:
                found.append((cid, cat.get("title")))
            if node.get("children"):
                walk(node["children"])

    walk(nodes)
    return found


# --------------------------------------------------------------------------- #
# Сессии (httpx-клиент с cookies + заголовками)
# --------------------------------------------------------------------------- #
def session_io_client(session: dict) -> httpx.Client:
    """httpx-клиент с cookies и auth-заголовками из снятой сессии."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        "Accept": "application/json, text/event-stream",
        "Accept-Encoding": "gzip",
    }
    headers.update(session.get("headers") or {})
    client = httpx.Client(headers=headers, timeout=config.TIMEOUT, follow_redirects=False)
    for ck in session.get("cookies", []):
        kw = {"path": ck.get("path") or "/"}
        if ck.get("domain"):
            kw["domain"] = ck["domain"]
        client.cookies.set(ck["name"], ck["value"], **kw)
    return client


def _raise_if_blocked(r: httpx.Response) -> None:
    if r.status_code in (401, 403, 429):
        raise ChainUnavailable(f"HTTP {r.status_code}: сессия не принята")
    body = r.text.lstrip()[:200]
    if body.startswith("<") and "DOCTYPE" in body.upper():
        raise ChainUnavailable("HTML-ответ вместо JSON (антибот/сессия не принята)")


# --------------------------------------------------------------------------- #
# Реестр обработчиков
# --------------------------------------------------------------------------- #
_HANDLERS = {
    "magnit": (_magnit_stores, _magnit_products),
    "lenta": (_lenta_stores, _lenta_products),
    "auchan": (_auchan_stores, _auchan_products),
    "metro": (_metro_stores, _metro_products),
    "pyaterochka": (_pyaterochka_stores, _pyaterochka_products),
    "perekrestok": (_perekrestok_stores, _perekrestok_products),
}

RADIUS = {
    "magnit": 2000.0, "pyaterochka": 2000.0,
    "lenta": 10000.0, "auchan": 10000.0, "metro": 10000.0,
    "perekrestok": 100000.0,  # весь город
}


def _ensure_session(chain: str) -> None:
    if not config.CHAINS[chain]["needs_session"]:
        return
    if not config.session_path(chain).exists():
        raise ChainUnavailable(
            f"Нет сессии «{config.CHAINS[chain]['label']}». "
            f"Снимите её: ai-prices login {chain}"
        )


# --------------------------------------------------------------------------- #
# Оркестрация
# --------------------------------------------------------------------------- #
def search_prices(
    category: str,
    city: str,
    lat: float,
    lng: float,
    chains: list[str] | None = None,
    max_stores: int = 5,
) -> list[ChainResult]:
    """Ищет цены по категории в указанных сетях.

    Возвращает список ChainResult (по одному на сеть), каждая с магазинами,
    товарами или ошибкой. Ошибки одной сети не влияют на остальные.
    """
    term, keep = config.resolve_category(category)
    selected = chains or list(config.CHAINS)
    results: list[ChainResult] = []

    for chain in selected:
        if chain not in _HANDLERS:
            results.append(ChainResult(chain, chain, error=f"Неизвестная сеть: {chain}"))
            continue
        label = config.CHAINS[chain]["label"]
        find_stores, search_products = _HANDLERS[chain]
        try:
            _ensure_session(chain)
            stores = find_stores(lat, lng, city)
            stores = _within(stores, RADIUS.get(chain, 10000.0))[:max_stores]
            if not stores:
                results.append(ChainResult(
                    chain, label, error="Магазины не найдены рядом с точкой"))
                continue
            products: list[Product] = []
            for store in stores:
                try:
                    for p in search_products(store, term):
                        if keep(p.name):
                            products.append(p)
                except ChainUnavailable:
                    continue  # один магазин не подтвердился — пропускаем
            results.append(ChainResult(chain, label, stores=stores, products=products))
        except ChainUnavailable as e:
            results.append(ChainResult(chain, label, error=str(e)))
        except Exception as e:  # noqa: BLE001 — изолируем любую ошибку сети
            results.append(ChainResult(chain, label, error=f"{type(e).__name__}: {e}"))

    return results
