from yojana_sahayak.kb import load_kb
from yojana_sahayak.agent.discovery import Profile, match_schemes, profile_from_text


def test_expanded_catalogue():
    schemes = load_kb().schemes
    assert len(schemes) == 37
    assert sum(s.level == 'state' for s in schemes) == 8
    assert len({state for s in schemes for state in s.states}) == 7


def test_state_results_are_scoped():
    for state in ('Bihar', 'Maharashtra', 'Gujarat', None):
        matches = match_schemes(Profile(state=state, needs={'education', 'income', 'health'}), 50)
        assert all(m.scheme.level == 'central' or state in m.scheme.states for m in matches)


def test_state_memory_and_hindi():
    profile = profile_from_text('मैं बिहार में छात्र हूं')
    assert profile.state == 'Bihar'
    assert profile.merge(profile_from_text('I live in Maharashtra')).state == 'Maharashtra'
    assert 'bihar-student-credit' in [m.scheme.id for m in match_schemes(profile, 50)]
