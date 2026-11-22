"""Load and check the IPS (src/config/ips.yaml) and market inputs."""

from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


def load_ips(path=CONFIG_DIR / "ips.yaml"):
    ips = yaml.safe_load(Path(path).read_text())
    check_ips(ips)
    return ips


def load_market_inputs(path=CONFIG_DIR / "market_inputs.yaml",
                       fetched_path=CONFIG_DIR / "market_inputs_fetched.yaml"):
    """Manual inputs (market_inputs.yaml) merged with fetched ones
    (market_inputs_fetched.yaml, written by fetch_market_inputs.ipynb).
    A manual value that is not null always wins; otherwise the fetched value is
    used. Each section gets as_of/source describing where its numbers came
    from, and `_provenance` records manual vs fetched for every field."""
    manual = yaml.safe_load(Path(path).read_text())
    fetched = yaml.safe_load(Path(fetched_path).read_text()) if Path(fetched_path).exists() else {}
    provenance = {}
    for section, fields in (fetched or {}).items():
        sec = manual.setdefault(section, {})
        used_dates, used_sources = [], []
        for field, rec in fields.items():
            if sec.get(field) is not None:
                provenance[f"{section}.{field}"] = "manual"
                continue
            if rec.get("value") is None:
                provenance[f"{section}.{field}"] = f"missing ({rec.get('status')})"
                continue
            sec[field] = rec["value"]
            provenance[f"{section}.{field}"] = (f"fetched {rec['as_of']}"
                                               + (" (STALE)" if rec.get("stale") else ""))
            used_dates.append(rec["as_of"])
            used_sources.append(rec["source"])
        if used_dates and not sec.get("as_of"):
            sec["as_of"] = min(used_dates)            # the oldest number decides staleness
            sec["source"] = "fetched: " + "; ".join(dict.fromkeys(used_sources))
    manual["_provenance"] = provenance
    return manual


def asset_max(ips, asset):
    caps = ips["constraints"]["asset_max"]
    return caps.get(asset, caps["default_asset_max"])


def check_ips(ips):
    """Fail fast on an IPS that cannot be satisfied."""
    bench = ips["benchmark"]
    total = sum(bench.values())
    if abs(total - 1) > 1e-9:
        raise ValueError(f"IPS benchmark weights sum to {total:.4f}, not 1.0")
    lo, hi = ips["objective"]["volatility_band"]
    if lo >= hi:
        raise ValueError("IPS volatility band is empty")
    for group, (gmin, gmax) in ips["constraints"]["groups"].items():
        members = ips["groups"][group]
        room = sum(asset_max(ips, a) for a in members)
        if room < gmin:
            raise ValueError(f"IPS group '{group}' needs >= {gmin:.0%} but its asset caps "
                             f"only allow {room:.0%}")
    if not ips["constraints"]["long_only"]:
        raise ValueError("This pipeline is built for a long-only IPS")
    return True
