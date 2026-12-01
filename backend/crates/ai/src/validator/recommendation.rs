//! The recommendation a text names is the computed one (#55, ADR 0123).
//!
//! The validator already drops a fact the text cannot cite (ADRs 0060, 0093). This module checks
//! the one thing a cited text could still get wrong: which weakness it puts first. Everything
//! here reads the computed inputs and the text's reference tokens (or, in the report, the item's
//! `weaknessId`, whose citations C3 already ties to that weakness's exemplars); nothing asks a
//! model, and nothing re-ranks.
//!
//! - **Report.** The weaknesses section leads with [`lead_weakness`] and the climb plan with
//!   [`lead_focus`]. The kept items must start with the lead: every returned item before it is
//!   dropped with `recommendation_mismatch`, and so is every item after it when the lead itself
//!   is dropped or missing; a section that returns no item names nothing and fails at its list
//!   path. `validator::section` applies it.
//! - **Chat.** After each suggestion cue ([`suggestion_cues`]), the first weakness or trainer
//!   source a token names in that sentence must be one the plan suggests
//!   ([`plan_recommendations`]: the running focus and the trainer sources not working yet)
//!   ([`names_plan_recommendation`]).
//! - **Weekly review.** Next week's advice that names a weakness or source by a token leads with
//!   the running focus ([`leads_with_focus`]).
//!
//! A chat paragraph or next week's advice that names nothing by a token passes: neither is
//! obliged to cite a weakness, and words are not read as names (only the suggestion cue is).
//!
//! Subjects are compared in one form: an id or key goes through the evidence's path-segment
//! mapping ([`path_segment`]) and then keeps its weakness id ([`subject_of`]), so a focus key
//! `W4.missed` and a path segment `W4_missed` are both `W4`.

use super::evidence::{Evidence, path_segment};
use super::focus::GENERAL_FOCUS;
use super::text::{TextCtx, TextRule};
use super::tokens::{Token, TokenBody};
use crate::input::types::CoachingInput;
use crate::output::codes::ValidationCode;
use crate::plan::{EfficacyVerdict, PlanContext};

/// What a reference path names.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Named {
    /// A subject in [`subject_of`]'s form.
    Subject(String),
    /// Anything under `plan.focus`: the running focus, whatever it is.
    PlanFocus,
}

/// The one form subjects are compared in: the key's path segment ([`path_segment`]), cut to
/// its weakness id when it starts with one (`W4.missed` and `W4_missed` give `W4`, `W9b` stays
/// `W9b`), else the whole segment (`blunder`, `opening_white_<lineKey>`).
pub fn subject_of(key: &str) -> String {
    let seg = path_segment(key);
    let b = seg.as_bytes();
    if b.first() == Some(&b'W') {
        let digits = b[1..].iter().take_while(|c| c.is_ascii_digit()).count();
        if digits > 0 {
            let mut end = 1 + digits;
            if b.get(end).is_some_and(u8::is_ascii_lowercase)
                && b.get(end + 1).is_none_or(|c| *c == b'_')
            {
                end += 1;
            }
            if b.get(end).is_none_or(|c| *c == b'_') {
                return seg[..end].to_owned();
            }
        }
    }
    seg
}

/// What a `num` or `date` path names, if anything: a weakness row (`weaknesses.<id>`,
/// `focusUpdates.<id>`, `byColor.<colour>.weaknesses.<series>`,
/// `trajectory.thenVsNow.weaknesses.<series>`), a chat tool's weakness
/// (`tools.<k>.weakness.…`, by the id `get_weakness` recorded in `ev`), a trainer source
/// (`plan.isItWorking.<source>`, `plan.training.<window>.bySource.<source>`) or the running
/// focus (`plan.focus.…`). Timeline changes, metrics and openings name no recommendation.
pub fn named_by_path(path: &str, ev: &Evidence) -> Option<Named> {
    let p: Vec<&str> = path.split('.').collect();
    match p.as_slice() {
        ["plan", "focus", ..] => Some(Named::PlanFocus),
        ["tools", k, "weakness", ..] => ev
            .path_subjects
            .get(&format!("tools.{k}.weakness"))
            .map(|id| Named::Subject(subject_of(id))),
        ["weaknesses" | "focusUpdates", id, ..]
        | ["byColor", _, "weaknesses", id, ..]
        | ["trajectory", "thenVsNow", "weaknesses", id, ..]
        | ["plan", "isItWorking", id, ..]
        | ["plan", "training", _, "bySource", id, ..] => Some(Named::Subject(subject_of(id))),
        _ => None,
    }
}

/// The subject one token names; `plan.focus` paths resolve to `focus` (nothing without one).
fn subject_of_token(t: &Token, ev: &Evidence, focus: Option<&str>) -> Option<String> {
    let path = match &t.body {
        TokenBody::Num { path, .. } | TokenBody::Date { path } => path,
        _ => return None,
    };
    match named_by_path(path, ev)? {
        Named::Subject(s) => Some(s),
        Named::PlanFocus => focus.map(str::to_owned),
    }
}

/// The subjects the tokens name, in token order, each once.
pub fn named_subjects(tokens: &[Token], ev: &Evidence, focus: Option<&str>) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for s in tokens.iter().filter_map(|t| subject_of_token(t, ev, focus)) {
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
    plan.focus.as_ref().map(|f| subject_of(&f.series_key))
}

/// What the plan suggests (ADR 0094 §7: "suggest the next drill in the trainer for the focus or
/// a source that is not working yet"): the running focus, then each `isItWorking` source whose
/// verdict is not `lower`, each once. Empty: the plan suggests nothing.
pub fn plan_recommendations(plan: &PlanContext) -> Vec<String> {
    let mut out: Vec<String> = focus_subject(plan).into_iter().collect();
    for s in plan
        .is_it_working
        .iter()
        .filter(|s| s.verdict != EfficacyVerdict::Lower)
    {
        let s = subject_of(&s.source);
        if !out.contains(&s) {
            out.push(s);
        }
    }
    out
}

// ---- suggestion cues ----------------------------------------------------------------------

/// A piece of a paragraph, for the cue rules.
#[derive(Clone, Debug, PartialEq, Eq)]
enum Piece {
    /// A lowercased word, apostrophes kept as `'`.
    Word(String),
    /// A reference token: its index in the paragraph's tokens.
    Tok(usize),
    /// `,`, `;`, `:`, a bracket or a dash: the clause ends.
    Clause,
    /// `.`, `!` or `?`: the sentence ends.
    Sentence,
}

fn pieces(canonical: &str, tokens: &[Token]) -> Vec<Piece> {
    let mut out = Vec::new();
    let mut word = String::new();
    let flush = |w: &mut String, out: &mut Vec<Piece>| {
        let t = w.trim_matches('\'');
        if !t.is_empty() {
            out.push(Piece::Word(t.to_owned()));
        }
        w.clear();
    };
    let mut toks: Vec<(usize, usize)> = tokens
        .iter()
        .enumerate()
        .map(|(i, t)| (t.index, i))
        .collect();
    toks.sort_unstable();
    let mut next = toks.into_iter().peekable();
    let mut i = 0;
    while i < canonical.len() {
        if let Some(&(at, k)) = next.peek()
            && at == i
        {
            flush(&mut word, &mut out);
            out.push(Piece::Tok(k));
            i += tokens[k].raw.len();
            next.next();
            continue;
        }
        let Some(c) = canonical[i..].chars().next() else {
            break;
        };
        i += c.len_utf8();
        if c.is_alphanumeric() {
            word.extend(c.to_lowercase());
        } else if matches!(c, '\'' | '\u{2019}') {
            word.push('\'');
        } else {
            flush(&mut word, &mut out);
            match c {
                '.' | '!' | '?' => out.push(Piece::Sentence),
                ',' | ';' | ':' | '(' | ')' | '\u{2013}' | '\u{2014}' => out.push(Piece::Clause),
                _ => {}
            }
        }
    }
    flush(&mut word, &mut out);
    out
}

/// The verbs of a suggestion, one word each: "practise" in both spellings and its "-ing"
/// forms, "drill" and "drills".
const CUE_WORDS: [&str; 6] = [
    "practise",
    "practice",
    "practising",
    "practicing",
    "drill",
    "drills",
];
/// The two-word cues: "focus on", "work on".
const CUE_PAIRS: [(&str, &str); 2] = [("focus", "on"), ("work", "on")];
/// A word before a cue that makes it a noun ("your work on", "the drills"), not a verb.
const DETERMINERS: [&str; 13] = [
    "your", "my", "our", "their", "his", "her", "its", "the", "a", "an", "this", "that", "these",
];
/// A word earlier in the clause that negates a cue ("don't", "never"); "do not" and "not yet"
/// are the two-word negations. A negation right before "forget" ("don't forget to") does not
/// negate; "make sure to" and "remember to" hold no negation.
const NEGATIONS: [&str; 3] = ["don't", "dont", "never"];

fn word(p: Option<&Piece>) -> Option<&str> {
    match p {
        Some(Piece::Word(w)) => Some(w),
        _ => None,
    }
}

/// The piece indexes where a suggestion cue ends. A cue is a [`CUE_WORDS`] word or a
/// [`CUE_PAIRS`] pair, used as a verb: not right after a [`DETERMINERS`] word, "drill" not
/// followed by "down", and no negation ([`NEGATIONS`], "do not", "not yet") earlier in its
/// clause.
fn cue_ends(ps: &[Piece]) -> Vec<usize> {
    let mut out = Vec::new();
    let mut clause_start = 0;
    for (i, p) in ps.iter().enumerate() {
        let w = match p {
            Piece::Word(w) => w.as_str(),
            Piece::Clause | Piece::Sentence => {
                clause_start = i + 1;
                continue;
            }
            Piece::Tok(_) => continue,
        };
        let end = if CUE_WORDS.contains(&w) {
            if w.starts_with("drill") && word(ps.get(i + 1)) == Some("down") {
                continue;
            }
            i
        } else if CUE_PAIRS
            .iter()
            .any(|(a, b)| *a == w && word(ps.get(i + 1)) == Some(*b))
        {
            i + 1
        } else {
            continue;
        };
        if i > 0 && word(ps.get(i - 1)).is_some_and(|d| DETERMINERS.contains(&d)) {
            continue;
        }
        let before: Vec<&str> = ps[clause_start..i]
            .iter()
            .filter_map(|p| word(Some(p)))
            .collect();
        // "Don't forget to", "do not forget to" and "never forget to" are instructions: a
        // negation right before "forget" does not negate.
        let forgets = |k: usize| before.get(k + 1) == Some(&"forget");
        let negated = before
            .iter()
            .enumerate()
            .any(|(k, w)| NEGATIONS.contains(w) && !forgets(k))
            || before
                .windows(2)
                .enumerate()
                .any(|(k, b)| (b == ["do", "not"] && !forgets(k + 1)) || b == ["not", "yet"]);
        if !negated {
            out.push(end);
        }
    }
    out
}

/// The cue phrases of a paragraph's text, as [`names_plan_recommendation`] reads them (for
/// tests and the ADR's examples): each cue's words.
pub fn suggestion_cues(text: &str) -> Vec<String> {
    let parsed = super::tokens::parse_tokens(text);
    let canonical = super::tokens::canonical_for_tokens(text);
    let ps = pieces(&canonical, &parsed.tokens);
    cue_ends(&ps)
        .into_iter()
        .filter_map(|e| {
            let w = word(ps.get(e))?;
            Some(match word(ps.get(e.wrapping_sub(1))) {
                Some(a) if w == "on" => format!("{a} on"),
                _ => w.to_owned(),
            })
        })
        .collect()
}

/// A token of the plan's practice counts (`plan.training.…`): it acknowledges practice done
/// and names no subject for a chat suggestion.
fn is_practice_count(t: &Token) -> bool {
    matches!(&t.body, TokenBody::Num { path, .. } | TokenBody::Date { path }
        if path.starts_with("plan.training."))
}

/// Chat (ADR 0123): after each suggestion cue, the first subject a token names before the
/// sentence ends, skipping the plan's practice counts ([`is_practice_count`]), is one of
/// `allowed` ([`plan_recommendations`]) (`recommendation_mismatch`).
/// A cue followed by no subject in its sentence names nothing and passes.
pub fn names_plan_recommendation(allowed: Vec<String>, focus: Option<String>) -> TextRule {
    Box::new(move |_: &str, ctx: &TextCtx| {
        if allowed.is_empty() {
            return Vec::new();
        }
        let ps = pieces(ctx.canonical, ctx.tokens);
        let mut out = Vec::new();
        for end in cue_ends(&ps) {
            let first = ps[end + 1..]
                .iter()
                .take_while(|p| **p != Piece::Sentence)
                .find_map(|p| match p {
                    // The plan's practice counts say what was done, not what to do next.
                    Piece::Tok(k) if !is_practice_count(&ctx.tokens[*k]) => {
                        subject_of_token(&ctx.tokens[*k], ctx.evidence, focus.as_deref())
                    }
                    _ => None,
                });
            if let Some(s) = first
                && !allowed.contains(&s)
            {
                let detail = format!("suggests {s}, not the plan's {}", allowed.join(", "));
                if !out.iter().any(|(_, d)| *d == detail) {
                    out.push((ValidationCode::RecommendationMismatch, detail));
                }
            }
        }
        out
    })
}

/// Weekly review (ADR 0123): the first subject the tokens name, if any, is the running focus
/// `focus` (`recommendation_mismatch`).
pub fn leads_with_focus(focus: String) -> TextRule {
    Box::new(move |_: &str, ctx: &TextCtx| {
        match named_subjects(ctx.tokens, ctx.evidence, Some(&focus)).first() {
            Some(first) if *first != focus => vec![(
                ValidationCode::RecommendationMismatch,
                format!("leads with {first}, not the running focus {focus}"),
            )],
            _ => Vec::new(),
        }
    })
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
            ("opening:white:italian", "opening_white_italian"),
            ("Wx", "Wx"),
            ("W4ab", "W4ab"),
        ] {
            assert_eq!(subject_of(k), s, "{k}");
        }
    }

    #[test]
    fn paths_that_name_a_recommendation() {
        let mut ev = Evidence::default();
        ev.put_path_subject("tools.2.weakness", "W9b");
        let s = |x: &str| Some(Named::Subject(x.to_owned()));
        let n = |p: &str| named_by_path(p, &ev);
        assert_eq!(n("weaknesses.W1.posteriorRate"), s("W1"));
        assert_eq!(n("focusUpdates.W3.pImp"), s("W3"));
        assert_eq!(n("byColor.white.weaknesses.W4_missed.rate"), s("W4"));
        assert_eq!(n("trajectory.thenVsNow.weaknesses.W9b.now"), s("W9b"));
        assert_eq!(n("plan.isItWorking.W3_shallow.after.rate"), s("W3"));
        assert_eq!(
            n("plan.training.lastWeek.bySource.blunder.attempts"),
            s("blunder")
        );
        assert_eq!(n("tools.2.weakness.posteriorRate"), s("W9b"));
        assert_eq!(n("plan.focus.progress.rate"), Some(Named::PlanFocus));
        for p in [
            "basis.analysedGames",
            "changes.W4_missed.rateAfter",
            "plan.training.lastWeek.daysPractised",
            "plan.patterns.drilled.rate",
            "metricDeltas.accuracy.after.value",
            "tools.3.weakness.posteriorRate",
            "tools.2.games.0.accuracy",
        ] {
            assert_eq!(n(p), None, "{p}");
        }
    }

    #[test]
    fn suggestion_cues_are_verbs_in_a_positive_clause() {
        let cues = |t: &str| suggestion_cues(t);
        assert_eq!(cues("Focus on this week."), ["focus on"]);
        assert_eq!(cues("Let's work on it."), ["work on"]);
        assert_eq!(cues("Practise the positions."), ["practise"]);
        assert_eq!(cues("Practice them daily."), ["practice"]);
        assert_eq!(
            cues("Keep practising, and keep practicing."),
            ["practising", "practicing"]
        );
        assert_eq!(cues("Next, drill the endings."), ["drill"]);
        assert!(cues("You practised on most days.").is_empty());
        assert!(cues("Your work on it shows, and your focus on it held.").is_empty());
        assert!(cues("The drills went well.").is_empty());
        assert!(cues("Let's drill down into that game.").is_empty());
        assert!(cues("Don't practise that yet.").is_empty());
        assert!(cues("Do not focus on it now.").is_empty());
        assert!(cues("It is not yet time to work on it.").is_empty());
        assert!(cues("Never drill it twice.").is_empty());
        // A negation ends with its clause.
        assert_eq!(cues("Don't rush, practise the positions."), ["practise"]);
        assert!(cues("A drilling rig.").is_empty());
        // Instructions, not negations.
        assert_eq!(cues("Don't forget to practise them."), ["practise"]);
        assert_eq!(cues("Do not forget to work on it."), ["work on"]);
        assert_eq!(
            cues("Make sure to drill it, and remember to practise."),
            ["drill", "practise"]
        );
    }
}
