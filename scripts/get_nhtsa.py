"""Gets owners' reports and recalls for 40 car models from NHTSA, free and without a key.

    python scripts/get_nhtsa.py            # about 80 requests, stops at 50 MB

How the cars were chosen: docs/ai-measurement.md. Everything is saved in .data/, which git ignores,
because these are other people's words. Vehicle numbers are dropped before saving. What came back is
listed in results/nhtsa-download.json.
"""

import hashlib
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".data" / "nhtsa"
LISTING = ROOT / "results" / "nhtsa-download.json"
YEAR = 2015
MOST_BYTES = 50_000_000

CARS = {
    "Toyota": ["Camry", "Corolla", "RAV4", "Highlander"],
    "Honda": ["Accord", "Civic", "CR-V", "Pilot"],
    "Ford": ["F-150", "Escape", "Explorer", "Fusion"],
    "Chevrolet": ["Silverado 1500", "Equinox", "Malibu", "Cruze"],
    "Nissan": ["Altima", "Rogue", "Sentra", "Pathfinder"],
    "Jeep": ["Cherokee", "Grand Cherokee", "Wrangler", "Renegade"],
    "Hyundai": ["Sonata", "Elantra", "Santa Fe", "Tucson"],
    "Kia": ["Optima", "Sorento", "Soul", "Sportage"],
    "Subaru": ["Outback", "Forester", "Impreza", "Legacy"],
    "Volkswagen": ["Jetta", "Passat", "Tiguan", "Golf"],
}
RESERVE = {
    "Toyota": "Sienna",
    "Honda": "Odyssey",
    "Ford": "Focus",
    "Chevrolet": "Traverse",
    "Nissan": "Murano",
    "Jeep": "Compass",
    "Hyundai": "Accent",
    "Kia": "Forte",
    "Subaru": "XV Crosstrek",
    "Volkswagen": "Beetle",
}


def car_id(make: str, model: str) -> str:
    return f"{make} {model}"


def practice_cars(cars: dict[str, list[str]] = CARS) -> set[str]:
    """One model of each maker, picked by chance: the lowest SHA-256 of its name."""
    return {
        min((car_id(make, m) for m in models), key=lambda c: hashlib.sha256(c.encode()).hexdigest())
        for make, models in cars.items()
    }


def file_for(kind: str, car: str) -> Path:
    return DATA / kind / f"{car.lower().replace(' ', '-')}.json"


class TooMuchError(RuntimeError):
    pass


class Nhtsa:
    """Counts every byte that arrives, and stops before the limit is passed."""

    def __init__(self, already: int = 0):
        self.bytes = already

    def get(self, kind: str, make: str, model: str) -> tuple[list[dict], int]:
        query = urllib.parse.urlencode({"make": make, "model": model, "modelYear": YEAR})
        url = f"https://api.nhtsa.gov/{kind}/{kind}ByVehicle?{query}"
        request = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = response.read(MOST_BYTES - self.bytes + 1)
        except urllib.error.HTTPError as e:
            if e.code not in (400, 404):  # how NHTSA answers for a name it doesn't know
                raise
            body = e.read(1_000_000)
            self.bytes += len(body)
            return [], len(body)
        self.bytes += len(body)
        if self.bytes > MOST_BYTES:
            raise TooMuchError(f"stopped at {MOST_BYTES:,} bytes, during {kind} for {make} {model}")
        answer = json.loads(body)
        return answer.get("results") or answer.get("Results") or [], len(body)


def main() -> int:
    listing = json.loads(LISTING.read_text(encoding="utf-8")) if LISTING.exists() else {}
    cars = listing.setdefault("cars", {})
    nhtsa = Nhtsa(listing.get("bytes", 0))
    practice = practice_cars()
    try:
        for turn in range(4):
            for make, models in CARS.items():
                chosen = car_id(make, models[turn])
                if chosen in cars:
                    continue
                model = models[turn]
                reports, _ = nhtsa.get("complaints", make, model)
                if not reports:
                    model = RESERVE[make]
                    reports, _ = nhtsa.get("complaints", make, model)
                recalls, _ = nhtsa.get("recalls", make, model)
                for row in reports:
                    row.pop("vin", None)
                car = car_id(make, model)
                for kind, rows in (("complaints", reports), ("recalls", recalls)):
                    path = file_for(kind, car)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
                cars[chosen] = {
                    "used": car,
                    "for": "practice" if chosen in practice else "test",
                    "complaints": len(reports),
                    "recalls": len(recalls),
                }
                listing |= {"downloaded": str(date.today()), "year": YEAR, "bytes": nhtsa.bytes}
                LISTING.write_text(
                    json.dumps(listing, indent=1) + "\n", encoding="utf-8", newline="\n"
                )
                print(car, len(reports), len(recalls), f"{nhtsa.bytes / 1e6:.1f} MB", flush=True)
                time.sleep(1)
    except TooMuchError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
