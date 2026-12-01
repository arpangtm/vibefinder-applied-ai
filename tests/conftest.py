"""Keep synthetic test fixtures out of the genuine recording cache."""
import pytest
from src import catalog_cache

@pytest.fixture(autouse=True)
def isolated_catalog_cache(monkeypatch,tmp_path):
    monkeypatch.setattr(catalog_cache,'CACHE_PATH',tmp_path/'recordings.json')
    monkeypatch.setattr(catalog_cache,'SEED_FILES',[])
    from src import music_catalog
    monkeypatch.setattr(music_catalog,'_UNAVAILABLE_UNTIL',0.0)

    from src import weather
    monkeypatch.setattr(weather,'_COUNTRIES',{})
    monkeypatch.setattr(weather,'_LAST_COUNTRY_REQUEST',0.0)

    from src import reccobeats
    monkeypatch.setattr(reccobeats,'CACHE_PATH',tmp_path/'reccobeats.json')
    monkeypatch.setattr(reccobeats,'SEED_FILES',[])
    monkeypatch.setattr(reccobeats,'_RESPONSES',{})
    monkeypatch.setattr(reccobeats,'_COOLDOWN',0.0)
