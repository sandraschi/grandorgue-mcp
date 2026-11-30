"""Organ / sample set management backed by real files and the real GrandOrgue process."""

from __future__ import annotations

import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from grandorgue_mcp.go_process import _read_config_text, go_config_value, go_process
from grandorgue_mcp.models import OrganInfo, SampleSetEntry
from grandorgue_mcp.organ_def import OrganDef, parse_ini, parse_odf

# External sample set pages. These are links to information pages, not installed
# organs; go_marketplace_download scrapes the page for a direct archive link.
FREE_SAMPLE_SET_SOURCES = [
    {
        "name": "Piotr Grabowski",
        "url": "https://piotrgrabowski.pl/",
        "description": "Free Hauptwerk-compatible sample sets",
    },
    {
        "name": "Lars Palo",
        "url": "http://familjenpalo.se/vpo/",
        "description": "Free virtual pipe organ sample sets",
    },
    {
        "name": "Burea Church",
        "url": "http://familjenpalo.se/vpo/burea/",
        "description": "Swedish church organ by Lars Palo",
    },
    {
        "name": "Pitea MHS",
        "url": "http://familjenpalo.se/vpo/pitea-mhs/",
        "description": "Swedish school organ by Lars Palo",
    },
    {
        "name": "Demo Organ",
        "url": "https://github.com/GrandOrgue/grandorgue/releases",
        "description": "Built-in GrandOrgue demo organ",
    },
]

_ARCHIVE_EXTS = (".zip", ".orgue")


def _norm(s: str) -> str:
    """Lower-case, strip diacritics, collapse separators."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


@dataclass
class _Cached:
    mtime: float
    org: OrganDef


class OrganManager:
    def __init__(self, organ_dir: str | None = None) -> None:
        self._organ_dir = Path(organ_dir) if organ_dir else Path.home() / "GrandOrgue" / "organs"
        self._custom_dir = organ_dir is not None
        self._cache: dict[str, _Cached] = {}

    # -- discovery -----------------------------------------------------------

    def search_dirs(self) -> list[Path]:
        dirs = [self._organ_dir]
        if not self._custom_dir:
            cfg = go_config_value("OrganPath")
            if cfg:
                dirs.append(Path(cfg))
        seen: list[Path] = []
        for d in dirs:
            if d.exists() and d not in seen:
                seen.append(d)
        return seen

    def _definition(self, odf: Path) -> OrganDef | None:
        try:
            mtime = odf.stat().st_mtime
        except OSError:
            return None
        hit = self._cache.get(str(odf))
        if hit and hit.mtime == mtime:
            return hit.org
        try:
            org = parse_odf(odf)
        except Exception:
            return None
        self._cache[str(odf)] = _Cached(mtime, org)
        return org

    def _scan_odfs(self) -> list[Path]:
        found: list[Path] = []
        for base in self.search_dirs():
            for path in base.rglob("*.organ"):
                if path.name.startswith("._"):
                    continue  # macOS resource fork junk
                if len(path.relative_to(base).parts) <= 4:
                    found.append(path)
        return found

    def _config_organs(self) -> list[dict[str, str]]:
        """Organs GrandOrgue itself has registered (includes packaged ones like the demo)."""
        text = _read_config_text()
        if not text:
            return []
        out = []
        for name, kv in parse_ini(text).items():
            if re.fullmatch(r"Organ\d+", name) and kv.get("ChurchName"):
                out.append(kv)
        return out

    def list_installed(self) -> list[SampleSetEntry]:
        entries: list[SampleSetEntry] = []
        for odf in self._scan_odfs():
            org = self._definition(odf)
            if org is None:
                continue
            keyboards = [m for m in org.manuals if not m.is_pedal]
            entries.append(
                SampleSetEntry(
                    name=org.church_name or odf.stem,
                    path=str(odf),
                    installed=True,
                    description=org.builder,
                    manuals=len(keyboards),
                    stops=org.stop_count,
                )
            )
        return entries

    def list_catalog(self) -> list[SampleSetEntry]:
        return [
            SampleSetEntry(
                name=src["name"],
                path="",
                installed=False,
                url=src["url"],
                description=src["description"],
                is_free=True,
            )
            for src in FREE_SAMPLE_SET_SOURCES
        ]

    # -- resolving -----------------------------------------------------------

    def find(self, ident: str) -> OrganDef | None:
        """Find an installed organ by ODF path, church name, folder name or file stem."""
        if not ident:
            return None
        p = Path(ident)
        if p.suffix.lower() == ".organ" and p.exists():
            return self._definition(p)
        want = _norm(ident)
        tokens = [t for t in want.split() if len(t) >= 4]
        best: tuple[int, int, OrganDef] | None = None
        for odf in sorted(self._scan_odfs(), key=lambda x: len(x.name)):
            org = self._definition(odf)
            if org is None:
                continue
            keys = [_norm(org.church_name), _norm(odf.stem), _norm(odf.parent.name)]
            if want in keys:
                return org
            score = sum(1 for t in tokens if any(t in k for k in keys))
            if score and (best is None or score > best[0]):
                best = (score, -len(odf.name), org)
        return best[2] if best else None

    def definition_for_name(self, church_name: str) -> OrganDef | None:
        """OrganDef for the organ GrandOrgue reports by name (installed or packaged)."""
        for odf in self._scan_odfs():
            org = self._definition(odf)
            if org and org.church_name == church_name:
                return org
        for kv in self._config_organs():
            if kv.get("ChurchName") != church_name:
                continue
            odf_path, archive = kv.get("ODFPath", ""), kv.get("ArchivePath") or None
            try:
                if archive and Path(archive).exists():
                    return parse_odf(odf_path, archive_path=archive)
                if odf_path and Path(odf_path).exists():
                    return parse_odf(odf_path)
            except Exception:
                return None
        return None

    # -- live state (from the running GrandOrgue, never remembered) ------------

    @property
    def current(self) -> OrganInfo | None:
        name = go_process.loaded_organ_name()
        if not name:
            return None
        org = self.definition_for_name(name)
        if org is None:
            return OrganInfo(name=name, loaded=True)
        keyboards = [m for m in org.manuals if not m.is_pedal]
        return OrganInfo(
            name=name,
            path=org.odf_path,
            loaded=True,
            manuals=len(keyboards),
            stops=org.stop_count,
            tremulants=len(org.tremulants),
            enclosures=len(org.enclosures),
        )

    def current_definition(self) -> OrganDef | None:
        name = go_process.loaded_organ_name()
        return self.definition_for_name(name) if name else None

    # -- actions ---------------------------------------------------------------

    def load_organ(self, ident: str) -> dict[str, Any]:
        """Load an installed organ into GrandOrgue. Raises when it cannot be verified."""
        org = self.find(ident)
        if org is None:
            raise FileNotFoundError(
                f"No installed organ matches '{ident}'. Use go_list_organs to see what is installed."
            )
        result = go_process.load_organ(org)
        result["organ"] = org.to_dict()
        return result

    async def download(self, name: str) -> dict[str, Any]:
        """Download and extract a sample set. Only succeeds when a real archive was fetched."""
        entry = next((e for e in self.list_catalog() if e.name.lower() == name.lower()), None)
        if entry is None or not entry.url:
            raise FileNotFoundError(f"Sample set '{name}' is not in the catalog.")
        dest_root = self._organ_dir
        dest_root.mkdir(parents=True, exist_ok=True)
        async with httpx.AsyncClient(follow_redirects=True, timeout=60) as client:
            url = entry.url
            if not urlparse(url).path.lower().endswith(_ARCHIVE_EXTS):
                page = await client.get(url)
                page.raise_for_status()
                links = re.findall(r'href=["\']([^"\']+)["\']', page.text, flags=re.I)
                archives = [urljoin(url, h) for h in links if urlparse(h).path.lower().endswith(_ARCHIVE_EXTS)]
                if not archives:
                    raise ValueError(
                        f"{url} has no direct .zip or .orgue link (found {len(links)} links). "
                        "Download it manually from that page and put it in the organs folder."
                    )
                url = archives[0]
            target = dest_root / (Path(urlparse(url).path).name or f"{name}.zip")
            size = 0
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                with target.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(1 << 20):
                        fh.write(chunk)
                        size += len(chunk)
        extracted = ""
        if zipfile.is_zipfile(target):
            out_dir = dest_root / target.stem
            root = out_dir.resolve()
            with zipfile.ZipFile(target) as z:
                for member in z.namelist():
                    if not (out_dir / member).resolve().is_relative_to(root):
                        raise ValueError(f"Unsafe path in archive: {member}")
                z.extractall(out_dir)
            extracted = str(out_dir)
        return {"url": url, "file": str(target), "bytes": size, "extracted_to": extracted}


organ_manager = OrganManager()
