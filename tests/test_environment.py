"""Behavior checks for context and natural-language discovery (no live APIs)."""
import math
import pytest
from src.agent import VibeFinderAgent
from src.environment import Environment, season_for, time_for
from src.web import recommend


@pytest.fixture
def agent():
    return VibeFinderAgent(use_llm=False, trace_path=None)


@pytest.mark.parametrize('month,north,south', [(1,'winter','summer'), (4,'spring','autumn'), (7,'summer','winter'), (10,'autumn','spring')])
def test_hemispheres(month, north, south):
    assert season_for(month) == north
    assert season_for(month, True) == south


@pytest.mark.parametrize('hour,expected', [(0,'night'), (5,'morning'), (12,'afternoon'), (17,'evening'), (22,'night')])
def test_day_period_boundaries(hour, expected):
    assert time_for(hour) == expected


def test_weather_changes_ranking_for_open_request(agent):
    rain = agent.run('music for right now', Environment(weather='rain', time_of_day='night', season='winter'))
    sun = agent.run('music for right now', Environment(weather='clear', time_of_day='afternoon', season='summer'))
    assert rain.ok and sun.ok
    assert rain.profile['energy'] < sun.profile['energy']
    assert [r.title for r in rain.recommendations] != [r.title for r in sun.recommendations]
    assert sum(r.energy for r in rain.recommendations[:3]) < sum(r.energy for r in sun.recommendations[:3])
    assert rain.context_used and any(t['step'] == 'environment' for t in rain.trace)


def test_explicit_energy_beats_rain(agent):
    result = agent.run('fun and exciting full of energy songs', Environment(weather='rain', time_of_day='night'))
    assert result.ok and result.profile['energy'] == .88
    assert 'energy' not in result.context_used
    assert sum(r.energy for r in result.recommendations[:3]) / 3 > .7
    # None of these recommendations need the query words in the title.
    assert all('exciting' not in r.title.lower() for r in result.recommendations)


def test_calm_beats_sunny_context(agent):
    result = agent.run('songs for a chill and calm day', Environment(weather='clear', season='summer', time_of_day='afternoon'))
    assert result.ok and result.profile['energy'] <= .35
    assert 'energy' not in result.context_used
    assert sum(r.energy for r in result.recommendations[:3]) / 3 < .5


def test_environment_does_not_turn_off_topic_into_music(agent):
    assert not agent.run("what's the capital of France", Environment(weather='rain')).ok


def test_context_keeps_excluded_genres_out(agent):
    result = agent.run('energetic music no metal and no edm', Environment(weather='rain'))
    assert result.ok
    assert not {'metal','edm'} & {r.genre for r in result.recommendations}


def test_context_not_required(agent):
    assert agent.run('chill music').ok
    assert agent.run('chill music').environment == {}


def test_named_song_still_seeds_similarity(agent):
    result = agent.run('more like Library Rain', Environment(weather='clear'))
    assert result.ok and result.profile['genre'] == 'lofi'
    assert all(r.title != 'Library Rain' for r in result.recommendations)


@pytest.mark.parametrize('context', [None, [], {'weather':'hurricane'}, {'season':[]}, {'temperature_c':math.nan}, {'temperature_c':True}, {'temperature_c':100}])
def test_invalid_context(context):
    with pytest.raises(ValueError):
        Environment.from_dict(context)


def test_request_validation():
    for payload in ([], {'request':{}}, {'request':'chill', 'use_ai':'true'}):
        with pytest.raises(ValueError):
            recommend(payload)


def test_web_result_contains_only_coarse_context():
    result = recommend({'request':'chill music', 'context':{'weather':'rain', 'latitude':36.12, 'longitude':-86.12}})
    assert result['ok']
    assert result['environment'] == {'weather':'rain'}
    assert 'latitude' not in str(result) and 'longitude' not in str(result)


def test_empty_candidate_pool_is_safe():
    agent = VibeFinderAgent(songs=[{'id':1,'title':'Only Song','artist':'Solo','genre':'pop','mood':'happy','energy':.8,'tempo_bpm':120,'valence':.8,'danceability':.8,'acousticness':.2}],use_llm=False,trace_path=None)
    result = agent.run('more like Only Song')
    assert not result.ok and 'No songs remain' in result.message


def test_title_search_and_vibe_search_are_distinct():
    exact = recommend({'request':'Library Rain', 'search_mode':'title'})
    assert exact['ok'] and exact['recommendations'][0]['title'] == 'Library Rain'
    artist = recommend({'request':'LoRoom', 'search_mode':'title'})
    assert len(artist['recommendations']) == 2
    missing = recommend({'request':'a song outside the demo', 'search_mode':'title'})
    assert not missing['ok']
    vibe = recommend({'request':'full of energy songs'})
    assert vibe['ok'] and vibe['profile']['energy'] == .88
