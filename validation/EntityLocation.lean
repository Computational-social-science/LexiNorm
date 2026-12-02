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

end LexiNorm.EntityLocation
