//! #55, ADR 0123: the recommendation a text names is the computed one. Fixture texts that
//! match, mismatch and name nothing, for the report's weaknesses section and climb plan, a chat
//! suggestion and the weekly review's advice for next week.

use ai::generate::weekly::{
    WeeklyItemKind, build_weekly_evidence, validate_weekly, weekly_text_rules,
};
use ai::input::types::CoachingInput;
use ai::output::codes::{SectionKey, ValidationCode};
use ai::output::report::ReportSectionEnvelope;
use ai::output::weekly::{WeeklyReviewInput, WeeklyReviewOutput};
use ai::plan::{PlanContext, add_plan_evidence, plan_json};
use ai::testing::{input, plan_fixture};
use ai::validator::evidence::{Evidence, build_evidence};
use ai::validator::focus::select_focuses;
use ai::validator::recommendation::{
    focus_subject, lead_focus, lead_weakness, names_plan_recommendation, plan_recommendations,
};
use ai::validator::section::{SectionContext, SectionValidation, validate_section};
use ai::validator::text::{TextRules, validate_text};
use serde_json::{Value, json};

const M: ValidationCode = ValidationCode::RecommendationMismatch;

// ---- the report ------------------------------------------------------------------------------

fn envelope(section: &str, part: &str, value: Value) -> ReportSectionEnvelope {
    let mut env = json!({
        "section": section,
        "overview": null, "weaknesses": null, "openings": null, "climbPlan": null, "areas": null,
    });
    env[part] = value;
    serde_json::from_value(env).expect("envelope")
}

const WINDOW: &str = "Over your last {{num:basis.analysedGames|int}} analysed rapid games";

fn w1() -> Value {
    json!({
        "text": format!("{WINDOW} you left pieces loose, as with {{{{move:li-w1-0:5}}}}."),
        "citations": [{"gameId": "li-w1-0", "ply": 5}],
        "weaknessId": "W1",
        "title": "Loose pieces",
    })
}

fn w3() -> Value {
    json!({
        "text": format!("{WINDOW} forks slipped past you, as with {{{{move:li-w3-0:16}}}}."),
        "citations": [{"gameId": "li-w3-0", "ply": 16}],
        "weaknessId": "W3",
        "title": "Missed forks",
    })
}

fn weaknesses(i: &CoachingInput, items: Vec<Value>) -> SectionValidation {
    let ev = build_evidence(i);
    let focuses = select_focuses(i, true);
    let ctx = SectionContext {
        input: i,
        evidence: &ev,
        focuses: &focuses,
    };
    let env = envelope("weaknesses", "weaknesses", json!({ "items": items }));
    validate_section(SectionKey::Weaknesses, &env, &ctx)
}

fn kept(v: &SectionValidation) -> Vec<String> {
    let c = v.content.as_ref().expect("content");
    c.weaknesses()
        .expect("weaknesses")
        .items
        .iter()
        .map(|w| w.weakness_id.clone())
        .collect()
}

fn dropped(v: &SectionValidation) -> Vec<(String, Vec<ValidationCode>)> {
    v.item_errors
        .iter()
        .map(|d| (d.path.clone(), d.errors.iter().map(|e| e.code).collect()))
        .collect()
}

#[test]
fn the_lead_is_the_top_ranked_weakness_with_an_exemplar() {
    let i = input("b2-rapid");
    assert_eq!(lead_weakness(&i), Some("W1"));
    // Without W1's exemplars the section cannot cite it, so W3 (rank 2) leads.
    let mut j = i.clone();
    j.weaknesses[0].exemplars.clear();
    assert_eq!(lead_weakness(&j), Some("W3"));
    // Rank, not the input's order, decides.
    let mut k = i.clone();
    k.weaknesses.swap(0, 1);
    assert_eq!(lead_weakness(&k), Some("W1"));
    // No exemplar anywhere: nothing to lead with, nothing to check.
    let mut n = i.clone();
    n.weaknesses.iter_mut().for_each(|w| w.exemplars.clear());
    assert_eq!(lead_weakness(&n), None);
    assert_eq!(lead_focus(&["W1".into(), "W3".into()]), "W1");
    assert_eq!(lead_focus(&[]), "general");
}

#[test]
fn a_weaknesses_section_that_leads_with_the_top_ranked_weakness_passes() {
    let v = weaknesses(&input("b2-rapid"), vec![w1(), w3()]);
    assert!(v.item_errors.is_empty(), "{:?}", v.item_errors);
    assert_eq!(kept(&v), ["W1", "W3"]);
}

#[test]
fn a_weaknesses_section_that_leads_with_another_weakness_drops_what_comes_first() {
    let v = weaknesses(&input("b2-rapid"), vec![w3(), w1()]);
    assert_eq!(kept(&v), ["W1"]);
    assert_eq!(dropped(&v), [("weaknesses.items[0]".to_owned(), vec![M])]);
    let e = &v.item_errors[0].errors[0];
    assert_eq!(e.path, "weaknesses.items[0].weaknessId");
    assert_eq!(e.detail, "W3 comes before the computed lead W1");
}

#[test]
fn a_weaknesses_section_without_the_lead_keeps_nothing() {
    let v = weaknesses(&input("b2-rapid"), vec![w3()]);
    assert!(kept(&v).is_empty());
    assert_eq!(dropped(&v), [("weaknesses.items[0]".to_owned(), vec![M])]);
}

#[test]
fn a_weaknesses_section_that_names_nothing_fails() {
    let v = weaknesses(&input("b2-rapid"), vec![]);
    assert!(kept(&v).is_empty());
    assert_eq!(dropped(&v), [("weaknesses.items".to_owned(), vec![M])]);
    assert_eq!(
        v.item_errors[0].errors[0].detail,
        "names nothing; the computed lead is W1"
    );
    // With no weakness to cite, an empty section is right.
    let mut n = input("b2-rapid");
    n.weaknesses.iter_mut().for_each(|w| w.exemplars.clear());
    assert!(weaknesses(&n, vec![]).item_errors.is_empty());
}

#[test]
fn a_lead_dropped_by_another_check_takes_what_follows_with_it() {
    // The model led with W1, but its text leaks a number. W3 must not lead in its place, so it
    // goes too, and the repair gets both errors.
    let mut bad = w1();
    bad["text"] = json!(format!(
        "{WINDOW} you left 3 pieces loose, as with {{{{move:li-w1-0:5}}}}."
    ));
    let v = weaknesses(&input("b2-rapid"), vec![bad, w3()]);
    assert!(kept(&v).is_empty());
    let d = dropped(&v);
    assert_eq!(d.len(), 2);
    assert_eq!(d[0].0, "weaknesses.items[0]");
    assert!(!d[0].1.contains(&M));
    assert_eq!(d[1], ("weaknesses.items[1]".to_owned(), vec![M]));
    assert_eq!(
        v.item_errors[1].errors[0].detail,
        "W3 would lead in place of the computed lead W1, which was dropped"
    );
}

fn general_focus(id: &str) -> Value {
    json!({
        "weaknessId": id,
        "why": {"text": "Over your last {{num:basis.analysedGames|int}} analysed rapid games you rushed, as in {{move:li-erw1-0:3}}.", "citations": [{"gameId": "li-erw1-0", "ply": 3}]},
        "drills": [{"drillType": "own_game_analysis", "rationale": "Go through your own games."}],
        "habit": {"text": "Sit on your hands before each move.", "citations": []},
    })
}

fn climb_plan(i: &CoachingInput, focuses: Vec<Value>) -> SectionValidation {
    let ev = build_evidence(i);
    let selected = select_focuses(i, true);
    let ctx = SectionContext {
        input: i,
        evidence: &ev,
        focuses: &selected,
    };
    let env = envelope(
        "climb_plan",
        "climbPlan",
        json!({
            "intro": {"text": "A plan for now.", "citations": []},
            "focuses": focuses,
            "weeklyRhythm": {"text": "Play slower games on weekdays.", "citations": []},
        }),
    );
    validate_section(SectionKey::ClimbPlan, &env, &ctx)
}

#[test]
fn a_climb_plan_leads_with_the_first_computed_focus() {
    // early-read selects no focus: the general focus leads.
    let v = climb_plan(&input("early-read"), vec![general_focus("general")]);
    assert!(v.item_errors.is_empty(), "{:?}", v.item_errors);
    // b2-rapid computes W1 then W3; a plan that puts W3 first loses it.
    let v = climb_plan(
        &input("b2-rapid"),
        vec![general_focus("W3"), general_focus("W1")],
    );
    let first = v
        .item_errors
        .iter()
        .find(|d| d.path == "climbPlan.focuses[0]")
        .expect("W3 dropped");
    assert_eq!(first.errors.iter().map(|e| e.code).collect::<Vec<_>>(), [M]);
    assert!(
        v.item_errors
            .iter()
            .filter(|d| d.path != "climbPlan.focuses[0]")
            .all(|d| d.errors.iter().all(|e| e.code != M)),
        "W1 itself is no mismatch: {:?}",
        v.item_errors
    );
}

fn focus_with(id: &str, drill: &str, cite: (&str, u32)) -> Value {
    json!({
        "weaknessId": id,
        "why": {
            "text": format!("{WINDOW} forks slipped past you, as with {{{{move:{}:{}}}}}.", cite.0, cite.1),
            "citations": [{"gameId": cite.0, "ply": cite.1}],
        },
        "drills": [{"drillType": drill, "rationale": "Go through your own games."}],
        "habit": {"text": "Sit on your hands before each move.", "citations": []},
    })
}

#[test]
fn a_climb_plan_whose_lead_focus_is_dropped_keeps_nothing_after_it() {
    let i = input("b2-rapid");
    // Both valid: W1 leads, W3 follows.
    let ok = climb_plan(
        &i,
        vec![
            focus_with("W1", "own_game_analysis", ("li-w1-0", 5)),
            focus_with("W3", "own_game_analysis", ("li-w3-0", 16)),
        ],
    );
    assert!(ok.item_errors.is_empty(), "{:?}", ok.item_errors);
    // W1 asks for a drill it does not allow: W3 must not lead in its place.
    let v = climb_plan(
        &i,
        vec![
            focus_with("W1", "mate_patterns", ("li-w1-0", 5)),
            focus_with("W3", "own_game_analysis", ("li-w3-0", 16)),
        ],
    );
    let cp = v.content.as_ref().unwrap().climb_plan().unwrap();
    assert!(cp.focuses.is_empty());
    assert_eq!(
        dropped(&v),
        [
            (
                "climbPlan.focuses[0]".to_owned(),
                vec![ValidationCode::DrillNotAllowed]
            ),
            ("climbPlan.focuses[1]".to_owned(), vec![M]),
        ]
    );
}

#[test]
fn a_climb_plan_that_names_nothing_fails() {
    let v = climb_plan(&input("early-read"), vec![]);
    assert_eq!(dropped(&v), [("climbPlan.focuses".to_owned(), vec![M])]);
    assert_eq!(
        v.item_errors[0].errors[0].detail,
        "names nothing; the computed lead is general"
    );
}

// ---- the chat --------------------------------------------------------------------------------

fn chat_ev(plan: &PlanContext) -> Evidence {
    let mut ev = build_evidence(&input("b2-rapid"));
    add_plan_evidence(&mut ev, plan);
    ev
}

fn chat_rules(plan: &PlanContext) -> TextRules {
    TextRules {
        implicit_citations: true,
        extra: vec![names_plan_recommendation(
            plan_recommendations(plan),
            focus_subject(plan),
        )],
        ..TextRules::default()
    }
}

fn chat_codes(text: &str) -> Vec<ValidationCode> {
    let plan = plan_fixture();
    match validate_text(text, &[], &chat_ev(&plan), &chat_rules(&plan), "chat.0") {
        Ok(_) => Vec::new(),
        Err(e) => e.into_iter().map(|e| e.code).collect(),
    }
}

#[test]
fn the_plan_recommends_its_focus_then_its_trainer_sources() {
    let p = plan_fixture();
    assert_eq!(focus_subject(&p).as_deref(), Some("W4"));
    // ADR 0094 §7: the focus, and the trainer sources not working yet (`isItWorking` without
    // `lower`). The fixture's blunder positions are practised but have no verdict row.
    assert_eq!(plan_recommendations(&p), ["W4"]);
    let mut working = p.clone();
    working.is_it_working[0].verdict = ai::plan::EfficacyVerdict::Lower;
    working.focus = None;
    assert!(plan_recommendations(&working).is_empty());
}

#[test]
fn a_chat_suggestion_that_names_the_plans_focus_passes() {
    assert_eq!(
        chat_codes(
            "Practise your focus positions next: you are at {{num:plan.focus.progress.rate|pct0}} \
             of chances."
        ),
        []
    );
    // A trainer source the plan suggests is fine too.
    assert_eq!(
        chat_codes(
            "Practice the source next: {{num:plan.isItWorking.W4_missed.after.rate|pct0}} so far."
        ),
        []
    );
    // The first subject after the cue is the plan's; another one later is fine.
    assert_eq!(
        chat_codes(
            "Focus on your goal at {{num:plan.focus.progress.rate|pct0}} before loose pieces at \
             {{num:weaknesses.W1.posteriorRate|pct0}}."
        ),
        []
    );
}

#[test]
fn a_chat_suggestion_that_names_another_weakness_mismatches() {
    assert_eq!(
        chat_codes(
            "Work on loose pieces next: {{num:weaknesses.W1.posteriorRate|pct0}} of your chances."
        ),
        [M]
    );
    let plan = plan_fixture();
    let e = validate_text(
        "Practise forks: {{num:weaknesses.W3.posteriorRate|pct0}} of chances.",
        &[],
        &chat_ev(&plan),
        &chat_rules(&plan),
        "chat.0",
    )
    .unwrap_err();
    assert_eq!(e[0].detail, "suggests W3, not the plan's W4");
    // The first subject after the cue decides: the plan's focus later does not save it.
    assert_eq!(
        chat_codes(
            "Focus on loose pieces at {{num:weaknesses.W1.posteriorRate|pct0}} rather than your \
             goal at {{num:plan.focus.progress.rate|pct0}}."
        ),
        [M]
    );
    // A source the plan does not suggest, named by its verdict row, is a mismatch.
    let mut ev = build_evidence(&input("b2-rapid"));
    add_plan_evidence(&mut ev, &plan_fixture());
    let rules = TextRules {
        implicit_citations: true,
        extra: vec![names_plan_recommendation(vec!["W3".to_owned()], None)],
        ..TextRules::default()
    };
    let e = validate_text(
        "Practise mates: {{num:plan.isItWorking.W4_missed.before.chances|int}} chances.",
        &[],
        &ev,
        &rules,
        "chat.0",
    )
    .unwrap_err();
    assert_eq!(e[0].code, M);
}

#[test]
fn a_chat_paragraph_that_names_nothing_or_suggests_nothing_passes() {
    // A suggestion with no weakness token names nothing a token could check.
    assert_eq!(chat_codes("Practise in the trainer every day."), []);
    // Practice the plan counts is acknowledged, never suggested: `plan.training.*` names no
    // subject, even a source the plan does not suggest.
    assert_eq!(
        chat_codes(
            "Keep practising: {{num:plan.training.lastWeek.bySource.blunder.attempts|int}} \
             blunder positions so far."
        ),
        []
    );
    // "Don't forget to", "make sure to" and "remember to" are instructions, not negations.
    assert_eq!(
        chat_codes(
            "Don't forget to practise loose pieces: {{num:weaknesses.W1.posteriorRate|pct0}}."
        ),
        [M]
    );
    assert_eq!(
        chat_codes(
            "Never forget to work on loose pieces: {{num:weaknesses.W1.posteriorRate|pct0}}."
        ),
        [M]
    );
    assert_eq!(
        chat_codes("Make sure to practise loose pieces: {{num:weaknesses.W1.posteriorRate|pct0}}."),
        [M]
    );
    // A noun, a negation or "drill down" is no suggestion.
    assert_eq!(
        chat_codes("Your work on loose pieces shows: {{num:weaknesses.W1.posteriorRate|pct0}}."),
        []
    );
    assert_eq!(
        chat_codes("Don't practise loose pieces yet: {{num:weaknesses.W1.posteriorRate|pct0}}."),
        []
    );
    assert_eq!(
        chat_codes("Let's drill down into loose pieces: {{num:weaknesses.W1.posteriorRate|pct0}}."),
        []
    );
    // A subject in the sentence before the cue is not what the cue suggests.
    assert_eq!(
        chat_codes("Loose pieces are at {{num:weaknesses.W1.posteriorRate|pct0}}. Practise daily."),
        []
    );
    // A weakness named without a suggestion is an answer, not a recommendation.
    assert_eq!(
        chat_codes("Loose pieces cost you {{num:weaknesses.W1.posteriorRate|pct0}} of chances."),
        []
    );
    // Without a plan nothing is checked.
    let none = TextRules {
        extra: vec![names_plan_recommendation(Vec::new(), None)],
        ..TextRules::default()
    };
    let ev = build_evidence(&input("b2-rapid"));
    assert!(
        validate_text(
            "Work on loose pieces: {{num:weaknesses.W1.posteriorRate|pct0}}.",
            &[],
            &ev,
            &none,
            "chat.0"
        )
        .is_ok()
    );
}

// ---- the weekly review -------------------------------------------------------------------------

fn weekly(plan: Option<PlanContext>) -> WeeklyReviewInput {
    let b2 = ai::testing::load_fixture("b2-rapid");
    let mut v = json!({
        "inputVersion": "weekly-input-v1",
        "timeClass": b2["timeClass"],
        "band": b2["band"],
        "weekStart": "2026-11-16",
        "weekEnd": "2026-11-22",
        "gamesThisWeek": 14,
        "basis": b2["basis"],
        "adherence": null,
        "metricDeltas": [],
        "focusUpdates": [],
        "exemplars": [],
        "changes": [],
    });
    if let Some(p) = plan {
        v["plan"] = plan_json(&p);
    }
    serde_json::from_value(v).unwrap()
}

/// A plan whose trainer also holds short-tactic positions.
fn plan_with_w3() -> PlanContext {
    let mut v = plan_json(&plan_fixture());
    let mut s = v["training"]["lastWeek"]["bySource"][0].clone();
    s["source"] = json!("W3.shallow");
    s["label"] = json!("Missing a short tactic");
    v["training"]["lastWeek"]["bySource"]
        .as_array_mut()
        .unwrap()
        .push(s);
    serde_json::from_value(v).unwrap()
}

fn next_week(w: &WeeklyReviewInput, text: &str) -> Vec<ValidationCode> {
    let ev = build_weekly_evidence(w);
    let rules = weekly_text_rules(w, WeeklyItemKind::NextWeek);
    match validate_text(text, &[], &ev, &rules, "nextWeek.text") {
        Ok(_) => Vec::new(),
        Err(e) => e.into_iter().map(|e| e.code).collect(),
    }
}

const FOCUS_NEXT: &str = "Next week, keep at the \
    {{num:plan.training.lastWeek.bySource.W4_missed.attempts|int}} positions of your focus.";
const OTHER_NEXT: &str = "Next week, try the \
    {{num:plan.training.lastWeek.bySource.W3_shallow.attempts|int}} short tactic positions.";

#[test]
fn next_weeks_advice_leads_with_the_running_focus() {
    let w = weekly(Some(plan_with_w3()));
    assert_eq!(next_week(&w, FOCUS_NEXT), []);
    assert_eq!(next_week(&w, OTHER_NEXT), [M]);
    // The same text is fine in the process, which acknowledges practice.
    let ev = build_weekly_evidence(&w);
    let process = weekly_text_rules(&w, WeeklyItemKind::Process);
    assert!(validate_text(OTHER_NEXT, &[], &ev, &process, "process.text").is_ok());
}

#[test]
fn next_weeks_advice_that_names_nothing_passes() {
    let w = weekly(Some(plan_with_w3()));
    assert_eq!(
        next_week(
            &w,
            "Next week, play slower games and practise your focus every day."
        ),
        []
    );
    // Without a plan, or a plan without a focus, there is no running focus to lead with.
    let mut p = plan_with_w3();
    p.focus = None;
    assert_eq!(next_week(&weekly(Some(p)), OTHER_NEXT), []);
}

#[test]
fn a_weekly_review_drops_mismatched_advice() {
    let w = weekly(Some(plan_with_w3()));
    let item = |t: &str| json!({"text": t, "citations": []});
    let out: WeeklyReviewOutput = serde_json::from_value(json!({
        "headline": item("A steady week of practice."),
        "process": item("You kept going."),
        "outcomes": [],
        "exemplars": [],
        "nextWeek": item(OTHER_NEXT),
    }))
    .unwrap();
    let (content, dropped) = validate_weekly(&out, &w, &build_weekly_evidence(&w));
    assert!(content.next_week.is_none());
    assert_eq!(dropped.len(), 1);
    assert_eq!(dropped[0].path, "nextWeek");
    assert_eq!(dropped[0].errors[0].code, M);
    assert_eq!(
        dropped[0].errors[0].detail,
        "leads with W3, not the running focus W4"
    );
}

#[test]
fn a_get_weakness_result_names_its_weakness() {
    // The chat's usual path: the model cites the numbers of a `get_weakness` result.
    let plan = plan_fixture();
    let mut ev = chat_ev(&plan);
    ev.put_number_path("tools.0.weakness.posteriorRate", 0.31);
    ev.add_rate_path("tools.0.weakness.posteriorRate");
    ev.put_path_subject("tools.0.weakness", "W1");
    let r = validate_text(
        "Work on loose pieces: {{num:tools.0.weakness.posteriorRate|pct0}} of chances.",
        &[],
        &ev,
        &chat_rules(&plan),
        "chat.0",
    );
    assert_eq!(r.unwrap_err()[0].code, M);
    ev.put_path_subject("tools.0.weakness", "W4");
    assert!(
        validate_text(
            "Work on it: {{num:tools.0.weakness.posteriorRate|pct0}} of chances.",
            &[],
            &ev,
            &chat_rules(&plan),
            "chat.0",
        )
        .is_ok()
    );
}
