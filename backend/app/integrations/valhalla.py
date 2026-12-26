"""Local-only road comparison. Service errors never silently fall back to another router."""

import math

import httpx


class RouteFailure(RuntimeError):
    pass


def polyline6(encoded):
    """Decode signed, delta-coded microdegree pairs from a Valhalla native trip."""
    if not isinstance(encoded, str) or len(encoded) > 600_000:
        raise ValueError
    values = [0, 0]
    points = []
    index = 0
    while index < len(encoded):
        for axis in (0, 1):
            number = 0
            shift = 0
            while True:
                digit = ord(encoded[index]) - 63
                index += 1
                if not 0 <= digit <= 63 or shift > 30:
                    raise ValueError
                number |= (digit & 31) << shift
                if digit < 32:
                    break
                shift += 5
            values[axis] += (number >> 1) ^ -(number & 1)
        points.append([values[0] / 1e6, values[1] / 1e6])
        if len(points) > 50000:
            raise ValueError
    return points


def point(lat, lon):
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Invalid lat,lon")
    return {"lat": lat, "lon": lon}


class Valhalla:
    def __init__(self, client: httpx.Client):
        self.client = client

    def route(self, origin, destination):
        body = {
            "locations": [
                dict(point(*p), radius=2, search_cutoff=2, minimum_reachability=0)
                for p in (origin, destination)
            ],
            "costing": "auto",
            "units": "kilometers",
            "shape_format": "polyline6",
        }
        try:
            response = self.client.post(
                "http://127.0.0.1:58002/route", json=body, timeout=4
            )
            if response.status_code == 400 and response.json().get("error_code") in (
                170,
                171,
                442,
            ):
                return None
            response.raise_for_status()
            trip = response.json()["trip"]
            shape = polyline6(trip["legs"][0]["shape"])
            length, seconds = trip["summary"]["length"], trip["summary"]["time"]
            if trip["units"] != "kilometers" or not 2 <= len(shape) <= 50000:
                raise ValueError
            if not all(math.isfinite(x) and 0 <= x <= 1e6 for x in (length, seconds)):
                raise ValueError
            for lat, lon in shape:
                point(lat, lon)
            return {"points": shape, "meters": length * 1000, "seconds": seconds}
        except httpx.HTTPStatusError as exc:
            raise RouteFailure(f"Valhalla HTTP {exc.response.status_code}") from None
        except httpx.RequestError:
            raise RouteFailure("Valhalla unavailable") from None
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            raise RouteFailure("Valhalla malformed response") from None
