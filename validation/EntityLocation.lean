import Std

namespace LexiNorm.EntityLocation

structure Mention where
  before : List String
  focal : String
  afterTokens : List String

def locate {α : Type} (find : List String → List String → List α)
    (m : Mention) := find m.before m.afterTokens

theorem same_anchors {α : Type} (find : List String → List String → List α)
    (m n : Mention) (left : m.before = n.before) (right : m.afterTokens = n.afterTokens) :
    locate find m = locate find n := by
  simp [locate, left, right]

def provisional {α : Type} (correct wrong : List α) : Prop :=
  correct.length = 1 ∧ wrong.length ≠ 1

theorem dual_unique_excluded {α : Type} (a b : α) :
    ¬ provisional [a] [b] := by simp [provisional]

theorem unique_interval {α : Type} {a b : α} {xs : List α}
    (single : xs = [a]) (alsoCandidate : b ∈ xs) : b = a := by
  simpa [single] using alsoCandidate

theorem unanimous_single_value {α : Type} {xs : List α} {w a b : α}
    (member : w ∈ xs) (one : ∀ x ∈ xs, x = a) (two : ∀ x ∈ xs, x = b) :
    a = b := (one w member).symm.trans (two w member)

def extend {α : Type} (base extra : List α) : List α :=
  if base.isEmpty then extra else base

theorem preserve_existing {α : Type} (first : α) (rest extra : List α) :
    extend (first :: rest) extra = first :: rest := by simp [extend]

theorem two_sided_in_right_only {α : Type} (base right : List α)
    (agrees : α → Bool) {span : α}
    (h : span ∈ extend base (right.filter agrees)) :
    span ∈ extend base right := by
  cases base with
  | nil => simpa [extend] using (List.mem_filter.mp (by simpa [extend] using h)).1
  | cons head tail => simpa [extend] using h

theorem fixed_right_exact {a b truthStart truthEnd : Nat} :
    (a, b) = (truthStart, truthEnd) ↔ a = truthStart ∧ b = truthEnd := by simp

theorem last_word_cannot_restore_multiword {last first stop : Nat}
    (later : first < last) : (last, stop) ≠ (first, stop) := by
  intro eq
  have h : last = first := congrArg Prod.fst eq
  omega

theorem exclusive_page_unique {α : Type} (support : α → Nat) {p q : α}
    (qEnough : 3 ≤ support q) (zeroElsewhere : ∀ x, x ≠ p → support x = 0) :
    q = p := by
  by_cases h : q = p
  · exact h
  · have hz := zeroElsewhere q h
    omega

theorem exact_gain_over_copy (kept harmed repaired : Int) :
    (kept + repaired) - (kept + harmed) = repaired - harmed := by omega

-- Each unscored supplied span can change the paired exact-score difference
-- by at most one in either direction, independent of its unknown reading.
theorem unscored_gain_bounds (repaired harmed missing extraRepairs extraHarms : Nat)
    (disjointCounts : extraRepairs + extraHarms ≤ missing) :
    (repaired : Int) - harmed - missing ≤
      ((repaired : Int) + extraRepairs) - (harmed + (extraHarms : Int)) ∧
    ((repaired : Int) + extraRepairs) - (harmed + (extraHarms : Int)) ≤
      (repaired : Int) - harmed + missing := by omega

theorem identical_outputs_contribute_zero {α : Type} [DecidableEq α]
    (prediction copied reference : α) (same : prediction = copied) :
    (if prediction = reference then (1 : Int) else 0) -
    (if copied = reference then (1 : Int) else 0) = 0 := by simp [same]

end LexiNorm.EntityLocation
