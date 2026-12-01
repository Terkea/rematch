# 0123. The coach leads with the computed recommendation

Date: 2026-12-01. Status: accepted (lane `coachlead`, branch `feat/coach-leads-with-computed`, issue #55). Builds on ADRs 0060 (facts by reference), 0093 (the validator drops claims, not wording), 0094 (the plan context) and 0105 (the version policy).

## Context

The validator drops a fact the text cannot cite, but nothing checked which recommendation the text puts first. A report could cite a real weakness, with its own exemplars, and still lead with the wrong one; a chat answer could tell a player to work on something other than the focus they chose. Recommendations are computed (the CoachingInput's ranking, `select_focuses`, the player's running focus), and the model only verbalises them, so the check has to be deterministic and read what the text cites, never ask a model.

## Decision

A new validation code, `recommendation_mismatch`, and one module, `backend/crates/ai/src/validator/recommendation.rs`. A mismatch is an ordinary validation failure: the item goes into the repair turn's error list and is dropped if the repair keeps it, so it lands in `report_sections.dropped`, the weekly review's `dropped` and `coach_messages.dropped_count` like any other code. `dropped` is JSON and the web reads codes as strings, so no migration is needed.

**What a text names.** In the report, an item names the weakness of its `weaknessId`; its citations are already tied to that weakness's exemplars (`unrelated_citation`). In the chat and the weekly review, a `num` or `date` token names what its path is about: `weaknesses.<id>`, `focusUpdates.<id>`, `byColor.<colour>.weaknesses.<series>` and `trajectory.thenVsNow.weaknesses.<series>` name a weakness; `tools.<k>.weakness.…` names the weakness the chat's `get_weakness` call returned (the tool records its id in the evidence, `path_subjects`), which is how most chat answers cite one; `plan.isItWorking.<source>` and `plan.training.<window>.bySource.<source>` name a trainer source; anything under `plan.focus` the running focus. Timeline changes, metrics, openings and every other path name nothing. Subjects are compared in one form: a key or id goes through the evidence's own path-segment mapping (`path_segment`: `.`, `|`, `:` and spaces become `_`), then keeps its weakness id when it starts with one, so the focus key `W4.missed` and the path segment `W4_missed` are both `W4`; `blunder` and an opening focus keep their whole segment.

**Report.** The weaknesses section leads with the top-ranked weakness (the smallest `rank`) that has an exemplar (the section skips one without, since it has nothing to cite). The climb plan leads with the first computed focus, or `general` when none is selected. The order is the CoachingInput's: ranks are unique by contract, and an equal rank would go to the one earlier in the input. Nothing is re-ranked. The kept items must start with the lead. Every returned item before the first one that names the lead is dropped with `recommendation_mismatch`, at `<item>.weaknessId`. When the lead is not returned, or another check drops it (a leaked number, `drill_not_allowed`), every kept item after it is dropped with `recommendation_mismatch` too: none may lead in its place. The section then fails like any other, is repaired once, and what still fails is dropped.

**Chat.** Each suggestion cue in a paragraph is checked on its own: the first weakness or source a token names after the cue, before its sentence ends, must be one the plan suggests. Naming the plan's focus later in the sentence does not help ("focus on {{W9}} rather than {{plan.focus}}" fails), and a cue with no subject after it in its sentence names nothing. What the plan suggests is ADR 0094 §7's "suggest the next drill in the trainer for the focus or a source that is not working yet": the running focus, and every `isItWorking` source whose verdict is not `lower`. A token of the plan's practice counts (`plan.training.…`) is skipped: it says what was done, not what to do next, so "keep practising: {{plan.training.lastWeek.bySource.blunder.attempts}} positions" passes even though the plan does not suggest blunders. A source the plan names only by a verdict row whose rate went down is no suggestion of it. Without a plan, or with a plan that suggests nothing, nothing is checked. The check is per paragraph, as every chat check is.

**Cues.** The cues are the one place words are read, and the rule is deterministic. A paragraph is split into words (lowercased, apostrophes kept), tokens, clause ends (`,` `;` `:` brackets, dashes) and sentence ends (`.` `!` `?`). A cue is "practise", "practice", "practising", "practicing", "drill" or "drills", or the pair "focus on" or "work on". It is a verb, so a suggestion, unless the word right before it is a determiner or possessive ("your", "my", "our", "their", "his", "her", "its", "the", "a", "an", "this", "that", "these"): "your work on" and "the drills" are nouns. "drill down" is no cue. A cue is skipped when its clause has a negation before it: "don't", "never", "do not" or "not yet". A negation right before "forget" does not negate: "don't forget to", "do not forget to" and "never forget to" are instructions, as are "make sure to" and "remember to", which hold no negation. Past forms ("practised", "worked on") report practice and are not cues.

**Weekly review.** Next week's advice, when the plan has a running focus, leads with it: the first subject its tokens name, if any, is the focus. The headline, the process text (which acknowledges practice by source) and the outcomes (each about its own `focusUpdates` entry) are not checked.

**Names nothing.**

- A report section that must recommend and returns no item fails: a section-level drop at `weaknesses.items` or `climbPlan.focuses`, so the repair asks for the lead. That is the "uncited" case: the section's job is the recommendation.
- A chat paragraph or next week's advice that names nothing by a token passes. Neither is obliged to cite a weakness (the chat has no required citation, and the weekly prompt names the focus by its label, in words), a chat answer often answers a question rather than recommends, and the computed focus is printed beside the weekly review (ADR 0091 §8). Reading a weakness's name from words is left out on purpose: the check reads tokens.

A paragraph that celebrates a source that works ("since your drills began", "you practised") has no cue, so it is never dropped.

## Options considered

1. **Re-order the report's items server-side** (rejected). An item's text may say "your biggest leak", and moving it would make the text false.
2. **Ask a model whether the text recommends the right thing** (rejected). No LLM-judge gates: the check must be deterministic.
3. **Check every chat paragraph that names a weakness** (rejected). A player who asks about their clock gets an answer about their clock; only a suggestion is a recommendation.
4. **Accept a chat suggestion that names any allowed subject anywhere** (rejected in review). "Focus on {{W9}} rather than your focus" names the focus and still recommends W9; the first subject after the cue is what it suggests.
5. **Allow every trainer source the plan lists** (rejected in review). ADR 0094 lets the coach suggest the focus or a source not working yet, not every source with practice.

## Consequences

- The algorithm version moves by a minor step: only `language.validator_digest` changes, and the replay goldens stay as they are (ADR 0105).
- A weaknesses section or climb plan whose lead fails its checks after the repair is shown without the items behind it rather than led by the wrong weakness.
- A suggestion that names another weakness only in words is not caught, by design.
