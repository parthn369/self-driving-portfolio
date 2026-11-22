"""
Fetch the current market inputs the fundamental methods need, from public pages:

  US Large Cap        CAPE, dividend yield      multpl.com (Shiller method, daily)
  Intl developed      CAPE, CAPE normal         Siblis Research "Global ex-U.S." (monthly)
                      dividend yield            iShares MSCI EAFE ETF (EFA): 12m yield + fee
  Emerging markets    CAPE, CAPE normal         Siblis Research "Emerging markets" (monthly)
                      dividend yield            iShares MSCI Emerging Markets ETF (EEM): 12m yield + fee
  REITs               dividend yield            Nareit REIT Industry Financial Snapshot
  Rates               10Y term premium          Federal Reserve Kim-Wright model (FRED THREEFYTP10;
                                                needs FRED_API_KEY)
  Growth              real GDP growth 2027-31   IMF World Economic Outlook (DataMapper API):
                                                EAFE countries GDP-weighted; emerging & developing group

Every value comes back with its source URL, the "as of" date the page states, and
a status: OK, FAILED (with the reason) or OUT_OF_RANGE (parsed but implausible).
Web pages change layout without notice; a parser that breaks reports FAILED rather
than guessing. `refresh()` writes config/market_inputs_fetched.yaml and keeps the
previous good value, marked stale, for anything that could not be fetched.
"""

import re
import statistics
from datetime import date, datetime
from html import unescape
from pathlib import Path

import requests
import yaml

from cma.ips import CONFIG_DIR

FETCHED_FILE = CONFIG_DIR / "market_inputs_fetched.yaml"
STALE_DAYS = 45                   # older than this is flagged stale
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                         "AppleWebKit/537.36 Chrome/140 Safari/537.36"}
PLAUSIBLE = {                     # reject parsed values outside these ranges
    "cape": (5, 70), "cape_normal": (5, 70), "dividend_yield_pct": (0.2, 12.0),
    "term_premium_pct": (-2.0, 5.0), "real_gdp_growth_pct": (-3.0, 10.0),
}
# MSCI EAFE countries (developed ex-US, ex-Canada), IMF ISO codes
EAFE = ["JPN", "GBR", "FRA", "DEU", "CHE", "NLD", "SWE", "DNK", "ITA", "ESP", "AUS", "HKG",
        "SGP", "FIN", "BEL", "NOR", "ISR", "IRL", "NZL", "AUT", "PRT"]
GROWTH_YEARS = ["2027", "2028", "2029", "2030", "2031"]

URLS = {
    "multpl_cape": "https://www.multpl.com/shiller-pe",
    "multpl_yield": "https://www.multpl.com/s-p-500-dividend-yield",
    "siblis_ex_us": "https://siblisresearch.com/data/global-markets-ex-us/",
    "siblis_em": "https://siblisresearch.com/data/emerging-markets-valuations/",
    "ishares_efa": "https://www.ishares.com/us/products/239623/ishares-msci-eafe-etf",
    "ishares_eem": "https://www.ishares.com/us/products/239637/ishares-msci-emerging-markets-etf",
    "nareit": "https://www.reit.com/data-research/reit-market-data/reit-industry-financial-snapshot",
}


# ------------------------------------------------------------------ helpers

def _get(url):
    r = requests.get(url, headers=HEADERS, timeout=40)
    r.raise_for_status()
    return r.text


def _text(page):
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", page, flags=re.S)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", page)))


def _tables(page):
    out = []
    for tb in re.findall(r"<table[^>]*>(.*?)</table>", page, re.S):
        rows = []
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S):
            cells = [re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", c))).strip()
                     for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)]
            if cells:
                rows.append(cells)
        out.append(rows)
    return out


def _parse_date(s, formats):
    for f in formats:
        try:
            return datetime.strptime(s.strip(), f).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date '{s}'")


def _value(v, as_of, source):
    return {"value": v, "as_of": as_of.isoformat(), "source": source, "status": "OK"}


def _failed(source, err):
    return {"value": None, "as_of": None, "source": source, "status": "FAILED",
            "reason": f"{type(err).__name__}: {err}"[:300]}


# ------------------------------------------------------------------ sources

def fetch_multpl():
    """US CAPE and dividend yield. The page shows e.g. '4:00 PM EDT, Fri Oct 16'
    without a year, so the year is today's (or last year's if that date is ahead)."""
    out = {}
    for field, key, label in [("cape", "multpl_cape", "Current Shiller PE Ratio"),
                              ("dividend_yield_pct", "multpl_yield", "Current Yield")]:
        url = URLS[key]
        try:
            txt = _text(_get(url))
            m = re.search(re.escape(label) + r"\s*:\s*([\d.]+)%?.*?,\s*\w{3}\s+(\w{3}\s+\d{1,2})", txt)
            if not m:
                raise ValueError(f"'{label}' not found on the page")
            d = _parse_date(f"{m.group(2)} {date.today().year}", ["%b %d %Y"])
            if d > date.today():
                d = d.replace(year=d.year - 1)
            out[field] = _value(float(m.group(1)), d, url)
        except Exception as e:
            out[field] = _failed(url, e)
    return out


def fetch_siblis(region):
    """CAPE for 'Global ex-U.S.' or 'Emerging markets', plus a region-specific
    normal CAPE = CAPE x (10-year median trailing P/E / current trailing P/E)."""
    key = "siblis_ex_us" if region == "Global ex-U.S." else "siblis_em"
    url = URLS[key]
    out = {}
    try:
        page = _get(url)
        m = re.search(r"Data through (\d{1,2} \w+ \d{4})", _text(page))
        if not m:
            raise ValueError("'Data through <date>' not found")
        as_of = _parse_date(m.group(1), ["%d %B %Y", "%d %b %Y"])
        tables = _tables(page)

        summary = next(t for t in tables if t and t[0][:1] == ["Index"] and "CAPE" in t[0])
        hdr = summary[0]
        row = next(r for r in summary[1:] if r[0].startswith(region))
        cape = float(row[hdr.index("CAPE")])
        trailing_now = float(row[hdr.index("Trailing P/E")])
        out["cape"] = _value(cape, as_of, url)

        hist = next(t for t in tables if t and t[0][:1] == ["Month"] and region in t[0])
        col = hist[0].index(region)
        year_ends = [float(r[col]) for r in hist[2:] if re.match(r"\d{4} Dec", r[0])]
        if len(year_ends) < 5:
            raise ValueError(f"only {len(year_ends)} years of P/E history")
        normal = cape * statistics.median(year_ends) / trailing_now
        out["cape_normal"] = _value(round(normal, 2), as_of, url)
        out["cape_normal"]["method"] = (f"CAPE x median trailing P/E of {len(year_ends)} year-ends "
                                        f"({statistics.median(year_ends):.2f}) / current {trailing_now:.2f}")
    except Exception as e:
        out.setdefault("cape", _failed(url, e))
        out["cape_normal"] = _failed(url, e)
    return out


def fetch_ishares(key):
    """Dividend yield ≈ fund's 12-month trailing yield + expense ratio
    (fund payouts are net of the fee)."""
    url = URLS[key]
    try:
        txt = _text(_get(url))
        m = re.search(r"12m Trailing Yield as of (\w{3} \d{1,2}, \d{4})\s*([\d.]+)%", txt)
        f = re.search(r"Expense Ratio[^%]{0,80}?([\d.]+)%", txt)
        if not m or not f:
            raise ValueError("12m trailing yield or expense ratio not found")
        as_of = _parse_date(m.group(1), ["%b %d, %Y"])
        v = _value(round(float(m.group(2)) + float(f.group(1)), 2), as_of, url)
        v["method"] = f"12m trailing yield {m.group(2)}% + expense ratio {f.group(1)}%"
        return {"dividend_yield_pct": v}
    except Exception as e:
        return {"dividend_yield_pct": _failed(url, e)}


def fetch_nareit():
    url = URLS["nareit"]
    try:
        txt = _text(_get(url))
        m = re.search(r"([\d.]+)%\s*FTSE Nareit All Equity REITs", txt)
        d = re.search(r"Data as of (\w+ \d{1,2}, \d{4})", txt)
        if not m or not d:
            raise ValueError("All Equity REITs yield or 'Data as of' date not found")
        return {"dividend_yield_pct": _value(float(m.group(1)),
                                             _parse_date(d.group(1), ["%B %d, %Y"]), url)}
    except Exception as e:
        return {"dividend_yield_pct": _failed(url, e)}


def fetch_term_premium():
    """Kim-Wright 10-year term premium (Federal Reserve Board), latest daily value."""
    import os
    url = "https://api.stlouisfed.org/fred/series/observations"
    source = "FRED THREEFYTP10 (Kim-Wright 10-year term premium, Federal Reserve Board)"
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"term_premium_pct": _failed(source, ValueError("FRED_API_KEY not set"))}
    try:
        r = requests.get(url, params={"series_id": "THREEFYTP10", "api_key": key, "file_type": "json",
                                      "sort_order": "desc", "limit": 10}, timeout=40)
        r.raise_for_status()
        obs = [o for o in r.json()["observations"] if o["value"] not in (".", "")]
        o = obs[0]
        return {"term_premium_pct": _value(round(float(o["value"]), 3),
                                           date.fromisoformat(o["date"]), source)}
    except Exception as e:
        return {"term_premium_pct": _failed(source, e)}


def fetch_imf_growth():
    """IMF WEO real GDP growth forecasts, average of 2027-2031:
    developed ex-US = EAFE countries weighted by 2026 GDP in USD; EM = IMF
    'emerging market and developing economies' group (OEMDC)."""
    base = "https://www.imf.org/external/datamapper/api/v1"
    source = "IMF World Economic Outlook via DataMapper API (NGDP_RPCH, NGDPD)"
    out = {}
    try:
        g = requests.get(f"{base}/NGDP_RPCH/{'/'.join(EAFE + ['OEMDC'])}", timeout=60).json()["values"]["NGDP_RPCH"]
        w = requests.get(f"{base}/NGDPD/{'/'.join(EAFE)}", timeout=60).json()["values"]["NGDPD"]
        avg = lambda d: sum(d[y] for y in GROWTH_YEARS) / len(GROWTH_YEARS)  # noqa: E731
        num = den = 0.0
        for c in EAFE:
            if c in g and c in w and all(y in g[c] for y in GROWTH_YEARS) and "2026" in w[c]:
                num += avg(g[c]) * w[c]["2026"]
                den += w[c]["2026"]
        if den == 0:
            raise ValueError("no EAFE countries with complete data")
        today = date.today()
        out["intl_real_gdp_growth_pct"] = _value(round(num / den, 3), today, source)
        out["intl_real_gdp_growth_pct"]["method"] = "EAFE countries, GDP-weighted, mean of 2027-2031 forecasts"
        out["em_real_gdp_growth_pct"] = _value(round(avg(g["OEMDC"]), 3), today, source)
        out["em_real_gdp_growth_pct"]["method"] = "IMF emerging & developing economies group, mean of 2027-2031"
    except Exception as e:
        out["intl_real_gdp_growth_pct"] = _failed(source, e)
        out["em_real_gdp_growth_pct"] = _failed(source, e)
    return out


# ------------------------------------------------------------------ orchestration

def fetch_all():
    """Fetch everything. Returns {section: {field: record}} plus checks."""
    sections = {
        "us_large_cap": fetch_multpl(),
        "intl_developed": {**fetch_siblis("Global ex-U.S."), **fetch_ishares("ishares_efa")},
        "emerging_markets": {**fetch_siblis("Emerging markets"), **fetch_ishares("ishares_eem")},
        "reits": fetch_nareit(),
        "rates": fetch_term_premium(),
        "growth": fetch_imf_growth(),
    }
    today = date.today()
    for fields in sections.values():
        for field, rec in fields.items():
            if rec["status"] != "OK":
                continue
            key = "real_gdp_growth_pct" if field.endswith("real_gdp_growth_pct") else field
            lo, hi = PLAUSIBLE.get(key, (float("-inf"), float("inf")))
            if not lo <= rec["value"] <= hi:
                rec["status"] = "OUT_OF_RANGE"
                rec["reason"] = f"{rec['value']} outside plausible range [{lo}, {hi}]"
                rec["value"] = None
                continue
            age = (today - date.fromisoformat(rec["as_of"])).days
            rec["age_days"] = age
            rec["stale"] = age > STALE_DAYS
    return sections


def refresh(path=FETCHED_FILE):
    """Fetch, keep the previous good value (marked stale) for anything that
    failed, and write the fetched-inputs file. Returns the merged records."""
    previous = yaml.safe_load(Path(path).read_text()) if Path(path).exists() else {}
    new = fetch_all()
    for section, fields in new.items():
        for field, rec in fields.items():
            if rec["status"] == "OK":
                continue
            old = (previous.get(section) or {}).get(field) or {}
            if old.get("value") is not None:
                rec.update({"value": old["value"], "as_of": old["as_of"],
                            "status": f"{rec['status']} - using previous value",
                            "stale": True})
    header = ("# AUTO-GENERATED by cma/market_data.py (fetch_market_inputs.ipynb) on "
              f"{date.today().isoformat()}. Do not edit by hand: put manual overrides in "
              "market_inputs.yaml, which always wins over this file.\n")
    Path(path).write_text(header + yaml.safe_dump(new, sort_keys=False, width=110))
    return new


def summary_rows(sections):
    rows = []
    for section, fields in sections.items():
        for field, rec in fields.items():
            rows.append({"section": section, "field": field, "value": rec.get("value"),
                         "as_of": rec.get("as_of"), "status": rec.get("status"),
                         "stale": rec.get("stale"), "note": rec.get("method") or rec.get("reason", ""),
                         "source": rec.get("source")})
    return rows
