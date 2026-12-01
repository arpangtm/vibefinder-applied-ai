"""Reproducible context ablation and vibe-search evidence, without API keys."""
import json
from src.agent import VibeFinderAgent
from src.environment import Environment


def main():
    agent = VibeFinderAgent(use_llm=False, trace_path=None)
    cases = [
        ('context_off', 'music for right now', None),
        ('rainy_winter_night', 'music for right now', Environment(weather='rain', season='winter', time_of_day='night')),
        ('sunny_summer_afternoon', 'music for right now', Environment(weather='clear', season='summer', time_of_day='afternoon')),
        ('energy_over_weather', 'fun and exciting full of energy songs', Environment(weather='rain', time_of_day='night')),
        ('calm_over_weather', 'songs for a chill and calm day', Environment(weather='clear', season='summer', time_of_day='afternoon')),
        ('off_topic_with_context', "what's the capital of France", Environment(weather='rain')),
        ('exclude_with_context', 'energetic songs no metal and no edm', Environment(weather='rain')),
    ]
    results = {}
    for name, request, context in cases:
        result = agent.run(request, context)
        repeat = agent.run(request, context)
        assert [r.title for r in result.recommendations] == [r.title for r in repeat.recommendations]
        results[name] = result
        print(json.dumps({'case':name,'request':request,'ok':result.ok,'profile':result.profile,
            'environment':result.environment,'context_used':result.context_used,
            'top_3':[{'title':r.title,'energy':r.energy} for r in result.recommendations[:3]],
            'feature_fit':result.confidence,'deterministic':True}))
    assert not results['context_off'].ok
    assert not results['off_topic_with_context'].ok
    assert results['rainy_winter_night'].profile['energy'] < results['sunny_summer_afternoon'].profile['energy']
    assert results['energy_over_weather'].profile['energy'] == .88
    assert results['calm_over_weather'].profile['energy'] <= .35
    assert not {'metal','edm'} & {r.genre for r in results['exclude_with_context'].recommendations}
    print('PASS: 7/7 deterministic cases; context changes ranking; explicit preferences and exclusions win; off-topic input refused.')


if __name__ == '__main__':
    main()
