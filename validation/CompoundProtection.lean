import Lean

namespace LexiNorm

def positives (values : List Bool) : Nat :=
  (values.filter id).length

def paired (pairs : List (Bool × Bool)) (left right : Bool) : Nat :=
  (pairs.filter fun row => row.1 == left && row.2 == right).length

theorem pairedCountIdentity (pairs : List (Bool × Bool)) :
    positives (pairs.map Prod.fst) + paired pairs false true =
      positives (pairs.map Prod.snd) + paired pairs true false := by
  induction pairs with
  | nil => rfl
  | cons pair rest ih =>
    obtain ⟨left, right⟩ := pair
    cases left <;> cases right <;>
      simp [positives, paired, List.filter, Nat.add_assoc, Nat.add_left_comm,
        Nat.add_comm] at * <;> omega

def retained (structuralAllowed passesVeto : Bool) : Bool :=
  structuralAllowed && passesVeto

theorem retainedRequiresStructural (structuralAllowed passesVeto : Bool)
    (selected : retained structuralAllowed passesVeto = true) :
    structuralAllowed = true := by
  cases structuralAllowed <;> simp [retained] at *

end LexiNorm
