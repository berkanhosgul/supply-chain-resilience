"""City coordinates and road distance estimates in Türkiye."""
import math

CITIES = {  # name: latitude, longitude
    "Istanbul": (41.01, 28.98), "Ankara": (39.93, 32.86), "Izmir": (38.42, 27.14),
    "Bursa": (40.19, 29.06), "Antalya": (36.90, 30.71), "Konya": (37.87, 32.48),
    "Adana": (37.00, 35.32), "Gaziantep": (37.07, 37.38), "Kocaeli": (40.77, 29.92),
    "Mersin": (36.80, 34.63), "Diyarbakir": (37.91, 40.24), "Kayseri": (38.73, 35.49),
    "Samsun": (41.29, 36.33), "Trabzon": (41.00, 39.72), "Erzurum": (39.90, 41.27),
    "Hatay": (36.20, 36.16), "Kahramanmaras": (37.58, 36.94), "Manisa": (38.61, 27.43),
    "Tekirdag": (40.98, 27.51), "Eskisehir": (39.78, 30.52), "Denizli": (37.78, 29.09),
}


def km(a, b):
    """Straight line x 1.25 as a road distance estimate."""
    (la1, lo1), (la2, lo2) = CITIES[a], CITIES[b]
    p1, p2, dl = math.radians(la1), math.radians(la2), math.radians(lo2 - lo1)
    return 1.25 * 6371 * math.acos(min(1, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)))
