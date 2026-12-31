"""Open Food Facts for the tests: searches, product reads and pictures, counted, and pictures that arrive only when the
test lets them (feature 0007). The same file in both add-ons (tests/test_shared.py).

A picture that comes after its answer is stored in the background, so nothing may still run when a test ends:
conftest.py waits for it with pictures_done()."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Late

import pytest
import requests

from app import product_data

EAN = "40084060"
JPEG = b"\xff\xd8\xff\xe0from Open Food Facts"
PICTURE_URL = "https://images.openfoodfacts.org/milch.jpg"
MILK = {"product_name": "Milk", "product_name_de": "Vollmilch", "brands": "Weihenstephan, Molkerei", "quantity": "1 l",
        "product_quantity": "1000", "product_quantity_unit": "ml", "serving_size": "1 Glas", "serving_quantity": 200,
        "image_front_url": PICTURE_URL,
        "nutriments": {"energy-kcal_100g": 64, "proteins_100g": 3.4, "carbohydrates_100g": "4,8", "fat_100g": 3.5,
                       "saturated-fat_100g": 2.4, "sugars_100g": 4.8, "salt_100g": 0.1}}


class Answer:
    def __init__(self, status=200, data=None, content=b""):
        self.status_code, self.data, self.content = status, data, content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def json(self):
        return self.data

    def iter_content(self, size):
        return (self.content[i:i + size] for i in range(0, len(self.content), size))

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class OpenFoodFacts:
    """get() takes the place of requests.get. asked: what was requested, by kind."""
    def __init__(self):
        self.products = {EAN: MILK}
        self.asked = {"search": [], "product": [], "picture": []}
        self.picture = Answer(content=JPEG)  # what a picture's address answers, or an exception to raise
        self.picture_takes = 0  # seconds
        self.down = False
        self._may_come = threading.Event()
        self._may_come.set()

    def get(self, url, params=None, **k):
        kind = "picture" if "//images." in url else "search" if "search" in url else "product"
        self.asked[kind].append(params["search_terms"] if kind == "search" else url)
        if self.down:
            raise requests.ConnectionError("down")
        if kind == "search":
            return Answer(data={"products": [{"code": ean, **p} for ean, p in self.products.items()]})
        if kind == "product":
            found = self.products.get(url.rsplit("/", 1)[1].removesuffix(".json"))
            return Answer(data={"status": 1, "product": found}) if found else Answer(404)
        self._may_come.wait(60)
        time.sleep(self.picture_takes)
        if isinstance(self.picture, Exception):
            raise self.picture
        return self.picture

    def hold_pictures(self):
        self._may_come.clear()

    def let_pictures_come(self):
        self._may_come.set()

    def answer_without_picture(self, request, within=5):
        """request()'s answer while the picture is held. Fails when it waits for the picture: then the picture may
        come, so that nothing keeps running."""
        with ThreadPoolExecutor(1) as pool:
            answer = pool.submit(request)
            try:
                return answer.result(timeout=within)
            except Late:
                self.let_pictures_come()
                answer.result(timeout=30)
        pytest.fail(f"no answer within {within} s: it waited for the picture")


def pictures_done(timeout=10):
    """Whether no picture is on its way to the database any more; waits for it at most timeout seconds."""
    wait = getattr(product_data, "wait_for_pictures", None)
    return wait(timeout) if wait else True


@pytest.fixture
def open_food_facts(monkeypatch):
    fake = OpenFoodFacts()
    monkeypatch.setattr(requests, "get", fake.get)
    yield fake
    fake.let_pictures_come()


@pytest.fixture
def slow_picture(open_food_facts, monkeypatch):
    """Pictures are held until let_pictures_come(), and an answer hardly waits for them."""
    monkeypatch.setattr(product_data, "PICTURE_WAIT", 0.1, raising=False)
    open_food_facts.hold_pictures()
    return open_food_facts
