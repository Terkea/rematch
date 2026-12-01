//! The recommendation a text names is the computed one (#55, ADR 0123).
//!
//! The validator already drops a fact the text cannot cite (ADRs 0060, 0093). This module checks
//! the one thing a cited text could still get wrong: which weakness it puts first. Everything
//! here reads the computed inputs and the text's reference tokens (or, in the report, the item's
//! `weaknessId`, whose citations C3 already ties to that weakness's exemplars); nothing asks a
//! model, and nothing re-ranks.
//!
//! - **Report.** The weaknesses section leads with [`lead_weakness`] and the climb plan with
//!   [`lead_focus`]. Every returned item before the first one that names the lead is dropped with
//!   `recommendation_mismatch` (all of them when the lead is not returned at all), and a section
//!   that returns no item names nothing and fails at its list path. `validator::section` applies
//!   it.
//! - **Chat.** A paragraph that suggests something ([`is_suggestion`]) and names a weakness or a
//!   trainer source by a token must name one of the plan context's ([`plan_recommendations`]):
//!   the running focus, or a source the player has in the trainer
//!   ([`names_plan_recommendation`]).
//! - **Weekly review.** Next week's advice that names a weakness or source by a token leads with
//!   the running focus. [`leads_with_focus`].
//!
//! A chat paragraph or next week's advice that names nothing by a token passes: neither is
//! obliged to cite a weakness, and words are not read as names (only the suggestion cue is).

use super::focus::GENERAL_FOCUS;
use super::language::folded_words;
use super::text::{TextCtx, TextRule};
use super::tokens::{Token, TokenBody};
use crate::input::types::CoachingInput;
use crate::output::codes::ValidationCode;
use crate::plan::PlanContext;

/// What a reference path names.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Named {
    /// A weakness id (`W4`, `W7a`), a trainer source that is no weakness (`blunder`) or an
    /// opening focus's series key.
    Subject(String),
    /// Anything under `plan.focus`: the running focus, whatever it is.
    PlanFocus,
}

/// The subject of a series key or its path segment: the weakness id before the variant
/// (`W4.missed` and `W4_missed` give `W4`, `W9b` stays `W9b`), else the key itself (`blunder`,
/// `opening:white:<lineKey>`).
pub fn subject_of_series(key: &str) -> String {
    let b = key.as_bytes();
    if b.first() == Some(&b'W') {
        let digits = b[1..].iter().take_while(|c| c.is_ascii_digit()).count();
        if digits > 0 {
            let mut end = 1 + digits;
            if b.get(end).is_some_and(u8::is_ascii_lowercase)
                && b.get(end + 1).is_none_or(|c| matches!(c, b'.' | b'_'))
            {
                end += 1;
            }
            if b.get(end).is_none_or(|c| matches!(c, b'.' | b'_')) {
                return key[..end].to_owned();
            }
        }
    }
    key.to_owned()
}

/// What a `num` or `date` path names, if anything: a weakness row (`weaknesses.<id>`,
/// `focusUpdates.<id>`, `byColor.<colour>.weaknesses.<series>`,
/// `trajectory.thenVsNow.weaknesses.<series>`), a trainer source
/// (`plan.isItWorking.<source>`, `plan.training.<window>.bySource.<source>`) or the running
/// focus (`plan.focus.…`). Timeline changes, metrics and openings name no recommendation.
pub fn named_by_path(path: &str) -> Option<Named> {
    let p: Vec<&str> = path.split('.').collect();
    match p.as_slice() {
        ["plan", "focus", ..] => Some(Named::PlanFocus),
        ["weaknesses" | "focusUpdates", id, ..]
        | ["byColor", _, "weaknesses", id, ..]
        | ["trajectory", "thenVsNow", "weaknesses", id, ..]
        | ["plan", "isItWorking", id, ..]
        | ["plan", "training", _, "bySource", id, ..] => {
            Some(Named::Subject(subject_of_series(id)))
        }
        _ => None,
    }
}

/// The subjects the tokens name, in token order, each once; `plan.focus` paths resolve to
/// `focus` (and name nothing without one).
pub fn named_subjects(tokens: &[Token], focus: Option<&str>) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for t in tokens {
        let path = match &t.body {
            TokenBody::Num { path, .. } | TokenBody::Date { path } => path,
            _ => continue,
        };
        let s = match named_by_path(path) {
            Some(Named::Subject(s)) => s,
            Some(Named::PlanFocus) => match focus {
                Some(f) => f.to_owned(),
                None => continue,
            },
            None => continue,
        };
        if !out.contains(&s) {
            out.push(s);
        }
    }
    out
}

/// The weakness the weaknesses section must lead with: the lowest `rank` among the weaknesses
/// with an exemplar (the section skips one without, since it has no position to cite). Ranks
/// are unique by contract; on a tie the earlier one in the input's order wins. `None` when no
/// weakness has an exemplar.
pub fn lead_weakness(input: &CoachingInput) -> Option<&str> {
    let mut lead: Option<&crate::input::types::RankedWeakness> = None;
    for w in input.weaknesses.iter().filter(|w| !w.exemplars.is_empty()) {
        if lead.is_none_or(|l| w.rank < l.rank) {
            lead = Some(w);
        }
    }
    lead.map(|w| w.id.as_str())
}

/// The focus the climb plan must lead with: the first computed focus
/// ([`super::focus::select_focuses`] keeps rank order), or [`GENERAL_FOCUS`] without one.
pub fn lead_focus(focuses: &[String]) -> &str {
    focuses.first().map_or(GENERAL_FOCUS, String::as_str)
}

/// The running focus's subject.
pub fn focus_subject(plan: &PlanContext) -> Option<String> {
    plan.focus
        .as_ref()
        .map(|f| subject_of_series(&f.series_key))
}

/// What a chat suggestion may name (ADR 0094): the running focus, then every trainer source the
/// plan lists (`isItWorking`, then the practice windows' `bySource`), each once. So every
/// subject a `plan.…` token names is one of them. Empty: the plan recommends nothing.
pub fn plan_recommendations(plan: &PlanContext) -> Vec<String> {
    let mut out: Vec<String> = focus_subject(plan).into_iter().collect();
    let sources = plan.is_it_working.iter().map(|s| &s.source).chain(
        [&plan.training.last_week, &plan.training.last_month]
            .into_iter()
            .flat_map(|w| w.by_source.iter().map(|s| &s.source)),
    );
    for s in sources {
        let s = subject_of_series(s);
        if !out.contains(&s) {
            out.push(s);
        }
    }
    out
}

/// The phrases that make a paragraph a suggestion: "focus on", "work on", "practise" and
/// "drill" ("drills" folds to it). Past forms ("practised", "worked on") report practice and
/// are not cues.
pub const SUGGESTION_CUES: [&str; 4] = ["focus on", "work on", "practise", "drill"];

/// The paragraph suggests a drill or a focus: its stripped text holds a [`SUGGESTION_CUES`]
/// phrase as whole words, both sides folded alike ([`folded_words`]).
pub fn is_suggestion(stripped: &str) -> bool {
    let words = folded_words(stripped);
    SUGGESTION_CUES.iter().any(|cue| {
        let cue = folded_words(cue);
        words.windows(cue.len()).any(|w| w == cue.as_slice())
    })
}

fn listed(xs: &[String]) -> String {
    xs.join(", ")
}

/// Chat (ADR 0123): a suggestion that names a subject by a token names one of `allowed`
/// ([`plan_recommendations`], the running focus first) (`recommendation_mismatch`).
pub fn names_plan_recommendation(allowed: Vec<String>, focus: Option<String>) -> TextRule {
    Box::new(move |stripped: &str, ctx: &TextCtx| {
        if allowed.is_empty() || !is_suggestion(stripped) {
            return Vec::new();
        }
        let named = named_subjects(ctx.tokens, focus.as_deref());
        if named.is_empty() || named.iter().any(|s| allowed.contains(s)) {
            return Vec::new();
        }
        vec![(
            ValidationCode::RecommendationMismatch,
            format!(
                "suggests {}, not the plan's {}",
                listed(&named),
                listed(&allowed)
            ),
        )]
    })
}

/// Weekly review (ADR 0123): the first subject the tokens name, if any, is the running focus
/// `focus` (`recommendation_mismatch`).
pub fn leads_with_focus(focus: String) -> TextRule {
    Box::new(
        move |_: &str, ctx: &TextCtx| match named_subjects(ctx.tokens, Some(&focus)).first() {
            Some(first) if *first != focus => vec![(
                ValidationCode::RecommendationMismatch,
                format!("leads with {first}, not the running focus {focus}"),
            )],
            _ => Vec::new(),
        },
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn subjects_of_series_keys_and_segments() {
        for (k, s) in [
            ("W4.missed", "W4"),
            ("W4_missed", "W4"),
            ("W3.shallow", "W3"),
            ("W9b", "W9b"),
            ("W7a", "W7a"),
            ("W12", "W12"),
            ("W9a_x", "W9a"),
            ("blunder", "blunder"),
            ("opening:white:italian", "opening:white:italian"),
            ("Wx", "Wx"),
            ("W4ab", "W4ab"),
        ] {
            assert_eq!(subject_of_series(k), s, "{k}");
        }
    }

    #[test]
    fn paths_that_name_a_recommendation() {
        let s = |x: &str| Some(Named::Subject(x.to_owned()));
        assert_eq!(named_by_path("weaknesses.W1.posteriorRate"), s("W1"));
        assert_eq!(named_by_path("focusUpdates.W3.pImp"), s("W3"));
        assert_eq!(
            named_by_path("byColor.white.weaknesses.W4_missed.rate"),
            s("W4")
        );
        assert_eq!(
            named_by_path("trajectory.thenVsNow.weaknesses.W9b.now"),
            s("W9b")
        );
        assert_eq!(
            named_by_path("plan.isItWorking.W3_shallow.after.rate"),
            s("W3")
        );
        assert_eq!(
            named_by_path("plan.training.lastWeek.bySource.blunder.attempts"),
            s("blunder")
        );
        assert_eq!(
            named_by_path("plan.focus.progress.rate"),
            Some(Named::PlanFocus)
        );
        for p in [
            "basis.analysedGames",
            "changes.W4_missed.rateAfter",
            "plan.training.lastWeek.daysPractised",
            "plan.patterns.drilled.rate",
            "metricDeltas.accuracy.after.value",
        ] {
            assert_eq!(named_by_path(p), None, "{p}");
        }
    }

    #[test]
    fn suggestion_cues_are_whole_words() {
        assert!(is_suggestion("Focus on § this week."));
        assert!(is_suggestion("Let's work on it."));
        assert!(is_suggestion("Practise the § positions."));
        assert!(is_suggestion("The next drills are short."));
        assert!(!is_suggestion("You practised on § days."));
        assert!(!is_suggestion("You worked on it, and your focus held."));
        assert!(!is_suggestion("A drilling rig."));
    }
}
