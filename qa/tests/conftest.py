import os, uuid
import pytest
from twiggy_qa.client import Api, NotConfigured, load_json

@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    try:
        return (yield)
    except NotConfigured as e:
        pytest.skip(f"NOT RUN: {e}")

@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item):
    try:
        return (yield)
    except NotConfigured as e:
        pytest.skip(f"NOT RUN: {e}")

@pytest.fixture(scope="session")
def api():
    url = os.getenv("TWIGGY_BASE_URL")
    if not url:
        raise NotConfigured("TWIGGY_BASE_URL not set")
    fixtures = {k: v for k, v in load_json("TWIGGY_FIXTURES", "fixtures.json").items() if v is not None}
    return Api(load_json("TWIGGY_CONTRACT", "contract.json"), fixtures, url)

def mint(api, diet="nonveg", allergens=(), city="Bengaluru", budget=5000):
    body = api.ok("eval_token", diet=diet, allergens=list(allergens), city=city, budget=budget)
    return api.field("eval_token", body, "token")

@pytest.fixture
def user(api):
    """Factory: each call creates a fresh user via POST /api/eval/token."""
    return lambda **profile: mint(api, **profile)
