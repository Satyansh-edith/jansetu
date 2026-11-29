"""Regression coverage for profile corrections, memory and discovery explanations."""
import pytest

from yojana_sahayak.agent.discovery import Profile, match_schemes, profile_from_text
from yojana_sahayak.agent.pipeline import YojanaPipeline
from yojana_sahayak.agent.responder import ConversationState


class NoSearch:
    def retrieve(self, *args, **kwargs):
        return []


@pytest.mark.parametrize("query", ["I am not a farmer", "main kisan nahi hoon", "मैं किसान नहीं हूँ"])
def test_denied_occupation(query):
    p = profile_from_text(query)
    assert "farmer" not in p.audiences
    assert "farmer" in p.excluded_audiences


def test_separate_clauses_keep_positive_fact():
    p = profile_from_text("I am not a farmer but I am a student")
    assert p.audiences == {"student"}
    assert p.excluded_audiences == {"farmer"}


def test_adult_and_daughter_ages_are_separate():
    p = profile_from_text("I am 30 years old, my daughter is 8 years old")
    assert p.age == 30 and p.daughter_age == 8
    assert "senior" not in p.audiences
    assert "girl_child" in p.audiences


def test_unpunctuated_parent_and_child_ages():
    p = profile_from_text("I am 30 years old my daughter is 8 years old")
    assert p.age == 30 and p.daughter_age == 8


def test_not_only_is_not_a_denial():
    assert "farmer" in profile_from_text("I am not only a farmer but a student").audiences


@pytest.mark.parametrize("query", ["mere paas bank khata nahi hai", "मेरे पास बैंक खाता नहीं है", "I have no bank account"])
def test_lacking_bank_account_means_banking_need(query):
    p = profile_from_text(query)
    assert "banking" in p.needs and "banking" not in p.excluded_needs
    assert "pmjdy" in [m.scheme.id for m in match_schemes(p)]


def test_explicitly_declining_banking_stays_excluded():
    p = profile_from_text("I do not need a bank account")
    assert "banking" in p.excluded_needs and "banking" not in p.needs


def test_gender_correction_removes_implied_audience():
    p = profile_from_text("I am a woman").merge(profile_from_text("I am male"))
    assert p.gender == "male" and "woman" not in p.audiences


def test_daughter_age_is_not_applicant_age():
    p = profile_from_text("My daughter is 8 years old")
    assert p.age is None and p.daughter_age == 8


def test_relative_occupation_not_assigned_to_user():
    p = profile_from_text("My father is a farmer and I am a student")
    assert p.audiences == {"student"}


def test_relative_widow_status_is_not_applicant_status():
    p = profile_from_text("My mother is a widow and I am a student")
    assert p.audiences == {"student"} and p.gender == "any"


def test_relative_gender_does_not_change_applicant_gender():
    p = profile_from_text("My daughter is female")
    assert p.gender == "any"


def test_spouse_loss_idiom_still_detects_widow():
    assert "widow" in profile_from_text("mere pati nahi hain").audiences


def test_age_correction_removes_derived_senior():
    p = profile_from_text("I am 65 years old").merge(profile_from_text("Actually my age is 35"))
    assert p.age == 35 and "senior" not in p.audiences


def test_memory_survives_need_followup_and_is_isolated():
    pipe = YojanaPipeline(NoSearch())
    a, b = ConversationState(), ConversationState()
    pipe.run(text_input="I am a farmer", state=a)
    result = pipe.run(text_input="I need a loan", state=a)
    assert result.intent == "discovery" and result.schemes[0] == "kcc"
    assert "pm-svanidhi" not in result.schemes
    assert a.profile.audiences == {"farmer"} and b.profile.is_empty()
    assert "Why this matches" in result.answer and "Official source" in result.answer
    assert "not confirmed eligibility" in result.answer


def test_explicit_occupation_correction_replaces_previous_fact():
    pipe, st = YojanaPipeline(NoSearch()), ConversationState()
    pipe.run(text_input="I am a farmer", state=st)
    pipe.run(text_input="I am not a farmer, I am a student", state=st)
    result = pipe.run(text_input="I need education support", state=st)
    assert st.profile.audiences == {"student"}
    assert "pm-kisan" not in result.schemes


def test_no_match_does_not_fall_back_to_contradictory_search():
    pipe, st = YojanaPipeline(NoSearch()), ConversationState()
    result = pipe.run(text_input="I am not a farmer", state=st)
    assert result.intent == "discovery" and not result.schemes


def test_reset_clears_all_profile_memory():
    pipe, st = YojanaPipeline(NoSearch()), ConversationState()
    pipe.run(text_input="I am a farmer", state=st)
    pipe.run(text_input="reset profile", state=st)
    assert st.profile.is_empty() and not st.discovery_scheme_ids and not st.last_scheme_ids
    result = pipe.run(text_input="my profile", state=st)
    assert "No details provided yet" in result.answer


def test_discovery_does_not_reuse_previously_selected_scheme():
    pipe, st = YojanaPipeline(NoSearch()), ConversationState()
    pipe.run(text_input="PM Kisan benefits", state=st)
    pipe.run(text_input="I am a student", state=st)
    result = pipe.run(text_input="documents", state=st)
    assert "pm-kisan" not in result.schemes


def test_daughter_scheme_uses_child_age():
    parent = Profile(audiences={"girl_child"}, age=35, daughter_age=8)
    matches = match_schemes(parent, limit=25)
    assert any("girl_child" in m.scheme.audience for m in matches)


def test_unknown_required_audience_is_reported():
    matches = match_schemes(Profile(needs={"pension"}), limit=25)
    widow = next(m for m in matches if m.scheme.id == "widow-pension")
    assert "widow" in widow.missing and "age" in widow.missing


def test_form_profile_is_available_to_chat(monkeypatch):
    from yojana_sahayak.demo import on_discover
    monkeypatch.setattr("yojana_sahayak.demo.shutil.which", lambda _: None)
    st = ConversationState()
    out = on_discover(["किसान / Farmer"], 35, [], "बताना नहीं / Prefer not", [], st, "English")
    assert "Why this matches" in out[0][-1]["content"]
    result = YojanaPipeline(NoSearch()).run(text_input="I need a loan", state=st)
    assert result.schemes[0] == "kcc" and st.profile.age == 35


def test_hindi_match_explanations():
    result = YojanaPipeline(NoSearch()).run(text_input="मैं किसान हूं", lang="hi")
    assert "मिलान का कारण" in result.answer and "आधिकारिक स्रोत" in result.answer


def test_unrelated_question_does_not_recommend_from_saved_profile():
    st, pipe = ConversationState(), YojanaPipeline(NoSearch())
    pipe.run(text_input="I am a farmer", state=st)
    assert pipe.run(text_input="What is the capital of France?", state=st).intent == "out_of_domain"
