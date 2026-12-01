import Lean

namespace LexiNorm

def referenceReachable {α : Type} [DecidableEq α] (outputs : List α) (gold : α) : Bool :=
  decide (gold ∈ outputs)

theorem exactSelectionImpliesReachability {α : Type} [DecidableEq α]
    (outputs : List α) (selected gold : α)
    (allowed : selected ∈ outputs) (exact : selected = gold) :
    referenceReachable outputs gold = true := by
  subst gold
  simp [referenceReachable, allowed]

end LexiNorm
