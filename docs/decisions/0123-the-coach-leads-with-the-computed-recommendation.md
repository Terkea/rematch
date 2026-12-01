# 0123. The coach leads with the computed recommendation

Date: 2026-12-01. Status: accepted (lane `coachlead`, branch `feat/coach-leads-with-computed`, issue #55). Builds on ADRs 0060 (facts by reference), 0093 (the validator drops claims, not wording), 0094 (the plan context) and 0105 (the version policy).

## Context

The validator drops a fact the text cannot cite, but nothing checked which recommendation the text puts first. A report could cite a real weakness, with its own exemplars, and still lead with the wrong one; a chat answer could tell a player to work on something other than the focus they chose. Recommendations are computed (the CoachingInput's ranking, `select_focuses`, the player's running focus), and the model only verbalises them, so the check has to be deterministic and read what the text cites, never ask a model.

## Decision

A new validation code, `recommendation_mismatch`, and one module, `backend/crates/ai/src/validator/recommendation.rs`. A mismatch is an ordinary validation failure: the item goes into the repair turn's error list and is dropped if the repair keeps it, so it lands in `report_sections.dropped`, the weekly review's `dropped` and `coach_messages.dropped_count` like any other code. `dropped` is JSON and the web reads codes as strings, so no migration is needed.

**What a text names.** In the report, an item names the weakness of its `weaknessId`; its citations are already tied to that weakness's exemplars (`unrelated_citation`). In the chat and the weekly review, a `num` or `date` token names what its path is about: `weaknesses.<id>`, `focusUpdates.<id>`, `byColor.<colour>.weaknesses.<series>` and `trajectory.thenVsNow.weaknesses.<series>` name a weakness; `plan.isItWorking.<source>` and `plan.training.<window>.bySource.<source>` a trainer source; anything under `plan.focus` the running focus. A series or source names its weakness id (`W4.missed` and `W4_missed` are `W4`); `blunder` and an opening focus name themselves. Timeline changes, metrics, openings and every other path name nothing.

**Report.** The weaknesses section leads with the top-ranked weakness (the smallest `rank`) that has an exemplar (the section skips one without, since it has nothing to cite). The climb plan leads with the first computed focus, or `general` when none is selected. The order is the CoachingInput's: ranks are unique by contract, and an equal rank would go to the one earlier in the input. Nothing is re-ranked. Every returned item before the first one that names the lead is dropped with `recommendation_mismatch`, at `<item>.weaknessId`; when no returned item names the lead, every item is dropped. A lead the model returned first but another check dropped is not a mismatch: the model led correctly, and that check's own error drives the repair.

**Chat.** A paragraph that suggests something, and names a weakness or source by a token, must name at least one of the plan's: the running focus or a trainer source the plan lists. Without a plan, or with a plan that names neither, nothing is checked. "Suggests" is the one place words are read: the folded phrases "focus on", "work on", "practise" or "drill" (`SUGGESTION_CUES`). Past forms ("practised") report practice and are not cues. The check is per paragraph, as every chat check is.

**Weekly review.** Next week's advice, when the plan has a running focus, leads with it: the first subject its tokens name, if any, is the focus. The headline, the process text (which acknowledges practice by source) and the outcomes (each about its own `focusUpdates` entry) are not checked.

**Names nothing.**

- A report section that must recommend and returns no item fails: a section-level drop at `weaknesses.items` or `climbPlan.focuses`, so the repair asks for the lead. That is the "uncited" case: the section's job is the recommendation.
- A chat paragraph or next week's advice that names nothing by a token passes. Neither is obliged to cite a weakness (the chat has no required citation, and the weekly prompt names the focus by its label, in words), a chat answer often answers a question rather than recommends, and the computed focus is printed beside the weekly review (ADR 0091 §8). Reading a weakness's name from words is left out on purpose: the check reads tokens.

The validator is still laxer than the prompts, which is safe (ADR 0093): the chat prompt asks for the focus or a source not yet working, and the check accepts any source the plan lists, so a paragraph that celebrates a source that works is never dropped.

## Options considered

1. **Re-order the report's items server-side** (rejected). An item's text may say "your biggest leak", and moving it would make the text false.
2. **Ask a model whether the text recommends the right thing** (rejected). No LLM-judge gates: the check must be deterministic.
3. **Check every chat paragraph that names a weakness** (rejected). A player who asks about their clock gets an answer about their clock; only a suggestion is a recommendation.
4. **Require the chat suggestion to lead with the focus** (rejected). The plan lists several things a suggestion may name; "names one of them" is the issue's rule and drops fewer honest answers.

## Consequences

- The algorithm version moves by a minor step: only `language.validator_digest` changes, and the replay goldens stay as they are (ADR 0105).
- A weaknesses section or climb plan whose lead fails every check twice is shown without the items behind it rather than led by the wrong weakness.
- A suggestion that names another weakness only in words is not caught, by design.
